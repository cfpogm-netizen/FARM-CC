"""health_engine — offline-first Multi-Species Livestock Health & Diagnostic Engine.

Public API:

* :func:`diagnose` — top-3 probable diseases (per species) from symptom tags
  and/or free text, each merged with the full KB row + vet disclaimer.
* :func:`learn_from_case` — safe incremental learning (``partial_fit``) on a
  confirmed/corrected diagnosis; KB content is never modified.
* :func:`search_kb` — full-text search over the Veterinary Knowledge Base.
* :func:`list_kb` — browse the whole KB (optionally one species), no query.
* :func:`get_disease` — fetch one KB disease by id.

100% offline, <50 MB RAM, no cloud APIs. See ``plan.md`` / ``sources.md``
in this folder and ``health_sources/plan.txt`` for the full spec.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from . import database
from .ml_model import DiseaseModel
from .schema import (
    DISCLAIMER,
    SPECIES,
    URGENCY_LEVELS,
    DiagnosisResult,
    DiseaseRecord,
    Symptom,
)

__version__ = "0.1.0"
__all__ = [
    "DISCLAIMER",
    "SPECIES",
    "URGENCY_LEVELS",
    "DiagnosisResult",
    "DiseaseModel",
    "DiseaseRecord",
    "Symptom",
    "diagnose",
    "ensure_db",
    "get_disease",
    "learn_from_case",
    "list_kb",
    "search_kb",
]

#: Default on-disk locations (canonical, relative to this package).
_DEFAULT_DB = Path(__file__).resolve().parent / "data" / "vet_knowledge.db"
_DEFAULT_MODELS_DIR = Path(__file__).resolve().parent / "data" / "models"
_DEFAULT_SEED_DIR = Path(__file__).resolve().parent / "seed"


def ensure_db(
    db_path: str | Path | None = None,
    seed_path: str | Path | None = None,
) -> Any:
    """Open the KB database, loading the seed on first run. Returns the connection."""
    return database.ensure_db(db_path or _DEFAULT_DB, seed_path or _DEFAULT_SEED_DIR)


def _model_path(models_dir: str | Path | None, species: str) -> Path:
    base = Path(models_dir) if models_dir else _DEFAULT_MODELS_DIR
    return base / f"{species}.joblib"


def diagnose(
    species: str,
    symptoms: list[str] | None = None,
    notes: str | None = None,
    top_k: int = 3,
    *,
    db_path: str | Path | None = None,
    models_dir: str | Path | None = None,
) -> list[DiagnosisResult]:
    """Return the top-``k`` probable diseases for ``species``.

    ``symptoms`` are standardized tags (any string works; unknown tags are
    simply ignored by the TF-IDF vocabulary) and ``notes`` is free text.
    """
    if species not in SPECIES:
        raise ValueError(f"unsupported species {species!r}; expected one of {SPECIES}")
    conn = database.ensure_db(db_path or _DEFAULT_DB, _DEFAULT_SEED_DIR)
    model = DiseaseModel.load_or_train(species, conn, _model_path(models_dir, species))
    return model.diagnose(symptoms, notes, top_k=top_k)


def learn_from_case(
    species: str,
    symptoms: list[str] | None,
    confirmed_disease_id: str,
    sample_weight: float = 2.0,
    *,
    notes: str | None = None,
    animal_id: str | None = None,
    db_path: str | Path | None = None,
    models_dir: str | Path | None = None,
) -> int:
    """Adapt the model to a confirmed diagnosis; returns the new ``case_id``."""
    if species not in SPECIES:
        raise ValueError(f"unsupported species {species!r}; expected one of {SPECIES}")
    conn = database.ensure_db(db_path or _DEFAULT_DB, _DEFAULT_SEED_DIR)
    model = DiseaseModel.load_or_train(species, conn, _model_path(models_dir, species))
    return model.learn_from_case(
        symptoms,
        confirmed_disease_id,
        notes=notes,
        sample_weight=sample_weight,
        animal_id=animal_id,
    )


def search_kb(
    query: str,
    species: str | None = None,
    limit: int = 10,
    *,
    db_path: str | Path | None = None,
) -> list[DiseaseRecord]:
    """Full-text (FTS5) search over the KB; returns matching :class:`DiseaseRecord`."""
    conn = database.ensure_db(db_path or _DEFAULT_DB, _DEFAULT_SEED_DIR)
    return database.search_kb(conn, query, species=species, limit=limit)


def list_kb(
    species: str | None = None,
    limit: int | None = None,
    *,
    db_path: str | Path | None = None,
) -> list[DiseaseRecord]:
    """Browse the KB (all diseases, or one species); no text query.

    ``limit`` truncates the listing (``None`` = everything).
    """
    if species is not None and species not in SPECIES:
        raise ValueError(f"unsupported species {species!r}; expected one of {SPECIES}")
    conn = database.ensure_db(db_path or _DEFAULT_DB, _DEFAULT_SEED_DIR)
    out = database.list_diseases(conn, species)
    return out[: int(limit)] if limit else out


def get_disease(
    disease_id: str,
    *,
    db_path: str | Path | None = None,
) -> DiseaseRecord | None:
    """Fetch one KB disease by id (``None`` when unknown)."""
    conn = database.ensure_db(db_path or _DEFAULT_DB, _DEFAULT_SEED_DIR)
    return database.get_disease(conn, str(disease_id))
