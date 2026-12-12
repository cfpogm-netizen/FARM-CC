"""Regression tests for unified Financial management reconciliation, scopes, date filters,
tx_type splitting, milk_center_payments + costs reconciliation, and unified FR/AR UI routes."""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from backend.api import FarmApi  # noqa: E402
from backend.core.db import DB  # noqa: E402
from services import farm_expansion as fe  # noqa: E402


class FinancialManagementReconciliationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="af_fin_mgmt_"))
        self.db = DB(self.tmp / "fin.db")
        self.api = FarmApi(self.db, frontend="test")
        from datetime import date, timedelta
        today = date.today()
        self.d_recent = (today - timedelta(days=5)).isoformat()
        self.d_recent2 = (today - timedelta(days=3)).isoformat()
        self.d_recent3 = (today - timedelta(days=2)).isoformat()
        self.d_may = (today - timedelta(days=35)).isoformat()
        self.d_old = (today - timedelta(days=120)).isoformat()
        # Ensure milk_records and milk_center_payments share the same YYYY-MM month on p1
        self.ym_start = today.replace(day=1).isoformat()
        self.ym_end = today.isoformat()

        # Seed minimal clean dataset across scopes, tx_types, costs, and milk_center_payments
        self.cow_id = self.db.insert("cows", {"number": "C101", "lactation_no": 1})
        self.db.insert("cow_milk", {
            "cow_number": "C101",
            "day": self.d_recent2,
            "liters": 25.0,
        })
        # Milk payment 1: fully paid (1000L @ 60 DA = 60,000 DA, paid = 55,000 DA)
        self.db.insert("milk_center_payments", {
            "day": self.d_recent,
            "liters": 1000.0,
            "price_per_liter": 60.0,
            "amount_paid": 55000.0,
            "details": "Collecte récente 1",
        })
        # Milk payment 2: unpaid delivery (500L @ 60 DA = 30,000 DA, paid = 0) in older month
        self.db.insert("milk_center_payments", {
            "day": self.d_may,
            "liters": 500.0,
            "price_per_liter": 60.0,
            "amount_paid": 0.0,
            "details": "Collecte précédente (attente paiement)",
        })
        # Cow transactions: one income, one expense (feed) in same month as d_recent
        self.db.insert("transactions", {
            "day": self.d_recent,
            "tx_type": "income",
            "category": "animal_sale",
            "amount": 40000.0,
            "scope": "species",
            "animal_type_code": "cows",
            "animal_type": "cow",
            "animal_id": self.cow_id,
            "description": "Vente veau",
        })
        self.db.insert("transactions", {
            "day": self.d_recent,
            "tx_type": "expense",
            "category": "feed",
            "amount": 12000.0,
            "scope": "species",
            "animal_type_code": "cows",
            "animal_type": "cow",
            "animal_id": self.cow_id,
            "description": "Concentré vache C101",
        })
        # Sheep transaction + cost (ensuring multi-species & costs table separation without double count)
        self.db.insert("transactions", {
            "day": self.d_recent3,
            "tx_type": "income",
            "category": "animal_sale",
            "amount": 25000.0,
            "scope": "species",
            "animal_type_code": "sheep",
            "description": "Vente agneau",
        })
        self.db.insert("costs", {
            "date": self.d_recent3,
            "tx_type": "expense",
            "category": "feed",
            "amount": 8000.0,
            "scope": "species",
            "animal_type_code": "sheep",
            "notes": "Orge ovins",
        })
        # Crop + Overhead (overhead at d_old > 90 days ago)
        self.db.insert("transactions", {
            "day": self.d_recent2,
            "tx_type": "income",
            "category": "crop_sale",
            "amount": 15000.0,
            "scope": "crop",
            "crop_type_code": "wheat",
            "description": "Vente blé",
        })
        self.db.insert("costs", {
            "date": self.d_old,
            "tx_type": "expense",
            "category": "energy",
            "amount": 5000.0,
            "scope": "overhead",
            "notes": "Électricité hors 90j",
        })
        # Indicative non-financial species log (MUST NOT be double-counted in financials)
        self.db.insert("species_production_logs", {
            "animal_type_code": "sheep",
            "metric_type": "production",
            "log_date": self.d_recent,
            "revenue_amount": 99999.0,
            "notes": "Log indicatif ne devant pas être additionné",
        })

    def tearDown(self):
        try:
            self.db.con.close()
        except Exception:
            pass
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _ok(self, method: str, args=None):
        res = self.api.call(method, args or [])
        self.assertTrue(res.get("ok"), res)
        return res["data"]

    def test_single_source_of_truth_all_endpoints_align(self):
        # Expected ALL-time totals:
        # Milk recognized = 55,000 (paid > 0 on p1) + 30,000 (500*60 estimated on p2) = 85,000
        # TX income = 40,000 (cows) + 25,000 (sheep) + 15,000 (crop) = 80,000
        # Total Revenue = 85,000 + 80,000 = 165,000
        # Total Expenses = 12,000 (cow tx) + 8,000 (sheep cost) + 5,000 (overhead cost) = 25,000
        # Net Profit = 140,000
        fin = self._ok("finance")
        cst = self._ok("costs", [None])
        ana = self._ok("finance_analytics")

        for payload in (fin["totals"], cst, ana):
            rev = payload.get("revenue")
            exp = payload.get("expenses")
            prof = payload.get("profit", payload.get("margin"))
            self.assertAlmostEqual(rev, 165000.0, places=2)
            self.assertAlmostEqual(exp, 25000.0, places=2)
            self.assertAlmostEqual(prof, 140000.0, places=2)

        # Cow margins: C101 cost MUST be ONLY 12,000 (NOT +40,000 income!)
        c101 = next(m for m in fin["margins"] if m["number"] == "C101")
        self.assertAlmostEqual(c101["cost"], 12000.0, places=2)
        if self.d_recent2[:7] == self.d_recent[:7] or self.d_recent2[:7] == self.d_may[:7]:
            self.assertAlmostEqual(c101["liters"], 25.0, places=2)

        # Milk cash reconciliation summary
        cs = fin["cash_summary"]
        self.assertAlmostEqual(cs["milk_estimated"], 90000.0, places=2)
        self.assertAlmostEqual(cs["milk_paid"], 55000.0, places=2)
        self.assertAlmostEqual(cs["milk_recognized"], 85000.0, places=2)
        self.assertAlmostEqual(cs["milk_unpaid"], 35000.0, places=2)
        self.assertAlmostEqual(cs["total_cash_in"], 135000.0, places=2)
        self.assertAlmostEqual(cs["cash_net"], 110000.0, places=2)

        # Expense categories only (never income categories inside transactions_by_category)
        self.assertNotIn("animal_sale", fin["transactions_by_category"])
        self.assertNotIn("crop_sale", fin["transactions_by_category"])
        self.assertAlmostEqual(fin["transactions_by_category"]["feed"], 12000.0, places=2)
        self.assertAlmostEqual(cst["service_totals"]["by_category"]["feed"], 8000.0, places=2)

        # 90-day window excludes d_old (120d ago) 5,000 overhead cost across finance/costs/analytics
        for endpoint_res in (
            self._ok("finance", [None, None, "all", "", "", 90])["totals"],
            self._ok("costs", [90]),
            self._ok("finance_analytics", [None, None, "all", "", "", 90]),
        ):
            self.assertAlmostEqual(endpoint_res["expenses"], 20000.0, places=2)

    def test_scope_and_date_window_filtering_and_dashboard_tx_type(self):
        # Cows scope: milk (85,000) + cow tx income (40,000) = 125,000 rev; 12,000 exp
        cows_fin = self._ok("finance", [None, None, "species:cows"])
        cows_ana = self._ok("finance_analytics", [None, None, "species:cows"])
        self.assertAlmostEqual(cows_fin["totals"]["revenue"], 125000.0, places=2)
        self.assertAlmostEqual(cows_fin["totals"]["expenses"], 12000.0, places=2)
        self.assertAlmostEqual(cows_ana["revenue"], 125000.0, places=2)
        self.assertAlmostEqual(cows_ana["expenses"], 12000.0, places=2)

        # Explicit 10-day window (excludes 35d unpaid milk & 120d overhead cost)
        win_from = min(self.d_recent, self.d_recent2, self.d_recent3)
        win_to = max(self.d_recent, self.d_recent2, self.d_recent3)
        win_fin = self._ok("finance", [win_from, win_to, "all"])
        win_cst = self._ok("costs", [None, win_from, win_to, "all"])
        # Window revenue: 55,000 (milk1) + 40,000 + 25,000 + 15,000 = 135,000; Window exp: 12,000 + 8,000 = 20,000
        self.assertAlmostEqual(win_fin["totals"]["revenue"], 135000.0, places=2)
        self.assertAlmostEqual(win_fin["totals"]["expenses"], 20000.0, places=2)
        self.assertAlmostEqual(win_cst["revenue"], 135000.0, places=2)
        self.assertAlmostEqual(win_cst["expenses"], 20000.0, places=2)

        # Overhead cost marked as income is treated as income in both analytics & farm_expansion.dashboard
        self.db.insert("costs", {
            "date": self.d_recent,
            "tx_type": "income",
            "category": "other",
            "amount": 3000.0,
            "scope": "overhead",
            "notes": "Subvention",
        })
        oh = self._ok("finance_analytics", [win_from, win_to, "overhead"])
        self.assertAlmostEqual(oh["revenue"], 3000.0, places=2)
        self.assertAlmostEqual(oh["expenses"], 0.0, places=2)
        dash = fe.financial_summary(self.db, date_from=win_from, date_to=win_to, scope_filter="overhead")
        self.assertAlmostEqual(dash["revenue"], 3000.0, places=2)
        self.assertAlmostEqual(dash["expenses"], 0.0, places=2)

    def test_domains_solar_fuel_custom_costs_payables_and_non_double_counting(self):
        from datetime import date, timedelta
        today = date.today()
        d_prev = (today - timedelta(days=32)).isoformat()
        d_cur = (today - timedelta(days=1)).isoformat()
        d_overdue = (today - timedelta(days=4)).isoformat()

        # Seed indicative farm_personnel (MUST NOT be added to expenses)
        self.db.insert("farm_personnel", {
            "full_name": "Ali Benali",
            "role": "worker",
            "daily_wage": 2500.0,
            "status": "active",
            "assigned_scope": "all",
        })

        # Add solar + fuel energy across 2 months
        solar_id = self._ok("save_custom_cost", [{
            "title": "Onduleur solaire",
            "date": d_prev,
            "category": "energy",
            "subcategory": "solar",
            "amount": 18000.0,
            "scope": "overhead",
            "payment_status": "paid",
        }])
        fuel_id = self._ok("save_custom_cost", [{
            "title": "Gasoil tracteur",
            "date": d_cur,
            "category": "energy",
            "subcategory": "fuel",
            "amount": 7500.0,
            "scope": "overhead",
            "payment_status": "unpaid",
            "due_date": d_overdue,
        }])

        # Add seeds & inputs (crop) + custom recurring cost (unpaid/pending)
        seeds_id = self._ok("save_custom_cost", [{
            "title": "Semences luzerne",
            "date": d_cur,
            "category": "seeds",
            "subcategory": "seeds",
            "amount": 9500.0,
            "scope": "crop",
            "crop_type_code": "wheat",
            "payment_status": "paid",
        }])
        custom_id = self._ok("save_custom_cost", [{
            "title": "Assurance ferme",
            "date": d_cur,
            "category": "custom",
            "custom_category": "Assurance & Transport",
            "amount": 12000.0,
            "scope": "overhead",
            "payment_status": "pending",
            "due_date": (today + timedelta(days=7)).isoformat(),
            "is_recurring": 1,
            "recurrence_interval": "monthly",
        }])

        fin = self._ok("finance")
        # Domain partition must sum strictly to total expenses (25,000 base + 18,000 + 7,500 + 9,500 + 12,000 = 72,000)
        dom = fin["domain_summary"]
        dom_sum = sum(dom[k]["expenses"] for k in ("livestock", "crops_seeds", "operations", "energy", "custom"))
        self.assertAlmostEqual(fin["totals"]["expenses"], 72000.0, places=2)
        self.assertAlmostEqual(dom_sum, fin["totals"]["expenses"], places=2)
        self.assertAlmostEqual(dom["crops_seeds"]["expenses"], 9500.0, places=2)
        self.assertAlmostEqual(dom["custom"]["expenses"], 12000.0, places=2)
        # Initial 5,000 electric overhead (energy) + 18,000 solar + 7,500 fuel = 30,500
        self.assertAlmostEqual(dom["energy"]["expenses"], 30500.0, places=2)

        en = fin["energy_summary"]
        self.assertAlmostEqual(en["solar"], 18000.0, places=2)
        self.assertAlmostEqual(en["fuel"], 7500.0, places=2)
        self.assertAlmostEqual(en["other"], 5000.0, places=2)
        self.assertGreaterEqual(len(en["monthly"]), 2)

        # Personnel is indicative only
        ops = fin["operations_summary"]
        self.assertEqual(ops["personnel_indicative"]["active_count"], 1)
        self.assertAlmostEqual(ops["personnel_indicative"]["daily_payroll"], 2500.0, places=2)

        # Payables & recurring
        pay = fin["payables_summary"]
        self.assertAlmostEqual(pay["due_total"], 19500.0, places=2)
        self.assertEqual(pay["unpaid_count"], 2)
        self.assertEqual(pay["overdue_count"], 1)
        self.assertAlmostEqual(pay["overdue_total"], 7500.0, places=2)
        self.assertEqual(pay["recurring_count"], 1)
        self.assertAlmostEqual(pay["recurring_monthly_total"], 12000.0, places=2)

        # Mark fuel paid and verify payables drop
        self.assertTrue(self._ok("mark_cost_paid", [fuel_id, "paid"]))
        fin_after_pay = self._ok("finance")
        self.assertAlmostEqual(fin_after_pay["payables_summary"]["due_total"], 12000.0, places=2)
        self.assertEqual(fin_after_pay["payables_summary"]["overdue_count"], 0)

        # Update custom cost & delete custom cost
        self._ok("save_custom_cost", [{
            "id": custom_id,
            "title": "Assurance ferme",
            "date": d_cur,
            "category": "custom",
            "custom_category": "Assurance",
            "amount": 10000.0,
            "scope": "overhead",
            "payment_status": "paid",
        }])
        self.assertAlmostEqual(self._ok("finance")["totals"]["expenses"], 70000.0, places=2)
        self.assertTrue(self._ok("delete_custom_cost", [solar_id]))
        self.assertTrue(self._ok("delete_custom_cost", [seeds_id]))
        self.assertTrue(self._ok("delete_custom_cost", [custom_id]))
        self.assertTrue(self._ok("delete_custom_cost", [fuel_id]))
        self.assertAlmostEqual(self._ok("finance")["totals"]["expenses"], 25000.0, places=2)

    def test_partial_payments_cash_flow_period_hints_classification_and_cow_herd_costs(self):
        from datetime import date, timedelta
        today = date.today()
        d_old_unpaid = (today - timedelta(days=45)).isoformat()
        d_cur = (today - timedelta(days=1)).isoformat()

        # 1. Partial payment on overdue expense (10,000 DA bill with 4,000 DA paid => 6,000 DA remaining, cash_out += 4,000)
        partial_id = self._ok("save_custom_cost", [{
            "title": "Réparation pompe",
            "date": d_cur,
            "category": "maintenance",
            "subcategory": "maintenance",
            "amount": 10000.0,
            "amount_paid": 4000.0,
            "scope": "overhead",
            "payment_status": "partial",
            "due_date": (today - timedelta(days=2)).isoformat(),
        }])
        # Out-of-window unpaid & recurring invoice at d_old_unpaid
        old_rec_id = self._ok("save_custom_cost", [{
            "title": "Loyer hangar",
            "date": d_old_unpaid,
            "category": "custom",
            "custom_category": "Loyer",
            "amount": 12000.0,
            "amount_paid": 0.0,
            "scope": "overhead",
            "payment_status": "unpaid",
            "due_date": (today - timedelta(days=15)).isoformat(),
            "is_recurring": 1,
            "recurrence_interval": "monthly",
        }])
        # 2. Classification guard: livestock feed with "water" & crop inputs with "solar" must stay in livestock / crops_seeds
        cow_feed_cost_id = self._ok("save_custom_cost", [{
            "title": "Foin et eau minérale vaches",
            "date": d_cur,
            "category": "feed",
            "amount": 6000.0,
            "scope": "species",
            "animal_type_code": "cows",
            "payment_status": "paid",
            "notes": "Mixed with clean water & solar pump trough",
        }])
        calf_cost_id = self._ok("save_custom_cost", [{
            "title": "Lait veaux",
            "date": d_cur,
            "category": "feed",
            "amount": 3000.0,
            "scope": "species",
            "animal_type_code": "cows",
            "animal_type": "heifer",
            "animal_group_code": "C2",
            "payment_status": "paid",
        }])
        crop_water_id = self._ok("save_custom_cost", [{
            "title": "Engrais NPK & solar water note",
            "date": d_cur,
            "category": "inputs",
            "subcategory": "fertilizer",
            "amount": 4000.0,
            "scope": "crop",
            "crop_type_code": "wheat",
            "payment_status": "paid",
            "notes": "Applied near solar water pump",
        }])

        fin = self._ok("finance")
        # Expenses accrued: base 25,000 + 10,000 + 12,000 + 6,000 + 3,000 + 4,000 = 60,000
        self.assertAlmostEqual(fin["totals"]["expenses"], 60000.0, places=2)
        cs = fin["cash_summary"]
        # Cash out = 12,000 (cow tx) + 8,000 (sheep paid) + 5,000 (overhead paid) + 4,000 (partial) + 0 (old_rec unpaid) + 6,000 + 3,000 + 4,000 = 42,000
        self.assertAlmostEqual(cs["total_cash_out"], 42000.0, places=2)
        self.assertAlmostEqual(cs["cash_net"], 135000.0 - 42000.0, places=2)
        self.assertAlmostEqual(cs["accrual_vs_cash_gap"], fin["totals"]["profit"] - cs["cash_net"], places=2)

        # Payables reflect remaining balance (6,000 partial + 12,000 old_rec = 18,000)
        pay = fin["payables_summary"]
        self.assertFalse(pay["period_filtered"])
        self.assertAlmostEqual(pay["due_total"], 18000.0, places=2)
        self.assertAlmostEqual(pay["overdue_total"], 18000.0, places=2)

        # Classification check: livestock includes cow_feed + calf (not misclassified as energy), crops includes crop_water_id
        dom = fin["domain_summary"]
        self.assertAlmostEqual(dom["energy"]["expenses"], 5000.0, places=2)
        self.assertAlmostEqual(dom["crops_seeds"]["expenses"], 4000.0, places=2)
        # livestock = 12k + 8k + 6k + 3k = 29k
        self.assertAlmostEqual(dom["livestock"]["expenses"], 29000.0, places=2)

        # Per-cow margins: C101 gets 12k direct tx + 6k allocated herd cost from `costs` = 18k; 3k youngstock C2 is isolated
        c101 = next(m for m in fin["margins"] if m["number"] == "C101")
        self.assertAlmostEqual(c101["direct_cost"], 12000.0, places=2)
        self.assertAlmostEqual(c101["allocated_cost"], 6000.0, places=2)
        self.assertAlmostEqual(c101["cost"], 18000.0, places=2)
        cms = fin["cows_summary"]["margins_summary"]
        self.assertAlmostEqual(cms["youngstock_cost"], 3000.0, places=2)
        self.assertAlmostEqual(cms["costs_table_cow_expenses"], 9000.0, places=2)

        # Filtered recent window hides old_rec_id from visible period while reporting hidden_due_count & hidden_recurring_count
        win_fin = self._ok("finance", [(today - timedelta(days=10)).isoformat(), today.isoformat(), "all"])
        wpay = win_fin["payables_summary"]
        self.assertTrue(wpay["period_filtered"])
        self.assertAlmostEqual(wpay["due_total"], 6000.0, places=2)
        self.assertEqual(wpay["hidden_due_count"], 1)
        self.assertAlmostEqual(wpay["hidden_due_total"], 12000.0, places=2)
        self.assertEqual(wpay["hidden_recurring_count"], 1)
        self.assertAlmostEqual(wpay["all_due_total"], 18000.0, places=2)

        # Update partial payment via mark_cost_paid(partial, 7500) then full paid
        self.assertTrue(self._ok("mark_cost_paid", [partial_id, "partial", 7500.0]))
        fin_p2 = self._ok("finance")
        self.assertAlmostEqual(fin_p2["cash_summary"]["total_cash_out"], 45500.0, places=2)
        self.assertAlmostEqual(fin_p2["payables_summary"]["due_total"], 14500.0, places=2)
        self.assertTrue(self._ok("mark_cost_paid", [partial_id, "paid"]))
        fin_p3 = self._ok("finance")
        self.assertAlmostEqual(fin_p3["cash_summary"]["total_cash_out"], 48000.0, places=2)
        self.assertAlmostEqual(fin_p3["payables_summary"]["due_total"], 12000.0, places=2)

        for cid in (partial_id, old_rec_id, cow_feed_cost_id, calf_cost_id, crop_water_id):
            self.assertTrue(self._ok("delete_custom_cost", [cid]))

    def test_revenue_streams_breakdown_and_anti_double_counting(self):
        # Add direct milk sale (transactions), meat sale (costs), organic fertilizer via both
        # direct cost/tx and linked species_production_logs (organic_waste sold), plus other income.
        milk_direct_tx = self.db.insert("transactions", {
            "day": self.d_recent,
            "tx_type": "income",
            "category": "milk_sale",
            "amount": 10000.0,
            "scope": "species",
            "animal_type_code": "cows",
            "description": "Vente directe lait cru",
        })
        meat_cost_id = self._ok("save_custom_cost", [{
            "title": "Vente carcasses agneaux",
            "date": self.d_recent2,
            "tx_type": "income",
            "category": "meat_sale",
            "subcategory": "meat",
            "amount": 18000.0,
            "scope": "species",
            "animal_type_code": "sheep",
            "payment_status": "paid",
        }])
        fert_cost_id = self._ok("save_custom_cost", [{
            "title": "Vente compost bovin",
            "date": self.d_recent2,
            "tx_type": "income",
            "category": "fertilizer_sale",
            "subcategory": "organic_fertilizer",
            "amount": 6000.0,
            "scope": "species",
            "animal_type_code": "cows",
            "payment_status": "paid",
        }])
        # Linked species_production_logs (creates ONE linked transaction with category='Autre')
        linked_fert = fe.save_species_production(self.db, {
            "animal_type_code": "sheep",
            "log_date": self.d_recent3,
            "metric_type": "organic_waste",
            "metric_key": "organic_waste",
            "quantity": 500.0,
            "unit": "kg",
            "unit_price": 8.0,
            "revenue_amount": 4000.0,
            "disposition": "sold",
            "notes": "Fumier ovins vendu",
        })
        self.assertIsNotNone(linked_fert.get("transaction_id"))
        other_inc_id = self._ok("save_custom_cost", [{
            "title": "Subvention fourragère",
            "date": self.d_recent,
            "tx_type": "income",
            "category": "other",
            "amount": 5000.0,
            "scope": "overhead",
            "payment_status": "paid",
        }])

        # Seed non-financial inventory, internal feed deductions, harvests, and unlinked production logs
        # that MUST NEVER be double-counted as revenue.
        wh_id = self.db.insert("warehouse_items", {
            "name": "Blé stocké",
            "category": "harvest",
            "crop_type_code": "wheat",
            "quantity": 2500.0,
            "unit": "kg",
            "unit_cost": 45.0,
        })
        self.db.insert("warehouse_movements", {
            "item_id": wh_id,
            "movement_type": "in",
            "quantity_delta": 2500.0,
            "balance_after": 2500.0,
            "unit": "kg",
            "movement_date": self.d_recent,
            "reason": "Stockage récolte interne",
        })
        self.db.insert("species_nutrition_logs", {
            "animal_type_code": "cows",
            "log_date": self.d_recent,
            "feed_name": "Blé stocké",
            "warehouse_item_id": wh_id,
            "quantity": 120.0,
            "unit": "kg",
            "cost": 5400.0,
            "deduct_stock": 1,
        })
        cult_id = self.db.insert("crop_cultivations", {
            "crop_type_code": "wheat",
            "field_name": "P1",
            "planting_date": self.d_may,
            "area_ha": 2.0,
        })
        self.db.insert("crop_harvests", {
            "cultivation_id": cult_id,
            "crop_type_code": "wheat",
            "batch_id": "LOT-TEST-1",
            "harvest_date": self.d_recent,
            "net_yield_kg": 4000.0,
            "production_cost": 30000.0,
            "exported_to_storage": 1,
            "warehouse_item_id": wh_id,
        })
        self.db.insert("species_production_logs", {
            "animal_type_code": "cows",
            "log_date": self.d_recent,
            "metric_type": "milk",
            "metric_key": "milk",
            "quantity": 999.0,
            "unit": "L",
            "revenue_amount": 88888.0,
            "disposition": "consumed",
            "notes": "Auto-consommation / relevé non lié",
        })

        # Expected stream totals:
        # - milk: 85,000 (milk_center) + 10,000 (direct) = 95,000
        # - meat_live_animals: 40,000 (veal) + 25,000 (lamb) + 18,000 (meat) = 83,000
        # - organic_fertilizer: 6,000 (compost) + 4,000 (linked organic_waste) = 10,000
        # - crops_other: 15,000 (wheat) + 5,000 (subsidy) = 20,000
        # Total = 208,000 (base 165k + 10k + 18k + 6k + 4k + 5k)
        fin = self._ok("finance")
        ana = self._ok("finance_analytics")
        cst = self._ok("costs", [None])
        for payload in (fin, ana, cst):
            rev_sum = payload["revenue_summary"]
            streams = rev_sum["streams"]
            self.assertAlmostEqual(rev_sum["total_revenue"], 208000.0, places=2)
            self.assertAlmostEqual(streams["milk"]["amount"], 95000.0, places=2)
            self.assertAlmostEqual(streams["meat_live_animals"]["amount"], 83000.0, places=2)
            self.assertAlmostEqual(streams["organic_fertilizer"]["amount"], 10000.0, places=2)
            self.assertAlmostEqual(streams["crops_other"]["amount"], 20000.0, places=2)
            self.assertAlmostEqual(sum(s["amount"] for s in rev_sum["distribution"]), 208000.0, places=2)

        sub = fin["revenue_summary"]["sub_breakdown"]
        self.assertAlmostEqual(sub["milk_center"], 85000.0, places=2)
        self.assertAlmostEqual(sub["milk_direct"], 10000.0, places=2)
        self.assertAlmostEqual(sub["meat"], 18000.0, places=2)
        self.assertAlmostEqual(sub["live_animals"], 65000.0, places=2)
        self.assertAlmostEqual(sub["organic_fertilizer"], 10000.0, places=2)
        self.assertAlmostEqual(sub["crops"], 15000.0, places=2)
        self.assertAlmostEqual(sub["other_income"], 5000.0, places=2)
        self.assertEqual(fin["revenue_summary"]["excluded_indicative"]["unlinked_production_logs"], 2)

        # Clean up extra records so existing DB state assumption remains intact
        fe.delete_species_production(self.db, int(linked_fert["id"]))
        self.db.delete("transactions", int(milk_direct_tx))
        for cid in (meat_cost_id, fert_cost_id, other_inc_id):
            self.assertTrue(self._ok("delete_custom_cost", [cid]))

    def test_profit_margin_and_financial_status_indicator(self):
        # 1. Succeeding on base dataset (165k rev, 25k exp => 140k profit, 84.8% margin, 110k cash_net)
        fin = self._ok("finance")
        st = fin["financial_status"]
        self.assertEqual(st["status"], "succeeding")
        self.assertEqual(st["reason_code"], "profitable")
        self.assertAlmostEqual(fin["totals"]["margin_pct"], 84.8, places=1)
        self.assertAlmostEqual(st["margin_pct"], 84.8, places=1)
        self.assertEqual(st["top_revenue_driver"]["key"], "milk")
        self.assertEqual(st["top_cost_driver"]["key"], "livestock")

        # 2. At risk — low positive margin (< 10%): push accrued expenses to 155,000 (unpaid/pending) => +10,000 profit (6.1% margin), cash_net > 0
        exp_low = self._ok("save_custom_cost", [{
            "title": "Gros achat fourrage",
            "date": self.d_recent,
            "category": "feed",
            "amount": 130000.0,
            "scope": "overhead",
            "payment_status": "pending",
        }])
        fin_low = self._ok("finance")
        self.assertEqual(fin_low["financial_status"]["status"], "at_risk")
        self.assertEqual(fin_low["financial_status"]["reason_code"], "low_margin")
        self.assertAlmostEqual(fin_low["totals"]["profit"], 10000.0, places=2)
        self.assertAlmostEqual(fin_low["totals"]["margin_pct"], 6.1, places=1)

        # 3. Failing — net loss (< 0 profit): add 40,000 expense => 195,000 exp vs 165,000 rev => -30,000 (-18.2%)
        exp_loss = self._ok("save_custom_cost", [{
            "title": "Réparation majeure",
            "date": self.d_recent,
            "category": "maintenance",
            "amount": 40000.0,
            "scope": "overhead",
            "payment_status": "paid",
        }])
        fin_loss = self._ok("finance")
        self.assertEqual(fin_loss["financial_status"]["status"], "failing")
        self.assertEqual(fin_loss["financial_status"]["reason_code"], "net_loss")
        self.assertAlmostEqual(fin_loss["totals"]["profit"], -30000.0, places=2)
        self.assertAlmostEqual(fin_loss["totals"]["margin_pct"], -18.2, places=1)
        self.assertIn("En déficit", fin_loss["financial_status"]["badge_fr"])
        self.assertIn("عجز", fin_loss["financial_status"]["badge_ar"])

        self.assertTrue(self._ok("delete_custom_cost", [exp_low]))
        self.assertTrue(self._ok("delete_custom_cost", [exp_loss]))

        # 4. At risk — cash deficit despite positive accrual profit >= 10% margin
        # Base cash_in=135k, cash_out=25k => cash_net=+110k. Add 115,000 paid expense -> profit=+25k (15.2%), cash_net=-5k
        exp_cash = self._ok("save_custom_cost", [{
            "title": "Stock carburant payé comptant",
            "date": self.d_recent,
            "category": "energy",
            "subcategory": "fuel",
            "amount": 115000.0,
            "scope": "overhead",
            "payment_status": "paid",
        }])
        fin_cash = self._ok("finance")
        self.assertGreaterEqual(fin_cash["totals"]["margin_pct"], 10.0)
        self.assertLess(fin_cash["cash_summary"]["cash_net"], 0.0)
        self.assertEqual(fin_cash["financial_status"]["status"], "at_risk")
        self.assertEqual(fin_cash["financial_status"]["reason_code"], "cash_deficit")
        self.assertTrue(self._ok("delete_custom_cost", [exp_cash]))

        # 5. At risk — empty date window (no activity)
        fin_empty = self._ok("finance", ["2020-01-01", "2020-01-31", "all"])
        self.assertEqual(fin_empty["financial_status"]["status"], "at_risk")
        self.assertEqual(fin_empty["financial_status"]["reason_code"], "no_activity")
        self.assertFalse(fin_empty["financial_status"]["has_activity"])

    def test_frontend_unified_routes_and_rtl_rendering(self):
        tmp_db = self.tmp / "ui_test.db"
        shutil.copy(self.tmp / "fin.db", tmp_db)

        node_script = r"""
const fs = require('fs');
const path = require('path');
const vm = require('vm');
const assert = require('assert');
const { spawn } = require('child_process');

const root = process.env.AF_ROOT;
const dbPath = process.env.AF_TEST_DB;

const pyWorker = spawn('python3', ['-c', `
import datetime, json, sys
from backend.core.db import DB
from backend.api import FarmApi
api = FarmApi(DB(${JSON.stringify(dbPath)}), frontend="test")
api.today = datetime.date(2026, 6, 30)
for line in sys.stdin:
    line = line.strip()
    if not line: continue
    req = json.loads(line)
    res = api.call(req["method"], req.get("args", []))
    sys.stdout.write(json.dumps({"id": req["id"], "res": res}, default=str) + "\\n")
    sys.stdout.flush()
`], { cwd: root });

const pending = new Map();
let buf = '', reqId = 0;
pyWorker.stdout.on('data', chunk => {
  buf += chunk.toString();
  let idx;
  while ((idx = buf.indexOf('\n')) >= 0) {
    const line = buf.slice(0, idx).trim();
    buf = buf.slice(idx + 1);
    if (!line) continue;
    const msg = JSON.parse(line);
    const resolve = pending.get(msg.id);
    if (resolve) { pending.delete(msg.id); resolve(msg.res); }
  }
});
const pyCall = (method, args) => new Promise(resolve => {
  const id = ++reqId;
  pending.set(id, resolve);
  pyWorker.stdin.write(JSON.stringify({ id, method, args: args || [] }) + '\n');
});

const makeEl = () => ({
  innerHTML: '', style: {}, dataset: {}, value: '', checked: false, hidden: false, open: false,
  classList: { toggle() {}, add() {}, remove() {}, contains() { return false; } },
  setAttribute() {}, removeAttribute() {}, addEventListener() {}, removeEventListener() {},
  querySelector() { return null; }, querySelectorAll() { return []; },
  closest() { return null; }, appendChild() {}, getBoundingClientRect() { return { left: 0, top: 0, width: 10, height: 10 }; },
});
const ids = new Map();
const getEl = (id) => { if (!ids.has(id)) ids.set(id, makeEl()); return ids.get(id); };
const store = {};
const sandbox = {
  console: { log() {}, warn() {}, error() {} },
  setTimeout, clearTimeout, setInterval: () => 0, clearInterval,
  Promise, Object, Array, Map, Set, Number, String, Boolean, Math, Date, RegExp, JSON, Error, Intl,
  encodeURIComponent, decodeURIComponent,
  CSS: { escape: (x) => String(x) },
  localStorage: { getItem: k => (k in store ? store[k] : null), setItem: (k, v) => { store[k] = String(v); } },
  location: { protocol: 'http:', hash: '#/finance', href: 'http://127.0.0.1/#/finance' },
  navigator: { clipboard: { writeText: async () => {} } },
  document: {
    documentElement: { lang: 'fr', dir: 'ltr', setAttribute() {}, getAttribute: () => 'light' },
    head: makeEl(), body: makeEl(),
    getElementById: getEl,
    querySelector: s => (s.startsWith('#') ? getEl(s.slice(1)) : null),
    querySelectorAll: () => [],
    getElementsByTagName: () => [makeEl()],
    createElement: makeEl,
    createTextNode: t => ({ nodeType: 3, textContent: String(t) }),
    addEventListener() {},
  },
  fetch: async (url, opts) => {
    const m = String(url).slice(5).split('?')[0];
    const parsed = JSON.parse((opts && opts.body) || '[]');
    const args = Array.isArray(parsed) ? parsed : (parsed.args || []);
    const res = await pyCall(m, args);
    return { ok: true, status: 200, json: async () => res, text: async () => JSON.stringify(res) };
  },
  addEventListener() {},
  globalThis: null,
};
sandbox.globalThis = sandbox;
sandbox.window = sandbox;

const indexHtml = fs.readFileSync(path.join(root, 'frontend/index.html'), 'utf8');
const skip = new Set(['qrc:///qtwebchannel/qwebchannel.js', 'assets/vendor/sweetalert2.all.js', 'assets/vendor/milk-trends.js', 'assets/vendor/pdf-export.js', 'assets/vendor/qr-tools.js', 'assets/vendor/farm-map.js']);
for (const rel of [...indexHtml.matchAll(/<script\s+src="([^"]+)"/g)].map(m => m[1])) {
  if (!skip.has(rel)) {
    vm.runInNewContext(fs.readFileSync(path.resolve(root, 'frontend', rel), 'utf8'), sandbox, { filename: rel });
  }
}

(async () => {
  await new Promise(r => setTimeout(r, 150));
  sandbox.GT.meta = (await pyCall('meta', [])).data;

  // Verify route aliases & nav targeting across all subpages
  assert.strictEqual(sandbox.GT.pages['financial-management'], sandbox.GT.pages.finance);
  assert.strictEqual(sandbox.GT.pages.financial_management, sandbox.GT.pages.finance);
  for (const h of [
    '#/finance', '#/finance/cows', '#/finance/livestock', '#/finance/crops',
    '#/finance/operations', '#/finance/energy', '#/finance/ledger', '#/finance/custom',
    '#/costs', '#/costs/cows', '#/financial-management',
  ]) {
    sandbox.location.hash = h;
    sandbox.GT.route = sandbox.AppCommon.parseRoute();
    assert.strictEqual(sandbox.AppCommon.currentNavTarget(), 'financial-management', h);
  }

  for (const lang of ['fr', 'ar']) {
    sandbox.I18N.setLang(lang);

    // Overview dashboard with Big KPIs, SVG Charts, domain cards & cost drawer trigger
    const dOv = await sandbox.GT.pages.finance.load();
    const hOv = sandbox.GT.pages.finance.view(dOv).s;
    assert.ok(hOv.includes('fm-shell'));
    assert.ok(hOv.includes('fm-action-bar'));
    assert.ok(hOv.includes('fm-btn-primary') && hOv.includes('data-open-cost-drawer'));
    assert.ok(hOv.includes('fm-btn-tonal') && hOv.includes('data-add-tx') && hOv.includes('data-add-pay'));
    assert.ok(hOv.includes('fm-btn-ai') && hOv.includes('data-fm-ask-agent'));
    assert.ok(hOv.includes('fm-util-group') && hOv.includes('data-import-costs') && hOv.includes('data-export') && hOv.includes('data-print'));
    assert.ok(hOv.includes(lang === 'ar' ? 'استشارة الوكيل الذكي' : 'Consulter l’agent intelligent'));
    assert.ok(hOv.includes('fm-nav-shell') && hOv.includes('fm-unified-menu') && hOv.includes('fm-menu-item') && hOv.includes('fm-menu-ic'));
    assert.ok(!hOv.includes('fm-main-tabs') && !hOv.includes('fm-subnav'), `[${lang}] split nav rows must be merged into one unified menu`);
    assert.ok(hOv.includes('data-fm-tab="overview"'));
    assert.ok(hOv.includes('data-fm-tab="production"'));
    assert.ok(hOv.includes('data-fm-tab="ledger"'));
    assert.ok(hOv.includes('data-go="#/finance/custom"'));
    assert.ok(hOv.includes('fm-status-banner') && hOv.includes('data-fm-status="succeeding"'), `[${lang}] status banner missing`);
    assert.ok(hOv.includes(lang === 'ar' ? 'هامش الربح (%)' : 'Marge bénéficiaire (%)'), `[${lang}] profit margin KPI missing`);
    assert.ok(hOv.includes(lang === 'ar' ? 'صافي السيولة' : 'Trésorerie nette'), `[${lang}] cash net KPI missing`);
    assert.ok(hOv.includes('fm-rev-grid') && hOv.includes('data-rev-stream="milk"') && hOv.includes('data-rev-stream="meat_live_animals"') && hOv.includes('data-rev-stream="organic_fertilizer"') && hOv.includes('data-rev-stream="crops_other"'), `[${lang}] revenue streams breakdown missing`);
    assert.ok(hOv.includes('fm-domain-grid'));
    assert.ok(hOv.includes('<svg'));
    assert.ok(hOv.includes('data-go="#/finance/cows"'));
    assert.ok(hOv.includes('data-go="#/finance/crops"'));
    assert.ok(hOv.includes('data-go="#/finance/operations"'));
    assert.ok(hOv.includes('data-go="#/finance/energy"'));
    assert.ok(hOv.includes('<div class="chart-donut"'));
    assert.ok(!hOv.includes('&lt;div') && !hOv.includes('&lt;svg'), `[${lang}] overview contains escaped HTML!`);
    assert.ok(hOv.includes(lang === 'ar' ? 'الإدارة المالية' : 'Gestion financière'));
    const ovMenu = sandbox.FarmSections.Farm.FinancialManagement.shell.buildUnifiedMenu(dOv, 'overview');
    assert.deepStrictEqual(ovMenu.filter(m => m.active).map(m => m.id), ['overview']);

    // Dedicated detail subpages
    for (const sp of ['cows', 'livestock', 'crops', 'operations', 'energy']) {
      const dSp = await sandbox.GT.pages.finance.load(sp);
      const hSp = sandbox.GT.pages.finance.view(dSp).s;
      assert.ok(hSp.includes('fm-unified-menu'), `[${lang}] unified menu missing on ${sp}`);
      assert.ok(hSp.includes('data-go="#/finance"') && hSp.includes('fm-back-btn'), `[${lang}] subpage ${sp} missing back link`);
      assert.ok(hSp.includes('<svg'), `[${lang}] subpage ${sp} missing chart SVG`);
      assert.ok(!hSp.includes('&lt;div') && !hSp.includes('&lt;svg'), `[${lang}] subpage ${sp} contains escaped HTML!`);
      assert.ok(hSp.includes('data-open-cost-drawer'), `[${lang}] subpage ${sp} missing drawer CTA`);
      const spMenu = sandbox.FarmSections.Farm.FinancialManagement.shell.buildUnifiedMenu(dSp, sp);
      assert.deepStrictEqual(spMenu.filter(m => m.active).map(m => m.id), [sp]);
    }

    // Production & Species subtabs via #/costs/*
    for (const sub of ['all', 'general', 'cows', 'sheep', 'crop', 'overhead']) {
      const dC = await sandbox.GT.pages.costs.load(sub);
      const hC = sandbox.GT.pages.costs.view(dC).s;
      assert.ok(hC.includes('fm-unified-menu'), `[${lang}] unified menu missing on production`);
      assert.ok(hC.includes('fm-prod-tabs'), `[${lang}] missing fm-prod-tabs`);
      assert.ok(hC.includes(`data-cost-tab="${sub}"`), `[${lang}] missing cost subtab ${sub}`);
      assert.ok(hC.includes('aria-selected="true" data-cost-tab') || hC.includes(`aria-selected="true" data-cost-tab="${sub}"`), `[${lang}] ${sub} not active`);
      const prodMenu = sandbox.FarmSections.Farm.FinancialManagement.shell.buildUnifiedMenu(dC, 'production');
      assert.deepStrictEqual(prodMenu.filter(m => m.active).map(m => m.id), ['production']);
    }

    // Ledger & Custom Costs / Payables (#/finance/ledger & #/finance/custom)
    const dLed = await sandbox.GT.pages.finance.load('ledger');
    const hLed = sandbox.GT.pages.finance.view(dLed).s;
    assert.ok(hLed.includes('fm-ledger-tabs'));
    assert.ok(hLed.includes('id="tx-table"'));
    assert.ok(hLed.includes('id="cost-table"'));
    assert.ok(hLed.includes('id="pay-table"'));
    assert.ok(hLed.includes('data-cost-status-filter'));
    assert.ok(hLed.includes(lang === 'ar' ? 'إيراد' : 'Recette'));
    assert.ok(hLed.includes(lang === 'ar' ? 'مصروف' : 'Dépense'));
    const ledMenu = sandbox.FarmSections.Farm.FinancialManagement.shell.buildUnifiedMenu(dLed, 'ledger');
    assert.deepStrictEqual(ledMenu.filter(m => m.active).map(m => m.id), ['ledger']);

    const dCust = await sandbox.GT.pages.finance.load('custom');
    assert.strictEqual(dCust.costStatusFilter, 'custom');
    const custMenu = sandbox.FarmSections.Farm.FinancialManagement.shell.buildUnifiedMenu(dCust, 'ledger');
    assert.deepStrictEqual(custMenu.filter(m => m.active).map(m => m.id), ['custom']);

    // Verify Intelligent Agent click handler + domain/period context building & fallback
    let askedQueries = [];
    const origAsk = sandbox.GT.askAssistant;
    sandbox.GT.askAssistant = async (q) => { askedQueries.push(q); };
    let clickHandler = null;
    const mockRoot = {
      addEventListener(ev, fn) { if (ev === 'click') clickHandler = fn; },
      querySelector() { return null; },
      querySelectorAll() { return []; },
    };
    const dEnergy = await sandbox.GT.pages.finance.load('energy');
    sandbox.GT.pages.finance.bind(mockRoot, dEnergy);
    assert.ok(typeof clickHandler === 'function', 'bind must attach click handler');
    await clickHandler({ target: { closest: (sel) => (sel === '[data-fm-ask-agent]' ? { dataset: {} } : null) } });
    assert.strictEqual(askedQueries.length, 1);
    assert.ok(askedQueries[0].includes('2026-06-30'), 'agent context must include active today date');
    assert.ok(askedQueries[0].includes(lang === 'ar' ? 'الطاقة' : 'Énergie'), 'agent context must include active domain');
    assert.ok(askedQueries[0].includes(lang === 'ar' ? 'صافي السيولة' : 'Trésorerie nette'), 'agent context must include cash net');

    // Verify enriched snapshots across overview, cows, energy, custom
    const ovCtx = sandbox.FarmSections.Farm.FinancialManagement.shell.buildAgentContext(dOv, 'overview');
    assert.strictEqual(ovCtx.cashNet, 110000);
    assert.strictEqual(ovCtx.status, 'succeeding');
    assert.ok(Array.isArray(ovCtx.revenueStreams) && ovCtx.revenueStreams.length === 4);
    assert.ok(ovCtx.prompt.includes(lang === 'ar' ? 'المزرعة رابحة' : 'Exploitation rentable'), 'agent prompt must include status label');
    assert.ok(ovCtx.marginPct > 80);
    const cowsData = await sandbox.GT.pages.finance.load('cows');
    const cowsCtx = sandbox.FarmSections.Farm.FinancialManagement.shell.buildAgentContext(cowsData, 'cows');
    assert.ok(cowsCtx.prompt.includes('C101') || cowsCtx.prompt.includes('vaches') || cowsCtx.prompt.includes('الأبقار'));

    // Verify Ledger tx_type filtering and custom expense/income split
    const dLedSearch = Object.assign({}, dLed, {
      txTypeFilter: 'expense',
      cost_rows: (dLed.cost_rows || []).concat([
        { id: 901, date: '2026-06-28', tx_type: 'expense', category: 'custom', custom_category: 'Transport', amount: 3500, payment_status: 'paid' },
        { id: 902, date: '2026-06-28', tx_type: 'income', category: 'custom', custom_category: 'Subvention', amount: 9000, payment_status: 'paid' },
      ]),
    });
    const hLedExp = sandbox.GT.pages.finance.view(dLedSearch).s;
    assert.ok(!hLedExp.includes('data-edit-pay='), `[${lang}] expense filter must hide milk income payment rows`);
    assert.ok(!hLedExp.includes('Subvention'), `[${lang}] expense filter must hide income custom cost row`);
    assert.ok(hLedExp.includes('Transport'), `[${lang}] expense filter must keep expense custom cost row`);

    // Verify Custom Costs context & Fallback when assistant service is unavailable
    const custCtx = sandbox.FarmSections.Farm.FinancialManagement.shell.buildAgentContext(dCust, 'ledger');
    assert.strictEqual(custCtx.domainId, 'custom');
    assert.ok(custCtx.prompt.includes(lang === 'ar' ? 'التكاليف المخصصة' : 'Coûts personnalisés'));

    sandbox.GT.askAssistant = async () => { throw new Error('service down'); };
    const origToggle = sandbox.GT.toggleAssistant;
    const origInfoDlg = sandbox.GT.infoDialog;
    sandbox.GT.toggleAssistant = undefined;
    let fallbackDlgTitle = '';
    let fallbackDlgBody = '';
    sandbox.GT.infoDialog = (title, body) => { fallbackDlgTitle = String(title); fallbackDlgBody = body && body.s ? body.s : String(body); };
    const resFallback = await sandbox.FarmSections.Farm.FinancialManagement.shell.consultAgent(dOv, 'overview');
    assert.strictEqual(resFallback.ok, false);
    assert.strictEqual(resFallback.reason, 'unavailable');
    assert.ok(fallbackDlgTitle.length > 0 && fallbackDlgBody.includes('fm-agent-fallback-ctx'));

    // Verify disabled assistant state handles gracefully
    const prevEnabled = sandbox.GT.meta.assistant_enabled;
    let toasted = '';
    const origToast = sandbox.GT.toast;
    sandbox.GT.toast = (m) => { toasted = String(m); };
    sandbox.GT.meta.assistant_enabled = false;
    const resDisabled = await sandbox.FarmSections.Farm.FinancialManagement.shell.consultAgent(dOv, 'overview');
    assert.strictEqual(resDisabled.reason, 'disabled');
    assert.ok(toasted.length > 0);
    sandbox.GT.meta.assistant_enabled = prevEnabled;
    sandbox.GT.toast = origToast;
    sandbox.GT.askAssistant = origAsk;
    sandbox.GT.toggleAssistant = origToggle;
    sandbox.GT.infoDialog = origInfoDlg;
  }

  // Verify Cost Drawer renders cleanly with partial payment input
  const dSample = await sandbox.GT.pages.finance.load();
  sandbox.FarmSections.Farm.FinancialManagement.drawer.open(dSample, { presetDomain: 'energy' });
  assert.ok(getEl('dlg').innerHTML.includes('fm-drawer-form'));
  assert.ok(getEl('dlg').innerHTML.includes('custom_category'));
  assert.ok(getEl('dlg').innerHTML.includes('fm-c-paid'));
  assert.ok(getEl('dlg').innerHTML.includes('fm-paid-wrap'));

  // Verify feed intervention ignores income transactions
  let triggeredPayload = null;
  sandbox.GT.runInterventions = (_evt, payload) => { triggeredPayload = payload; };
  sandbox.FarmSections.Farm.FinancialManagement.api.evaluateFeedIntervention({
    transactions: [
      { tx_type: 'income', category: 'feed_rebate', amount: 50000 },
      { tx_type: 'expense', category: 'feed', amount: 12000 },
    ],
    serviceTotals: { by_category: { feed: 8000 } },
    revenue: 100000,
    slot: makeEl(),
  });
  assert.strictEqual(triggeredPayload.feed_cost_share_pct, 20);

  pyWorker.kill();
})().catch(err => {
  console.error(err);
  pyWorker.kill();
  process.exit(1);
});
"""
        res = subprocess.run(
            ["node", "-e", node_script],
            env={**os.environ, "AF_ROOT": str(ROOT), "AF_TEST_DB": str(tmp_db)},
            capture_output=True,
            text=True,
        )
        self.assertEqual(res.returncode, 0, res.stderr or res.stdout)


if __name__ == "__main__":
    unittest.main()
