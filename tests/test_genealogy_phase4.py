"""Phase 4 : création automatique du veau au vêlage + généalogie consolidée."""
from datetime import date, timedelta
import pathlib
import tempfile

from backend.core.db import DB
from services.genealogy import get_offspring, get_pedigree


def _db():
    folder = tempfile.TemporaryDirectory()
    return DB(pathlib.Path(folder.name) / "herd.db"), folder


def test_create_calf_in_unified_model():
    db, folder = _db()
    try:
        dam = db.insert("animals", {"number": "V-001", "birth_date": "2022-01-01", "sex": "F",
                                    "status": "cow", "current_category_code": "COW"})
        day = date.today() - timedelta(days=3)
        calf = db.create_calf("V-001-01", day, sex="F", dam_id=dam,
                              sire_or_semen="ST001", weight_kg=42.0)
        row = db.con.execute("SELECT * FROM animals WHERE id=?", (calf,)).fetchone()
        assert row["number"] == "V-001-01"
        assert row["dam_id"] == dam
        assert row["sire_or_semen"] == "ST001"
        assert row["current_category_code"] == "C1"
        weight = db.con.execute("SELECT weight_kg FROM weights WHERE animal_id=?", (calf,)).fetchone()
        assert weight[0] == 42.0

        try:
            db.create_calf("V-001-01", day)
            raise AssertionError("numéro en double accepté")
        except ValueError:
            pass
    finally:
        db.con.close()
        folder.cleanup()


def test_calving_autocreats_calf_record_when_dam_is_unified():
    db, folder = _db()
    try:
        cow_id = db.insert("cows", {"number": "V-001"})
        dam = db.insert("animals", {"number": "V-001", "birth_date": "2022-01-01", "sex": "F",
                                    "status": "cow", "current_category_code": "COW"})
        day = date.today() - timedelta(days=2)
        # dernière insémination avec le père, pour le lien de généalogie
        db.add_event("cow", cow_id, "insemination", day - timedelta(days=283),
                     sire="Sperme-77")
        db.record_calving(cow_id, day, "V-001-01", calf_sex="F", calf_weight=45)

        calf = db.con.execute("SELECT * FROM animals WHERE number=?", ("V-001-01",)).fetchone()
        assert calf is not None
        calf = dict(calf)
        assert calf["dam_id"] == dam
        assert calf["sire_or_semen"] == "Sperme-77"
        assert calf["current_category_code"] == "C1"
        assert calf["birth_date"] == day.isoformat()
        weight = db.con.execute("SELECT weight_kg FROM weights WHERE animal_id=?",
                                (calf["id"],)).fetchone()
        assert weight[0] == 45.0

        # généalogie exploitable : la mère retrouve sa descendance
        animals = [dict(r) for r in db.con.execute("SELECT * FROM animals").fetchall()]
        offspring = get_offspring(dam, animals)
        assert [a["number"] for a in offspring] == ["V-001-01"]
        tree = get_pedigree(calf["id"], animals, depth=1)
        assert tree["dam"]["animal"]["number"] == "V-001"
    finally:
        db.con.close()
        folder.cleanup()


def test_calving_without_unified_dam_creates_no_animals_row():
    db, folder = _db()
    try:
        cow_id = db.insert("cows", {"number": "V-500"})  # pas de ligne animals
        day = date.today()
        db.record_calving(cow_id, day, "V-500-01", calf_sex="F")
        assert db.con.execute(
            "SELECT 1 FROM animals WHERE number=?", ("V-500-01",)).fetchone() is None
    finally:
        db.con.close()
        folder.cleanup()


from datetime import date, timedelta
from services.core import weight_curve_data


def test_weight_curve_data_boundaries_and_reference():
    animal = {"birth_date": "2026-05-01", "has_calved": False}
    weights = [
        {"date": date(2026, 5, 10), "weight_kg": 42.0},
        {"date": date(2026, 6, 1), "weight_kg": 60.0},
    ]
    data = weight_curve_data(animal, weights)
    assert [p["weight_kg"] for p in data["points"]] == [42.0, 60.0]
    # Frontières alignées sur les bandes GMQ (90/180/270/365 jours)
    assert [label for _, label in data["boundaries"]] == ["C2", "C3", "C4", "C5"]
    assert data["boundaries"][0][0] == date(2026, 5, 1) + timedelta(days=90)
    # Référence : poids de départ puis cibles C1→C4 (90, 150, 220, 300 kg)
    assert [w for _, w in data["reference"]] == [42.0, 90.0, 150.0, 220.0, 300.0]


def test_weight_curve_data_no_reference_for_cow():
    animal = {"birth_date": "2022-01-01", "has_calved": True}
    data = weight_curve_data(animal, [{"date": date(2024, 1, 1), "weight_kg": 650.0}])
    assert data["reference"] is None
    assert data["boundaries"] is not None


def test_weight_curve_data_accepts_legacy_weight_rows():
    animal = {"birth_date": "2026-01-01"}
    data = weight_curve_data(animal, [
        {"day": "2026-02-01", "weight": 55.0},
        {"day": "2026-03-01", "weight": 80.0},
    ])
    assert [p["weight_kg"] for p in data["points"]] == [55.0, 80.0]
