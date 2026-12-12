"""Regression tests for P0 data integrity, financial tx_type, status enum, and warehouse fixes."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

SERVER_DIR = Path(__file__).resolve().parent.parent
if str(SERVER_DIR) not in sys.path:
    sys.path.insert(0, str(SERVER_DIR))

from backend.core import db as db_mod
from backend.core.db import DB
from asstant.custom_training import collect_farm_variables
from asstant.farm_query_engine.finance import _query_finance
from asstant.mobile_adapter import build_mobile_full_report
from services import farm_expansion as fe
from backend.api import FarmApi


class TestP0Fixes(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory(prefix="test_p0_")
        self.tmp_path = Path(self.tmp.name)
        self.db = DB(self.tmp_path / "animals_farm.db")
        self.api = FarmApi(self.db)

    def tearDown(self) -> None:
        self.api.heartbeat.stop()
        self.db.con.close()
        self.tmp.cleanup()

    def _ok(self, res: dict):
        self.assertTrue(res.get("ok"), msg=f"API error: {res.get('error')}")
        return res.get("data")

    def test_financial_tx_type_income_vs_expense_across_queries(self) -> None:
        today = date(2026, 5, 20)
        self.db.insert("milk_center_payments", {
            "day": "2026-05-10", "liters": 100, "price_per_liter": 50, "amount_paid": 5000,
        })
        self.db.insert("transactions", {
            "day": "2026-05-11", "category": "Autre", "animal_type": "herd",
            "description": "Vente agneaux", "amount": 12000, "tx_type": "income", "scope": "species",
            "animal_type_code": "sheep",
        })
        self.db.insert("transactions", {
            "day": "2026-05-12", "category": "feed", "animal_type": "herd",
            "description": "Achat orge", "amount": 3000, "tx_type": "expense", "scope": "species",
            "animal_type_code": "sheep",
        })
        self.db.insert("costs", {
            "date": "2026-05-13", "category": "vet", "amount": 1000, "notes": "Soins",
            "tx_type": "expense", "scope": "species",
        })

        # 1. asstant/custom_training.py
        vars_map = collect_farm_variables(self.db, today=today)
        self.assertAlmostEqual(vars_map["revenue_30d"], 17000.0)
        self.assertAlmostEqual(vars_map["expenses_30d"], 4000.0)
        self.assertAlmostEqual(vars_map["margin_30d"], 13000.0)
        self.assertAlmostEqual(vars_map["feed_cost_30d"], 3000.0)

        # 2. asstant/mobile_adapter.py
        mob = build_mobile_full_report("finance", {"days": 30}, db=self.db, today=today, lang="fr")
        kv = {f["label"]: f["value"] for f in mob["card"]["fields"]}
        self.assertAlmostEqual(float(kv["Recettes (DA)"]), 17000.0)
        self.assertAlmostEqual(float(kv["Dépenses (DA)"]), 4000.0)
        self.assertAlmostEqual(float(kv["Solde (DA)"]), 13000.0)

        # 3. asstant/farm_query_engine/finance.py
        win = {
            "code": "this_month",
            "start_iso": "2026-05-01", "end_iso": "2026-05-31",
            "prev_start_iso": "2026-04-01", "prev_end_iso": "2026-04-30",
            "days": 31,
            "label": "Mai 2026",
        }
        qres = _query_finance(self.db, today, "fr", {"operation": "summary"}, win)
        fields = {f["label"]: f["value"] for f in qres["data"]["card"]["fields"]}
        self.assertIn("17", fields["Revenus"])
        self.assertIn("4", fields["Coûts"])
        self.assertIn("13", fields["Bénéfice net"])

    def test_status_validation_and_dead_deceased_aliases(self) -> None:
        self._ok(self.api.call("toggle_animal_type", ["sheep", True]))
        ewe = self._ok(self.api.call("save_species_animal", [{
            "animal_type_code": "sheep", "tag_or_batch": "OV-101", "count": 1, "status": "deceased",
        }]))
        self.assertEqual(ewe["status"], "deceased")

        upd = self._ok(self.api.call("set_species_animal_status", [ewe["id"], "dead"]))
        self.assertEqual(upd["status"], "dead")

        upd2 = self._ok(self.api.call("set_species_animal_status", [ewe["id"], "deceased"]))
        self.assertEqual(upd2["status"], "deceased")

        upd3 = self._ok(self.api.call("set_species_animal_status", [ewe["id"], "sick"]))
        self.assertEqual(upd3["status"], "sick")

        bad = self.api.call("set_species_animal_status", [ewe["id"], "unknown_status"])
        self.assertFalse(bad.get("ok"))

        # Conditional group with status="dead" should match animal with status="deceased"
        self._ok(self.api.call("set_species_animal_status", [ewe["id"], "deceased"]))
        self._ok(self.api.call("save_species_settings", ["sheep", {
            "groups_config": {"grouping_mode": "conditional"},
        }]))
        self._ok(self.api.call("save_animal_group", ["sheep", {
            "name": "Mortalité",
            "is_manual": False,
            "criteria": {"status": "dead"},
        }]))
        ev = self._ok(self.api.call("evaluate_animal_groups", ["sheep", False]))
        grp = next(g for g in ev["groups"] if g["name"] == "Mortalité")
        self.assertEqual(grp["members_count"], 1)

    def test_delete_species_animal_cascades_and_cleans_orphans(self) -> None:
        self._ok(self.api.call("toggle_animal_type", ["sheep", True]))
        dam = self._ok(self.api.call("save_species_animal", [{
            "animal_type_code": "sheep", "tag_or_batch": "DAM-1", "sex": "Femelle", "count": 1,
        }]))
        kid = self._ok(self.api.call("save_species_animal", [{
            "animal_type_code": "sheep", "tag_or_batch": "KID-1", "sex": "Femelle",
            "dam_id": dam["id"], "count": 1,
        }]))
        self._ok(self.api.call("save_animal_insemination", ["sheep", dam["id"], {
            "event_date": "2026-05-01", "straw_serial": "ST-001", "straw_type": "sexée",
        }]))
        self._ok(self.api.call("save_species_weight", ["sheep", {
            "animal_id": dam["id"], "day": "2026-05-10", "weight": 55.0,
        }]))
        self._ok(self.api.call("save_species_task", [{
            "animal_type": "sheep", "animal_id": dam["id"], "title": "Vaccin", "due_date": "2026-06-01",
        }]))
        self._ok(self.api.call("save_species_health", [{
            "animal_type_code": "sheep", "animal_ref_id": dam["id"],
            "event_date": "2026-05-05", "title": "Traitement",
        }]))

        self.assertTrue(self._ok(self.api.call("delete_species_animal", [dam["id"]])))

        kid_after = self.db.con.execute("SELECT dam_id FROM species_animals WHERE id=?", (kid["id"],)).fetchone()
        self.assertIsNone(kid_after["dam_id"])
        self.assertEqual(self.db.con.execute("SELECT COUNT(*) FROM species_inseminations WHERE animal_id=?", (dam["id"],)).fetchone()[0], 0)
        self.assertEqual(self.db.con.execute("SELECT COUNT(*) FROM weights WHERE animal_type='sheep' AND animal_id=?", (dam["id"],)).fetchone()[0], 0)
        self.assertEqual(self.db.con.execute("SELECT COUNT(*) FROM care_tasks WHERE animal_type='sheep' AND animal_id=?", (dam["id"],)).fetchone()[0], 0)
        self.assertEqual(self.db.con.execute("SELECT COUNT(*) FROM species_health_logs WHERE animal_type_code='sheep' AND animal_ref_id=?", (dam["id"],)).fetchone()[0], 0)

    def test_nutrition_health_production_delete_reverses_warehouse_and_tx(self) -> None:
        self._ok(self.api.call("toggle_animal_type", ["sheep", True]))
        feed_item = self._ok(self.api.call("save_warehouse_item", [{
            "name": "Foin", "category": "feed", "quantity": 100.0, "unit": "kg", "unit_cost": 40.0,
        }]))
        med_item = self._ok(self.api.call("save_warehouse_item", [{
            "name": "Ivermectine", "category": "medicine", "quantity": 20.0, "unit": "dose", "unit_cost": 150.0,
        }]))

        # Nutrition deduction + cost transaction
        nut = self._ok(self.api.call("save_species_nutrition", [{
            "animal_type_code": "sheep", "log_date": "2026-05-10", "warehouse_item_id": feed_item["id"],
            "quantity": 30.0, "deduct_stock": True, "cost": 1200.0,
        }]))
        self.assertIsNotNone(nut.get("transaction_id"))
        self.assertAlmostEqual(
            self.db.con.execute("SELECT quantity FROM warehouse_items WHERE id=?", (feed_item["id"],)).fetchone()[0],
            70.0,
        )
        self._ok(self.api.call("delete_species_nutrition", [nut["id"]]))
        self.assertAlmostEqual(
            self.db.con.execute("SELECT quantity FROM warehouse_items WHERE id=?", (feed_item["id"],)).fetchone()[0],
            100.0,
        )
        self.assertIsNone(
            self.db.con.execute("SELECT 1 FROM transactions WHERE id=?", (nut["transaction_id"],)).fetchone()
        )

        # Health deduction + cost transaction
        hl = self._ok(self.api.call("save_species_health", [{
            "animal_type_code": "sheep", "event_date": "2026-05-11", "title": "Déparasitage",
            "warehouse_item_id": med_item["id"], "dosage_qty": 5.0, "deduct_stock": True, "cost": 750.0,
        }]))
        self.assertIsNotNone(hl.get("transaction_id"))
        self.assertAlmostEqual(
            self.db.con.execute("SELECT quantity FROM warehouse_items WHERE id=?", (med_item["id"],)).fetchone()[0],
            15.0,
        )
        self._ok(self.api.call("delete_species_health", [hl["id"]]))
        self.assertAlmostEqual(
            self.db.con.execute("SELECT quantity FROM warehouse_items WHERE id=?", (med_item["id"],)).fetchone()[0],
            20.0,
        )
        self.assertIsNone(
            self.db.con.execute("SELECT 1 FROM transactions WHERE id=?", (hl["transaction_id"],)).fetchone()
        )

        # Production export to warehouse + reversal on delete
        prod = self._ok(self.api.call("save_species_production", [{
            "animal_type_code": "sheep", "log_date": "2026-05-12", "metric_type": "fur",
            "quantity": 40.0, "unit": "kg", "disposition": "stored",
        }]))
        wh_exp = self._ok(self.api.call("export_species_production_to_warehouse", [prod["id"], "Hangar B", 0]))
        self.assertAlmostEqual(wh_exp["quantity"], 40.0)
        self._ok(self.api.call("delete_species_production", [prod["id"]]))
        self.assertAlmostEqual(
            self.db.con.execute("SELECT quantity FROM warehouse_items WHERE id=?", (wh_exp["id"],)).fetchone()[0],
            0.0,
        )

    def test_delete_habitat_and_delete_record_pen_occupancy_and_cleanup(self) -> None:
        self._ok(self.api.call("toggle_animal_type", ["sheep", True]))
        pen = self._ok(self.api.call("save_habitat", [{
            "animal_type_code": "sheep", "code": "OV-P1", "name": "Bergerie 1", "capacity": 50,
        }]))
        ewe = self._ok(self.api.call("save_species_animal", [{
            "animal_type_code": "sheep", "tag_or_batch": "OV-200", "pen_id": pen["id"],
            "count": 4, "status": "sick",
        }]))
        # delete_record('pens', ...) and delete_habitat must both block when occupied by active/sick species_animals
        res_del_rec = self.api.call("delete_record", ["pens", pen["id"]])
        self.assertFalse(res_del_rec.get("ok"))
        res_del_hab = self.api.call("delete_habitat", [pen["id"]])
        self.assertFalse(res_del_hab.get("ok"))

        # Mark animal sold (inactive) and attach group rule + log referencing pen_id
        self._ok(self.api.call("set_species_animal_status", [ewe["id"], "sold"]))
        self._ok(self.api.call("save_species_nutrition", [{
            "animal_type_code": "sheep", "pen_id": pen["id"], "log_date": "2026-05-10",
            "feed_name": "Orge", "quantity": 10,
        }]))
        grp = self._ok(self.api.call("save_animal_group", ["sheep", {
            "name": "Bergerie Rule", "is_manual": False, "criteria": {"pen_id": pen["id"]},
        }]))

        self.assertTrue(self._ok(self.api.call("delete_habitat", [pen["id"]])))
        self.assertIsNone(self.db.con.execute("SELECT pen_id FROM species_animals WHERE id=?", (ewe["id"],)).fetchone()[0])
        self.assertIsNone(self.db.con.execute("SELECT pen_id FROM species_nutrition_logs WHERE animal_type_code='sheep'").fetchone()[0])
        crit_after = json.loads(self.db.con.execute("SELECT criteria_json FROM animal_groups WHERE id=?", (grp["id"],)).fetchone()[0])
        self.assertNotIn("pen_id", crit_after)

    def test_db_tables_contains_all_expansion_and_system_tables(self) -> None:
        required = {
            "animal_groups", "species_inseminations", "soil_analyses", "soil_sensors",
            "soil_page_elements", "workers", "worker_sync_queue", "worker_jobs",
            "worker_special_tasks", "worker_special_items", "worker_job_log",
            "worker_milk_cows", "assistant_training", "alert_history",
            "mobile_clients", "mobile_pairing_sessions",
        }
        self.assertTrue(required <= db_mod.TABLES, msg=f"Missing from db.TABLES: {required - db_mod.TABLES}")
        for tbl in required:
            self.assertIsInstance(self.db.rows(tbl), list)

    def test_profit_cost_margin_heartbeat_printable_and_heifer_costs_split_tx_type(self) -> None:
        from asstant.farm_actions.herd_calcs import calc_cost_margin
        from asstant.farm_actions.printable_report import generate_printable_report
        from asstant.farm_actions.profits import _profit_breakdown, calculate_profit
        from asstant.heartbeat import HeartbeatMonitor
        from services import costs as costs_service

        today = date(2026, 5, 20)
        self.db.insert("cows", {"number": "C-100", "last_calving": "2026-01-10"})
        hid = self.db.insert("heifers", {"number": "H-1", "birth": "2025-02-01"})
        self.db.insert("milk", {"day": "2026-05-15", "lactating": 1, "delivered": 100, "calves_milk": 0, "self_milk": 0})
        self.db.insert("milk_center_payments", {
            "day": "2026-05-15", "liters": 100, "price_per_liter": 50, "amount_paid": 5000,
        })
        # Income transactions (including a feed refund/sale category to prove category does not invert tx_type!)
        self.db.insert("transactions", {
            "day": "2026-05-15", "category": "feed", "animal_type": "heifer", "animal_id": hid,
            "description": "Revente excédent foin", "amount": 2000, "tx_type": "income", "scope": "species",
        })
        self.db.insert("transactions", {
            "day": "2026-05-20", "category": "Autre", "animal_type": "herd",
            "description": "Vente veau", "amount": 8000, "tx_type": "income", "scope": "species",
        })
        # Expense transactions (explicit expense + unknown defaults to expense)
        self.db.insert("transactions", {
            "day": "2026-05-16", "category": "feed", "animal_type": "heifer", "animal_id": hid,
            "description": "Orge", "amount": 1500, "tx_type": "expense", "scope": "species",
        })
        self.db.insert("transactions", {
            "day": "2026-05-20", "category": "Autre", "animal_type": "herd",
            "description": "Entretien", "amount": 500, "tx_type": "unknown_kind", "scope": "overhead",
        })
        # Costs table with both income and expense rows
        self.db.insert("costs", {"date": "2026-05-20", "category": "feed", "amount": 1000, "tx_type": "expense"})
        self.db.insert("costs", {"date": "2026-05-20", "category": "other", "amount": 400, "tx_type": "income"})

        # 1. services.costs.cost_totals ignores income rows
        c_tot = costs_service.cost_totals(self.db.rows("costs"))
        self.assertAlmostEqual(c_tot["total"], 1000.0)
        self.assertAlmostEqual(c_tot["by_category"]["feed"], 1000.0)

        # 2. profits._profit_breakdown & calculate_profit (today = 2026-05-20)
        bd = _profit_breakdown(self.db, today, today)
        self.assertAlmostEqual(bd["revenue"], 8400.0)
        self.assertAlmostEqual(bd["total_cost"], 1500.0)
        self.assertAlmostEqual(bd["profit"], 6900.0)
        _, p_data = calculate_profit({"timeframe": "today"}, {"templates": {}}, {"db": self.db, "today": today, "lang": "fr"})
        self.assertAlmostEqual(p_data["revenue"], 8400.0)
        self.assertAlmostEqual(p_data["total_cost"], 1500.0)

        # 3. herd_calcs.calc_cost_margin (30d window covering all rows)
        _, cm_data = calc_cost_margin({"days": 30}, {"templates": {}}, {"db": self.db, "today": today, "lang": "fr"})
        # Revenue = 5000 (milk) + 2000 + 8000 (tx income) + 400 (cost income) = 15400
        # Total cost = 1500 + 500 (tx expense) + 1000 (cost expense) = 3000
        # Feed cost = 1500 (tx feed expense) + 1000 (cost feed expense) = 2500
        self.assertAlmostEqual(cm_data["kpis"]["revenue"], 15400.0)
        self.assertAlmostEqual(cm_data["kpis"]["total_cost"], 3000.0)
        self.assertAlmostEqual(cm_data["kpis"]["feed_cost"], 2500.0)
        self.assertAlmostEqual(cm_data["kpis"]["margin"], 12400.0)

        # 4. printable_report splits tx_type properly
        _, pr = generate_printable_report({}, {}, {"db": self.db, "today": today, "lang": "fr"})
        self.assertIn("15400", pr["print_doc"]["body_html"])
        self.assertIn("3000", pr["print_doc"]["body_html"])

        # 5. heartbeat._evaluate_finance does not misclassify feed income as feed_cost
        self.db.insert("transactions", {
            "day": "2026-05-19", "category": "feed", "description": "Subvention aliment",
            "amount": 50000, "tx_type": "income",
        })
        mon = HeartbeatMonitor(self.db, today_fn=lambda: today)
        hb_alerts = mon.pulse(force=True)
        # Feed cost = 2500 vs revenue = 65400 (< 4% feed share -> neither negative IOFC nor >60% feed alert triggers!)
        hb_ids = {a["rule_id"] for a in hb_alerts}
        self.assertNotIn("hb_iofc_negative", hb_ids)
        self.assertNotIn("hb_feed_cost_share_60", hb_ids)

        # 6. FichesMixin.growth heifer costs ignore tx_type == 'income'
        growth = self._ok(self.api.call("growth"))
        h1 = next(h for h in growth["heifers"] if h["number"] == "H-1")
        self.assertAlmostEqual(h1["costs"], 1500.0)

    def test_placeholder_warehouse_cleanup_protects_positive_stock(self) -> None:
        from services.farm_expansion.migrations import clean_warehouse_placeholders

        keep_pos = self._ok(self.api.call("save_warehouse_item", [{
            "name": "test 1", "category": "feed", "quantity": 12.5, "unit": "kg",
        }]))
        drop_zero = self._ok(self.api.call("save_warehouse_item", [{
            "name": "dummy 2", "category": "feed", "quantity": 0.0, "unit": "kg",
        }]))
        keep_real = self._ok(self.api.call("save_warehouse_item", [{
            "name": "Maïs grain", "category": "feed", "quantity": 0.0, "unit": "kg",
        }]))

        res = clean_warehouse_placeholders(self.db)
        self.assertIn(drop_zero["id"], res["removed_ids"])
        self.assertNotIn(keep_pos["id"], res["removed_ids"])
        self.assertNotIn(keep_real["id"], res["removed_ids"])
        self.assertIsNotNone(self.db.con.execute("SELECT 1 FROM warehouse_items WHERE id=?", (keep_pos["id"],)).fetchone())
        self.assertIsNotNone(self.db.con.execute("SELECT 1 FROM warehouse_items WHERE id=?", (keep_real["id"],)).fetchone())
        self.assertIsNone(self.db.con.execute("SELECT 1 FROM warehouse_items WHERE id=?", (drop_zero["id"],)).fetchone())


if __name__ == "__main__":
    unittest.main()
