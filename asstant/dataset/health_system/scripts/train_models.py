"""M2: ingest source datasets, retrain the per-species pipelines, write the
accuracy report (``asstant/dataset/health_system/accuracy_report.md``).

All paths are canonical (computed from this file) — run from anywhere::

    server/.venv/Scripts/python.exe server/asstant/dataset/health_system/scripts/train_models.py
"""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

SERVER = Path(__file__).resolve().parents[4]  # server/
ROOT = SERVER.parent  # repo root
HS = SERVER / "asstant" / "dataset" / "health_system"
sys.path.insert(0, str(HS))

from health_engine import database, ingestion  # noqa: E402
from health_engine.ml_model import DiseaseModel  # noqa: E402
from health_engine.schema import SPECIES  # noqa: E402

CATTLE_DIR = (
    ROOT / "health_sources"
    / "Cattle-disease-prediction-using-Machine-Learning-main"
    / "Cattle-disease-prediction-using-Machine-Learning-main"
)
ANIMAL_DISEASE_CSV = ROOT / "health_sources" / "archive (2)" / "animal_disease_dataset.csv"
CLEANED_CSV = ROOT / "health_sources" / "archive (4)" / "cleaned_animal_disease_prediction.csv"
DIAGNOSA_CSV = ROOT / "health_sources" / "archive (3)" / "Diagnosa.csv"
REPORT_PATH = HS / "accuracy_report.md"


def collect_samples(db: sqlite3.Connection) -> tuple[
    dict[str, list[tuple[str, str]]], dict[str, int], dict[str, dict[str, int]]
]:
    """Ingest every source, KB-ground it, split by pipeline species."""
    kb_ids = {rec.id for rec in database.list_diseases(db)}
    raw: dict[str, list[dict[str, str]]] = {
        "cow": ingestion.from_cattle_ml_csv(CATTLE_DIR / "Training.csv"),
        "sheep": [],
    }
    ruminant = ingestion.from_animal_disease_csv(ANIMAL_DISEASE_CSV)
    raw["cow"] += [s for s in ruminant if s["species"] == "cow"]
    raw["sheep"] += [s for s in ruminant if s["species"] == "sheep"]
    cleaned = ingestion.from_cleaned_prediction_csv(CLEANED_CSV)
    raw["cow"] += [s for s in cleaned if s["species"] == "cow"]
    raw["sheep"] += [s for s in cleaned if s["species"] == "sheep"]
    raw["chicken"] = []

    pairs: dict[str, list[tuple[str, str]]] = {sp: [] for sp in SPECIES}
    dropped: dict[str, int] = {sp: 0 for sp in SPECIES}
    dropped_labels: dict[str, dict[str, int]] = {sp: {} for sp in SPECIES}
    for sp in SPECIES:
        for s in raw.get(sp, []):
            if s["disease_id"] in kb_ids:
                pairs[sp].append((s["feature_text"], s["disease_id"]))
            else:
                dropped[sp] += 1
                dl = dropped_labels[sp]
                dl[s["disease_id"]] = dl.get(s["disease_id"], 0) + 1
    return pairs, dropped, dropped_labels


def evaluate(model: DiseaseModel, cases: list[tuple[str, str]]) -> dict[str, Any]:
    """cases: (feature_text, expected disease id). Returns top-1/top-3 accuracy."""
    if not cases:
        return {"n": 0, "top1": 0.0, "top3": 0.0, "errors": []}
    t1 = t3 = 0
    errors: list[str] = []
    for text, expected in cases:
        res = model.diagnose(symptoms=text.split(" "), top_k=3)
        ids = [r.disease_id for r in res]
        if ids and ids[0] == expected:
            t1 += 1
        if expected in ids:
            t3 += 1
        else:
            errors.append(f"{expected} -> {ids}")
    return {"n": len(cases), "top1": t1 / len(cases), "top3": t3 / len(cases), "errors": errors}


def kb_self_cases(db: sqlite3.Connection) -> dict[str, list[tuple[str, str]]]:
    """For each KB disease: its own symptom tags + definition words as input."""
    out: dict[str, list[tuple[str, str]]] = {sp: [] for sp in SPECIES}
    for rec in database.list_diseases(db):
        text = " ".join(
            [rec.name.lower()] + [s.tag for s in rec.symptoms]
        )
        out[rec.species].append((text, rec.id))
    return out


