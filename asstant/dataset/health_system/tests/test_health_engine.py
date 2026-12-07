"""M1+M2 pytest suite: KB, search, diagnosis, species isolation,
incremental learning, ingestion normalizers, corpus training.

Run from the repo root:
    .venv/Scripts/python -m pytest server/asstant/dataset/health_system/tests -q
(or inside server/:  .venv/Scripts/python -m pytest asstant/dataset/health_system/tests -q)
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from health_engine import (
    DISCLAIMER,
    SPECIES,
    DiagnosisResult,
    DiseaseModel,
    learn_from_case,
    search_kb,
)
from health_engine import database as dbm
from health_engine.ingestion import (
    from_animal_disease_csv,
    from_cattle_ml_csv,
    from_cleaned_prediction_csv,
    from_diagnosa_csv,
    map_cattle_ml_label,
)
from health_engine.schema import DiseaseRecord

SEED_DIR = Path(__file__).resolve().parents[1] / "health_engine" / "seed"
ROOT = Path(__file__).resolve().parents[5]  # repo root
CATTLE_TESTING = (
    ROOT / "health_sources"
    / "Cattle-disease-prediction-using-Machine-Learning-main"
    / "Cattle-disease-prediction-using-Machine-Learning-main"
    / "Testing.csv"
)
ANIMAL_CSV = ROOT / "health_sources" / "archive (2)" / "animal_disease_dataset.csv"
CLEANED_CSV = ROOT / "health_sources" / "archive (4)" / "cleaned_animal_disease_prediction.csv"
DIAGNOSA_CSV = ROOT / "health_sources" / "archive (3)" / "Diagnosa.csv"


def _require_source(p: Path) -> None:
    if not p.is_file():
        pytest.skip(f"source dataset not present: {p.name}")


# ------------------------------------------------------------------ fixtures

@pytest.fixture()
def db(tmp_path: Path):
    conn = dbm.init_db(tmp_path / "vet.db")
    dbm.load_seed(conn, SEED_DIR)  # whole seed directory (base + extended)
    yield conn
    conn.close()


@pytest.fixture()
def models_dir(tmp_path: Path) -> Path:
    d = tmp_path / "models"
    d.mkdir()
    return d


def _kb_fingerprint(conn) -> str:
    """Hash of every row's vet-owned fields — must never change after learning."""
    rows = conn.execute(
        "SELECT id, definition, treatment_methods, notes, urgency_level"
        " FROM diseases ORDER BY id"
    ).fetchall()
    return hashlib.sha256(json.dumps([dict(r) for r in rows]).encode()).hexdigest()


def _confidence(model: DiseaseModel, symptoms, target: str, top_k=5) -> float:
    for r in model.diagnose(symptoms, top_k=top_k):
        if r.disease_id == target:
            return r.confidence
    return 0.0


# ------------------------------------------------------------------- schema

def test_seed_schema_valid(db):
    for rec in dbm.list_diseases(db):
        assert rec.species in SPECIES
        assert rec.urgency_level in ("low", "medium", "high", "critical_notifiable")
        assert rec.definition.strip(), rec.id
        assert rec.symptoms, f"{rec.id} has no symptoms"
        assert rec.treatment_methods.strip(), rec.id


def test_seed_counts_per_species(db):
    counts: dict[str, int] = {}
    for rec in dbm.list_diseases(db):
        counts[rec.species] = counts.get(rec.species, 0) + 1
    # M5: +22 cow / +2 sheep from the Diagnosa translation pass (seed_diagnosa.json)
    assert counts == {"cow": 52, "sheep": 13, "chicken": 5}, counts


def test_base_seed_counts(tmp_path: Path):
    """The original M1 seed file alone still loads on its own (5/5/5)."""
    base = SEED_DIR / "seed_diseases.json"
    conn = dbm.init_db(tmp_path / "base.db")
    try:
        assert dbm.load_seed(conn, base) == 15
    finally:
        conn.close()


def test_bad_species_rejected():
    with pytest.raises(ValueError):
        DiseaseRecord(id="x", species="donkey", name="X", definition="d")
    with pytest.raises(ValueError):
        DiseaseRecord(id="x", species="cow", name="X", definition="d", urgency_level="urgent")


