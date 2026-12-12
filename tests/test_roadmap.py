"""Regression tests for the finance, growth, task, backup and undo workflows."""
import csv
import pathlib
import sys
import tempfile
from datetime import date

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from backend.core.db import DB
from backend.core import logic as L


def test_finance_growth_tasks_and_backup():
    with tempfile.TemporaryDirectory() as folder:
        path = pathlib.Path(folder) / "herd.db"
        db = DB(path)
        try:
            cow_id = db.insert("cows", {"number": "C1", "ia1": None})
            heifer_id = db.insert("heifers", {"number": "H1", "birth": "2025-01-01"})
            db.add_transaction("2026-03-05", "Aliment", 250, "C1", "Ration")
            db.add_transaction("2026-03-05", "Aliment", 150, description="Élevage",
                               animal_type="heifer", animal_id=heifer_id)
            payment_id = db.record_milk_payment("2026-03-06", 1200, 65, 60000, "Centre A")
            db.add_weight("heifer", heifer_id, "2026-03-07", 245, "Pesée")
            db.add_weight("heifer", heifer_id, "2026-03-07", 248, "Pesée corrigée")
            task_id = db.add_care_task("heifer", heifer_id, "Vaccin", "2026-03-08")
            herd_task_id = db.add_care_task("herd", 0, "Nettoyage", "2026-03-08")

            assert db.rows("transactions")[0]["cow_number"] == "C1"
            assert db.rows("transactions")[1]["animal_type"] == "heifer"
            assert db.rows("milk_center_payments")[0]["id"] == payment_id
            assert db.count("weights") == 1 and db.rows("weights")[0]["weight"] == 248
            with pytest_raises(ValueError):
                db.set_cow_milk_record("C1", "2026-03-07", 200)
            assert {task["id"] for task in db.due_tasks("2026-03-08")} == {task_id, herd_task_id}
            with pytest_raises(ValueError):
                db.record_milk_payment("2026-03-06", float("nan"), 65)

            backup = pathlib.Path(folder) / "copy" / "daily.db"
            db.backup(backup)
            copy = DB(backup)
            try:
                assert copy.rows("transactions")[0]["amount"] == 250
                assert copy.count("milk_center_payments") == 1
            finally:
                copy.con.close()
            assert cow_id == db.rows("cows")[0]["id"]
        finally:
            db.con.close()


def test_undo_restores_legacy_events_and_deleted_animals():
    with tempfile.TemporaryDirectory() as folder:
        db = DB(pathlib.Path(folder) / "herd.db")
        try:
            cow_id = db.insert("cows", {"number": "C1", "ia1": "2026-01-10"})
            assert db.undo_last_change()
            assert db.count("cows") == 0
            assert db.count("events") == 0

            cow_id = db.insert("cows", {"number": "C1", "ia1": "2026-01-10"})
            event_id = db.add_event("cow", cow_id, "pregnancy_check", "2026-02-20", result="positive")
            db.delete("cows", cow_id)
            assert db.undo_last_change()
            assert db.rows("cows")[0]["number"] == "C1"
            events = db.events_for_animal("cow", cow_id)
            assert {event["id"] for event in events} == {event_id, next(
                event["id"] for event in events if event["legacy_field"] == "ia1")}

            db.update("cows", cow_id, {"ia1": "2026-01-11"})
            assert db.undo_last_change()
            assert next(event for event in db.events_for_animal("cow", cow_id)
                        if event["legacy_field"] == "ia1")["event_date"] == "2026-01-10"
        finally:
            db.con.close()


