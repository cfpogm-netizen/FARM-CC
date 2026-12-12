"""Tests for the health-engine API endpoints (M4: farm-app wiring).

Run from ``server/``: ``.venv/Scripts/python.exe -m pytest tests/test_health_api.py -q``

The read-only endpoints (``health_diseases`` / ``health_diagnose``) run against
the repo's own engine (KB + trained models) which they never modify. The
write path (``health_case``) is hermetic: the engine's default DB/models
locations are pointed at a temp folder so the repo's ``vet_knowledge.db`` and
``.joblib`` files are never touched by the test run.
"""
from __future__ import annotations

import gc
import sqlite3
import tempfile
import unittest
from pathlib import Path

from backend.core.db import DB
from backend.api import _EXPOSED, FarmApi, _health_engine

TODAY = "2026-11-29"


def _api(folder: str):
    db = DB(Path(folder) / "farm.db")
    cow_id = db.insert("cows", {"number": "201", "last_calving": "2026-02-01"})
    return db, FarmApi(db, frontend="test"), int(cow_id)


class RegistrationTests(unittest.TestCase):
    def test_health_endpoints_are_exposed(self) -> None:
        for name in ("health_diseases", "health_diagnose", "health_case"):
            self.assertIn(name, _EXPOSED)


class HealthDiseasesTests(unittest.TestCase):
    def test_browse_by_species(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            db, api, _ = _api(td)
            try:
                env = api.call("health_diseases", [{"species": "cow"}])
                self.assertTrue(env["ok"], env)
                rows = env["data"]["diseases"]
                self.assertGreater(len(rows), 10)
                for row in rows:
                    self.assertEqual(row["species"], "cow")
                    for key in ("id", "name", "definition", "symptoms",
                                "treatment_methods", "notes", "urgency_level"):
                        self.assertIn(key, row)
                self.assertEqual(env["data"]["count"], len(rows))
            finally:
                db.con.close()

    def test_search_q_ranks_matches(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            db, api, _ = _api(td)
            try:
                env = api.call("health_diseases", [{"q": "mastitis", "species": "cow"}])
                self.assertTrue(env["ok"], env)
                rows = env["data"]["diseases"]
                self.assertGreaterEqual(len(rows), 1)
                self.assertTrue(any("mastitis" in r["id"].lower() for r in rows))
            finally:
                db.con.close()

    def test_unknown_species_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            db, api, _ = _api(td)
            try:
                env = api.call("health_diseases", [{"species": "donkey"}])
                self.assertFalse(env["ok"])
                self.assertEqual(env["code"], "invalid")
            finally:
                db.con.close()

    def test_engine_unavailable_reports_invalid(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            db, api, _ = _api(td)
            try:
                import backend.api as m
                saved = m._health_engine
                m._health_engine = lambda: None
                try:
                    env = api.call("health_diseases")
                finally:
                    m._health_engine = saved
                self.assertFalse(env["ok"])
                self.assertEqual(env["code"], "invalid")
                self.assertIn("indisponible", env["error"])
            finally:
                db.con.close()


class HealthDiagnoseTests(unittest.TestCase):
    def test_symptom_notes_return_top3_with_disclaimer(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            db, api, _ = _api(td)
            try:
                env = api.call("health_diagnose", [
                    {"species": "cow",
                     "symptoms": ["fever", "drop in milk yield"],
                     "notes": "sudden drop in milk, swollen udder, clotted milk"},
                ])
                self.assertTrue(env["ok"], env)
                data = env["data"]
                self.assertEqual(data["species"], "cow")
                self.assertGreaterEqual(len(data["results"]), 1)
                for r in data["results"]:
                    self.assertTrue(r["disease_id"])
                    self.assertGreaterEqual(r["confidence"], 0.0)
                    self.assertLessEqual(r["confidence"], 1.0)
                    self.assertIn(r["urgency_level"],
                                 {"low", "medium", "high", "critical_notifiable"})
                    self.assertTrue(r["disclaimer"])
                self.assertIsInstance(data["notifiable"], bool)
                self.assertTrue(data["disclaimer"])
            finally:
                db.con.close()

    def test_bad_symptoms_type_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            db, api, _ = _api(td)
            try:
                env = api.call("health_diagnose", [{"species": "cow", "symptoms": "fever"}])
                self.assertFalse(env["ok"])
                self.assertEqual(env["code"], "invalid")
            finally:
                db.con.close()


class HealthCaseTests(unittest.TestCase):
    """Write path: hermetic engine DB + models (repo engine files untouched)."""

    def _hermetic_engine(self, td: str):
        he = _health_engine()
        saved = (he._DEFAULT_DB, he._DEFAULT_MODELS_DIR)
        he._DEFAULT_DB = Path(td) / "kb.db"
        he._DEFAULT_MODELS_DIR = Path(td) / "models"
        return he, saved

    def test_case_records_event_and_history(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            db, api, cow_id = _api(td)
            he, saved = self._hermetic_engine(td)
            try:
                env = api.call("health_case", [{
                    "species": "cow", "disease_id": "cow_mastitis",
                    "symptoms": ["fever"], "notes": "swollen udder",
                    "animal_type": "cow", "animal_id": cow_id, "date": TODAY,
                }])
                self.assertTrue(env["ok"], env)
                data = env["data"]
                self.assertEqual(data["disease_id"], "cow_mastitis")
                self.assertEqual(data["disease_name"], "Bovine Mastitis")
                self.assertEqual(data["urgency_level"], "high")
                self.assertFalse(data["notifiable"])
                self.assertFalse(data["alert_created"])
                self.assertIsInstance(data["case_id"], int)

                # farm events row (the SCC/withdrawal/heartbeat pipelines see it)
                row = db.con.execute(
                    "SELECT event_type, event_date, details FROM events "
                    "WHERE animal_type='cow' AND animal_id=? AND event_type='disease'",
                    (cow_id,),
                ).fetchone()
                self.assertEqual(
                    dict(row),
                    {"event_type": "disease", "event_date": TODAY,
                     "details": "Bovine Mastitis — confirmé via l'API santé"})
                self.assertEqual(data["event_id"], int(db.con.execute(
                    "SELECT MAX(id) FROM events").fetchone()[0]))

                # engine case_history row (hermetic KB, not the repo one)
                conn = sqlite3.connect(Path(td) / "kb.db")
                try:
                    n = conn.execute("SELECT COUNT(*) FROM case_history").fetchone()[0]
                    hist = conn.execute(
                        "SELECT species, predicted_disease_id, confirmed_disease_id, "
                        "animal_id, is_verified FROM case_history"
                    ).fetchone()
                finally:
                    conn.close()
                self.assertEqual(n, 1)
                # predicted_* is the model's top-1 *before* the weight update
                # (audit trail) ; the confirmed id is what we logged.
                self.assertEqual(hist[0], "cow")
                self.assertEqual(hist[2], "cow_mastitis")
                self.assertEqual(hist[3], str(cow_id))
                self.assertEqual(hist[4], 1)
            finally:
                he._DEFAULT_DB, he._DEFAULT_MODELS_DIR = saved
                db.con.close()
                gc.collect()

    def test_notifiable_case_creates_critical_alert_and_dedupes(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            db, api, cow_id = _api(td)
            he, saved = self._hermetic_engine(td)
            payload = {"species": "cow", "disease_id": "cow_foot_and_mouth_disease",
                      "animal_type": "cow", "animal_id": cow_id, "date": TODAY}
            try:
                env = api.call("health_case", [payload])
                self.assertTrue(env["ok"], env)
                data = env["data"]
                self.assertTrue(data["notifiable"])
                self.assertEqual(data["urgency_level"], "critical_notifiable")
                self.assertTrue(data["alert_created"])

                alert = db.con.execute(
                    "SELECT type, animal_id, severity, status FROM alerts WHERE animal_id=?",
                    (cow_id,),
                ).fetchone()
                self.assertEqual(
                    dict(alert),
                    {"type": "notifiable_disease", "animal_id": cow_id,
                     "severity": "critical", "status": "open"})

                # same confirmation again → the open-row dedupe index blocks the re-insert
                env2 = api.call("health_case", [payload])
                self.assertTrue(env2["ok"], env2)
                self.assertFalse(env2["data"]["alert_created"])
                self.assertEqual(
                    db.con.execute("SELECT COUNT(*) FROM alerts").fetchone()[0], 1)
            finally:
                he._DEFAULT_DB, he._DEFAULT_MODELS_DIR = saved
                db.con.close()
                gc.collect()

    def test_unknown_disease_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            db, api, _ = _api(td)
            he, saved = self._hermetic_engine(td)
            try:
                env = api.call("health_case", [{"disease_id": "cow_no_such_disease"}])
                self.assertFalse(env["ok"])
                self.assertEqual(env["code"], "invalid")
            finally:
                he._DEFAULT_DB, he._DEFAULT_MODELS_DIR = saved
                db.con.close()
                gc.collect()


if __name__ == "__main__":
    unittest.main()