# -------------------------------------------------------------- kb + search

def test_kb_export_import_roundtrip(db, tmp_path):
    rows = dbm.export_kb(db)
    # 46 base seed + 24 M5 Diagnosa-pass rows
    assert len(rows) == 70
    db2 = dbm.init_db(tmp_path / "vet2.db")
    try:
        assert dbm.import_kb(db2, rows) == 70
        assert [d.id for d in dbm.list_diseases(db2, "cow")] == [
            d.id for d in dbm.list_diseases(db, "cow")
        ]
        assert dbm.get_disease(db2, "cow_mastitis").definition == dbm.get_disease(
            db, "cow_mastitis"
        ).definition
    finally:
        db2.close()


def test_fts_search(db):
    ids = [d.id for d in dbm.search_kb(db, "mastitis", species="cow")]
    assert "cow_mastitis" in ids
    ids = [d.id for d in dbm.search_kb(db, "coccidiosis", species="chicken")]
    assert "chicken_coccidiosis" in ids
    # LIKE fallback path: a single word that FTS may treat as stopword-ish
    ids = [d.id for d in dbm.search_kb(db, "hypocalcemia", species="cow")]
    assert "cow_milk_fever" in ids


def test_public_search_kb(tmp_path):
    db_path = tmp_path / "d.db"
    results = search_kb("lameness", species="sheep", db_path=db_path, limit=5)
    assert results and all(r.species == "sheep" for r in results)


# --------------------------------------------------------------- diagnosis

@pytest.fixture()
def cow_model(db, models_dir):
    return DiseaseModel("cow", db, models_dir / "cow.joblib")


def test_diagnose_relevance(cow_model):
    top = cow_model.diagnose(["udder_swelling", "clotted_or_watery_milk", "udder_pain"], top_k=3)
    assert top, "no diagnosis returned"
    assert top[0].disease_id == "cow_mastitis", [r.disease_id for r in top]


def test_diagnose_free_text(cow_model):
    top = cow_model.diagnose(
        notes="my cow is down after calving, cold ears, not ruminating", top_k=3
    )
    assert top[0].disease_id == "cow_milk_fever", [r.disease_id for r in top]


def test_top3_ordering_and_species(cow_model):
    res = cow_model.diagnose(["fever", "lameness"], top_k=3)
    assert len(res) <= 3
    assert all(r.species == "cow" for r in res)
    confs = [r.confidence for r in res]
    assert confs == sorted(confs, reverse=True), confs


def test_species_isolation_chicken(db, models_dir):
    model = DiseaseModel("chicken", db, models_dir / "chicken.joblib")
    res = model.diagnose(["bloody_diarrhea", "pale_birds"], top_k=3)
    assert res and all(r.species == "chicken" for r in res)
    assert all(r.disease_id.startswith("chicken_") for r in res)


def test_species_isolation_sheep(db, models_dir):
    model = DiseaseModel("sheep", db, models_dir / "sheep.joblib")
    res = model.diagnose(["diarrhea", "dehydration"], top_k=3)
    assert res and all(r.disease_id.startswith("sheep_") for r in res)


def test_zero_overlap_fallback_is_deterministic(cow_model):
    res = cow_model.diagnose(["zzz_totally_unknown_token"], top_k=3)
    assert len(res) == 3
    assert all(r.confidence == 0.0 for r in res)
    # urgency-ordered: notifiable first
    assert res[0].urgency_level == "critical_notifiable"


def test_result_carries_kb_fields_and_disclaimer(cow_model):
    r: DiagnosisResult = cow_model.diagnose(["udder_swelling"], top_k=1)[0]
    assert r.definition and r.treatment_methods and r.notes
    assert r.disclaimer == DISCLAIMER
    assert "veterinarian" in r.disclaimer


# ------------------------------------------------------- incremental learning

def test_learn_from_case_improves_confidence(cow_model):
    symptoms = ["fever", "anorexia"]
    target = "cow_milk_fever"
    before = _confidence(cow_model, symptoms, target)
    cow_model.learn_from_case(symptoms, target, sample_weight=50.0)
    after1 = _confidence(cow_model, symptoms, target)
    cow_model.learn_from_case(symptoms, target, sample_weight=50.0)
    after2 = _confidence(cow_model, symptoms, target)
    assert after1 > before
    assert after2 >= after1, (after1, after2)


