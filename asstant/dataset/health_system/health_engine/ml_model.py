"""Species-aware diagnostic model: TF-IDF + ``SGDClassifier(loss='log_loss')``
with pure-Python stdlib TF-IDF fallback when scikit-learn/joblib/numpy are unavailable.

Design:
* One model per species — strict species isolation: ``species="chicken"`` can
  only ever score chicken diseases.
* Baseline: each KB disease becomes one TF-IDF document (name + definition +
  symptom tags/text). In M2, ingested dataset rows augment the corpus.
* Persistence: single file per species, written atomically (``.tmp`` +
  ``os.replace``).
* Incremental learning: ``learn_from_case`` adapts to confirmed cases; it NEVER
  writes to the ``diseases`` table (treatment protocols stay vet-owned), and
  every call is audited in ``case_history``.
"""
from __future__ import annotations

import json
import math
import os
import re
from collections import Counter
from pathlib import Path
from typing import Any, Iterable

try:
    import joblib
    import numpy as np
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.linear_model import SGDClassifier
    _HAS_SKLEARN = True
except ImportError:  # pragma: no cover - pure-Python offline fallback
    joblib = None  # type: ignore[assignment]
    np = None  # type: ignore[assignment]
    TfidfVectorizer = None  # type: ignore[assignment,misc]
    SGDClassifier = None  # type: ignore[assignment,misc]
    _HAS_SKLEARN = False

from . import database
from .schema import DISCLAIMER, DiagnosisResult, DiseaseRecord, URGENCY_RANK

_TOK_RE = re.compile(r"[a-z0-9_]{2,}|\b[a-z0-9]+\b", re.IGNORECASE)


def _tokenize(text: str) -> list[str]:
    return [t.lower() for t in _TOK_RE.findall(str(text or ""))]


