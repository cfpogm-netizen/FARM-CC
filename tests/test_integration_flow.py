"""End-to-end flow: calving -> calf record -> category -> pen -> weight -> GMQ."""
from __future__ import annotations

import pathlib
import tempfile
from datetime import date, timedelta

from backend.core.db import DB
from services.core import get_category, gmq_per_category
from services.repro import ai_is_fertile, expected_calving_date


def test_calving_to_gmq_flow():
    with tempfile.TemporaryDirectory() as folder:
        db = None
        try:
            db = DB(pathlib.Path(folder) / "herd.db")
            calving_day = date.today() - timedelta(days=100)

            cow_id = db.insert("cows", {"number": "V-001"})
            calf_id = db.record_calving(
                cow_id, calving_day, "V-001-01", calf_sex="F", calf_weight=38,
            )
            calf = dict(db.con.execute("SELECT * FROM calves WHERE id=?", (calf_id,)).fetchone())
            assert calf["number"] == "V-001-01"
            assert calf["mother"] == "V-001"

            db.insert("animals", {
                "number": "V-001-01",
                "birth_date": calving_day.isoformat(),
                "sex": "F",
                "dam_id": None,
                "current_category_code": "C1",
            })
            animal_id = db.con.execute("SELECT id FROM animals WHERE number=?", ("V-001-01",)).fetchone()[0]

            animal = dict(db.con.execute("SELECT * FROM animals WHERE id=?", (animal_id,)).fetchone())
            initial_category = get_category(animal, date.today())
            assert initial_category == "C2"

            db.refresh_categories([animal], date.today())
            assert animal["current_category_code"] == "C2"
            history = db.category_history_for_animal(animal_id)
            assert history and history[-1]["to_code"] == "C2"

            pen_id = db.add_pen("H02", name="Génisses 3-6 mois", category_code="C2", capacity=12)
            result = db.move_animal(animal_id, pen_id, reason="Passage en C2", event_date=date.today())
            assert result["warnings"] == []
            stored_pen = db.con.execute("SELECT current_pen_id FROM animals WHERE id=?", (animal_id,)).fetchone()[0]
            assert stored_pen == pen_id
            movements = [dict(r) for r in db.con.execute(
                "SELECT * FROM pen_movements WHERE animal_id=?", (animal_id,)).fetchall()]
            assert movements[-1]["to_pen_id"] == pen_id

            for offset, weight in ((0, 42.0), (30, 62.0), (60, 84.0)):
                day = calving_day + timedelta(days=offset)
                db.insert("weights", {
                    "animal_type": "calf", "animal_id": animal_id,
                    "day": day.isoformat(), "weight": weight,
                    "date": day.isoformat(), "weight_kg": weight,
                })

            rows = db.rows("weights")
            assert len(rows) == 3
            trend = gmq_per_category(dict(animal), rows)
            assert trend
            # The weighings fall in the first 60 days of life, i.e. inside the
            # C1 band (0-90 days), so the first GMQ row is C1 even though the
            # animal's current category at 100 days is C2 (asserted above).
            assert trend[0]["category"] == "C1"
            assert trend[0]["gmq_g_day"] > 0
        finally:
            if db is not None:
                db.con.close()


def test_reproduction_cycle_dates_and_fertility():
    with tempfile.TemporaryDirectory() as folder:
        db = None
        try:
            db = DB(pathlib.Path(folder) / "herd.db")
            db.insert("animals", {"number": "V-100", "birth_date": "2023-01-01", "sex": "F"})
            animal_id = db.con.execute("SELECT id FROM animals WHERE number=?", ("V-100",)).fetchone()[0]

            calving = date(2024, 1, 10)
            ai_first = date(2024, 3, 1)
            ai_second = date(2024, 4, 2)
            check = date(2024, 5, 5)
            for event_type, day, result_value in (
                ("calving", calving, None),
                ("heat", calving + timedelta(days=40), None),
                ("ai", ai_first, None),
                ("ai", ai_second, None),
                ("pregnancy_check", check, "positive"),
            ):
                db.insert("repro_events", {
                    "animal_id": animal_id,
                    "event_type": event_type,
                    "date": day.isoformat(),
                    "result": result_value,
                })

            events = [dict(r) for r in db.con.execute(
                "SELECT * FROM repro_events WHERE animal_id=? ORDER BY date", (animal_id,)).fetchall()]

            ai_events = [event for event in events if event["event_type"] == "ai"]
            assert ai_is_fertile(ai_events[0], events) is False
            assert ai_is_fertile(ai_events[1], events) is True
            assert expected_calving_date(ai_events[1]["date"]) == date(2025, 1, 10)
        finally:
            if db is not None:
                db.con.close()