def test_learn_from_case_unknown_disease_rejected(cow_model):
    with pytest.raises(ValueError):
        cow_model.learn_from_case(["fever"], "cow_nonexistent_disease")
    with pytest.raises(ValueError):
        cow_model.learn_from_case(["fever"], "sheep_pox")


def test_learn_never_touches_kb(db, models_dir):
    model = DiseaseModel("cow", db, models_dir / "cow.joblib")
    fp_before = _kb_fingerprint(db)
    model.learn_from_case(["fever", "anorexia"], "cow_milk_fever", sample_weight=50.0)
    model.learn_from_case(["fever", "anorexia"], "cow_milk_fever", sample_weight=50.0)
    assert _kb_fingerprint(db) == fp_before


def test_learn_logs_case_history(db, models_dir):
    model = DiseaseModel("cow", db, models_dir / "cow.joblib")
    case_id = model.learn_from_case(
        ["fever", "anorexia"], "cow_milk_fever", animal_id="cow-42"
    )
    cases = dbm.list_cases(db, limit=5, species="cow")
    assert len(cases) == 1
    row = cases[0]
    assert row["case_id"] == case_id
    assert row["confirmed_disease_id"] == "cow_milk_fever"
    assert row["animal_id"] == "cow-42"
    assert row["is_verified"] == 1
    assert row["predicted_disease_id"]


# --------------------------------------------------------------- persistence

def test_model_persistence_roundtrip(db, models_dir):
    path = models_dir / "cow.joblib"
    m1 = DiseaseModel("cow", db, path)
    m1.learn_from_case(["fever", "anorexia"], "cow_milk_fever", sample_weight=50.0)
    m2 = DiseaseModel("cow", db, path)  # reload from disk
    assert m2._samples == m1._samples
    assert _confidence(m2, ["fever", "anorexia"], "cow_milk_fever") > 0.0


def test_no_stray_tmp_files(db, models_dir):
    m = DiseaseModel("cow", db, models_dir / "cow.joblib")
    m.learn_from_case(["fever"], "cow_mastitis")
    leftovers = list(models_dir.glob("*.tmp"))
    assert leftovers == [], leftovers


# ------------------------------------------------------------------ public api

def test_public_diagnose_rejects_bad_species(tmp_path):
    with pytest.raises(ValueError):
        learn_from_case("donkey", ["x"], "cow_mastitis", db_path=tmp_path / "d.db")
    from health_engine import diagnose

    with pytest.raises(ValueError):
        diagnose("donkey", ["x"], db_path=tmp_path / "d.db")


def test_public_learn_and_search_use_default_seed(tmp_path):
    db_path = tmp_path / "d.db"
    models_dir = tmp_path / "m"
    case_id = learn_from_case(
        "sheep",
        ["diarrhea", "dehydration", "sudden_death"],
        "sheep_enterotoxemia",
        db_path=db_path,
        models_dir=models_dir,
    )
    assert case_id >= 1
    # second call must load the persisted model, not retrain
    learn_from_case(
        "sheep", ["diarrhea"], "sheep_enterotoxemia", db_path=db_path, models_dir=models_dir
    )
    conn = dbm.init_db(db_path)
    try:
        cases = dbm.list_cases(conn, species="sheep")
        assert len(cases) == 2
    finally:
        conn.close()
    # cow_abortion's text also mentions brucellosis, so the FTS ranking may put
    # it first; the test intent is that the named disease is found.
    assert "sheep_brucellosis" in [d.id for d in search_kb("brucellosis", db_path=db_path)]


# --------------------------------------------------------------- ingestion m2


def test_map_cattle_ml_label():
    assert map_cattle_ml_label("Bloat") == "cow_bloat"
    assert map_cattle_ml_label("Foot and Mouth") == "cow_foot_and_mouth_disease"
    assert map_cattle_ml_label("Mastitis") == "cow_mastitis"
    assert map_cattle_ml_label("schmallen_berg_virus") == "cow_schmallenberg_virus"
    assert map_cattle_ml_label("traumatic_reticulitis") == "cow_traumatic_reticulitis"
    # unknown raw label falls back to a cow_<normalized> id (dropped later if unmapped)
    assert map_cattle_ml_label("Some New Ailment") == "cow_some_new_ailment"