def test_calving_creates_linked_calf_and_is_undoable_as_one_change():
    with tempfile.TemporaryDirectory() as folder:
        db = DB(pathlib.Path(folder) / "herd.db")
        try:
            cow_id = db.insert("cows", {"number": "C1", "last_calving": "2024-01-01"})
            calf_id = db.record_calving(cow_id, "2026-03-10", "V12", "Femelle", 38, "Facile", "Sans aide")
            calf = next(row for row in db.rows("calves") if row["id"] == calf_id)
            event = next(row for row in db.events_for_animal("cow", cow_id)
                         if row["legacy_field"] == "last_calving")
            assert calf["mother"] == "C1" and calf["birth"] == "2026-03-10"
            assert event["linked_calf_id"] == calf_id
            assert event["calving_ease"] == "Facile" and event["calf_weight"] == 38
            assert db.undo_last_change()
            assert db.count("calves") == 0
            assert db.rows("cows")[0]["last_calving"] == "2024-01-01"
            assert next(row for row in db.events_for_animal("cow", cow_id)
                        if row["legacy_field"] == "last_calving")["event_date"] == "2024-01-01"

            heifer_id = db.insert("heifers", {"number": "H1", "birth": "2024-01-01"})
            calf_id = db.record_calving(heifer_id, "2026-03-11", "V13", "Mâle",
                                        animal_type="heifer")
            event = db.events_for_animal("heifer", heifer_id)[0]
            assert event["linked_calf_id"] == calf_id
            assert db.undo_last_change()
            assert db.count("calves") == 0 and db.events_for_animal("heifer", heifer_id) == []
        finally:
            db.con.close()


def test_milking_csv_import_rolls_back_invalid_batch():
    with tempfile.TemporaryDirectory() as folder:
        db = DB(pathlib.Path(folder) / "herd.db")
        try:
            db.insert("cows", {"number": "C1"})
            path = pathlib.Path(folder) / "milk.csv"
            with path.open("w", newline="", encoding="utf-8") as stream:
                writer = csv.DictWriter(stream, fieldnames=["cow_number", "day", "liters", "fat"])
                writer.writeheader()
                writer.writerow({"cow_number": "C1", "day": "2026-03-01", "liters": "24.5", "fat": "3.8"})
                writer.writerow({"cow_number": "UNKNOWN", "day": "2026-03-02", "liters": "23"})
            with pytest_raises(ValueError):
                db.import_milking_csv(path)
            assert db.count("cow_milk") == 0
        finally:
            db.con.close()


def test_reproduction_alert_results_and_abortion_table():
    cow = {"id": 7, "number": "C7"}
    insemination = {"id": 1, "animal_type": "cow", "animal_id": 7,
                    "event_type": "insemination", "event_date": "2026-03-01"}
    positive = {"id": 2, "animal_type": "cow", "animal_id": 7,
                "event_type": "pregnancy_check", "event_date": "2026-03-20",
                "result": "Positive / gestante"}
    today = date(2026, 3, 22)
    _, return_rows = L.alert_table("return_heat", [cow], [], [], today, L.DEFAULT_SETTINGS,
                                  reproduction_events=[insemination])
    assert len(return_rows) == 1 and return_rows[0][0] == "C7"
    entries = L.alert_entries([cow], [], [], today, L.DEFAULT_SETTINGS,
                              reproduction_events=[insemination, positive])
    assert not any(entry["category"] == "return_heat" for entry in entries)
    assert L.pregnancy_result_positive("Positive / gestante")
    assert not L.pregnancy_result_positive("Négative / non gestante")

    abortion = {"id": 3, "animal_type": "cow", "animal_id": 7,
                "event_type": "abortion", "event_date": "2026-03-21"}
    heads, rows = L.alert_table("abortion", [cow], [], [], today, L.DEFAULT_SETTINGS,
                                reproduction_events=[insemination, abortion])
    assert heads == ["Animal / tâche", "Alerte"]
    assert rows == [["C7", "C7 : avortement suspecté le 21/03/2026."]]


def test_existing_transactions_table_gets_animal_columns():
    import sqlite3

    with tempfile.TemporaryDirectory() as folder:
        path = pathlib.Path(folder) / "previous-version.db"
        con = sqlite3.connect(path)
        con.execute("""CREATE TABLE transactions(
            id INTEGER PRIMARY KEY AUTOINCREMENT, day TEXT NOT NULL, category TEXT NOT NULL,
            amount REAL NOT NULL, cow_number TEXT, description TEXT)""")
        con.commit()
        con.close()

        db = DB(path)
        try:
            columns = {row["name"] for row in db.con.execute("PRAGMA table_info(transactions)")}
            assert {"animal_type", "animal_id"} <= columns
        finally:
            db.con.close()


class pytest_raises:
    """Tiny context manager so the tests can also run without pytest installed."""

    def __init__(self, exception_type):
        self.exception_type = exception_type

    def __enter__(self):
        return self

    def __exit__(self, actual_type, actual, traceback):
        assert actual_type is self.exception_type
        return True
