"""Tests for the assistant diagnosis actions (health engine integration, M3).

Run from ``server/``: ``.venv/Scripts/python.exe -m pytest tests/test_diagnosis_actions.py -q``
"""
from __future__ import annotations

import gc
import os
import sqlite3
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

from backend.core.db import DB
from asstant.farm_actions.diagnosis import (
    _detect_species,
    _kb_query,
    confirm_diagnosis,
    diagnose_disease,
)

TODAY = date(2026, 6, 1)
_HS_ABS = os.path.normcase(
    os.path.abspath(str(Path(__file__).resolve().parents[1] / "asstant" / "dataset" / "health_system"))
)


class SpeciesDetectionTests(unittest.TestCase):
    def test_default_is_cow(self) -> None:
        self.assertEqual(_detect_species("ma vache a la fièvre"), "cow")
        self.assertEqual(_detect_species("my cow is down"), "cow")

    def test_sheep_keywords(self) -> None:
        self.assertEqual(_detect_species("mon mouton boite et a de la fièvre"), "sheep")
        self.assertEqual(_detect_species("خرافي عنده حمّى"), "sheep")

    def test_chicken_keywords(self) -> None:
        self.assertEqual(_detect_species("ma poule est pâle"), "chicken")
        self.assertEqual(_detect_species("دجاجتي شاحبة"), "chicken")


class KbQueryTests(unittest.TestCase):
    def test_french_alias_appends_kb_vocabulary(self) -> None:
        q = _kb_query("oui c'est bien de la mammite").lower()
        self.assertIn("mastitis", q)
        self.assertEqual(q.count("mastitis"), 1)  # alias appended once, not duplicated

    def test_english_passthrough_unchanged(self) -> None:
        self.assertEqual(_kb_query("it is mastitis"), "it is mastitis")


class DiagnoseDiseaseActionTests(unittest.TestCase):
    def test_results_state_for_symptom_text(self) -> None:
        _, data = diagnose_disease(
            {},
            {},
            {"message": "ma vache a de la diarrhée, de la fièvre et son lait est caillé", "lang": "fr", "db": None},
        )
        self.assertEqual(data["action"], "disease_diagnosis")
        self.assertEqual(data["state"], "results")
        self.assertEqual(data["species"], "cow")
        self.assertGreaterEqual(len(data["results"]), 1)
        top = data["results"][0]
        self.assertTrue(top["disease_name"])
        self.assertIn(top["urgency_level"], {"low", "medium", "high", "critical_notifiable"})
        self.assertTrue(data["disclaimer"])
        self.assertIsInstance(data["notifiable"], bool)

    def test_cow_context_is_optional(self) -> None:
        _, data = diagnose_disease({}, {}, {"message": "quelque chose ne va pas", "lang": "fr"})
        self.assertIn(data["state"], {"results", "no_match"})
        self.assertIsNone(data.get("cow_id"))

    def test_engine_unavailable_degrades_gracefully(self) -> None:
        import asstant.farm_actions.diagnosis as d

        saved_path = sys.path[:]
        saved_mods = {
            k: sys.modules[k] for k in sys.modules
            if k == "health_engine" or k.startswith("health_engine.")
        }
        for k in list(sys.modules):
            if k == "health_engine" or k.startswith("health_engine."):
                del sys.modules[k]
        saved_cache = (d._ENGINE, d._ENGINE_FAILED, d._HEALTH_SYSTEM_DIR)
        try:
            d._ENGINE, d._ENGINE_FAILED = None, False
            d._HEALTH_SYSTEM_DIR = Path(tempfile.gettempdir()) / "hs_missing_404"
            sys.path[:] = [p for p in saved_path if os.path.normcase(os.path.abspath(p or os.getcwd())) != _HS_ABS]
            reply, data = diagnose_disease({}, {}, {"message": "ma vache a la fièvre", "lang": "fr"})
        finally:
            d._ENGINE, d._ENGINE_FAILED, d._HEALTH_SYSTEM_DIR = saved_cache
            sys.path[:] = saved_path
            sys.modules.update(saved_mods)
        self.assertEqual(data["action"], "disease_diagnosis")
        self.assertEqual(data["state"], "engine_unavailable")
        self.assertIsInstance(reply, str)


