"""Tests for the sheep ear-tag list UI configuration and multi-species animal profile page."""
from __future__ import annotations

import base64
import sys
import tempfile
import unittest
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from backend.core.db import DB  # noqa: E402
from backend.api import FarmApi  # noqa: E402


class TestSpeciesAnimalPage(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory(prefix="test_species_animal_")
        self.tmp_path = Path(self.tmp.name)
        self.db = DB(self.tmp_path / "farm.db")
        self.api = FarmApi(self.db, frontend="test")
        # Enable sheep species
        res = self.api.call("toggle_animal_type", ["sheep", True])
        self.assertTrue(res["ok"], res)

    def tearDown(self) -> None:
        try:
            self.db.con.close()
        except Exception:
            pass
        try:
            self.tmp.cleanup()
        except Exception:
            pass

    def test_sheep_list_meta_uses_ear_tag_icons(self):
        settings = self.api.call("get_species_settings", ["sheep"])["data"]
        self.assertEqual(settings["list_config"]["display_mode"], "table")
        self.assertTrue(settings["list_meta"]["use_tag_icon"])
        self.assertEqual(settings["list_meta"]["labels"]["tag_column"], "Numéro")

        # Neutral custom species in default listed-animals ('table') mode also uses ear-tag icons by default
        self.api.call("save_animal_type", [{
            "code": "goats",
            "name_fr": "Chèvres",
            "habitat_type": "pen",
            "tracking_mode": "individual",
            "enabled": 1,
        }])
        goat_settings = self.api.call("get_species_settings", ["goats"])["data"]
        self.assertEqual(goat_settings["list_config"]["display_mode"], "table")
        self.assertTrue(goat_settings["list_meta"]["use_tag_icon"])

        # Coop/batch species defaults to headcount card ('number'), and also uses ear-tag icons when switched to 'table'
        self.api.call("save_animal_type", [{
            "code": "ducks",
            "name_fr": "Canards",
            "habitat_type": "coop",
            "tracking_mode": "batch",
            "enabled": 1,
        }])
        duck_settings = self.api.call("get_species_settings", ["ducks"])["data"]
        self.assertEqual(duck_settings["list_config"]["display_mode"], "number")
        self.assertTrue(duck_settings["list_meta"]["use_tag_icon"])
        duck_table = self.api.call("save_species_settings", ["ducks", {"list_config": {"display_mode": "table"}}])["data"]
        self.assertEqual(duck_table["list_config"]["display_mode"], "table")
        self.assertTrue(duck_table["list_meta"]["use_tag_icon"])

    def test_sheep_profile_endpoints_photo_qr_search_and_delete(self):
        # Create dam, sire, ewe, and lamb
        dam = self.api.call("save_species_animal", [{
            "animal_type_code": "sheep",
            "tag_or_batch": "OV-M01",
            "name": "Mère",
            "sex": "Femelle",
            "status": "active",
            "count": 1,
        }])["data"]
        sire = self.api.call("save_species_animal", [{
            "animal_type_code": "sheep",
            "tag_or_batch": "OV-P01",
            "name": "Bélier",
            "sex": "Mâle",
            "status": "active",
            "count": 1,
        }])["data"]
        ewe = self.api.call("save_species_animal", [{
            "animal_type_code": "sheep",
            "tag_or_batch": "OV-104",
            "name": "Ouled Djellal",
            "breed": "Ouled Djellal",
            "sex": "Femelle",
            "birth_or_stock_date": "2024-03-10",
            "dam_id": dam["id"],
            "sire_id": sire["id"],
            "status": "active",
            "count": 1,
        }])["data"]
        self.api.call("save_species_animal", [{
            "animal_type_code": "sheep",
            "tag_or_batch": "OV-204",
            "name": "Agneau",
            "sex": "Mâle",
            "dam_id": ewe["id"],
            "status": "active",
            "count": 1,
        }])

        eid = int(ewe["id"])
        # Weight, health, task, and insemination (pregnant -> green ear tag)
        self.api.call("save_species_weight", ["sheep", {"animal_id": eid, "day": "2026-03-01", "weight": 54.5}])
        self.api.call("save_species_health", [{
            "animal_type_code": "sheep",
            "animal_ref_id": eid,
            "event_date": "2026-03-05",
            "title": "Vaccin entérotoxémie",
            "event_type": "vaccination",
        }])
        self.api.call("save_species_task", [{
            "animal_type": "sheep",
            "animal_id": eid,
            "title": "Parage onglons",
            "due_date": "2026-04-10",
        }])
        self.api.call("save_animal_insemination", ["sheep", eid, {
            "event_date": "2026-03-15",
            "straw_serial": "OV-STR-88",
            "straw_type": "standard",
            "is_fertile": True,
        }])

        prof = self.api.call("animal", ["sheep", eid])["data"]
        self.assertTrue(prof["is_species"])
        self.assertEqual(prof["kind"], "sheep")
        self.assertEqual(prof["record"]["number"], "OV-104")
        self.assertEqual(prof["summary"]["phase"], "pregnant")
        self.assertEqual(prof["summary"]["weight"], 54.5)
        self.assertEqual(prof["summary"]["n_ia"], 1)
        self.assertEqual(prof["parents"]["dam"]["number"], "OV-M01")
        self.assertEqual(prof["parents"]["sire"]["number"], "OV-P01")
        self.assertEqual(len(prof["offspring"]), 1)
        self.assertEqual(prof["offspring"][0]["number"], "OV-204")
        self.assertEqual(len(prof["weights"]), 1)
        self.assertEqual(len(prof["tasks"]), 1)
        self.assertEqual(len(prof["health"]), 1)
        self.assertGreaterEqual(len(prof["events"]), 2)
        self.assertGreaterEqual(len(prof["history"]), 4)

        form_info = self.api.call("animal_form", ["sheep"])["data"]
        self.assertTrue(form_info["is_species"])

        # Photo upload + fetch
        png_1x1 = base64.b64encode(
            b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00\x00\x00\x1f\x15c4"
            b"\x00\x00\x00\nIDATx\x9cc`\x00\x00\x00\x02\x00\x01H\xaf\xa4q\x00\x00\x00\x00IEND\xaeB`\x82"
        ).decode("ascii")
        up = self.api.call("upload_photo", ["sheep", eid, "ewe.png", png_1x1])["data"]
        self.assertTrue(isinstance(up, str) and up.endswith(".png"))
        ph = self.api.call("animal_photo", ["sheep", eid])["data"]
        self.assertTrue(ph["url"].startswith("data:image/"))

        # Search + QR lookup
        hits = self.api.call("search", ["OV-104"])["data"]
        self.assertTrue(any(h["kind"] == "sheep" and h["id"] == eid for h in hits))

        qr_code = self.api.call("lookup_qr", ["GT:sheep:OV-104"])["data"]
        self.assertIsNotNone(qr_code["match"])
        self.assertEqual(qr_code["match"]["kind"], "sheep")
        self.assertEqual(qr_code["match"]["id"], eid)
        qr_hash = self.api.call("lookup_qr", [f"#/animal/sheep/{eid}"])["data"]
        self.assertIsNotNone(qr_hash["match"])
        self.assertEqual(qr_hash["match"]["kind"], "sheep")
        self.assertEqual(qr_hash["match"]["id"], eid)

        # Delete via unified endpoint
        deleted = self.api.call("delete_animal", ["sheep", eid])["data"]
        self.assertTrue(deleted)
        self.assertIsNone(self.db.con.execute("SELECT 1 FROM species_animals WHERE id=?", (eid,)).fetchone())


if __name__ == "__main__":
    unittest.main()