def main() -> None:
    """Full M2 pipeline: ingest, per-class cap, train, evaluate, write the report."""
    import health_engine

    # The KB DB and model files are derived artifacts: rebuild from the full
    # seed directory so the extended entries are present.
    from health_engine import _DEFAULT_DB, _DEFAULT_MODELS_DIR

    if _DEFAULT_DB.exists():
        _DEFAULT_DB.unlink()
    for sp in SPECIES:
        for stale in (_DEFAULT_MODELS_DIR / f"{sp}.joblib",
                      _DEFAULT_MODELS_DIR.parent / "models_baseline" / f"{sp}.joblib"):
            if stale.exists():
                stale.unlink()

    db = health_engine.ensure_db()  # package data dir, default seed dir
    kb_ids = {rec.id for rec in database.list_diseases(db)}
    print(f"KB: {len(kb_ids)} diseases "
          f"({sum(1 for r in kb_ids)} loaded)")

    pairs, dropped, dropped_labels = collect_samples(db)
    for sp in SPECIES:
        print(f"{sp}: {len(pairs[sp])} samples (dropped {dropped[sp]} unmapped)")

    # 1) baseline (KB-only) evaluation on the cattle hold-out
    baseline_dir = _DEFAULT_MODELS_DIR.parent / "models_baseline"
    baseline = DiseaseModel("cow", db, baseline_dir / "cow.joblib")
    holdout = ingestion.from_cattle_ml_csv(CATTLE_DIR / "Testing.csv")
    baseline_res = evaluate(baseline, [(s["feature_text"], s["disease_id"]) for s in holdout])

    # 2) retrain on ingested corpora (KB-grounded) into the default model dir.
    #    Per-class capping keeps class priors roughly uniform so KB-only
    #    diseases are not buried under dominant classes (blackleg/anthrax).
    import numpy as np
    from collections import defaultdict

    MAX_PER_CLASS = 512
    capped_counts: dict[str, int] = {}
    for sp in SPECIES:
        per_class: dict[str, list[str]] = defaultdict(list)
        for text, label in pairs[sp]:
            per_class[label].append(text)
        capped: list[tuple[str, str]] = []
        for label in sorted(per_class):
            texts = per_class[label]
            if len(texts) > MAX_PER_CLASS:
                rng = np.random.default_rng(42)
                idx = sorted(rng.choice(len(texts), MAX_PER_CLASS, replace=False).tolist())
                texts = [texts[i] for i in idx]
            capped.extend((t, label) for t in texts)
        model = DiseaseModel.load_or_train(sp, db, _DEFAULT_MODELS_DIR / f"{sp}.joblib")
        n_used = model.train(capped)
        capped_counts[sp] = len(capped)
        print(f"{sp}: trained on {n_used} samples "
              f"(capped {sum(len(v) for v in per_class.values())} -> {len(capped)})")

    # 3) trained-model evaluation
    report: dict[str, dict[str, Any]] = {}
    for sp in SPECIES:
        model = DiseaseModel.load_or_train(sp, db, _DEFAULT_MODELS_DIR / f"{sp}.joblib")
        report[sp] = {
            "n_samples": len(pairs[sp]),
            "dropped_unmapped": dropped[sp],
            "kb_self": evaluate(model, kb_self_cases(db)[sp]),
        }
    trained = DiseaseModel.load_or_train("cow", db, _DEFAULT_MODELS_DIR / "cow.joblib")
    report["cow"]["holdout_testing_csv"] = evaluate(
        trained, [(s["feature_text"], s["disease_id"]) for s in holdout]
    )
    report["cow"]["holdout_baseline"] = baseline_res

    lines = [
        "# Health Engine — M2 Training & Accuracy Report",
        "",
        "Corpora: `health_sources/Cattle-disease-prediction-using-Machine-Learning-main/…/Training.csv` "
        "(2 044 cow rows), `health_sources/archive (2)/animal_disease_dataset.csv` "
        "(43 778 ruminant rows, bovine→cow / ovine→sheep), "
        "`health_sources/archive (4)/cleaned_animal_disease_prediction.csv` "
        "(431 rows, cow/sheep/goat kept). All labels KB-grounded; unmapped rows dropped.",
        "",
        "| species | corpus rows | trained (capped) | dropped unmapped | KB self top-1 | KB self top-3 |",
        "|---|---|---|---|---|---|",
    ]
    for sp in SPECIES:
        r = report[sp]
        lines.append(
            f"| {sp} | {r['n_samples']} | {capped_counts[sp]} | {r['dropped_unmapped']} | "
            f"{r['kb_self']['top1']:.0%} | {r['kb_self']['top3']:.0%} |"
        )
    lines += [
        "",
        "## Cattle hold-out (`Testing.csv`, 26 rows — one per disease)",
        "",
        f"Per-class cap: {MAX_PER_CLASS} samples (class-prior balancing).",
        "",
    ]
    for sp in SPECIES:
        if dropped_labels[sp]:
            top = sorted(dropped_labels[sp].items(), key=lambda t: -t[1])
            lines.append(
                f"Dropped unmapped targets ({sp}): "
                + ", ".join(f"{t} ×{n}" for t, n in top)
            )
    lines += [
        "",
        f"- baseline (KB documents only): top-1 {baseline_res['top1']:.0%}, "
        f"top-3 {baseline_res['top3']:.0%}",
        f"- trained (KB + ingested corpora): top-1 {report['cow']['holdout_testing_csv']['top1']:.0%}, "
        f"top-3 {report['cow']['holdout_testing_csv']['top3']:.0%}",
        "",
        "Top misclassifications (trained):",
    ]
    lines += [f"- `{e}`" for e in report["cow"]["holdout_testing_csv"]["errors"][:10]]
    lines += [
        "",
        "## Notes",
        "",
        "- Models persist atomically to `server/asstant/dataset/health_system/health_engine/data/models/<species>.joblib`.",
        "- Baseline comparison models live under `health_engine/data/models_baseline/`.",
        f"- `health_sources/archive (3)/Diagnosa.csv` is parsed+deduplicated "
        f"({len(ingestion.from_diagnosa_csv(DIAGNOSA_CSV))} unique rows). The ID→EN "
        "translation pass is done (M5): the new English rows live in "
        "`health_engine/seed/seed_diagnosa.json` (dispositions in "
        "`asstant/dataset/health_system/diagnosa_mapping.json`) and feed the pipelines as KB-self "
        "samples; the raw Indonesian CSV itself is not used for training.",
        "- 100% offline, scikit-learn only.",
        "",
    ]
    REPORT_PATH.write_text("\n".join(lines), encoding="utf-8")
    print(f"report written: {REPORT_PATH.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