def test_ingest_cattle_ml_testing_holdout(db):
    _require_source(CATTLE_TESTING)
    samples = from_cattle_ml_csv(CATTLE_TESTING)
    assert len(samples) == 26
    kb = {r.id for r in dbm.list_diseases(db)}
    for s in samples:
        assert s["species"] == "cow"
        assert s["disease_id"] in kb, s["disease_id"]
        # disease-name words are part of the feature text (name-mention support)
        assert s["feature_text"].startswith("cow ")
    labels = {s["disease_id"] for s in samples}
    assert "cow_mastitis" in labels and "cow_bloat" in labels


def test_ingest_animal_disease_kb_grounded(db):
    _require_source(ANIMAL_CSV)
    samples = from_animal_disease_csv(ANIMAL_CSV)
    assert samples, "ruminant dataset produced no samples"
    kb = {r.id for r in dbm.list_diseases(db)}
    assert all(s["species"] in ("cow", "sheep") for s in samples)
    assert all(s["disease_id"] in kb for s in samples)
    # every disease name is present in the text so name-mentions can match
    by_id = {}
    for s in samples:
        by_id.setdefault(s["disease_id"], s)
    assert "cow_blackleg" in by_id, "expected bovine blackleg rows in the dataset"
    assert "blackleg" in by_id["cow_blackleg"]["feature_text"].lower()


def test_ingest_cleaned_fmd_and_coccidiosis_resolve(db):
    _require_source(CLEANED_CSV)
    samples = from_cleaned_prediction_csv(CLEANED_CSV)
    assert samples, "cleaned dataset produced no samples"
    kb = {r.id for r in dbm.list_diseases(db)}
    ids = [s["disease_id"] for s in samples]
    assert all(i in kb for i in ids)
    # regression: species-dependent keys must resolve to real KB ids,
    # never the raw resolution markers
    assert "fmd" not in ids and "coccidiosis" not in ids
    assert "sheep_foot_and_mouth" in ids and "sheep_coccidiosis" in ids


def test_ingest_diagnosa_dedup_and_flag():
    _require_source(DIAGNOSA_CSV)
    rows = from_diagnosa_csv(DIAGNOSA_CSV)
    assert rows
    assert len(rows) < 1000, "dedupe by disease did not collapse 1 000 rows"
    assert all(r["needs_translation"] for r in rows)
    assert all(r["treatment_raw"] for r in rows)


# ---------------------------------------------------------- corpus training

def test_train_keeps_kb_docs_and_drops_unmapped(db, models_dir):
    model = DiseaseModel("cow", db, models_dir / "cow.joblib")
    kb_count = len(model._classes)
    n = model.train(
        [
            ("udder swelling clotted milk udder pain", "cow_mastitis"),
            ("totally new disease text here", "cow_not_in_kb"),  # dropped
            ("", "cow_mastitis"),  # empty text dropped
        ]
    )
    assert n == kb_count + 1, (n, kb_count)
    assert model.dropped_samples == 2
    # the unmapped label never entered the sample set
    labels_in_samples = {lbl for _, lbl in model._samples}
    assert "cow_not_in_kb" not in labels_in_samples
    assert labels_in_samples <= set(model._classes) | {"cow_mastitis"}


def test_train_on_subset_improves_holdout(db, models_dir):
    _require_source(CATTLE_TESTING)
    _require_source(
        CATTLE_TESTING.parent / "Training.csv"
    )
    model = DiseaseModel("cow", db, models_dir / "cow.joblib")
    # train on a small KB-grounded slice of the cattle corpus
    slice_ = from_cattle_ml_csv(CATTLE_TESTING.parent / "Training.csv")[:400]
    model.train([(s["feature_text"], s["disease_id"]) for s in slice_])

    def holdout_top1(m: DiseaseModel) -> float:
        cases = from_cattle_ml_csv(CATTLE_TESTING)
        hits = 0
        for s in cases:
            res = m.diagnose(symptoms=s["feature_text"].split(" "), top_k=1)
            if res and res[0].disease_id == s["disease_id"]:
                hits += 1
        return hits / len(cases)

    assert holdout_top1(model) >= 0.8