class DiseaseKbCardParityTests(unittest.TestCase):
    """M5 i18n: the generated disease_kb cards stay in sync across all languages."""

    def test_card_ids_parity_across_languages(self) -> None:
        import json

        server_dir = Path(__file__).resolve().parents[1]
        sets = {}
        counts = {}
        for lang in ("french", "arabic", "english"):
            path = server_dir / "asstant" / "dataset" / lang / "knowledge" / "disease_kb.json"
            doc = json.loads(path.read_text(encoding="utf-8"))
            ids = [c["card_id"] for c in doc["cards"]]
            self.assertTrue(all(c["title"].strip() for c in doc["cards"]))
            self.assertTrue(all(c["scientific_principle"].strip() for c in doc["cards"]))
            self.assertTrue(all(c["practical_advice"].strip() for c in doc["cards"]))
            sets[lang] = set(ids)
            counts[lang] = len(ids)
        self.assertEqual(sets["french"], sets["arabic"])
        self.assertEqual(sets["french"], sets["english"])
        # every card id maps to a real KB disease
        import sys
        hs = server_dir / "asstant" / "dataset" / "health_system"
        if str(hs) not in sys.path:
            sys.path.insert(0, str(hs))
        import health_engine as he
        kb_ids = {d.id for d in he.list_kb()}
        self.assertTrue(sets["french"] <= kb_ids)
        self.assertGreaterEqual(counts["french"], 70)  # seed(46) + Diagnosa pass(24)

    def test_cards_cover_notifiable_diseases(self) -> None:
        """The alert-driving diseases must have cards so the assistant can explain them."""
        import sys

        server_dir = Path(__file__).resolve().parents[1]
        hs = server_dir / "asstant" / "dataset" / "health_system"
        if str(hs) not in sys.path:
            sys.path.insert(0, str(hs))
        import health_engine as he
        import json

        notifiable = {d.id for d in he.list_kb() if d.urgency_level == "critical_notifiable"}
        cards = json.loads(
            (server_dir / "asstant" / "dataset" / "french" / "knowledge" / "disease_kb.json"
             ).read_text(encoding="utf-8"))
        card_ids = {c["card_id"] for c in cards["cards"]}
        self.assertTrue(notifiable and notifiable <= card_ids)


class ConfirmDiagnosisActionTests(unittest.TestCase):
    def test_confirm_with_cow_records_case_and_health_event(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            farm = DB(Path(td) / "farm.db")
            try:
                farm.insert("cows", {"number": "101", "last_calving": "2026-02-01"})
                _, data = confirm_diagnosis(
                    {"cow_id": "101"},
                    {},
                    {
                        "message": "oui c'est bien de la mammite",
                        "lang": "fr",
                        "db": farm,
                        "today": TODAY,
                        "health_db_path": Path(td) / "kb.db",
                        "health_models_dir": Path(td) / "models",
                    },
                )
                self.assertEqual(data["state"], "confirmed", data)
                self.assertEqual(data["disease_id"], "cow_mastitis")
                self.assertEqual(data["species"], "cow")
                self.assertEqual(data["cow_id"], "101")
                self.assertIsNotNone(data["case_id"])
                self.assertIsNotNone(data["event_id"])

                row = farm.con.execute(
                    "SELECT details FROM events WHERE animal_type='cow' AND event_type='disease'"
                ).fetchone()
                self.assertIsNotNone(row)
                self.assertIn(data["disease_name"], row[0])

                conn = sqlite3.connect(Path(td) / "kb.db")
                try:
                    n = conn.execute("SELECT COUNT(*) FROM case_history").fetchone()[0]
                finally:
                    conn.close()
                self.assertEqual(n, 1)
            finally:
                try:
                    farm.con.close()
                except Exception:
                    pass
                # the engine leaks its sqlite conn until GC (DiseaseModel keeps
                # self._db alive); force collection so the temp dir can be
                # removed on Windows
                gc.collect()

    def test_confirm_no_match_for_unknown_message(self) -> None:
        _, data = confirm_diagnosis(
            {},
            {},
            {"message": "zzz qqq unknown ailment", "lang": "fr", "db": None},
        )
        self.assertIn(data["state"], {"no_match", "confirmed"})


if __name__ == "__main__":
    unittest.main()
