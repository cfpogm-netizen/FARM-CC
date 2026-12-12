from __future__ import annotations

import base64
import os
import re
import shutil
import sqlite3
import sys
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import patch

SERVER_DIR = Path(__file__).resolve().parent.parent
if str(SERVER_DIR) not in sys.path:
    sys.path.insert(0, str(SERVER_DIR))

from backend.core import db as db_mod
from backend.core.db import DB
from services import farm_expansion as fe
from backend.api import FarmApi


class TestFarmExpansion(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory(prefix="test_af_")
        self.tmp_path = Path(self.tmp.name)
        self.db_path = self.tmp_path / "animals_farm.db"
        self.db = DB(self.db_path)
        self.api = FarmApi(self.db, frontend="test")  # sans thread heartbeat (libère le fichier DB sur Windows)

    def tearDown(self) -> None:
        try:
            self.db.con.close()
        except Exception:
            pass
        try:
            self.tmp.cleanup()
        except Exception:
            pass

    def _ok(self, res: dict):
        self.assertTrue(res.get("ok"), msg=f"Expected ok=True, got: {res}")
        return res.get("data")

    def test_default_db_migration_preserves_legacy_troupeau(self):
        fake_root = self.tmp_path / "app_root"
        data_dir = fake_root / "Data"
        data_dir.mkdir(parents=True)
        legacy_path = data_dir / "troupeau.db"

        legacy_db = DB(legacy_path)
        legacy_db.set_setting("farm_name", "Cows farm")
        legacy_db.insert("cows", {"number": "LEG-001", "race": "Holstein"})
        legacy_db.con.close()

        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop("ANIMALS_FARM_DB", None)
            os.environ.pop("GESTION_TROUPEAU_DB", None)
            with patch.object(db_mod, "app_root_dir", return_value=fake_root):
                resolved = db_mod.default_db_path()

        self.assertEqual(resolved.name, "animals_farm.db")
        self.assertTrue(resolved.exists())
        self.assertTrue(legacy_path.exists(), "Legacy troupeau.db must never be deleted")

        migrated = DB(resolved)
        try:
            cows = migrated.rows("cows")
            self.assertTrue(any(c["number"] == "LEG-001" for c in cows))
            self.assertEqual(migrated.settings().get("farm_name"), "Animals farm")
            atypes = {r["code"]: r for r in fe.list_animal_types(migrated)}
            self.assertEqual(atypes["cows"]["enabled"], 1)
        finally:
            migrated.con.close()

    def test_presets_and_strict_pork_exclusion(self):
        cat = self._ok(self.api.call("catalog_state"))
        animal_codes = [a["code"] for a in cat["animal_types"]]
        for expected in ("cows", "chicken", "sheep", "camels", "turkey", "pigeons", "fish"):
            self.assertIn(expected, animal_codes)

        crop_codes = [c["code"] for c in cat["crop_types"]]
        for expected in ("alfalfa", "barley", "corn", "oats", "sorghum", "clover"):
            self.assertIn(expected, crop_codes)

        # Ensure zero pork tokens anywhere in presets or icon catalog
        for entry in cat["animal_types"] + cat["icon_catalog"]:
            combined = " ".join(str(v) for v in entry.values()).lower()
            words = set(re.findall(r"[a-z\u0600-\u06FF]+", combined))
            for tok in ("pork", "pig", "pigs", "porc", "cochon", "swine", "خنزير", "خنازير"):
                self.assertNotIn(tok, words)

        # Reject all pork creation attempts
        for bad_name in ("Pork", "Pig", "Porc fermier", "Cochon", "Swine", "خنزير"):
            res = self.api.call("save_animal_type", [{"name": bad_name, "icon": "paw"}])
            self.assertFalse(res["ok"], f"Expected rejection for {bad_name}")

        # All animals, including the default "Cows", are freely removable:
        # no hardcoded silo may lock a species.
        res_cow_off = self._ok(self.api.call("toggle_animal_type", ["cows", False]))
        self.assertEqual(res_cow_off["enabled"], 0)
        self.assertEqual(self._ok(self.api.call("toggle_animal_type", ["cows", True]))["enabled"], 1)

        # Custom animal & crop CRUD + toggle
        custom_sp = self._ok(self.api.call("save_animal_type", [{
            "name": "Goats", "name_fr": "Chèvres", "name_ar": "الماعز",
            "icon": "goat", "habitat_type": "pen", "default_shape": "l_shape",
            "unit_label": "têtes", "tracking_mode": "batch",
        }]))
        self.assertEqual(custom_sp["code"], "goats")
        toggled = self._ok(self.api.call("toggle_animal_type", ["goats", False]))
        self.assertEqual(toggled["enabled"], 0)
        self.assertTrue(self._ok(self.api.call("delete_animal_type", ["goats"])))
        # A preset can be deleted too (its business data stays intact).
        self.assertTrue(self._ok(self.api.call("delete_animal_type", ["chicken"])))

        custom_cr = self._ok(self.api.call("save_crop_type", [{
            "name": "Triticale", "name_fr": "Triticale", "icon": "wheat",
            "expected_yield_per_ha": 4800, "growth_days": 140,
        }]))
        self.assertEqual(custom_cr["code"], "triticale")
        self.assertTrue(self._ok(self.api.call("delete_crop_type", ["triticale"])))

    def test_habitat_shapes_and_fish_pond_rule(self):
        # Test each enclosure shape + dimensions
        for idx, sh in enumerate(("rectangle", "square", "l_shape", "circle_oval"), start=1):
            hab = self._ok(self.api.call("save_habitat", [{
                "animal_type_code": "sheep",
                "code": f"SHP-{idx}",
                "name": f"Enclos {sh}",
                "shape": sh,
                "capacity": 40,
                "length_m": 12,
                "width_m": 8,
            }]))
            self.assertEqual(hab["shape"], sh)
            self.assertEqual(hab["habitat_type"], "pen")

        # Fish MUST always be forced to habitat_type='pond' even if 'pen' is submitted
        pond = self._ok(self.api.call("save_habitat", [{
            "animal_type_code": "fish",
            "code": "BAS-01",
            "name": "Bassin Tilapia",
            "habitat_type": "pen",
            "shape": "circle_oval",
            "capacity": 2000,
            "length_m": 10,
            "width_m": 6,
            "depth_m": 2,
            "water_temp_c": 24.5,
            "water_ph": 7.2,
            "dissolved_oxygen": 6.8,
        }]))
        self.assertEqual(pond["habitat_type"], "pond")
        self.assertEqual(pond["shape"], "circle_oval")
        self.assertGreater(pond["volume_m3"], 90.0)
        self.assertAlmostEqual(pond["water_ph"], 7.2)

        # Put a fish batch inside the pond, verify occupancy & delete guard
        batch = self._ok(self.api.call("save_species_animal", [{
            "animal_type_code": "fish",
            "tag_or_batch": "TIL-2026-A",
            "pen_id": pond["id"],
            "count": 500,
            "avg_weight_kg": 0.35,
        }]))
        ov = self._ok(self.api.call("species_overview", ["fish"]))
        self.assertEqual(ov["kpis"]["total_count"], 500)
        self.assertEqual(ov["habitats"][0]["occupied"], 500)

        # Refuses delete while occupied, succeeds after batch removed
        self.assertFalse(self.api.call("delete_habitat", [pond["id"]])["ok"])
        self._ok(self.api.call("delete_species_animal", [batch["id"]]))
        self.assertTrue(self._ok(self.api.call("delete_habitat", [pond["id"]])))

    def test_crop_separation_yield_calculator_and_warehouse_export(self):
        # Legacy cow feed stays completely separated from crop cultivation
        cow_feed_id = self.db.insert("feeds", {
            "name": "Ensilage Mais Vaches", "ms": 34.0, "price": 18.0, "qty": 500.0
        })
        feeds_before = len(self.db.rows("feeds"))

        plot = self._ok(self.api.call("save_crop_cultivation", [{
            "crop_type_code": "alfalfa",
            "field_name": "Parcelle Nord",
            "area_ha": 2.5,
            "planting_date": "2026-03-01",
            "growth_stage": "ready",
            "expected_yield_rate": 10000,
            "production_cost": 50000,
        }]))
        self.assertEqual(plot["field_name"], "Parcelle Nord")

        # Care log updates plot production cost cleanly
        self._ok(self.api.call("save_crop_care", [{
            "cultivation_id": plot["id"],
            "log_type": "fertilizer",
            "log_date": "2026-04-10",
            "product_used": "NPK",
            "quantity": 100,
            "unit": "kg",
            "cost": 10000,
        }]))

        calc = self._ok(self.api.call("calculate_harvest_yield", [{
            "area_harvested_ha": 2.5,
            "yield_rate": 10000,
            "gross_harvested_kg": 24000,
            "moisture_pct": 25.0,   # 10% excess above 15% => -2400 kg -> 21600
            "loss_pct": 5.0,        # 5% of 21600 => -1080 kg -> 20520
            "bales_count": 60,
            "production_cost": 60000,
        }]))
        self.assertEqual(calc["expected_yield_kg"], 25000.0)
        self.assertEqual(calc["net_yield_kg"], 20520.0)

        rec = self._ok(self.api.call("record_crop_harvest", [{
            "cultivation_id": plot["id"],
            "harvest_date": "2026-05-15",
            "area_harvested_ha": 2.5,
            "yield_rate": 10000,
            "gross_harvested_kg": 24000,
            "moisture_pct": 25.0,
            "loss_pct": 5.0,
            "bales_count": 60,
            "export_to_storage": False,
        }]))
        harv_id = rec["harvest"]["id"]
        self.assertEqual(rec["harvest"]["exported_to_storage"], 0)

        exp = self._ok(self.api.call("export_harvest_to_storage", [harv_id, "Silo A", 1000.0]))
        self.assertFalse(exp["already_exported"])
        wh_item = exp["warehouse_item"]
        self.assertEqual(wh_item["category"], "harvested_crop")
        self.assertAlmostEqual(wh_item["quantity"], 20520.0)

        # Idempotent re-export + guarded delete
        exp2 = self._ok(self.api.call("export_harvest_to_storage", [harv_id, "Silo A", 1000.0]))
        self.assertTrue(exp2["already_exported"])
        self.assertFalse(self.api.call("delete_crop_harvest", [harv_id])["ok"])

        # Ensure `feeds` table was never polluted
        self.assertEqual(len(self.db.rows("feeds")), feeds_before)
        self.assertEqual(self.db.rows("feeds")[0]["id"], cow_feed_id)

    def test_species_nutrition_health_warehouse_deduction_and_low_stock(self):
        self._ok(self.api.call("toggle_animal_type", ["chicken", True]))
        feed_item = self._ok(self.api.call("save_warehouse_item", [{
            "name": "Aliment Démarrage Volaille",
            "category": "feed",
            "quantity": 100.0,
            "unit": "kg",
            "min_stock_threshold": 30.0,
            "unit_cost": 120.0,
        }]))
        med_item = self._ok(self.api.call("save_warehouse_item", [{
            "name": "Vaccin Newcastle",
            "category": "medicine",
            "quantity": 10.0,
            "unit": "flacon",
            "min_stock_threshold": 3.0,
            "unit_cost": 800.0,
        }]))

        # Nutrition log deducts 80 kg -> leaves 20 kg (<= 30 threshold => low stock alert!)
        nlog = self._ok(self.api.call("save_species_nutrition", [{
            "animal_type_code": "chicken",
            "log_date": date.today().isoformat(),
            "warehouse_item_id": feed_item["id"],
            "quantity": 80.0,
            "deduct_stock": True,
        }]))
        self.assertEqual(nlog["deduct_stock"], 1)
        self.assertAlmostEqual(nlog["cost"], 9600.0)

        # Refuses deducting more than available stock
        over = self.api.call("save_species_nutrition", [{
            "animal_type_code": "chicken",
            "log_date": date.today().isoformat(),
            "warehouse_item_id": feed_item["id"],
            "quantity": 50.0,
            "deduct_stock": True,
        }])
        self.assertFalse(over["ok"])

        # Health log deducts 2 vials and adds withdrawal reminder
        wd_date = (date.today() + timedelta(days=5)).isoformat()
        hlog = self._ok(self.api.call("save_species_health", [{
            "animal_type_code": "chicken",
            "event_type": "vaccination",
            "event_date": date.today().isoformat(),
            "title": "Rappel Newcastle",
            "warehouse_item_id": med_item["id"],
            "dosage_qty": 2.0,
            "deduct_stock": True,
            "withdrawal_until": wd_date,
        }]))
        self.assertEqual(hlog["deduct_stock"], 1)

        wh = self._ok(self.api.call("warehouse_overview", ["all", False]))
        self.assertEqual(wh["summary"]["low_stock_count"], 1)

        dash = self._ok(self.api.call("farm_dashboard"))
        alert_kinds = {a["kind"] for a in dash["alerts"]}
        self.assertIn("low_stock", alert_kinds)
        self.assertIn("vet_withdrawal", alert_kinds)

    def test_scoped_finance_analytics_and_personnel(self):
        self._ok(self.api.call("toggle_animal_type", ["chicken", True]))
        self._ok(self.api.call("save_species_production", [{
            "animal_type_code": "chicken",
            "log_date": "2026-05-10",
            "metric_type": "eggs",
            "quantity": 300,
            "unit": "oeufs",
            "revenue_amount": 7500,
        }]))
        self.db.insert("transactions", {
            "day": "2026-05-12", "category": "Autre", "animal_type": "herd",
            "description": "Electricité ferme", "amount": 2000,
            "tx_type": "expense", "scope": "overhead",
        })
        self.db.insert("milk_center_payments", {
            "day": "2026-05-15", "liters": 200, "price_per_liter": 60, "amount_paid": 12000,
        })

        all_fin = self._ok(self.api.call("finance_analytics", [None, None, "all"]))
        self.assertAlmostEqual(all_fin["revenue"], 19500.0)
        self.assertAlmostEqual(all_fin["expenses"], 2000.0)
        self.assertAlmostEqual(all_fin["profit"], 17500.0)

        ch_fin = self._ok(self.api.call("finance_analytics", [None, None, "species:chicken"]))
        self.assertAlmostEqual(ch_fin["revenue"], 7500.0)
        self.assertAlmostEqual(ch_fin["expenses"], 0.0)

        ov_fin = self._ok(self.api.call("finance_analytics", [None, None, "overhead"]))
        self.assertAlmostEqual(ov_fin["expenses"], 2000.0)
        self.assertAlmostEqual(ov_fin["revenue"], 0.0)

        # Personnel CRUD
        p = self._ok(self.api.call("save_personnel", [{
            "full_name": "Karim Benali", "role": "manager", "assigned_scope": "all", "daily_wage": 2500
        }]))
        pov = self._ok(self.api.call("personnel_overview"))
        self.assertEqual(len(pov["personnel"]), 1)
        self.assertEqual(pov["personnel"][0]["full_name"], "Karim Benali")
        self.assertTrue(self._ok(self.api.call("delete_personnel", [p["id"]])))

    def test_backup_restore_validation_and_atomicity(self):
        self.db.insert("cows", {"number": "LIVE-01", "race": "Montbéliarde"})

        # Reject invalid bytes
        bad_res = self.api.call("backup_restore", [base64.b64encode(b"not a sqlite file").decode()])
        self.assertFalse(bad_res["ok"])

        # Reject SQLite file that is not an Animals farm / Gestion de Troupeau database
        foreign_path = self.tmp_path / "foreign.db"
        con = sqlite3.connect(foreign_path)
        con.execute("CREATE TABLE other(x INT)")
        con.commit()
        con.close()
        bad_schema = self.api.call("backup_restore", [base64.b64encode(foreign_path.read_bytes()).decode()])
        self.assertFalse(bad_schema["ok"])
        self.assertTrue(any(c["number"] == "LIVE-01" for c in self.db.rows("cows")))

        # Build valid backup containing RESTORED-99 cow and restore using data URI prefix
        bk_path = self.tmp_path / "good_backup.db"
        bk_db = DB(bk_path)
        bk_db.insert("cows", {"number": "RESTORED-99", "race": "Holstein"})
        bk_db.con.close()
        b64 = "data:application/octet-stream;base64," + base64.b64encode(bk_path.read_bytes()).decode()

        restored = self._ok(self.api.call("backup_restore", [b64]))
        self.assertTrue(restored["restored"])
        self.assertTrue(Path(restored["safety_backup"]).exists())
        cow_nums = [c["number"] for c in self.db.rows("cows")]
        self.assertIn("RESTORED-99", cow_nums)
        self.assertNotIn("LIVE-01", cow_nums)

    def test_warehouse_placeholder_cleanup_and_search(self):
        # Insert legitimate stock, harvested export, and placeholder/invalid rows
        legit = self._ok(self.api.call("save_warehouse_item", [{
            "name": "Orge concassée", "batch_id": "LOT-OG-01", "category": "feed",
            "quantity": 600, "unit": "kg", "min_stock_threshold": 100, "location": "Silo A",
        }]))
        # Simulate harvested export (must never be removed by cleanup)
        self._ok(self.api.call("toggle_crop_type", ["barley", True]))
        cult = self._ok(self.api.call("save_crop_cultivation", [{
            "crop_type_code": "barley", "field_name": "Parcelle Ouest",
            "area_ha": 1.0, "planting_date": "2026-03-01", "expected_yield_rate": 4000,
        }]))
        harv_res = self._ok(self.api.call("record_crop_harvest", [{
            "cultivation_id": cult["id"], "harvest_date": "2026-06-10",
            "area_harvested_ha": 1.0, "yield_rate": 4000, "moisture_pct": 14, "loss_pct": 0,
            "export_to_storage": True,
        }]))
        harv_wh_id = harv_res["warehouse_item"]["id"]

        # Positive-stock item whose name matches _PLACEHOLDER_WH_RE must NOT be removed
        kept_test = self._ok(self.api.call("save_warehouse_item", [{
            "name": "Test", "batch_id": "LOT-TEST-KEEP", "category": "feed",
            "quantity": 25, "unit": "kg",
        }]))

        # Inject invalid/placeholder rows directly
        self.db.con.execute(
            "INSERT INTO warehouse_items(name, category, quantity, unit, notes) VALUES(?,?,?,?,?)",
            ("", "feed", 10, "kg", "empty name"),
        )
        self.db.con.execute(
            "INSERT INTO warehouse_items(name, category, quantity, unit, notes) VALUES(?,?,?,?,?)",
            ("Demo", "other", 0, "kg", "placeholder"),
        )
        self.db.con.execute(
            "INSERT INTO warehouse_items(name, category, quantity, unit, notes) VALUES(?,?,?,?,?)",
            ("Article fantôme", "feed", -5, "kg", "negative qty"),
        )
        self.db.con.commit()

        cleaned = self._ok(self.api.call("clean_warehouse_placeholders"))
        self.assertGreaterEqual(cleaned["removed_count"], 3)

        wh_all = self._ok(self.api.call("warehouse_overview", ["all", False, ""]))
        names = {it["name"] for it in wh_all["items"]}
        ids = {it["id"] for it in wh_all["items"]}
        self.assertIn(legit["id"], ids)
        self.assertIn(harv_wh_id, ids)
        self.assertIn(kept_test["id"], ids)
        self.assertNotIn("Demo", names)
        self.assertNotIn("Article fantôme", names)

        # Search filtering
        filtered = self._ok(self.api.call("warehouse_overview", ["all", False, "LOT-OG-01"]))
        self.assertEqual(len(filtered["items"]), 1)
        self.assertEqual(filtered["items"][0]["id"], legit["id"])

    def test_per_animal_settings_and_nine_production_types(self):
        # Catalog check in meta()
        meta = self._ok(self.api.call("meta"))
        self.assertEqual(len(meta["production_catalog"]), 9)
        prod_keys = {p["key"] for p in meta["production_catalog"]}
        self.assertEqual(
            prod_keys,
            {"milk", "meat", "live_production", "hides_leather", "eggs", "organic_waste", "fur", "honey", "other"},
        )

        # Cows settings sync with db.settings() & ration_rules(), reset preserves farm_name
        self.api.save_settings({"farm": {"farm_name": "Ferme Atlas"}})
        cow_st = self._ok(self.api.call("get_species_settings", ["cows"]))
        self.assertIn("cow_settings", cow_st)
        self.assertIn("cow_phase_rules", cow_st)
        saved_cows = self._ok(self.api.call("save_species_settings", ["cows", {
            "cow_values": {"default_gestation": "285", "milk_price": "72.5"},
            "cow_switches": {"dry_mandatory_vl14": False},
            "production": {
                "enabled_types": ["milk", "meat", "hides_leather", "organic_waste", "other"],
                "custom_types": [{"label_fr": "Colostrum", "label_ar": "اللبأ", "unit": "L"}],
            },
        }]))
        self.assertEqual(float(saved_cows["cow_settings"]["default_gestation"]), 285.0)
        self.assertEqual(float(saved_cows["cow_settings"]["milk_price"]), 72.5)
        self.assertFalse(saved_cows["cow_settings"]["dry_mandatory_vl14"])
        self.assertEqual(saved_cows["production"]["custom_types"][0]["label_fr"], "Colostrum")

        self._ok(self.api.call("reset_species_settings", ["cows"]))
        self.assertEqual(self.db.settings()["farm_name"], "Ferme Atlas")

        # Non-cow species: chicken & fish (water pH & oxygen + stage health rules + custom types)
        self._ok(self.api.call("toggle_animal_type", ["chicken", True]))
        self._ok(self.api.call("toggle_animal_type", ["fish", True]))

        fish_st = self._ok(self.api.call("save_species_settings", ["fish", {
            "alert_thresholds": {"water_ph_min": 6.8, "water_ph_max": 8.0, "min_dissolved_oxygen": 6.0},
            "production": {
                "enabled_types": ["meat", "organic_waste", "other"],
                "custom_types": [{"label_fr": "Alevins", "label_ar": "زريعة", "unit": "unités"}],
            },
            "health_rules": {
                "stages": [{
                    "stage": "Alevinage", "age_range_days": "0-45 j",
                    "vaccine_or_protocol": "Oxygénation & sel", "isolation_days": 7, "withdrawal_days": 0,
                }]
            },
        }]))
        self.assertAlmostEqual(fish_st["alert_thresholds"]["water_ph_min"], 6.8)
        self.assertAlmostEqual(fish_st["alert_thresholds"]["min_dissolved_oxygen"], 6.0)
        self.assertEqual(len(fish_st["health_rules"]["stages"]), 1)
        self.assertEqual(fish_st["health_rules"]["stages"][0]["stage"], "Alevinage")

        # Logging production on chicken uses enabled types
        ch_st = self._ok(self.api.call("save_species_settings", ["chicken", {
            "production": {
                "enabled_types": ["eggs", "meat", "organic_waste"],
                "custom_types": [],
            },
        }]))
        self.assertEqual(set(ch_st["production"]["enabled_types"]), {"eggs", "meat", "organic_waste"})
        prod_row = self._ok(self.api.call("save_species_production", [{
            "animal_type_code": "chicken", "log_date": "2026-05-20",
            "metric_type": "Œufs", "quantity": 180, "unit": "unités", "revenue_amount": 4500,
        }]))
        self.assertEqual(prod_row["metric_type"], "Œufs")

    def test_strict_per_animal_warehouse_feed_links_and_fodder_integration(self):
        self._ok(self.api.call("toggle_animal_type", ["chicken", True]))
        self._ok(self.api.call("toggle_animal_type", ["sheep", True]))

        corn = self._ok(self.api.call("save_warehouse_item", [{
            "name": "Maïs grain", "category": "feed", "quantity": 1000, "unit": "kg", "unit_cost": 45,
        }]))
        hay = self._ok(self.api.call("save_warehouse_item", [{
            "name": "Foin de luzerne", "category": "harvested_crop", "quantity": 500, "unit": "kg", "unit_cost": 35,
        }]))

        # Link Maïs to chicken and cows; link Foin ONLY to sheep and cows
        self._ok(self.api.call("link_species_feed", ["chicken", corn["id"], "Maïs broyé", "60g/j"]))
        self._ok(self.api.call("link_species_feed", ["sheep", hay["id"], "", "1.2kg/j"]))
        self._ok(self.api.call("link_species_feed", ["cows", corn["id"], "", "3kg/j"]))
        self._ok(self.api.call("link_species_feed", ["cows", hay["id"], "", "6kg/j"]))

        ch_links = self._ok(self.api.call("list_species_feeds", ["chicken"]))
        sh_links = self._ok(self.api.call("list_species_feeds", ["sheep"]))
        self.assertEqual([x["warehouse_item_id"] for x in ch_links["linked_feeds"]], [corn["id"]])
        self.assertEqual(ch_links["linked_feeds"][0]["display_name"], "Maïs broyé")
        self.assertEqual([x["warehouse_item_id"] for x in sh_links["linked_feeds"]], [hay["id"]])

        # fodder_state exposes cows linked feeds from central warehouse
        fstate = self._ok(self.api.call("fodder_state"))
        cow_wh_ids = {x["warehouse_item_id"] for x in fstate["warehouse_feed_links"]["linked_feeds"]}
        self.assertEqual(cow_wh_ids, {corn["id"], hay["id"]})

        # Deducting from chicken and cows updates the shared central Maïs balance accurately
        self._ok(self.api.call("save_species_nutrition", [{
            "animal_type_code": "chicken", "log_date": "2026-05-21",
            "warehouse_item_id": corn["id"], "quantity": 120, "deduct_stock": True,
        }]))
        self._ok(self.api.call("save_species_nutrition", [{
            "animal_type_code": "cows", "log_date": "2026-05-21",
            "warehouse_item_id": corn["id"], "quantity": 80, "deduct_stock": True,
        }]))

        wh_after = self._ok(self.api.call("warehouse_overview", ["all", False, "Maïs"]))
        self.assertAlmostEqual(wh_after["items"][0]["quantity"], 800.0)

        # Unlinking Maïs from chicken removes only chicken's link; cows link & warehouse stock stay intact
        ch_link_id = ch_links["linked_feeds"][0]["link_id"]
        self._ok(self.api.call("unlink_species_feed", ["chicken", ch_link_id]))
        self.assertEqual(self._ok(self.api.call("list_species_feeds", ["chicken"]))["linked_feeds"], [])
        cow_links_after = self._ok(self.api.call("list_species_feeds", ["cows"]))["linked_feeds"]
        self.assertEqual(len(cow_links_after), 2)
        wh_final = self._ok(self.api.call("warehouse_overview", ["all", False, "Maïs"]))
        self.assertAlmostEqual(wh_final["items"][0]["quantity"], 800.0)

    def test_dynamic_species_menus_personalization_and_species_tasks(self):
        # A newly added animal starts with the 6 core menu items only and no
        # production type enabled (no implicit ["meat"] fallback).
        self._ok(self.api.call("save_animal_type", [{
            "code": "bees", "name_fr": "Abeilles", "name_ar": "النحل",
            "icon": "hive", "enabled": True, "habitat_type": "pen",
        }]))
        meta = self._ok(self.api.call("meta"))
        bees = next(a for a in meta["animal_types"] if a["code"] == "bees")
        self.assertEqual([m["key"] for m in bees["menu_items"]],
                         ["overview", "habitats", "nutrition", "health", "tasks", "settings"])
        settings = self._ok(self.api.call("get_species_settings", ["bees"]))
        self.assertEqual(settings["production"]["enabled_types"], [])

        # Enabling a built-in production type adds one dedicated sidebar entry
        # carrying the user-chosen name and icon.
        self._ok(self.api.call("save_species_settings", ["bees", {
            "production": {
                "enabled_types": ["honey"],
                "type_prefs": {"honey": {
                    "icon": "hive", "label_fr": "Miel de thym",
                    "label_ar": "عسل الزعتر", "show_in_menu": True,
                }},
            },
        }]))
        bees = next(a for a in self._ok(self.api.call("meta"))["animal_types"] if a["code"] == "bees")
        prod_items = [m for m in bees["menu_items"] if m["kind"] == "production"]
        self.assertEqual(len(prod_items), 1)
        self.assertEqual(prod_items[0]["prod_key"], "honey")
        self.assertEqual(prod_items[0]["label_fr"], "Miel de thym")
        self.assertEqual(prod_items[0]["icon"], "hive")
        self.assertEqual(prod_items[0]["route"], "species/bees/production/honey")

        # Rename / hide / reorder base items and add a custom tracking section.
        self._ok(self.api.call("save_species_settings", ["bees", {
            "menu_config": {
                "base_items": [
                    {"key": "overview", "label_fr": "Ma ruche", "label_ar": "خليتي",
                     "icon": "hive", "visible": True, "order": 5},
                    {"key": "habitats", "label_fr": "Ruchers", "label_ar": "المناحل",
                     "icon": "hive", "visible": False, "order": 20},
                    {"key": "nutrition", "label_fr": "Sirop", "label_ar": "الشراب",
                     "icon": "ration", "visible": True, "order": 30},
                    {"key": "health", "label_fr": "Santé", "label_ar": "الصحة",
                     "icon": "health", "visible": True, "order": 40},
                    {"key": "tasks", "label_fr": "Tâches", "label_ar": "المهام",
                     "icon": "tasks", "visible": True, "order": 50},
                    {"key": "settings", "label_fr": "Paramètres", "label_ar": "الإعدادات",
                     "icon": "settings", "visible": True, "order": 900},
                ],
                "custom_sections": [
                    {"label_fr": "فحص الخلايا", "label_ar": "فحص الخلايا",
                     "icon": "clipboard", "unit": "u", "show_in_menu": True},
                ],
            },
        }]))
        settings = self._ok(self.api.call("get_species_settings", ["bees"]))
        section_key = settings["menu_config"]["custom_sections"][0]["key"]
        bees = next(a for a in self._ok(self.api.call("meta"))["animal_types"] if a["code"] == "bees")
        items = bees["menu_items"]
        self.assertEqual(items[0]["key"], "overview")
        self.assertEqual(items[0]["label_fr"], "Ma ruche")
        self.assertEqual(items[0]["icon"], "hive")
        self.assertNotIn("habitats", [m["key"] for m in items])
        custom = next(m for m in items if m["kind"] == "custom_section")
        self.assertEqual(custom["section_key"], section_key)
        self.assertEqual(custom["icon"], "clipboard")
        self.assertEqual(custom["route"], f"species/bees/custom/{section_key}")

        # Custom section records persist via species_custom_logs.
        log = self._ok(self.api.call("save_species_custom_log", [{
            "animal_type_code": "bees", "section_key": section_key,
            "log_date": "2026-12-01", "title": "Couvain sain",
            "value_num": 12, "unit": "cadres",
        }]))
        logs = self._ok(self.api.call("list_species_custom_logs", ["bees", section_key]))
        self.assertEqual(len(logs), 1)
        self.assertAlmostEqual(float(logs[0]["value_num"]), 12.0)
        self._ok(self.api.call("delete_species_custom_log", [log["id"]]))
        self.assertEqual(self._ok(self.api.call("list_species_custom_logs", ["bees", section_key])), [])

        # Per-species tasks: species-wide and attached to one subject/lot.
        animal_id = self._ok(self.api.call("save_species_animal", [{
            "animal_type_code": "bees", "tag_or_batch": "RUCHE-001", "count": 1,
        }]))["id"]
        herd_task = self._ok(self.api.call("save_species_task", [{
            "animal_type": "bees", "animal_id": 0, "title": "Fumigation",
            "due_date": "2026-12-10",
        }]))
        unit_task = self._ok(self.api.call("save_species_task", [{
            "animal_type": "bees", "animal_id": animal_id, "title": "Contrôle couvain",
            "due_date": "2026-12-11",
        }]))
        overview = self._ok(self.api.call("species_overview", ["bees"]))
        task_ids = {t["id"] for t in overview["tasks"]}
        self.assertIn(herd_task, task_ids)
        self.assertIn(unit_task, task_ids)
        self._ok(self.api.call("toggle_species_task", [herd_task, True]))
        overview = self._ok(self.api.call("species_overview", ["bees"]))
        self.assertEqual(next(t for t in overview["tasks"] if t["id"] == herd_task)["completed"], 1)
        self._ok(self.api.call("delete_species_task", [herd_task]))
        self._ok(self.api.call("delete_species_task", [unit_task]))
        self.assertFalse(any(t["id"] in (herd_task, unit_task)
                             for t in self._ok(self.api.call("species_overview", ["bees"]))["tasks"]))

        # Reset restores the default menu (habitats visible again).
        self._ok(self.api.call("reset_species_settings", ["bees"]))
        bees = next(a for a in self._ok(self.api.call("meta"))["animal_types"] if a["code"] == "bees")
        self.assertIn("habitats", [m["key"] for m in bees["menu_items"]])

    def _animal_type(self, code: str) -> dict:
        meta = self._ok(self.api.call("meta"))
        return next(a for a in meta["animal_types"] if a["code"] == code)

    def test_arabic_only_custom_productions_and_sections_are_kept(self):
        """Libellés arabes seuls : aucun type ni section ne doit être perdu ni entrer en collision."""
        self._ok(self.api.call("save_animal_type", [{
            "code": "goats", "name_fr": "Chèvres", "name_ar": "الماعز",
            "icon": "goat", "enabled": True, "habitat_type": "pen",
        }]))

        # Trois produits personnalisés aux libellés purement arabes : _slugify
        # retombe sur « custom » pour les trois → suffixe déterministe obligatoire.
        self._ok(self.api.call("save_species_settings", ["goats", {
            "production": {
                "custom_types": [
                    {"label_ar": "اللبن", "unit": "L", "icon": "milk"},
                    {"label_ar": "اللحم", "unit": "kg", "icon": "meat"},
                    {"label_ar": "الجلد", "unit": "kg", "icon": "hides_leather"},
                ],
            },
        }]))
        settings = self._ok(self.api.call("get_species_settings", ["goats"]))
        custom = settings["production"]["custom_types"]
        self.assertEqual([c["label_ar"] for c in custom], ["اللبن", "اللحم", "الجلد"])
        # label_fr est déduit du libellé arabe (pas de champ vide).
        self.assertTrue(all(c["label_fr"] for c in custom))
        keys = [c["key"] for c in custom]
        self.assertEqual(len(keys), len(set(keys)), f"clés en collision : {keys}")
        self.assertIn("other", settings["production"]["enabled_types"])

        goats = self._animal_type("goats")
        prod_items = [m for m in goats["menu_items"] if m["kind"] == "production"]
        self.assertEqual([m["prod_key"] for m in prod_items], keys)
        for item, src in zip(prod_items, custom):
            self.assertEqual(item["label_ar"], src["label_ar"])
            self.assertEqual(item["route"], f"species/goats/production/{src['key']}")
            self.assertEqual(item["icon"], src["icon"])

        # Deux sections de suivi arabes : mêmes slugs de secours, clés distinctes.
        self._ok(self.api.call("save_species_settings", ["goats", {
            "menu_config": {
                "custom_sections": [
                    {"label_ar": "فحص الخلايا", "icon": "clipboard", "unit": "u"},
                    {"label_ar": "جودة المياه", "icon": "water_drop", "unit": "pH"},
                ],
            },
        }]))
        settings = self._ok(self.api.call("get_species_settings", ["goats"]))
        sections = settings["menu_config"]["custom_sections"]
        self.assertEqual([s["label_ar"] for s in sections], ["فحص الخلايا", "جودة المياه"])
        sec_keys = [s["key"] for s in sections]
        self.assertEqual(len(sec_keys), len(set(sec_keys)), f"clés en collision : {sec_keys}")

        goats = self._animal_type("goats")
        sec_items = [m for m in goats["menu_items"] if m["kind"] == "custom_section"]
        self.assertEqual([m["section_key"] for m in sec_items], sec_keys)
        for item, src in zip(sec_items, sections):
            self.assertEqual(item["label_ar"], src["label_ar"])
            self.assertEqual(item["route"], f"species/goats/custom/{src['key']}")

        # Les relevés de production acceptent les libellés arabes (et les clés).
        for metric in ("اللبن", custom[1]["key"], custom[2]["label_ar"]):
            row = self._ok(self.api.call("save_species_production", [{
                "animal_type_code": "goats", "log_date": "2026-12-01",
                "metric_type": metric, "quantity": 3, "unit": "L",
            }]))
            self.assertEqual(row["metric_type"], metric)

    def test_cows_menu_items_expose_individual_productions(self):
        """Le menu des vaches liste chaque production (Lait/الحليب) au lieu de « Production »."""
        cows = self._animal_type("cows")
        default_routes = [m["route"] for m in cows["menu_items"]]
        # Routes spécialisées conservées pour les vaches.
        for route in ("herd", "pens", "fodder", "health", "species/cows/settings"):
            self.assertIn(route, default_routes, f"route manquante : {route}")
        self.assertNotIn("species/cows/production", default_routes)
        self.assertNotIn("Revenus et consommation",
                         [m["label_fr"] for m in cows["menu_items"]])

        milk = next(m for m in cows["menu_items"] if m.get("prod_key") == "milk")
        self.assertEqual(milk["kind"], "production")
        self.assertEqual(milk["label_fr"], "Lait")
        self.assertEqual(milk["label_ar"], "الحليب")
        self.assertEqual(milk["icon"], "milk")
        self.assertEqual(milk["route"], "milk")
        # Plus d'entrée générique « Production » / « الإنتاج ».
        labels = {(m["label_fr"], m["label_ar"]) for m in cows["menu_items"]}
        self.assertNotIn(("Production", "الإنتاج"), labels)

        # Ajout d'un produit personnalisé + activation d'une autre production.
        self._ok(self.api.call("save_species_settings", ["cows", {
            "production": {
                "enabled_types": ["milk", "meat"],
                "custom_types": [{"label_fr": "Fromage", "label_ar": "الجبن",
                                  "unit": "kg", "icon": "other"}],
            },
        }]))
        cows = self._animal_type("cows")
        prod_items = [m for m in cows["menu_items"] if m["kind"] == "production"]
        self.assertEqual([m["prod_key"] for m in prod_items], ["milk", "meat", "fromage"])
        self.assertEqual(prod_items[0]["label_fr"], "Lait")
        self.assertEqual(prod_items[0]["label_ar"], "الحليب")
        self.assertEqual(prod_items[0]["route"], "milk")
        self.assertEqual(prod_items[1]["route"], "species/cows/production/meat")
        self.assertEqual(prod_items[2]["route"], "species/cows/production/fromage")
        self.assertEqual(prod_items[2]["label_fr"], "Fromage")
        self.assertEqual(prod_items[2]["icon"], "other")

        # Le lait personnalisé garde sa route dédiée mais prend le libellé choisi.
        self._ok(self.api.call("save_species_settings", ["cows", {
            "production": {"type_prefs": {"milk": {"label_fr": "Lait cru",
                                                   "label_ar": "حليب خام"}}},
        }]))
        milk = next(m for m in self._animal_type("cows")["menu_items"]
                    if m.get("prod_key") == "milk")
        self.assertEqual(milk["route"], "milk")
        self.assertEqual(milk["label_fr"], "Lait cru")
        self.assertEqual(milk["label_ar"], "حليب خام")

        # Une section de suivi personnalisée sur les vaches.
        self._ok(self.api.call("save_species_settings", ["cows", {
            "menu_config": {"custom_sections": [
                {"label_fr": "Contrôle qualité", "label_ar": "مراقبة الجودة",
                 "icon": "clipboard", "unit": "note"},
            ]},
        }]))
        sec = next(m for m in self._animal_type("cows")["menu_items"]
                   if m["kind"] == "custom_section")
        self.assertEqual(sec["route"], f"species/cows/custom/{sec['section_key']}")

    # ------------------------------------------------ gestion par produit (vaches)
    def test_cows_product_management_crud_transaction_and_warehouse_export(self):
        """Vue produit complète : overview vaches, CRUD, transaction liée, entrepôt."""
        # 1. species_overview('cows') reste valide (species, habitats, logs, réglages)
        ov = self._ok(self.api.call("species_overview", ["cows"]))
        self.assertEqual(ov["species"]["code"], "cows")
        self.assertIsInstance(ov["habitats"], list)
        self.assertIsInstance(ov["production_logs"], list)
        self.assertIn("production", ov["species_settings"])

        # 2. Paramètres par produit (prix par défaut, objectif, qualité)
        self._ok(self.api.call("save_species_settings", ["cows", {
            "production": {"type_prefs": {"hides_leather": {
                "default_price": 1500, "daily_target": 3, "quality_standard": "A",
            }}},
        }]))
        prefs = self._ok(self.api.call("get_species_settings", ["cows"]))["production"]["type_prefs"]
        self.assertEqual(prefs["hides_leather"]["default_price"], 1500.0)
        self.assertEqual(prefs["hides_leather"]["daily_target"], 3.0)
        self.assertEqual(prefs["hides_leather"]["quality_standard"], "A")

        # 3. Création « stocké » : pas de recette, pas de transaction
        log_id = self._ok(self.api.call("save_species_production", [{
            "animal_type_code": "cows", "log_date": "2026-11-20",
            "metric_type": "hides_leather", "quantity": 4, "unit": "pièces",
            "disposition": "stored", "unit_price": 1500, "lot_or_batch": "Lot cuirs A",
        }]))["id"]
        logs = self._ok(self.api.call("species_overview", ["cows"]))["production_logs"]
        row = next(r for r in logs if r["id"] == log_id)
        self.assertEqual(row["disposition"], "stored")
        self.assertEqual(row["revenue_amount"], 0)
        self.assertEqual(row["lot_or_batch"], "Lot cuirs A")
        self.assertIsNone(row["transaction_id"])

        # 4. Édition → vente : recette auto (quantité × prix) + transaction créée
        self._ok(self.api.call("save_species_production", [{
            "id": log_id, "animal_type_code": "cows", "log_date": "2026-11-20",
            "metric_type": "hides_leather", "quantity": 4, "unit": "pièces",
            "disposition": "sold", "unit_price": 1500,
        }]))
        row = next(r for r in self._ok(self.api.call("species_overview", ["cows"]))["production_logs"]
                   if r["id"] == log_id)
        self.assertEqual(row["revenue_amount"], 6000.0)
        tx_id = row["transaction_id"]
        self.assertTrue(tx_id)
        tx = self.db.con.execute("SELECT * FROM transactions WHERE id=?", (tx_id,)).fetchone()
        self.assertEqual(tx["amount"], 6000.0)
        self.assertEqual(tx["tx_type"], "income")

        # 5. Édition d'une vente : la MÊME transaction est mise à jour (pas d'orphelin)
        self._ok(self.api.call("save_species_production", [{
            "id": log_id, "animal_type_code": "cows", "log_date": "2026-11-20",
            "metric_type": "hides_leather", "quantity": 2, "unit": "pièces",
            "disposition": "sold", "unit_price": 1500,
        }]))
        row = next(r for r in self._ok(self.api.call("species_overview", ["cows"]))["production_logs"]
                   if r["id"] == log_id)
        self.assertEqual(row["transaction_id"], tx_id)
        self.assertEqual(row["revenue_amount"], 3000.0)
        self.assertEqual(
            self.db.con.execute("SELECT COUNT(*) FROM transactions WHERE id=?", (tx_id,)).fetchone()[0], 1)
        self.assertEqual(
            self.db.con.execute("SELECT amount FROM transactions WHERE id=?", (tx_id,)).fetchone()["amount"],
            3000.0)

        # 6. Retour en stock : recette 0 et transaction liée supprimée
        self._ok(self.api.call("save_species_production", [{
            "id": log_id, "animal_type_code": "cows", "log_date": "2026-11-20",
            "metric_type": "hides_leather", "quantity": 2, "unit": "pièces",
            "disposition": "stored",
        }]))
        row = next(r for r in self._ok(self.api.call("species_overview", ["cows"]))["production_logs"]
                   if r["id"] == log_id)
        self.assertEqual(row["revenue_amount"], 0)
        self.assertIsNone(row["transaction_id"])
        self.assertIsNone(
            self.db.con.execute("SELECT 1 FROM transactions WHERE id=?", (tx_id,)).fetchone())

        # 7. Export entrepôt (une seule fois) puis vente pour le test de suppression
        wh = self._ok(self.api.call("export_species_production_to_warehouse", [log_id, "Zone A", 0]))
        self.assertEqual(wh["category"], "other")
        self.assertEqual(wh["animal_type_code"], "cows")
        self.assertEqual(wh["quantity"], 2)
        row = next(r for r in self._ok(self.api.call("species_overview", ["cows"]))["production_logs"]
                   if r["id"] == log_id)
        self.assertEqual(row["warehouse_item_id"], wh["id"])
        self.assertEqual(row["disposition"], "stored")
        denied = self.api.call("export_species_production_to_warehouse", [log_id, "", 0])
        self.assertFalse(denied.get("ok"), msg=f"Second export should fail, got: {denied}")

        self._ok(self.api.call("save_species_production", [{
            "id": log_id, "animal_type_code": "cows", "log_date": "2026-11-20",
            "metric_type": "hides_leather", "quantity": 2, "unit": "pièces",
            "disposition": "sold", "unit_price": 1500,
        }]))
        row = next(r for r in self._ok(self.api.call("species_overview", ["cows"]))["production_logs"]
                   if r["id"] == log_id)
        tx2 = row["transaction_id"]
        self.assertTrue(tx2)

        # 8. Suppression : le relevé ET sa transaction disparaissent
        self._ok(self.api.call("delete_species_production", [log_id]))
        self.assertIsNone(
            self.db.con.execute("SELECT 1 FROM species_production_logs WHERE id=?", (log_id,)).fetchone())
        self.assertIsNone(
            self.db.con.execute("SELECT 1 FROM transactions WHERE id=?", (tx2,)).fetchone())

    def test_cows_product_accepts_arabic_metric_label(self):
        """Le libellé arabe « الجلود » est accepté comme type de production."""
        log_id = self._ok(self.api.call("save_species_production", [{
            "animal_type_code": "cows", "log_date": "2026-11-21",
            "metric_type": "الجلود", "quantity": 1, "unit": "pièce",
            "disposition": "sold", "unit_price": 1200,
        }]))["id"]
        row = next(r for r in self._ok(self.api.call("species_overview", ["cows"]))["production_logs"]
                   if r["id"] == log_id)
        self.assertEqual(row["metric_type"], "الجلود")
        self.assertEqual(row["revenue_amount"], 1200.0)

    def test_invalid_disposition_is_rejected(self):
        res = self.api.call("save_species_production", [{
            "animal_type_code": "cows", "log_date": "2026-11-21",
            "metric_type": "hides_leather", "quantity": 1, "disposition": "donated",
        }])
        self.assertFalse(res.get("ok"))
        self.assertIn("Destination", str(res.get("error") or res))

    def test_poultry_list_display_mode_defaults_and_toggle(self):
        self._ok(self.api.call("toggle_animal_type", ["chicken", True]))
        self._ok(self.api.call("toggle_animal_type", ["sheep", True]))
        self._ok(self.api.call("toggle_animal_type", ["fish", True]))

        ch_set = self._ok(self.api.call("get_species_settings", ["chicken"]))
        self.assertEqual(ch_set["list_config"]["display_mode"], "number")
        self.assertFalse(ch_set["list_config"]["organization_enabled"])

        sh_set = self._ok(self.api.call("get_species_settings", ["sheep"]))
        self.assertEqual(sh_set["list_config"]["display_mode"], "table")
        self.assertFalse(sh_set["list_config"]["organization_enabled"])

        fs_set = self._ok(self.api.call("get_species_settings", ["fish"]))
        self.assertEqual(fs_set["list_config"]["display_mode"], "table")

        # Save production setting first, then toggle list_config using aliases ('list' / 'count' + legacy poultry_organization alias)
        self._ok(self.api.call("save_species_settings", ["chicken", {
            "production": {"enabled_types": ["eggs", "meat"]},
        }]))
        toggled = self._ok(self.api.call("save_species_settings", ["chicken", {
            "list_config": {"display_mode": "list", "poultry_organization": True},
        }]))
        self.assertEqual(toggled["list_config"]["display_mode"], "table")
        self.assertTrue(toggled["list_config"]["organization_enabled"])
        self.assertEqual(toggled["production"]["enabled_types"], ["eggs", "meat"])

        back = self._ok(self.api.call("save_species_settings", ["chicken", {
            "list_config": {"display_mode": "count"},
        }]))
        self.assertEqual(back["list_config"]["display_mode"], "number")
        self.assertTrue(back["list_config"]["organization_enabled"])

    def test_poultry_headcount_updates_preserve_existing_rows(self):
        self._ok(self.api.call("toggle_animal_type", ["chicken", True]))

        # Empty -> set 40 -> +5 -> 45 -> -100 clamps to 0 without deleting row
        r1 = self._ok(self.api.call("set_species_headcount", ["chicken", 40, None]))
        self.assertEqual(r1["total_count"], 40)
        r2 = self._ok(self.api.call("set_species_headcount", ["chicken", None, 5]))
        self.assertEqual(r2["total_count"], 45)
        r3 = self._ok(self.api.call("set_species_headcount", ["chicken", None, -100]))
        self.assertEqual(r3["total_count"], 0)
        rows_now = self._ok(self.api.call("species_overview", ["chicken"]))["animals"]
        self.assertEqual(len(rows_now), 1)
        self.assertEqual(rows_now[0]["tag_or_batch"], "EFFECTIF")

        # Multi-row DB: add 2 existing batches (180 + 220 = 400); quick updates never delete rows
        b1 = self._ok(self.api.call("save_species_animal", [{
            "animal_type_code": "chicken", "tag_or_batch": "LOT-POND-01",
            "name": "Pondeuses A", "count": 180, "status": "active",
        }]))
        b2 = self._ok(self.api.call("save_species_animal", [{
            "animal_type_code": "chicken", "tag_or_batch": "LOT-CHAIR-02",
            "name": "Chair B", "count": 220, "status": "active",
        }]))
        inc = self._ok(self.api.call("set_species_headcount", ["chicken", None, 25]))
        self.assertEqual(inc["total_count"], 425)

        ov = self._ok(self.api.call("species_overview", ["chicken"]))
        by_id = {x["id"]: x for x in ov["animals"]}
        self.assertEqual(by_id[b1["id"]]["count"], 180)
        self.assertEqual(by_id[b2["id"]]["count"], 220)

        dec = self._ok(self.api.call("set_species_headcount", ["chicken", 390, None]))
        self.assertEqual(dec["total_count"], 390)
        ov_after = self._ok(self.api.call("species_overview", ["chicken"]))
        self.assertGreaterEqual(len(ov_after["animals"]), 2)

    def test_optional_poultry_divisions_purpose_stage_coop_and_closed_status(self):
        self._ok(self.api.call("toggle_animal_type", ["chicken", True]))
        coop = self._ok(self.api.call("save_habitat", [{
            "animal_type_code": "chicken", "code": "POUL-1", "name": "Poulailler Nord",
            "habitat_type": "coop", "shape": "rectangle", "capacity": 500,
        }]))
        batch = self._ok(self.api.call("save_species_animal", [{
            "animal_type_code": "chicken",
            "tag_or_batch": "BANDE-2026-01",
            "name": "Lot Pondeuses Nord",
            "breed": "ISA Brown",
            "production_purpose": "layers",
            "age_stage": "growers",
            "birth_or_stock_date": "2026-09-01",
            "pen_id": coop["id"],
            "count": 150,
            "status": "active",
        }]))
        self.assertEqual(batch["production_purpose"], "layers")
        self.assertEqual(batch["age_stage"], "growers")
        self.assertEqual(batch["pen_id"], coop["id"])

        ov = self._ok(self.api.call("species_overview", ["chicken"]))
        self.assertEqual(ov["kpis"]["total_count"], 150)
        self.assertEqual(ov["habitats"][0]["occupied"], 150)

        # Closing batch preserves row while removing it from active occupancy & headcount
        closed = self._ok(self.api.call("set_species_animal_status", [batch["id"], "closed"]))
        self.assertEqual(closed["status"], "closed")
        ov_closed = self._ok(self.api.call("species_overview", ["chicken"]))
        self.assertEqual(ov_closed["kpis"]["total_count"], 0)
        self.assertEqual(ov_closed["habitats"][0]["occupied"], 0)
        self.assertEqual(len(ov_closed["animals"]), 1)

        reopened = self._ok(self.api.call("set_species_animal_status", [batch["id"], "active"]))
        self.assertEqual(reopened["status"], "active")
        self.assertEqual(self._ok(self.api.call("species_overview", ["chicken"]))["kpis"]["total_count"], 150)

    def test_customizable_groups_modes_custom_criteria_and_zero_data_loss(self):
        self._ok(self.api.call("toggle_animal_type", ["chicken", True]))

        # Default chicken keeps small-farmer friendly defaults (number + none grouping)
        ch_set = self._ok(self.api.call("get_species_settings", ["chicken"]))
        self.assertEqual(ch_set["groups_config"]["grouping_mode"], "none")
        self.assertGreaterEqual(len(ch_set["groups_meta"]["scale_presets"]), 3)

        coop = self._ok(self.api.call("save_habitat", [{
            "animal_type_code": "chicken", "code": "COOP-A", "name": "Bâtiment A",
            "habitat_type": "coop", "shape": "rectangle", "capacity": 400,
        }]))

        # Configure conditional grouping with custom option + custom dimension
        saved_cfg = self._ok(self.api.call("save_species_settings", ["chicken", {
            "list_config": {"display_mode": "groups", "organization_enabled": True},
            "groups_config": {
                "grouping_mode": "conditional",
                "scale_preset": "large_structured",
                "enabled_dimensions": ["purpose", "age_stage", "sex", "housing", "batch_cycle", "custom"],
                "dimension_options": {
                    "purpose": [
                        {"key": "layers", "label_fr": "Pondeuses", "label_ar": "بياض"},
                        {"key": "free_range", "label_fr": "Plein air", "label_ar": "رعي حر"},
                    ],
                    "age_stage": [
                        {"key": "chicks", "label_fr": "Poussins", "label_ar": "كتاكيت"},
                        {"key": "production", "label_fr": "Production", "label_ar": "إنتاج"},
                    ],
                    "sex": [
                        {"key": "Femelle", "label_fr": "Femelle", "label_ar": "أنثى"},
                        {"key": "Mâle", "label_fr": "Mâle", "label_ar": "ذكر"},
                        {"key": "Mixte", "label_fr": "Mixte", "label_ar": "مختلط"},
                    ],
                },
                "custom_dimensions": [
                    {
                        "label_fr": "Programme",
                        "label_ar": "البرنامج",
                        "options": [{"key": "bio", "label_fr": "Bio"}, {"key": "standard", "label_fr": "Standard"}],
                    },
                ],
            },
        }]))
        self.assertEqual(saved_cfg["list_config"]["display_mode"], "groups")
        self.assertEqual(saved_cfg["groups_config"]["grouping_mode"], "conditional")
        self.assertEqual(saved_cfg["groups_config"]["custom_dimensions"][0]["key"], "programme")

        # Save batches with batch_cycle + custom_attrs + division attributes
        b1 = self._ok(self.api.call("save_species_animal", [{
            "animal_type_code": "chicken",
            "tag_or_batch": "CYC-01",
            "name": "Pondeuses Bio",
            "production_purpose": "layers",
            "age_stage": "production",
            "batch_cycle": "2026-C1",
            "sex": "Femelle",
            "pen_id": coop["id"],
            "count": 120,
            "custom_attrs": {"programme": "bio"},
        }]))
        self.assertEqual(b1["batch_cycle"], "2026-C1")
        self.assertEqual(b1["custom_attrs"], {"programme": "bio"})

        # Create a conditional animal_group matching purpose + age_stage + batch_cycle + custom_criteria
        grp = self._ok(self.api.call("save_animal_group", ["chicken", {
            "name": "Pondeuses Bio C1",
            "is_manual": False,
            "criteria": {
                "production_purpose": "layers",
                "age_stage": "production",
                "batch_cycle": "2026-C1",
                "pen_id": coop["id"],
                "custom_criteria": {"programme": "bio"},
            },
        }]))
        ev = self._ok(self.api.call("evaluate_animal_groups", ["chicken", True]))
        matched = next(g for g in ev["groups"] if g["id"] == grp["id"])
        self.assertEqual(matched["headcount"], 120)
        self.assertEqual([m["tag_or_batch"] for m in matched["members"]], ["CYC-01"])

        # Add a production log and verify switching back to simple 'number' + 'none' keeps all data intact
        prod = self._ok(self.api.call("save_species_production", [{
            "animal_type_code": "chicken",
            "log_date": "2026-12-05",
            "metric_type": "eggs",
            "quantity": 95,
            "unit": "œufs",
            "disposition": "sold",
            "unit_price": 20,
        }]))
        self._ok(self.api.call("save_species_settings", ["chicken", {
            "list_config": {"display_mode": "number", "organization_enabled": False},
            "groups_config": {"grouping_mode": "none", "scale_preset": "small_simple"},
        }]))
        ov = self._ok(self.api.call("species_overview", ["chicken"]))
        self.assertEqual(ov["kpis"]["total_count"], 120)
        self.assertEqual(ov["animals"][0]["batch_cycle"], "2026-C1")
        self.assertEqual(ov["animals"][0]["custom_attrs"], {"programme": "bio"})
        self.assertEqual(len(ov["groups_summary"]["groups"]), 1)
        self.assertTrue(any(p["id"] == prod["id"] for p in ov["production_logs"]))


if __name__ == "__main__":
    unittest.main()
