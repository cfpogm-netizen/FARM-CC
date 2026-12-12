"""Multilingual Animal Health Assistant integration & regression tests.

Covers:
1. Multilingual intent classification & entity extraction across EN, FR, MSA AR,
   Darija AR, and mixed-language inputs across all 5 symptom/vet categories and
   all 7 supported farm species (strictly excluding pork/pigs).
2. Read-only farm DB lookup (animal record, medical history, active withdrawals,
   pen/pond context, outbreak check, recent feed/production, warehouse meds).
3. Concise, structured, same-language Animal Health Report generation.
4. One-click Save Health Observation Note persistence via FarmApi.
5. Disambiguation preservation for herd sick lists/counts, diagnosis
   confirmations, bare cow lookups, and OOD fallback.
"""
from __future__ import annotations

import shutil
import sys
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

SERVER_DIR = Path(__file__).resolve().parent.parent
if str(SERVER_DIR) not in sys.path:
    sys.path.insert(0, str(SERVER_DIR))

from asstant.farm_bot import FarmAssistant
from backend.core.db import DB
from backend.api import FarmApi


class TestHealthAnalysisAssistant(unittest.TestCase):
    def setUp(self) -> None:
        self.folder = Path(tempfile.mkdtemp(prefix="health-asst-"))
        self.db = DB(self.folder / "animals_farm.db")
        self.db.ensure_default_cow_groups()
        self.today = date.today()
        self.api = FarmApi(self.db)
        self.bot = FarmAssistant()

        # Enable all farm species presets
        for sp in ("chicken", "sheep", "camels", "turkey", "pigeons", "fish"):
            self.api.call("toggle_animal_type", [sp, True])

        # Seed pens & cattle records (Cow 104 with mastitis history, active withdrawal, milk drop + high SCC)
        pen_res = self.api.call("save_habitat", [{
            "animal_type_code": "cows",
            "code": "PEN-A",
            "name": "Dairy Pen A",
            "shape": "rectangle",
            "capacity": 25,
        }])
        self.cow_pen_id = pen_res["data"]["id"]

        self.cow_104_id = self.db.insert("cows", {
            "number": "104",
            "race": "Holstein",
            "lactation_no": 3,
            "last_calving": (self.today - timedelta(days=75)).isoformat(),
        })
        self.db.insert("animals", {
            "number": "104",
            "birth_date": "2022-03-10",
            "sex": "F",
            "current_pen_id": self.cow_pen_id,
        })
        self.cow_105_id = self.db.insert("cows", {
            "number": "105",
            "race": "Holstein",
            "lactation_no": 2,
        })
        self.db.insert("animals", {
            "number": "105",
            "sex": "F",
            "current_pen_id": self.cow_pen_id,
        })
        self.db.insert("weights", {
            "animal_type": "cow",
            "animal_id": self.cow_104_id,
            "day": (self.today - timedelta(days=5)).isoformat(),
            "weight": 612.0,
        })
        # Prior mastitis + active withdrawal on Cow 104 + recent pen event on 105
        self.wd_date = (self.today + timedelta(days=5)).isoformat()
        self.db.add_health_event(
            "cow", self.cow_104_id, "mastitis", (self.today - timedelta(days=3)).isoformat(),
            details="Left rear quarter swelling", withdrawal_until=self.wd_date,
            somatic_cell_count=480000,
        )
        self.db.add_health_event(
            "cow", self.cow_104_id, "vaccination", (self.today - timedelta(days=90)).isoformat(),
            details="BVD booster",
        )
        self.db.add_health_event(
            "cow", self.cow_105_id, "disease", (self.today - timedelta(days=2)).isoformat(),
            details="Mild fever in Dairy Pen A",
        )
        # Milk records showing a sharp drop in the last 7 days + high SCC
        for offset in range(7, 14):
            d = (self.today - timedelta(days=offset)).isoformat()
            self.db.insert("cow_milk", {"day": d, "cow_number": "104", "liters": 32.0, "somatic_cell_count": 140000})
        for offset in range(7):
            d = (self.today - timedelta(days=offset)).isoformat()
            self.db.insert("cow_milk", {"day": d, "cow_number": "104", "liters": 21.0, "somatic_cell_count": 520000})

        # Seed Fish Pond 1 with hypoxic water metrics + Tilapia batch
        pond_res = self.api.call("save_habitat", [{
            "animal_type_code": "fish",
            "code": "1",
            "name": "Pond 1",
            "habitat_type": "pond",
            "shape": "circle_oval",
            "capacity": 1200,
            "water_temp_c": 29.0,
            "water_ph": 8.4,
            "dissolved_oxygen": 3.8,
        }])
        self.pond_id = pond_res["data"]["id"]
        self.fish_batch_id = self.api.call("save_species_animal", [{
            "animal_type_code": "fish",
            "tag_or_batch": "TIL-01",
            "pen_id": self.pond_id,
            "breed": "Nile Tilapia",
            "count": 800,
            "avg_weight_kg": 0.42,
        }])["data"]["id"]

        # Seed Sheep & Chicken batches with production & nutrition context
        shp_pen = self.api.call("save_habitat", [{
            "animal_type_code": "sheep", "code": "S1", "name": "Bergerie 1", "capacity": 50,
        }])["data"]["id"]
        self.sheep_id = self.api.call("save_species_animal", [{
            "animal_type_code": "sheep", "tag_or_batch": "SHP-12", "pen_id": shp_pen,
            "breed": "Ouled Djellal", "count": 1, "weight_kg": 46.0, "sex": "F",
        }])["data"]["id"]
        self.db.con.execute(
            "INSERT INTO species_health_logs(animal_type_code, animal_ref_id, pen_id, event_type, event_date, title, treatment, notes) "
            "VALUES('sheep', ?, ?, 'vaccination', ?, 'Enterotoxemia Vaccine', 'Coglavax', 'Annual')",
            (self.sheep_id, shp_pen, (self.today - timedelta(days=20)).isoformat()),
        )

        chk_coop = self.api.call("save_habitat", [{
            "animal_type_code": "chicken", "code": "C1", "name": "Coop A", "capacity": 200,
        }])["data"]["id"]
        self.chicken_id = self.api.call("save_species_animal", [{
            "animal_type_code": "chicken", "tag_or_batch": "CHK-01", "pen_id": chk_coop,
            "breed": "ISA Brown", "count": 120,
        }])["data"]["id"]
        self.db.con.execute(
            "INSERT INTO species_nutrition_logs(animal_type_code, pen_id, log_date, feed_name, quantity, unit) "
            "VALUES('chicken', ?, ?, 'New Layer Mash', 45.0, 'kg')",
            (chk_coop, (self.today - timedelta(days=1)).isoformat()),
        )
        for off in range(1, 5):
            self.db.con.execute(
                "INSERT INTO species_production_logs(animal_type_code, log_date, metric_type, quantity, unit) VALUES('chicken', ?, 'eggs', ?, 'eggs')",
                ((self.today - timedelta(days=off)).isoformat(), 92.0 if off >= 2 else 60.0),
            )

        # Warehouse stocked veterinary medications
        for med in (
            {"name": "Oxytetracycline LA 20%", "category": "medicine", "animal_type_code": "cows", "quantity": 12, "unit": "bottles", "expiry_date": "2027-01-01"},
            {"name": "Flunixin Anti-Inflammatory", "category": "medicine", "animal_type_code": "", "quantity": 6, "unit": "vials", "expiry_date": "2026-12-01"},
            {"name": "Poultry Electrolyte Mix", "category": "supplement", "animal_type_code": "chicken", "quantity": 8, "unit": "packs", "expiry_date": "2027-03-01"},
            {"name": "Aqua Salt & Aerator Tabs", "category": "medicine", "animal_type_code": "fish", "quantity": 20, "unit": "kg", "expiry_date": "2027-06-01"},
        ):
            self.api.call("save_warehouse_item", [med])
        self.db.con.commit()

    def tearDown(self) -> None:
        try:
            self.db.con.close()
        except Exception:
            pass
        shutil.rmtree(self.folder, ignore_errors=True)

    def _ask(self, msg: str, lang: str | None = None) -> dict:
        ctx = {"db": self.db, "today": self.today, "session_id": f"sess-{hash(msg)}"}
        if lang:
            ctx["lang"] = lang
        return self.bot.ask(msg, context=ctx)

    def test_multilingual_symptom_categories_and_species_routing(self) -> None:
        cases = [
            # General health & symptoms (EN, FR, AR MSA, AR Darija)
            ("my cow 104 is sick with high fever and weakness", "en", "cows"),
            ("vache 104 malade avec fièvre enflure et perte de poids", "fr", "cows"),
            ("البقرة 104 عندها سخانة وانتفاخ ووزنها ينقص وتحتاج عزل", "ar", "cows"),
            # Digestive & feeding (Darija + FR + EN)
            ("البقرة ما تاكلش وعندها تخمة وإسهال وتوقف الاجترار", "ar", "cows"),
            ("brebis ne mange pas avec météorisation diarrhée et déshydratation", "fr", "sheep"),
            ("sheep batch SHP-12 has bloating loss of appetite and stopped ruminating", "en", "sheep"),
            # Respiratory & mobility
            ("turkey has coughing sneezing nasal discharge and breathing difficulty", "en", "turkey"),
            ("ديك رومي داندو عنده كحة وسعال وصعوبة التنفس", "ar", "turkey"),
            ("mouton boite et ne peut pas se lever avec paralysie", "fr", "sheep"),
            ("خروف يعرج وعنده شلل لا يستطيع الوقوف", "ar", "sheep"),
            # Mammary, skin & aquatic + camel + pigeon
            ("cow 104 has mastitis swollen udder blood in milk and milk drop", "en", "cows"),
            ("poulet baisse de ponte perte de plumes et parasites poux", "fr", "chicken"),
            ("دجاج نقص البيض وتساقط الريش وطفح جلدي وطفيليات قمل", "ar", "chicken"),
            ("camel has skin rash ticks lice and hair loss", "en", "camels"),
            ("ناقة عندها تساقط الشعر وقراد وجرح والتهاب", "ar", "camels"),
            ("pigeon malade avec diarrhée et fatigue", "fr", "pigeons"),
            ("حمام مريض وعنده إسهال وتساقط الريش", "ar", "pigeons"),
            ("fish floating in pond 1 with fin rot and gill issue", "en", "fish"),
            ("poisson qui flotte pourriture des nageoires et branchies dans bassin 1", "fr", "fish"),
            ("سمك يطفو في الحوض مع تعفن الزعانف ومشكلة الخياشيم", "ar", "fish"),
            # Mixed-language query + Vet action query
            ("vache 104 عندها سخانة و mastitis", None, "cows"),
            ("what antibiotic dose or treatment should I check with vet for sheep SHP-12", "en", "sheep"),
            ("ما هو الدواء أو المضاد الحيوي المتوفر للبقرة 104 وفحص البيطري", "ar", "cows"),
        ]
        for query, expected_lang, expected_species in cases:
            with self.subTest(query=query):
                res = self._ask(query)
                self.assertEqual(res["action"], "health_analysis", res)
                self.assertEqual(res["data"]["species"], expected_species, res)
                if expected_lang:
                    self.assertEqual(res["data"]["lang"], expected_lang, res)
                hr = res["data"].get("health_report")
                self.assertIsInstance(hr, dict, res)
                self.assertGreaterEqual(len(hr["possible_causes"]), 2, hr)
                self.assertLessEqual(len(hr["possible_causes"]), 4, hr)
                for cause in hr["possible_causes"]:
                    self.assertNotEqual(cause.get("likelihood"), "0%", cause)
                self.assertTrue(hr["vet_note"]["red_flags"], hr)
                self.assertTrue(hr["vet_note"]["disclaimer"], hr)
                qas = res["data"].get("quick_actions") or []
                self.assertTrue(any(q.get("kind") == "save_health_note" for q in qas), qas)

    def test_readonly_lookup_grounds_report_in_farm_records_without_mutation(self) -> None:
        ev_before = self.db.con.execute("SELECT COUNT(*) FROM events").fetchone()[0]
        sh_before = self.db.con.execute("SELECT COUNT(*) FROM species_health_logs").fetchone()[0]
        nt_before = self.db.con.execute("SELECT COUNT(*) FROM notifications").fetchone()[0]

        res = self._ask("cow 104 has swollen udder fever and drop in milk")
        self.assertEqual(res["action"], "health_analysis")

        # Read-only guarantee: no rows added during query
        self.assertEqual(self.db.con.execute("SELECT COUNT(*) FROM events").fetchone()[0], ev_before)
        self.assertEqual(self.db.con.execute("SELECT COUNT(*) FROM species_health_logs").fetchone()[0], sh_before)
        self.assertEqual(self.db.con.execute("SELECT COUNT(*) FROM notifications").fetchone()[0], nt_before)

        hr = res["data"]["health_report"]
        summary = hr["animal_summary"]
        self.assertEqual(summary["tag"], "104")
        self.assertEqual(summary["breed"], "Holstein")
        self.assertIn(self.wd_date, summary["active_withdrawals"])
        self.assertEqual(hr["herd_risk"]["recent_pen_cases"], 2)
        med_names = [m["name"] for m in hr["available_meds"]]
        self.assertTrue(any("Oxytetracycline" in n for n in med_names), med_names)
        self.assertIn("Mastitis", " ".join(c["name"] for c in hr["possible_causes"]))

        # Aquatic pond lookup includes water telemetry + pond meds
        fish_res = self._ask("fish floating in pond 1 with gill issue")
        fish_hr = fish_res["data"]["health_report"]
        self.assertEqual(fish_hr["animal_summary"]["species"], "fish")
        self.assertTrue(any("Aqua Salt" in m["name"] for m in fish_hr["available_meds"]))
        self.assertTrue(any("O2=3.8" in c["name"] or "Hypoxia" in c["name"] for c in fish_hr["possible_causes"]))

    def test_one_click_save_health_observation_note_persistence(self) -> None:
        # 1. Cattle observation -> saved to events ('vet_visit')
        cow_res = self._ask("vache 104 a de la fièvre et mammite")
        payload_cow = cow_res["data"]["health_note_payload"]
        saved_cow = self.api.call("save_assistant_health_note", [payload_cow])
        self.assertTrue(saved_cow["ok"], saved_cow)
        self.assertEqual(saved_cow["data"]["saved_to"], "events")
        row_ev = self.db.con.execute("SELECT event_type, details FROM events WHERE id=?", (saved_cow["data"]["record_id"],)).fetchone()
        self.assertEqual(row_ev["event_type"], "vet_visit")
        self.assertIn("mammite", (row_ev["details"] or "").lower())

        # 2. Non-cattle observation -> saved to species_health_logs ('observation')
        shp_res = self._ask("sheep SHP-12 has coughing and limping")
        payload_shp = shp_res["data"]["health_note_payload"]
        saved_shp = self.api.call("save_assistant_health_note", [payload_shp])
        self.assertTrue(saved_shp["ok"], saved_shp)
        self.assertEqual(saved_shp["data"]["saved_to"], "species_health_logs")
        row_sh = self.db.con.execute("SELECT animal_type_code, event_type FROM species_health_logs WHERE id=?", (saved_shp["data"]["record_id"],)).fetchone()
        self.assertEqual(row_sh["animal_type_code"], "sheep")
        self.assertEqual(row_sh["event_type"], "observation")

        # 3. General herd observation without cow id -> notifications fallback
        herd_res = self._ask("a cow is limping and refuses feed")
        payload_herd = dict(herd_res["data"]["health_note_payload"])
        payload_herd["animal_id"] = None
        payload_herd["animal_tag"] = None
        saved_herd = self.api.call("save_assistant_health_note", [payload_herd])
        self.assertTrue(saved_herd["ok"], saved_herd)
        self.assertEqual(saved_herd["data"]["saved_to"], "notifications")

    def test_existing_herd_and_confirmation_disambiguation_preserved(self) -> None:
        for q, lg, allowed in (
            ("كم بقرة مريضة اليوم", "ar", ("cow_health_report", "query_health_list")),
            ("هل يوجد بقر مريض", "ar", ("cow_health_report", "query_health_list")),
            ("ماهي الابقار المريضة", "ar", ("cow_health_report", "query_health_list")),
            ("how many sick cows do we have today", "en", ("cow_health_report", "query_health_list")),
            ("liste des vaches malades", "fr", ("cow_health_report", "query_health_list")),
            ("oui c'est bien de la mammite", "fr", ("confirm_diagnosis",)),
            ("vache 104", "fr", ("lookup_cow",)),
            ("ما هي عاصمة الجزائر", "ar", ("fallback",)),
        ):
            with self.subTest(q=q):
                res = self._ask(q, lang=lg)
                self.assertIn(res["action"], allowed, res)


if __name__ == "__main__":
    unittest.main()
