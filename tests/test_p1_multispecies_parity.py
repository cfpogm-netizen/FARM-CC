"""Regression tests for P1 Multi-Species Parity (Assistant, Diagnosis, Worker Sync) and Warehouse Suppliers fix."""
from __future__ import annotations

import gc
import re
import sqlite3
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

from asstant.custom_training import collect_farm_variables
from asstant.farm_actions.alerts import get_urgent_alerts
from asstant.farm_actions.diagnosis import (
    _detect_species,
    confirm_diagnosis,
    diagnose_disease,
)
from asstant.farm_actions.farm_report import get_farm_report
from asstant.farm_actions.printable_report import generate_printable_report
from asstant.farm_query_engine.health import _query_health
from asstant.farm_query_engine.herd import _query_alerts, _query_herd
from asstant.mobile_adapter import _parse_nav_target, adapt_assistant_response, build_mobile_full_report
from backend.core.db import DB
from backend.api import FarmApi, _health_engine

TODAY = date.today()


class TestP1MultiSpeciesParity(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory(prefix="test_p1_")
        self.tmp_path = Path(self.tmp.name)
        self.db = DB(self.tmp_path / "animals_farm.db")
        self.api = FarmApi(self.db)

        # Enable non-cattle species
        for sp in ("sheep", "chicken", "turkey", "pigeons", "camels", "fish"):
            self.api.call("toggle_animal_type", [sp, True])

        # Cattle baseline
        self.cow_id = self.db.insert("cows", {"number": "101", "last_calving": "2026-02-01"})

        # Habitats & non-cattle animals
        shp_pen = self.api.call("save_habitat", [{
            "animal_type_code": "sheep", "code": "S1", "name": "Bergerie 1", "capacity": 40,
        }])["data"]["id"]
        self.shp_pen = shp_pen
        self.ewe_active_id = self.api.call("save_species_animal", [{
            "animal_type_code": "sheep", "tag_or_batch": "OV-10", "name": "Brebis 10",
            "pen_id": shp_pen, "count": 5, "status": "active",
        }])["data"]["id"]
        self.ewe_sick_id = self.api.call("save_species_animal", [{
            "animal_type_code": "sheep", "tag_or_batch": "OV-99", "name": "Brebis 99",
            "pen_id": shp_pen, "count": 1, "status": "sick",
        }])["data"]["id"]

        chk_pen = self.api.call("save_habitat", [{
            "animal_type_code": "chicken", "code": "C1", "name": "Poulailler 1", "capacity": 200,
        }])["data"]["id"]
        self.chk_id = self.api.call("save_species_animal", [{
            "animal_type_code": "chicken", "tag_or_batch": "CHK-A", "pen_id": chk_pen,
            "count": 80, "status": "active",
        }])["data"]["id"]

        # Active withdrawal on OV-10 until TODAY + 4 days
        self.wd_until = (TODAY + timedelta(days=4)).isoformat()
        self.db.con.execute(
            "INSERT INTO species_health_logs("
            "animal_type_code, animal_ref_id, pen_id, event_type, event_date, title, withdrawal_until"
            ") VALUES('sheep', ?, ?, 'treatment', ?, 'Antibio Ovins', ?)",
            (self.ewe_active_id, shp_pen, TODAY.isoformat(), self.wd_until),
        )

        # Species insemination alert (>= 3 unclosed IAs)
        self.db.con.execute(
            "INSERT INTO species_inseminations(animal_type_code, animal_id, event_date, straw_serial, is_fertile) "
            "VALUES('sheep', ?, ?, 'STR-1', 0),('sheep', ?, ?, 'STR-2', 0),('sheep', ?, ?, 'STR-3', 0)",
            (
                self.ewe_active_id, (TODAY - timedelta(days=50)).isoformat(),
                self.ewe_active_id, (TODAY - timedelta(days=25)).isoformat(),
                self.ewe_active_id, (TODAY - timedelta(days=5)).isoformat(),
            ),
        )

        # Recent species production
        self.db.con.execute(
            "INSERT INTO species_production_logs("
            "animal_type_code, pen_id, log_date, metric_type, quantity, unit, revenue_amount"
            ") VALUES('chicken', ?, ?, 'eggs', 120, 'eggs', 2400)",
            (chk_pen, (TODAY - timedelta(days=2)).isoformat()),
        )

        # Crops + Harvest
        crop_type = self.db.con.execute("SELECT code FROM crop_types LIMIT 1").fetchone()
        self.db.con.execute(
            "INSERT INTO crop_cultivations(crop_type_code, field_name, area_ha, status) "
            "VALUES(?, 'Parcelle Nord', 3.5, 'active')",
            (crop_type["code"],),
        )
        cult_id = self.db.con.execute("SELECT last_insert_rowid()").fetchone()[0]
        self.db.con.execute(
            "INSERT INTO crop_harvests(cultivation_id, crop_type_code, batch_id, harvest_date, net_yield_kg) "
            "VALUES(?, ?, 'BATCH-NR-1', ?, 450)",
            (cult_id, crop_type["code"], (TODAY - timedelta(days=3)).isoformat()),
        )

        # Warehouse items: low-stock vet med + normal feed
        self.api.call("save_warehouse_item", [{
            "name": "Amoxicilline Vet", "category": "medicine",
            "quantity": 2, "min_stock_threshold": 5, "unit_cost": 500, "unit": "flacons",
        }])
        self.api.call("save_warehouse_item", [{
            "name": "Orge concassée", "category": "feed",
            "quantity": 100, "min_stock_threshold": 20, "unit_cost": 40, "unit": "kg",
        }])
        self.db.con.commit()

    def tearDown(self) -> None:
        self.api.heartbeat.stop()
        self.db.con.close()
        self.tmp.cleanup()
        gc.collect()

    # ------------------------------------------------- Item 1: Assistant Queries & Reports
    def test_assistant_multispecies_queries_reports_training_and_mobile(self) -> None:
        win = {
            "code": "last_30_days", "start_iso": (TODAY - timedelta(days=30)).isoformat(),
            "end_iso": TODAY.isoformat(), "prev_start_iso": (TODAY - timedelta(days=60)).isoformat(),
            "prev_end_iso": (TODAY - timedelta(days=31)).isoformat(), "days": 30, "label": "30j",
        }

        # Herd query: sheep list & species profile lookup
        hq_list = _query_herd(self.db, TODAY, "fr", {"operation": "list", "filters": {"animal_kind": "sheep"}}, win)
        self.assertEqual(hq_list["data"]["species_code"], "sheep")
        self.assertTrue(any("OV-10" in r for r in hq_list["data"]["tables"][0]["rows"]))
        hq_one = _query_herd(self.db, TODAY, "fr", {"operation": "profile", "filters": {"cow_id": "OV-10"}}, win)
        self.assertEqual(hq_one["data"]["species_code"], "sheep")
        self.assertEqual(hq_one["data"]["tag_or_batch"], "OV-10")

        # Alerts query + action
        aq = _query_alerts(self.db, TODAY, "fr", {"operation": "list", "filters": {}}, win)
        self.assertGreaterEqual(len(aq["data"]["withdrawals"]), 1)
        self.assertGreaterEqual(len(aq["data"]["species_withdrawals"]), 1)
        self.assertGreaterEqual(len(aq["data"]["low_stock_items"]), 1)
        _, ua = get_urgent_alerts({}, {}, {"db": self.db, "today": TODAY, "lang": "fr"})
        self.assertGreaterEqual(len(ua["species_withdrawals"]), 1)
        self.assertGreaterEqual(len(ua["low_stock_items"]), 1)

        # Health query merges sick sheep & withdrawals
        hlq = _query_health(self.db, TODAY, "fr", {"operation": "list", "filters": {}}, win)
        self.assertGreaterEqual(hlq["data"]["sick_count"], 1)
        self.assertGreaterEqual(len(hlq["data"]["withdrawals"]), 1)
        self.assertGreaterEqual(len(hlq["data"]["species_withdrawals"]), 1)

        # Farm report + printable report
        _, rep = get_farm_report({}, {}, {"db": self.db, "today": TODAY, "lang": "fr"})
        self.assertGreaterEqual(rep["species_animals_count"], 86)  # 5 + 1 + 80
        self.assertEqual(rep["crops_active_count"], 1)
        self.assertAlmostEqual(rep["warehouse_total_value"], 5000.0)
        _, pr = generate_printable_report({}, {}, {"db": self.db, "today": TODAY, "lang": "fr"})
        self.assertGreaterEqual(pr["species_animals_count"], 86)

        # Custom training variables
        vars_map = collect_farm_variables(self.db, today=TODAY)
        self.assertGreaterEqual(vars_map["species_animals_count"], 86.0)
        self.assertGreaterEqual(vars_map["species_sick_count"], 1.0)
        self.assertEqual(vars_map["crops_active_count"], 1.0)
        self.assertEqual(vars_map["crops_harvested_30d_kg"], 450.0)
        self.assertEqual(vars_map["warehouse_low_stock_count"], 1.0)
        self.assertAlmostEqual(vars_map["warehouse_total_value"], 5000.0)

        # Mobile adapter full reports + nav targets
        self.assertEqual(_parse_nav_target("#/species/sheep/42"), ("herd", {"species": "sheep"}))
        self.assertEqual(_parse_nav_target("#/warehouse"), ("overview", {}))
        self.assertEqual(_parse_nav_target("#/crops"), ("overview", {}))

        mob_herd = build_mobile_full_report("herd", {}, db=self.db, today=TODAY, lang="fr")
        self.assertTrue(any("Autres espèces" in f["label"] for f in mob_herd["card"]["fields"]))
        mob_health = build_mobile_full_report("health", {}, db=self.db, today=TODAY, lang="fr")
        self.assertGreaterEqual(len(mob_health["tables"]), 3)
        self.assertTrue(mob_health["tables"][2]["rows"])
        adapted = adapt_assistant_response(
            {"reply": "Alertes", "data": ua},
            action_id="get_urgent_alerts",
            context={"db": self.db, "today": TODAY, "client_type": "mobile"},
            lang="fr",
        )
        self.assertTrue(adapted["data"]["card"]["fields"])

    # ------------------------------------------------- Item 2: Diagnosis Species & Health Logging
    def test_diagnosis_species_detection_and_non_cattle_logging(self) -> None:
        self.assertEqual(_detect_species("mon chameau tousse et a de la fièvre"), "camels")
        self.assertEqual(_detect_species("سمك مريض في الحوض"), "fish")
        self.assertEqual(_detect_species("my turkey is sneezing"), "turkey")
        self.assertEqual(_detect_species("حمام مريض"), "pigeons")

        # Fish is never misrouted to cow
        _, fish_diag = diagnose_disease(
            {}, {}, {"message": "fish has fin rot in pond", "lang": "en", "db": self.db, "today": TODAY}
        )
        self.assertEqual(fish_diag["species"], "fish")
        self.assertEqual(fish_diag["state"], "no_match")

        # Non-cattle confirm logs into species_health_logs + preserves species
        _, shp_conf = confirm_diagnosis(
            {"tag": "OV-10"},
            {},
            {
                "message": "mon mouton a la clavelée (sheep pox)",
                "lang": "fr",
                "db": self.db,
                "today": TODAY,
                "health_db_path": self.tmp_path / "kb.db",
                "health_models_dir": self.tmp_path / "models",
            },
        )
        self.assertEqual(shp_conf["state"], "confirmed", shp_conf)
        self.assertEqual(shp_conf["species"], "sheep")
        self.assertIsNotNone(shp_conf["species_health_log_id"])
        row = self.db.con.execute(
            "SELECT animal_type_code, animal_ref_id, event_type FROM species_health_logs WHERE id=?",
            (shp_conf["species_health_log_id"],),
        ).fetchone()
        self.assertEqual(dict(row), {
            "animal_type_code": "sheep",
            "animal_ref_id": self.ewe_active_id,
            "event_type": "disease",
        })

        # health_case API preserves turkey/sheep and logs to species_health_logs
        he = _health_engine()
        saved_paths = (he._DEFAULT_DB, he._DEFAULT_MODELS_DIR)
        he._DEFAULT_DB = self.tmp_path / "api_kb.db"
        he._DEFAULT_MODELS_DIR = self.tmp_path / "api_models"
        try:
            sheep_kb = he.list_kb(species="sheep", limit=1)[0]
            hc = self.api.call("health_case", [{
                "species": "sheep",
                "disease_id": sheep_kb.id,
                "animal_id": self.ewe_active_id,
                "date": TODAY.isoformat(),
            }])
            self.assertTrue(hc["ok"], hc)
            self.assertEqual(hc["data"]["species"], "sheep")
            self.assertIsNotNone(hc["data"]["species_health_log_id"])
            self.assertIsNone(hc["data"]["event_id"])
        finally:
            he._DEFAULT_DB, he._DEFAULT_MODELS_DIR = saved_paths

    # ------------------------------------------------- Item 3: Worker Tasks & Offline Sync
    def test_worker_multispecies_and_offline_client_timestamp_sync(self) -> None:
        # herd(kind) supports non-cattle
        sheep_list = self.api.call("herd", ["sheep"])["data"]
        self.assertTrue(any(a["number"] == "OV-10" for a in sheep_list))

        # Worker registration & special task targeting sheep
        self.db.upsert_worker(device_id="tab-1", device_name="Tablet A", user_name="Karim")
        tid = self.api.call("add_special_task", [{
            "worker_device_id": "tab-1",
            "title_fr": "Peser brebis OV-10",
            "animal_type": "sheep",
            "animal_id": self.ewe_active_id,
        }])["data"]
        stasks = self.db.worker_special_tasks("tab-1")
        created = next(t for t in stasks if t["id"] == tid)
        self.assertEqual(created["pen_id"], self.shp_pen)
        self.assertEqual(created["items"][0]["kind"], "sheep")
        self.assertEqual(created["items"][0]["animal_number"], "OV-10")

        # worker_jobs exposes species_animals with withdrawal blocking
        jobs = self.db.worker_jobs()
        milk_job = next(j for j in jobs if j["code"] == "milk")
        sp_map = {s["tag_or_batch"]: s for s in milk_job["species_animals"]}
        self.assertEqual(sp_map["OV-10"]["allowed"], 0)
        self.assertEqual(sp_map["CHK-A"]["allowed"], 1)

        # Offline sync with historical client_timestamp applies log_date from client, not server now
        offline_ts = "2026-05-03T07:45:00Z"
        res_sync = self.db.apply_worker_sync(
            "tab-1",
            "job_log",
            {
                "job_code": "species_production",
                "entries": [
                    {"animal_type_code": "chicken", "tag_or_batch": "CHK-A", "metric_type": "eggs", "quantity": 65, "unit": "eggs"},
                    {"animal_type_code": "sheep", "tag_or_batch": "OV-10", "metric_type": "milk", "quantity": 2.5, "unit": "L"},
                ],
            },
            client_item_id="outbox-sp-1",
            client_timestamp=offline_ts,
        )
        self.assertTrue(res_sync["applied"])
        # CHK-A logged with historical client date 2026-05-03
        egg_row = self.db.con.execute(
            "SELECT log_date, quantity FROM species_production_logs "
            "WHERE animal_type_code='chicken' AND lot_or_batch='CHK-A' ORDER BY id DESC LIMIT 1"
        ).fetchone()
        self.assertEqual(egg_row["log_date"], "2026-05-03")
        self.assertAlmostEqual(egg_row["quantity"], 65.0)
        # OV-10 was under active withdrawal -> blocked from food production log
        ov_count = self.db.con.execute(
            "SELECT COUNT(*) FROM species_production_logs WHERE lot_or_batch='OV-10'"
        ).fetchone()[0]
        self.assertEqual(ov_count, 0)

        # Special item done with offline client_timestamp preserves done_at
        item_id = created["items"][0]["id"]
        done_ts = "2026-05-04T10:15:00Z"
        self.db.apply_worker_sync(
            "tab-1",
            "field_log",
            {"kind": "special_item", "task_id": tid, "item_id": item_id, "done": True},
            client_item_id="outbox-done-1",
            client_timestamp=done_ts,
        )
        t_after = next(t for t in self.db.worker_special_tasks("tab-1") if t["id"] == tid)
        self.assertEqual(t_after["status"], "done")
        self.assertTrue(t_after["done_at"].startswith("2026-05-04"))

    # ------------------------------------------------- PS Fix: warehouse.js suppliers guard
    def test_warehouse_suppliers_no_unguarded_add_item_onclick(self) -> None:
        js = Path(__file__).resolve().parents[1] / "frontend" / "sections" / "farm" / "warehouse.js"
        txt = js.read_text(encoding="utf-8")
        self.assertIn("if (addItemBtn) addItemBtn.onclick", txt)
        self.assertIsNone(re.search(r"\$\(\s*'\[data-add-item\]'\s*,\s*root\s*\)\.onclick\s*=", txt))


if __name__ == "__main__":
    unittest.main()
