from __future__ import annotations

import pathlib
import tempfile
from datetime import date, timedelta

from backend.core.db import DB
from services.nutrition import intake_capacity, requirements


def test_phase_1_tables_and_indexes_are_present():
    with tempfile.TemporaryDirectory() as folder:
        db = None
        try:
            db = DB(pathlib.Path(folder) / "herd.db")
            tables = {
                row[0]
                for row in db.con.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")
            }
            expected = {
                "animals",
                "categories",
                "pens",
                "pen_movements",
                "repro_events",
                "milk_records",
                "costs",
                "rations",
                "ration_items",
                "inra_requirements",
                "reports",
            }
            assert expected.issubset(tables)
            assert db.con.execute("SELECT COUNT(*) FROM categories WHERE code='C1'").fetchone()[0] == 1
            assert db.con.execute(
                "SELECT COUNT(*) FROM sqlite_master WHERE type='index' AND name='idx_repro_events_animal_date'"
            ).fetchone()[0] == 1
            assert db.con.execute(
                "SELECT COUNT(*) FROM sqlite_master WHERE type='table' AND name='category_history'"
            ).fetchone()[0] == 1
        finally:
            if db is not None:
                db.con.close()


def test_backfill_category_uses_current_legacy_birth_dates():
    with tempfile.TemporaryDirectory() as folder:
        db = None
        try:
            db = DB(pathlib.Path(folder) / "herd.db")
            birth = (date.today() - timedelta(days=40)).isoformat()
            db.con.execute("INSERT INTO animals(number, birth_date) VALUES(?, ?)", ("A-100", birth))
            db.backfill_current_category_code()
            code = db.con.execute("SELECT current_category_code FROM animals WHERE number=?", ("A-100",)).fetchone()[0]
            assert code == "C1"
        finally:
            if db is not None:
                db.con.close()


def test_inra_requirements_are_seeded_and_usable_by_the_nutrition_service():
    with tempfile.TemporaryDirectory() as folder:
        db = None
        try:
            db = DB(pathlib.Path(folder) / "herd.db")
            reference = db.inra_requirements()
            assert set(reference) == {
                "maintenance", "per_litre", "gestation", "intake_per_100kg_bw", "intake_per_litre",
                "growth", "phase_rules",
            }
            assert reference["maintenance"]["ufl"] == 5.2
            # règles de rationnement par phase (seuils en jours et objectifs par phase)
            assert reference["phase_rules"]["days"]["peak_max"] == 90
            assert reference["phase_rules"]["phases"]["1"]["concentrate_pct"] == 60.0
            assert reference["phase_rules"]["phases"]["4"]["hay_pct"] == 60.0
            assert reference["intake_per_litre"]["dry_period"] == 0.0

            seeded = requirements(650, 30, 4.0, 3.2, "early_lactation", 0, reference=reference)
            assert seeded["ufl"] == 18.72
            assert intake_capacity(650, 30, "early_lactation", reference=reference) == 28.45

            db._seed_inra_requirements()
            assert db.inra_requirements()["per_litre"]["pdie"] == 48.0
        finally:
            if db is not None:
                db.con.close()