class DiseaseModel:
    """Diagnostic model for a single species."""

    def __init__(
        self,
        species: str,
        db: Any,
        model_path: str | Path | None = None,
    ) -> None:
        self.species = species
        self._db = db
        self._path = Path(model_path) if model_path else None
        self._records: dict[str, DiseaseRecord] = {
            r.id: r for r in database.list_diseases(db, species)
        }
        if not self._records:
            raise ValueError(f"no KB diseases for species {species!r}")
        self._classes: list[str] = sorted(self._records)
        self._samples: list[tuple[str, str]] = []
        self.dropped_samples = 0

        # Pure-Python fallback index fields
        self._idf: dict[str, float] = {}
        self._class_vecs: dict[str, dict[str, float]] = {}
        self._class_norms: dict[str, float] = {}
        self._class_boost: dict[str, dict[str, float]] = {}

        if _HAS_SKLEARN and self._path and self._path.exists():
            try:
                payload = joblib.load(self._path)
                self._vectorizer = payload["vectorizer"]
                self._clf = payload["clf"]
                self._samples = list(payload.get("samples", []))
                return
            except Exception:
                pass
        if not _HAS_SKLEARN and self._path:
            py_path = self._py_cache_path()
            if py_path and py_path.exists():
                try:
                    raw = json.loads(py_path.read_text(encoding="utf-8"))
                    if isinstance(raw, dict) and raw.get("species") == self.species:
                        self._samples = [
                            (str(t), str(lbl))
                            for t, lbl in (raw.get("samples") or [])
                            if str(lbl) in self._records
                        ]
                        self._class_boost = {
                            str(k): {str(tk): float(tv) for tk, tv in v.items()}
                            for k, v in (raw.get("boost") or {}).items()
                            if str(k) in self._records and isinstance(v, dict)
                        }
                        if self._samples:
                            self._fit_pure_python(self._samples)
                            return
                except Exception:
                    pass
        self._fit_baseline()

    def _py_cache_path(self) -> Path | None:
        if self._path is None:
            return None
        return self._path.with_suffix(".pymodel.json")

    # ------------------------------------------------------------------ fit

    @staticmethod
    def _doc_text(rec: DiseaseRecord) -> str:
        return rec.feature_text()

    def _fit_pure_python(self, pairs: list[tuple[str, str]]) -> None:
        """Fit a deterministic normalized TF-IDF index over KB + extra samples."""
        by_class_tokens: dict[str, Counter[str]] = {c: Counter() for c in self._classes}
        for text, lbl in pairs:
            if lbl not in self._records:
                continue
            by_class_tokens[lbl].update(_tokenize(text))

        # Apply any incremental learned boosts
        for lbl, bmap in self._class_boost.items():
            if lbl in by_class_tokens:
                for tok, w in bmap.items():
                    by_class_tokens[lbl][tok] += w  # type: ignore[assignment]

        n_docs = max(1, len(self._classes))
        df: Counter[str] = Counter()
        for c in self._classes:
            df.update(by_class_tokens[c].keys())
        self._idf = {
            tok: math.log((1.0 + n_docs) / (1.0 + count)) + 1.0
            for tok, count in df.items()
        }

        self._class_vecs = {}
        self._class_norms = {}
        for c in self._classes:
            cnt = by_class_tokens[c]
            vec: dict[str, float] = {}
            norm_sq = 0.0
            for tok, tf in cnt.items():
                if tf <= 0:
                    continue
                w = (1.0 + math.log(float(tf))) * self._idf.get(tok, 1.0)
                vec[tok] = w
                norm_sq += w * w
            self._class_vecs[c] = vec
            self._class_norms[c] = math.sqrt(norm_sq) if norm_sq > 0 else 1.0

    def _fit_baseline(self) -> None:
        """Fit TF-IDF + SGD (or pure-Python TF-IDF fallback) over KB documents."""
        docs = [self._doc_text(self._records[c]) for c in self._classes]
        self._samples = list(zip(docs, self._classes))
        if _HAS_SKLEARN:
            self._vectorizer = TfidfVectorizer(lowercase=True)
            x = self._vectorizer.fit_transform(docs)
            self._clf = SGDClassifier(loss="log_loss", random_state=42)
            self._clf.fit(x, np.array(self._classes))
        else:
            self._fit_pure_python(self._samples)
        self._save()

    # ---------------------------------------------------- M2: corpus training

    def train(self, extra_samples: list[tuple[str, str]] | None = None) -> int:
        """Retrain the pipeline on KB documents + ingested ``(text, label)`` pairs."""
        self.dropped_samples = 0
        pairs: list[tuple[str, str]] = [
            (self._doc_text(self._records[c]), c) for c in self._classes
        ]
        for text, label in extra_samples or []:
            if label not in self._records or not text:
                self.dropped_samples += 1
                continue
            pairs.append((text, label))
        texts = [t for t, _ in pairs]
        labels = [l for _, l in pairs]
        self._samples = pairs
        if _HAS_SKLEARN:
            self._vectorizer = TfidfVectorizer(lowercase=True)
            x = self._vectorizer.fit_transform(texts)
            self._clf = SGDClassifier(loss="log_loss", random_state=42)
            self._clf.fit(x, np.array(labels))
        else:
            self._fit_pure_python(pairs)
        self._save()
        return len(pairs)

    def _save(self) -> None:
        """Atomically persist the model (tmp file + ``os.replace``)."""
        if self._path is None:
            return
        if _HAS_SKLEARN:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self._path.with_suffix(self._path.suffix + ".tmp")
            joblib.dump(
                {
                    "species": self.species,
                    "vectorizer": self._vectorizer,
                    "clf": self._clf,
                    "samples": self._samples,
                },
                tmp,
            )
            os.replace(tmp, self._path)
        else:
            py_path = self._py_cache_path()
            if py_path is None:
                return
            py_path.parent.mkdir(parents=True, exist_ok=True)
            tmp = py_path.with_suffix(py_path.suffix + ".tmp")
            tmp.write_text(
                json.dumps(
                    {
                        "species": self.species,
                        "samples": self._samples,
                        "boost": self._class_boost,
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            os.replace(tmp, py_path)

    @classmethod
    def load_or_train(
        cls: type, species: str, db: Any, model_path: str | Path
    ) -> "DiseaseModel":
        """Load from disk, or fit + save the baseline on first use."""
        return cls(species, db, model_path)

    # ----------------------------------------------------------------- input

    @staticmethod
    def input_text(
        symptoms: Iterable[str] | None, notes: str | None
    ) -> str:
        """Combine structured tags and free text into one normalized string."""
        parts = [str(s).strip().lower() for s in (symptoms or []) if str(s).strip()]
        if notes and notes.strip():
            parts.append(notes.strip().lower())
        return " ".join(parts)

    # -------------------------------------------------------------- diagnose

    def _diagnose_pure_python(self, text: str, top_k: int) -> list[DiagnosisResult]:
        q_counts = Counter(t for t in _tokenize(text) if t in self._idf)
        if not q_counts:
            return []
        q_vec: dict[str, float] = {}
        q_norm_sq = 0.0
        for tok, tf in q_counts.items():
            w = (1.0 + math.log(float(tf))) * self._idf[tok]
            q_vec[tok] = w
            q_norm_sq += w * w
        q_norm = math.sqrt(q_norm_sq) if q_norm_sq > 0 else 1.0

        raw_sims: list[tuple[str, float]] = []
        for c in self._classes:
            c_vec = self._class_vecs.get(c) or {}
            dot = sum(w * c_vec.get(tok, 0.0) for tok, w in q_vec.items())
            if dot <= 0.0:
                continue
            sim = dot / (q_norm * (self._class_norms.get(c, 1.0)))
            # Boost exact symptom-tag matches
            rec = self._records[c]
            tag_hits = sum(
                1 for s in rec.symptoms
                if any(part in q_counts for part in _tokenize(s.tag))
            )
            score = sim + 0.08 * tag_hits
            raw_sims.append((c, score))
        if not raw_sims:
            return []

        # Softmax calibration over matching classes so confidences sum cleanly in (0, 1]
        max_s = max(s for _, s in raw_sims)
        exps = [(c, math.exp((s - max_s) * 8.0)) for c, s in raw_sims]
        total_exp = sum(e for _, e in exps) or 1.0
        ranked = sorted(((c, e / total_exp) for c, e in exps), key=lambda t: t[1], reverse=True)
        return [self._result(c, p) for c, p in ranked[:top_k] if p > 0.0]

    def diagnose(
        self,
        symptoms: Iterable[str] | None = None,
        notes: str | None = None,
        top_k: int = 3,
    ) -> list[DiagnosisResult]:
        """Top-``k`` probable diseases for this species, with KB-merged fields."""
        text = self.input_text(symptoms, notes)
        results: list[DiagnosisResult] = []
        if _HAS_SKLEARN:
            x = self._vectorizer.transform([text])
            if x.sum() > 0:
                proba = self._clf.predict_proba(x)[0]
                ranked = sorted(zip(self._clf.classes_, proba), key=lambda t: t[1], reverse=True)
                for disease_id, p in ranked[:top_k]:
                    p = float(p)
                    if p <= 0.0:
                        continue
                    results.append(self._result(str(disease_id), p))
        else:
            results = self._diagnose_pure_python(text, top_k=top_k)

        if not results:
            by_urgency = sorted(
                self._classes, key=lambda c: URGENCY_RANK[self._records[c].urgency_level], reverse=True
            )
            results = [self._result(c, 0.0) for c in by_urgency[:top_k]]
        return results

    def _result(self, disease_id: str, confidence: float) -> DiagnosisResult:
        rec = self._records[disease_id]
        return DiagnosisResult(
            species=self.species,
            disease_id=disease_id,
            disease_name=rec.name,
            confidence=round(confidence, 4),
            definition=rec.definition,
            symptoms=[s.to_dict() for s in rec.symptoms],
            treatment_methods=rec.treatment_methods,
            notes=rec.notes,
            urgency_level=rec.urgency_level,
            disclaimer=DISCLAIMER,
        )

    # -------------------------------------------------- incremental learning

    def learn_from_case(
        self,
        symptoms: Iterable[str] | None,
        confirmed_disease_id: str,
        notes: str | None = None,
        sample_weight: float = 2.0,
        animal_id: str | None = None,
    ) -> int:
        """Safely adapt to a confirmed/corrected diagnosis."""
        if confirmed_disease_id not in self._records:
            raise ValueError(
                f"unknown disease {confirmed_disease_id!r} for species {self.species!r}"
            )
        text = self.input_text(symptoms, notes)
        predicted = self.diagnose(symptoms, notes, top_k=1)
        predicted_id = predicted[0].disease_id if predicted else None

        if _HAS_SKLEARN:
            x = self._vectorizer.transform([text])
            self._clf.partial_fit(
                x,
                np.array([confirmed_disease_id]),
                classes=np.array(self._classes),
                sample_weight=np.array([sample_weight]),
            )
            self._samples.append((text, confirmed_disease_id))
        else:
            bmap = self._class_boost.setdefault(confirmed_disease_id, {})
            for tok in _tokenize(text):
                bmap[tok] = float(bmap.get(tok, 0.0)) + float(sample_weight)
            self._samples.append((text, confirmed_disease_id))
            self._fit_pure_python(self._samples)

        case_id = database.log_case(
            self._db,
            animal_id=animal_id,
            species=self.species,
            input_symptoms=text,
            predicted_disease_id=predicted_id,
            confirmed_disease_id=confirmed_disease_id,
            is_verified=True,
        )
        self._save()
        return case_id
