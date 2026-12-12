"""Vérifie les événements sanitaires, retraits du lait et campagnes."""
import pathlib
import sqlite3
import sys
import tempfile
from datetime import date

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from backend.core.db import DB, SCHEMA
from backend.core import logic as L


TODAY = date(2026, 11, 12)


def test_health_events_withdrawals_and_campaign_alerts():
    with tempfile.TemporaryDirectory() as folder:
        db = DB(pathlib.Path(folder) / "health.db")
        try:
            cow_id = db.insert("cows", {"number": "C1"})
            db.add_health_event("cow", cow_id, "treatment", "2026-11-10", "Antibiotique",
                                withdrawal_until="2026-11-15")
            db.add_health_event("cow", cow_id, "mastitis", "2026-11-11", "Quartier avant gauche")
            db.add_health_event("cow", cow_id, "somatic_cell_count", "2026-11-12",
                                somatic_cell_count=450000)
            db.add_health_campaign("Vaccination automnale", "Vaccination officielle",
                                   "2026-11-20", "Lot entier")

            active = db.active_withdrawals(TODAY)
            assert len(active) == 1
            assert active[0]["animal_number"] == "C1"
            assert active[0]["withdrawal_until"] == "2026-11-15"
            assert len(db.active_withdrawals(date(2026, 11, 16))) == 0

            events = db.health_events()
            campaigns = db.rows("health_campaigns", "campaign_date")
            alerts = L.alert_entries([], [], [], TODAY, L.DEFAULT_SETTINGS, events, campaigns)
            assert {alert["category"] for alert in alerts} == {"withdrawal", "campaign"}
            assert "C1" in alerts[0]["message"]
            _, withdrawal_rows = L.alert_table(
                "withdrawal", [], [], [], TODAY, L.DEFAULT_SETTINGS, events, campaigns)
            assert withdrawal_rows == [["C1", "treatment", "10/11/2026", "15/11/2026"]]
            _, campaign_rows = L.alert_table(
                "campaign", [], [], [], TODAY, L.DEFAULT_SETTINGS, events, campaigns)
            assert campaign_rows == [["Vaccination automnale", "Vaccination officielle", "20/11/2026", "Lot entier"]]
        finally:
            db.con.close()


def test_health_event_validation_and_history_details():
    with tempfile.TemporaryDirectory() as folder:
        db = DB(pathlib.Path(folder) / "health.db")
        try:
            cow_id = db.insert("cows", {"number": "C2"})
            for args in (
                ("cow", cow_id, "treatment", "2026-11-12", None, None, "2026-11-11", None),
                ("cow", cow_id, "unknown", "2026-11-12", None, None, None, None),
                ("cow", cow_id, "mastitis", "2026-11-12", None, None, None, float("nan")),
            ):
                try:
                    db.add_health_event(*args)
                except ValueError:
                    pass
                else:
                    raise AssertionError(f"Expected validation failure for {args}")
            db.add_health_event("cow", cow_id, "mastitis", "2026-11-12", "Mammite clinique")
            record = db.health_events()[0]
            assert record["event_type"] == "mastitis"
            assert record["details"] == "Mammite clinique"
            history = L.cow_history({"number": "C2"}, TODAY, L.DEFAULT_SETTINGS, [record])
            assert history[0]["label"] == "Mammite — Mammite clinique"
        finally:
            db.con.close()


def test_existing_event_table_gets_health_columns():
    with tempfile.TemporaryDirectory() as folder:
        path = pathlib.Path(folder) / "previous-version.db"
        con = sqlite3.connect(path)
        con.executescript(SCHEMA[:SCHEMA.index("CREATE TABLE IF NOT EXISTS events(")])
        con.executescript("""
            CREATE TABLE events(
                id INTEGER PRIMARY KEY AUTOINCREMENT, animal_type TEXT NOT NULL, animal_id INTEGER NOT NULL,
                event_type TEXT NOT NULL, event_date TEXT NOT NULL, details TEXT, user TEXT, legacy_field TEXT,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(animal_type, animal_id, legacy_field));
        """)
        con.execute("INSERT INTO cows(number) VALUES(?)", ("C3",))
        con.commit()
        con.close()

        db = DB(path)
        try:
            columns = {row["name"] for row in db.con.execute("PRAGMA table_info(events)")}
            assert {"withdrawal_until", "somatic_cell_count"} <= columns
            cow_id = db.rows("cows")[0]["id"]
            db.add_health_event("cow", cow_id, "treatment", TODAY, "Antibiotique", withdrawal_until=TODAY)
            assert len(db.active_withdrawals(TODAY)) == 1
        finally:
            db.con.close()
