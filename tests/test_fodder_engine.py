"""Unit and API persistence tests for services.fodder_engine, DB, and FarmApi."""
from __future__ import annotations

import math
import tempfile
import time
import unittest
from datetime import date, timedelta
from pathlib import Path

from backend.core.db import DB
from services import fodder_engine as fe
from backend.api import FarmApi


class FodderEngineTests(unittest.TestCase):
    def setUp(self) -> None:
        self.ref = date(2026, 3, 1)
        self.settings = fe.default_settings(self.ref)
        self.feeds = [dict(f) for f in fe.DEFAULT_FEEDS]
        self.rations = fe.default_rations()
        self.limits = fe.DEFAULT_LIMITS

    def _base_state(self, **overrides):
        st = {
            "settings": dict(self.settings),
            "feeds": [dict(f) for f in self.feeds],
            "rations": [list(r) for r in self.rations],
            "limits": {p: dict(v) for p, v in self.limits.items()},
            "cows": [],
            "calves": [],
            "plots": [],
            "suppliers": [],
            "supply_lines": [],
            "dismissed_alerts": [],
        }
        st.update(overrides)
        return st

    def test_stage_transitions_and_heifer_no_last_calving(self) -> None:
        # Cow with last calving 10 days ago and no AI -> HIGH (0), later DECLINING (1), then DRY (2)
        c_open = fe.kc({"last_calving": "2026-02-19", "ai_date": None, "count": 2}, 283, 365)
        d0 = fe.parse_day(self.ref)
        assert d0 is not None
        self.assertEqual(fe.stage(c_open, d0, 60, 140, 365), 0)
        self.assertEqual(fe.stage(c_open, d0 + 150, 60, 140, 365), 1)
        self.assertEqual(fe.stage(c_open, d0 + 310, 60, 140, 365), 2)

        # If exp <= last calving, exp falls back to last + cycle
        c_bad_ai = fe.kc({"last_calving": "2026-02-19", "ai_date": "2025-01-01", "count": 1}, 283, 365)
        self.assertEqual(c_bad_ai["exp"], c_bad_ai["last"] + 365)

        # Future-calving heifer: no last calving, AI 2025-07-01 -> exp = AI + 283 = 2026-04-10
        heifer = fe.kc({"last_calving": None, "ai_date": "2025-07-01", "count": 1}, 283, 365)
        exp_d = heifer["exp"]
        assert exp_d is not None
        self.assertIsNone(fe.stage(heifer, exp_d - 61, 60, 140, 365))
        self.assertEqual(fe.stage(heifer, exp_d - 60, 60, 140, 365), 2)
        self.assertEqual(fe.stage(heifer, exp_d, 60, 140, 365), 0)

    def test_phase_1_per_feed_day_limits(self) -> None:
        # Single newborn calf (age 0 on ref_date), horizon 90 days, forecast_births off
        st = self._base_state(
            settings={**self.settings, "horizon_days": 90, "forecast_births": 0},
            calves=[{"label": "C1", "birth_date": self.ref.isoformat(), "count": 1, "sex": "M"}],
        )
        res = fe.calc(st["settings"], st["cows"], st["calves"], st["rations"], st["limits"], len(st["feeds"]))
        # Feed 3 (maize silage): 1 kg/d capped at 50d -> 50 kg
        self.assertAlmostEqual(res["need"][3][3], 50.0, places=6)
        # Feed 8 (molasses): 0.1 kg/d capped at 60d -> 6 kg
        self.assertAlmostEqual(res["need"][3][8], 6.0, places=6)
        # Feed 10 (hay): 0.5 kg/d capped at 60d -> 30 kg
        self.assertAlmostEqual(res["need"][3][10], 30.0, places=6)
        # Feed 12 (VL18): 1.5 kg/d capped at 50d -> 75 kg
        self.assertAlmostEqual(res["need"][3][12], 75.0, places=6)
        # Feed 16 (milk): 6 L/d capped at 90d -> 540 L
        self.assertAlmostEqual(res["need"][3][16], 540.0, places=6)
        # Feed 22 (CMV calf): no limit -> 0.056 * 90 = 5.04 kg
        self.assertAlmostEqual(res["need"][3][22], 0.056 * 90, places=6)

    def test_birth_forecast_and_kept_pct(self) -> None:
        # Heifer calving on ref + 100d, calves_kept_pct = 50%
        ai_d = self.ref + timedelta(days=100 - 283)
        st = self._base_state(
            settings={**self.settings, "horizon_days": 200, "calves_kept_pct": 50.0, "forecast_births": 1},
            cows=[{"label": "H1", "count": 2, "last_calving": None, "ai_date": ai_d.isoformat()}],
        )
        res = fe.calc(st["settings"], st["cows"], st["calves"], st["rations"], st["limits"], len(st["feeds"]))
        # 2 cows * 50% = 1 kept calf born on t=100; from t=100..199 is 100 days (90d in phase 0 + 10d in phase 1)
        self.assertAlmostEqual(res["heads"][3], 90.0, places=6)
        self.assertAlmostEqual(res["heads"][4], 10.0, places=6)

    def test_harvest_arrival_runout_and_dm_extra_ha(self) -> None:
        # 1 dry cow eating feed 2 (straw: 10 kg/day, 20 kg/unit). Horizon 30d => 300 kg need.
        # Stock = 5 units = 100 kg (enough for 10 days -> runs out on t=10 unless harvest arrives).
        # Plot 1: past harvest -> ignored from own production (assumed in stock).
        # Plot 2: future harvest at ref + 15d -> 1 ha * 1 t/ha * 0.9 = 900 kg -> still gaps at t=10!
        feeds = [dict(f) for f in self.feeds]
        feeds[2]["stock_units"] = 5.0
        st = self._base_state(
            settings={**self.settings, "horizon_days": 30, "forecast_births": 0},
            cows=[{"label": "D1", "count": 1, "last_calving": None, "ai_date": (self.ref + timedelta(days=40 - 283)).isoformat()}],
            feeds=feeds,
            plots=[
                {"label": "PastStraw", "crop_feed_idx": 2, "area_ha": 10.0, "sowing_date": "2025-10-01", "harvest_date": "2026-02-01", "yield_fresh_t_ha": 5.0, "yield_dm_t_ha": 4.5, "storage_loss_pct": 0.0},
                {"label": "FutStraw", "crop_feed_idx": 2, "area_ha": 1.0, "sowing_date": "2025-11-01", "harvest_date": (self.ref + timedelta(days=15)).isoformat(), "yield_fresh_t_ha": 0.15, "yield_dm_t_ha": 0.135, "storage_loss_pct": 10.0},
            ],
        )
        out = fe.compute_all(st)
        ev2 = out["feed_eval"][2]
        self.assertAlmostEqual(ev2["need_kg"], 300.0, places=6)
        self.assertAlmostEqual(ev2["own_units"] * 20.0, 135.0, places=6)
        # Stock 100 kg runs out on t=10 (cumulative 110 > 100) before day 15 harvest arrives
        self.assertEqual(ev2["runout_day"], 10)
        # Deficit = 300 - 100 - 135 = 65 kg -> buy ceil(65/20) = 4 units
        self.assertEqual(ev2["to_buy_units"], 4)
        # Gap alert generated
        self.assertTrue(any(a["k"] == "gap2" and a["l"] == "ko" for a in out["alerts"]))
        # DM table extra_ha uses mean net yield across matching plots (mean of 5000 and 135? mean of total_kg/total_ha!)
        dm2 = next(r for r in out["dm_table"] if r["i"] == 2)
        expected_mean_yield = (10 * 5000 + 1 * 135) / 11.0
        self.assertAlmostEqual(dm2["extra_ha"], 65.0 / expected_mean_yield, places=6)

    def test_calf_measured_gmq_and_male_sale_optimum(self) -> None:
        # 2 cohorts: M1 underweight (lagging < 85% target GMQ) and F1
        # Birth 120d before ref; theoretical weight at 120d = 40 + 90*0.75 + 30*0.8 = 131.5 kg.
        # Measured weight 80 kg => gain 40 kg in 120d => GMQ = 333 g/d (< 85% of 762.5 g/d)
        b_iso = (self.ref - timedelta(days=120)).isoformat()
        st = self._base_state(
            calves=[
                {"label": "M1", "birth_date": b_iso, "count": 4, "sex": "M", "measured_weight": 80.0},
                {"label": "F1", "birth_date": b_iso, "count": 3, "sex": "F", "measured_weight": 135.0},
            ]
        )
        out = fe.compute_all(st)
        ce = {e["id"]: e for e in out["calves_eval"]["ce"]}
        self.assertAlmostEqual(ce["M1"]["gmq"], 40.0 / 120.0 * 1000.0, places=4)
        self.assertGreaterEqual(ce["M1"]["best"], 120)
        # Check target weight cap respected (or upper bound 599)
        self.assertLessEqual(ce["M1"]["best"], 599)
        # Lagging growth alert for M1, sale alert only for M1 (never F1)
        keys = {a["k"] for a in out["alerts"]}
        self.assertIn("gmM1", keys)
        self.assertNotIn("saleF1", keys)
        self.assertEqual(len(out["calves_eval"]["sc_rows"]), 4)
        self.assertEqual(len(out["calves_eval"]["sc2_rows"]), 1)

    def test_two_suppliers_split_due_dates_and_unallocated(self) -> None:
        # Feed 4 (VL22%): 1 cow eating 5 kg/d * 30d = 150 kg needed, 0 stock, 0 farm => 150 kg purchase
        st = self._base_state(
            settings={**self.settings, "horizon_days": 30, "forecast_births": 0},
            cows=[{"label": "C1", "count": 1, "last_calving": (self.ref - timedelta(days=10)).isoformat(), "ai_date": None}],
            suppliers=[
                {"id": 1, "name": "SupA", "phone": "", "payment_term_days": 10, "note": ""},
                {"id": 2, "name": "SupB", "phone": "", "payment_term_days": 30, "note": ""},
            ],
            supply_lines=[
                {"id": 10, "supplier_id": 1, "feed_idx": 4, "share_pct": 60.0, "agreed_price_per_kg": 54.0, "delivered_units": 1.0, "delivery_date": "2026-02-01", "paid_amount": 1000.0},
                {"id": 11, "supplier_id": 2, "feed_idx": 4, "share_pct": 25.0, "agreed_price_per_kg": 55.0, "delivered_units": 1.0, "delivery_date": "2026-02-05", "paid_amount": 0.0},
            ],
        )
        out = fe.compute_all(st)
        sup_calc = out["suppliers_calc"]
        # SupA due 2026-02-11 (< ref 2026-03-01 -> overdue ko), balance = 100*54 - 1000 = 4400
        self.assertEqual(sup_calc["sup"][1]["due_iso"], "2026-02-11")
        self.assertAlmostEqual(sup_calc["sup"][1]["bal"], 4400.0, places=6)
        # SupB due 2026-03-07 (ref + 6d <= 7 -> wa), balance = 100*55 = 5500
        self.assertEqual(sup_calc["sup"][2]["due_iso"], "2026-03-07")
        self.assertAlmostEqual(sup_calc["sup"][2]["bal"], 5500.0, places=6)
        # Unallocated for feed 4: 15% of 150 kg = 22.5 kg
        un4 = next(u for u in sup_calc["un"] if u["i"] == 4)
        self.assertAlmostEqual(un4["pct"], 85.0, places=6)
        self.assertAlmostEqual(un4["rest"], 22.5, places=6)
        alerts = {a["k"]: a for a in out["alerts"]}
        self.assertEqual(alerts["sb1"]["l"], "ko")
        self.assertEqual(alerts["sb2"]["l"], "wa")
        self.assertIn("un4", alerts)

    def test_milk_balance_and_actual_comparison(self) -> None:
        # 1 HIGH cow + 1 newborn calf (drinks 6 L/day); 30 days horizon
        feeds = [dict(f) for f in self.feeds]
        feeds[4]["actual_consumed_units"] = 2.0  # 200 kg vs theoretical 150 kg (+33.3%)
        st = self._base_state(
            settings={
                **self.settings,
                "horizon_days": 30,
                "forecast_births": 0,
                "actual_period_start": self.ref.isoformat(),
                "actual_period_end": (self.ref + timedelta(days=29)).isoformat(),
                "milk_actual_period_l": 800.0,
            },
            cows=[{"label": "C1", "count": 1, "last_calving": (self.ref - timedelta(days=10)).isoformat(), "ai_date": None}],
            calves=[{"label": "B1", "birth_date": self.ref.isoformat(), "count": 1, "sex": "M"}],
            feeds=feeds,
        )
        out = fe.compute_all(st)
        m1 = out["milk"]["m1"]
        # 30 days * 28 L = 840 L production; 30 * 6 = 180 L calf milk; 660 L sold
        self.assertAlmostEqual(m1["p"], 840.0, places=6)
        self.assertAlmostEqual(m1["cvl"], 180.0, places=6)
        self.assertAlmostEqual(m1["sold"], 660.0, places=6)
        # Feed cost excludes milk row (idx 16)
        total_with_milk = out["kpis"]["total_cost"]
        self.assertAlmostEqual(m1["c"], total_with_milk - 180.0 * feeds[16]["price_per_kg"], places=6)
        # Actual comparison row for feed 4: +33.3% -> bad
        act4 = next(r for r in out["actual"]["rows"] if r["i"] == 4)
        self.assertTrue(act4["bad"])
        self.assertEqual(act4["status"], "over")
        self.assertAlmostEqual(act4["p"], (200.0 - 150.0) / 150.0 * 100.0, places=4)

    def test_db_persistence_api_cache_and_herd_seed(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db = DB(Path(tmp) / "test.db")
            try:
                api = FarmApi(db, frontend="test")
                # Real farms start with empty fodder cows/calves/plots/suppliers, but 23 seeded feeds & default rations
                st0 = api.fodder_state()
                self.assertEqual(len(st0["state"]["feeds"]), 23)
                self.assertEqual(len(st0["state"]["cows"]), 0)
                self.assertAlmostEqual(st0["state"]["rations"][0][0], 18.0, places=6)

                # Seed real herd records into main tables and test fodder_seed_from_herd
                db.insert("cows", {"number": "C100", "last_calving": "2026-01-10", "ia1": "2026-03-01"})
                db.insert("heifers", {"number": "H200", "birth": "2024-05-01", "ia1": "2026-02-01"})
                db.insert("heifers", {"number": "H201", "birth": "2025-06-01"})
                db.insert("calves", {"number": "K300", "sex": "Mâle", "birth": "2026-02-20"})
                seeded = api.fodder_seed_from_herd()
                self.assertEqual(len(seeded["state"]["cows"]), 2)  # C100 + inseminated H200
                self.assertEqual(len(seeded["state"]["calves"]), 2)  # H201 + K300

                # Test alert dismissal persists across cache invalidation
                alerts_before = seeded["results"]["alerts"]
                self.assertTrue(len(alerts_before) > 0)
                first_key = alerts_before[0]["k"]
                after_dismiss = api.fodder_dismiss_alert(first_key)
                self.assertFalse(any(a["k"] == first_key for a in after_dismiss["results"]["alerts"]))

                # Test optional demo seed
                demo_res = api.fodder_seed_demo()
                self.assertEqual(len(demo_res["state"]["cows"]), 24)
                self.assertEqual(len(demo_res["state"]["plots"]), 4)
                self.assertEqual(len(demo_res["state"]["suppliers"]), 3)
            finally:
                db.con.close()

    def test_performance_250_cow_groups(self) -> None:
        cows = []
        for i in range(250):
            c_d = self.ref - timedelta(days=5 + (i % 60) * 5)
            a_d = c_d + timedelta(days=65 + (i % 10) * 4)
            cows.append({"label": f"G{i}", "count": 2, "last_calving": c_d.isoformat(), "ai_date": a_d.isoformat()})
        st = self._base_state(cows=cows)
        t0 = time.perf_counter()
        out = fe.compute_all(st)
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        self.assertGreater(out["kpis"]["heads_today"], 400)
        self.assertLess(elapsed_ms, 200.0)


if __name__ == "__main__":
    unittest.main()
