"""Vérifie la migration des anciennes dates vers le journal d'événements."""
import pathlib
import sqlite3
import sys
import tempfile
from datetime import date

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from backend.core import logic as L
from backend.core.db import DB, SCHEMA


def _legacy_database(path):
    con = sqlite3.connect(path)
    con.executescript(SCHEMA[:SCHEMA.index("CREATE TABLE IF NOT EXISTS events(")])
    con.execute(
        "INSERT INTO cows(number,prev_calving,last_calving,heat1,ia1,ia2,iaf,dry_date) "
        "VALUES(?,?,?,?,?,?,?,?)",
        ("C1", "2024-01-01", "2026-01-01", "2026-01-20", "2026-03-01",
         "2026-04-01", "2026-03-01", "2026-10-01"))
    con.execute("INSERT INTO heifers(number,ia1,iaf) VALUES(?,?,?)", ("H1", "2026-05-01", "2026-05-01"))
    con.execute("INSERT INTO calves(number,birth) VALUES(?,?)", ("V1", "2026-06-01"))
    con.commit()
    con.close()


def test_legacy_reproduction_dates_migrate_and_remain_editable():
    with tempfile.TemporaryDirectory() as folder:
        path = pathlib.Path(folder) / "legacy.db"
        _legacy_database(path)
        db = DB(path)
        try:
            cow = db.rows("cows")[0]
            events = db.events_for_animal("cow", cow["id"])
            assert len(events) == 7
            assert {event["event_type"] for event in events} == {"calving", "heat", "insemination", "dry_off"}
            assert len(db.events_for_animal("heifer", db.rows("heifers")[0]["id"])) == 2
            assert len(db.events_for_animal("calf", db.rows("calves")[0]["id"])) == 1

            history = L.cow_history(cow, date(2026, 11, 12), L.DEFAULT_SETTINGS, events)
            actual = [event for event in history if not event["forecast"]]
            assert [event["label"] for event in actual] == [
                "Vêlage précédent", "Dernier vêlage", "1re chaleur",
                "IA / SN n°1 — fécondante (gestation)", "IA / SN n°2", "Tarissement",
            ]

            db.update("cows", cow["id"], {"ia1": "2026-03-02", "iaf": None})
            events = db.events_for_animal("cow", cow["id"])
            assert any(event["legacy_field"] == "ia1" and event["event_date"] == "2026-03-02" for event in events)
            assert not any(event["legacy_field"] == "iaf" for event in events)
        finally:
            db.con.close()

        reopened = DB(path)
        try:
            cow = reopened.rows("cows")[0]
            assert not any(event["legacy_field"] == "iaf" for event in reopened.events_for_animal("cow", cow["id"]))
            treatment_id = reopened.add_event("cow", cow["id"], "treatment", "2026-07-01", "Mammite", "Vétérinaire")
            treatment = next(event for event in reopened.events_for_animal("cow", cow["id"]) if event["id"] == treatment_id)
            assert treatment["user"] == "Vétérinaire"
            assert treatment["details"] == "Mammite"
            new_cow_id = reopened.insert("cows", {"number": "C2", "ia1": "2026-08-01"})
            assert any(event["legacy_field"] == "ia1"
                       for event in reopened.events_for_animal("cow", new_cow_id))
            reopened.update("cows", new_cow_id, {"ia1": None})
            assert reopened.events_for_animal("cow", new_cow_id) == []
            heifer_id = reopened.rows("heifers")[0]["id"]
            reopened.clear("heifers")
            assert reopened.events_for_animal("heifer", heifer_id) == []
            reopened.delete("cows", cow["id"])
            assert reopened.events_for_animal("cow", cow["id"]) == []
        finally:
            reopened.con.close()
