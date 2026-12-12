"""Tests for P2 Workflow & Lego Rule Hardening (backward-compatible & non-destructive)."""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

SERVER_DIR = Path(__file__).resolve().parent.parent
if str(SERVER_DIR) not in sys.path:
    sys.path.insert(0, str(SERVER_DIR))

from backend.core.db import DB  # noqa: E402
from services import farm_expansion as fe  # noqa: E402
from backend.api import FarmApi  # noqa: E402


class TestP2Hardening(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory(prefix="test_p2_")
        self.tmp_path = Path(self.tmp.name)
        self.db_path = self.tmp_path / "animals_farm.db"
        self.db = DB(self.db_path)
        self.api = FarmApi(self.db, frontend="test")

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

    def _create_species(self, code: str = "goats", template: str = "sheep_breeding") -> None:
        self._ok(self.api.call("save_animal_type", [{
            "code": code,
            "name_fr": code.title(),
            "name_ar": code,
            "icon": "sheep",
            "enabled": True,
            "habitat_type": "pen",
            "template_key": template,
        }]))

    # ------------------------------------------------------------------ 1. Production formulas, editing & canonical keys
    def test_production_recalc_unit_weight_and_canonical_keys(self):
        self._create_species("hens_p2", "poultry_layers")
        self._ok(self.api.call("save_species_settings", ["hens_p2", {
            "production": {
                "enabled_types": ["eggs", "other"],
                "type_prefs": {
                    "eggs": {
                        "calculation_method": "unit_weight",
                        "unit": "plateau",
                        "unit_weight": 1.8,
                        "default_price": 12.0,
                    },
                },
                "custom_types": [
                    {"key": "manure_bag", "label_fr": "Fumier ensaché", "label_ar": "سماد", "unit": "sac", "calculation_method": "manual", "default_price": 25.0},
                ],
            },
        }]))

        # Server-side rejects disabled or unknown production types
        err_res = self.api.call("save_species_production", [{
            "animal_type_code": "hens_p2",
            "log_date": "2026-04-01",
            "metric_type": "wool",
            "quantity": 10,
            "unit": "kg",
        }])
        self.assertFalse(err_res.get("ok"))

        # Create initial auto-calculated log: 10 * 1.8 = 18.0 kg * 12 = 216.00
        created = self._ok(self.api.call("save_species_production", [{
            "animal_type_code": "hens_p2",
            "log_date": "2026-04-01",
            "metric_type": "Œufs",
            "quantity": 10,
            "unit": "plateau",
            "calculation_method": "unit_weight",
            "unit_weight": 1.8,
            "unit_price": 12.0,
            "disposition": "sold",
        }]))
        self.assertEqual(created["metric_key"], "eggs")
        self.assertEqual(created["metric_type"], "Œufs")
        self.assertAlmostEqual(created["computed_value"], 18.0, places=2)
        self.assertAlmostEqual(created["revenue_amount"], 216.0, places=2)
        self.assertEqual(created["revenue_pinned"], 0)

        # Edit quantity & unit_price while stale revenue_amount=216.0 is passed -> auto recalculates
        edited = self._ok(self.api.call("save_species_production", [{
            "id": created["id"],
            "animal_type_code": "hens_p2",
            "log_date": "2026-04-01",
            "metric_type": "Œufs",
            "metric_key": "eggs",
            "quantity": 15,
            "unit": "plateau",
            "calculation_method": "unit_weight",
            "unit_weight": 1.8,
            "unit_price": 10.0,
            "revenue_amount": 216.0,
            "disposition": "sold",
        }]))
        self.assertAlmostEqual(edited["computed_value"], 27.0, places=2)
        self.assertAlmostEqual(edited["revenue_amount"], 270.0, places=2)
        self.assertEqual(edited["revenue_pinned"], 0)

        # Clear unit_weight to None explicitly -> persists NULL instead of re-injecting 1.8
        cleared_uw = self._ok(self.api.call("save_species_production", [{
            "id": created["id"],
            "animal_type_code": "hens_p2",
            "log_date": "2026-04-01",
            "metric_type": "Œufs",
            "metric_key": "eggs",
            "quantity": 15,
            "unit": "plateau",
            "calculation_method": "manual",
            "unit_weight": None,
            "unit_price": 10.0,
            "disposition": "sold",
        }]))
        self.assertIsNone(cleared_uw["unit_weight"])
        self.assertIsNone(cleared_uw["computed_value"])
        self.assertAlmostEqual(cleared_uw["revenue_amount"], 150.0, places=2)

        # Explicit revenue override pins revenue so later quantity edit preserves override unless unpinned
        pinned = self._ok(self.api.call("save_species_production", [{
            "id": created["id"],
            "animal_type_code": "hens_p2",
            "log_date": "2026-04-01",
            "metric_type": "Œufs",
            "metric_key": "eggs",
            "quantity": 15,
            "unit": "plateau",
            "calculation_method": "manual",
            "unit_weight": None,
            "unit_price": 10.0,
            "revenue_amount": 199.5,
            "revenue_pinned": True,
            "disposition": "sold",
        }]))
        self.assertEqual(pinned["revenue_pinned"], 1)
        self.assertAlmostEqual(pinned["revenue_amount"], 199.5, places=2)

        pinned_reedit = self._ok(self.api.call("save_species_production", [{
            "id": created["id"],
            "animal_type_code": "hens_p2",
            "log_date": "2026-04-01",
            "metric_type": "Œufs",
            "metric_key": "eggs",
            "quantity": 20,
            "unit": "plateau",
            "calculation_method": "manual",
            "unit_weight": None,
            "unit_price": 10.0,
            "revenue_amount": 199.5,
            "disposition": "sold",
        }]))
        self.assertEqual(pinned_reedit["revenue_pinned"], 1)
        self.assertAlmostEqual(pinned_reedit["revenue_amount"], 199.5, places=2)

        unpinned = self._ok(self.api.call("save_species_production", [{
            "id": created["id"],
            "animal_type_code": "hens_p2",
            "log_date": "2026-04-01",
            "metric_type": "Œufs",
            "metric_key": "eggs",
            "quantity": 20,
            "unit": "plateau",
            "calculation_method": "manual",
            "unit_weight": None,
            "unit_price": 10.0,
            "revenue_amount": 199.5,
            "revenue_pinned": False,
            "disposition": "sold",
        }]))
        self.assertEqual(unpinned["revenue_pinned"], 0)
        self.assertAlmostEqual(unpinned["revenue_amount"], 200.0, places=2)

        # Custom production type stores canonical metric_key
        custom_log = self._ok(self.api.call("save_species_production", [{
            "animal_type_code": "hens_p2",
            "log_date": "2026-04-02",
            "metric_type": "Fumier ensaché",
            "quantity": 4,
            "unit": "sac",
            "unit_price": 25.0,
            "disposition": "sold",
        }]))
        self.assertEqual(custom_log["metric_key"], "manure_bag")
        self.assertAlmostEqual(custom_log["revenue_amount"], 100.0, places=2)

        # Verify JS computeProductionCalculation parity via Node
        js_script = (
            "require('./backend/code_preload/helpers.js');"
            "const H = globalThis.PreloadBackend;"
            "const r1 = H.computeProductionCalculation({quantity: 15, unit_weight: null, unit_price: 10, calculation_method: 'manual', disposition: 'sold', revenue_amount: 216, revenue_pinned: false});"
            "const r2 = H.computeProductionCalculation({quantity: 15, unit_weight: 1.8, unit_price: 10, calculation_method: 'unit_weight', disposition: 'sold', revenue_amount: 199.5, revenue_pinned: true});"
            "console.log(JSON.stringify({r1, r2}));"
        )
        proc = subprocess.run(
            ["node", "-e", js_script],
            cwd=str(SERVER_DIR),
            capture_output=True,
            text=True,
            check=True,
        )
        js_out = json.loads(proc.stdout.strip())
        self.assertAlmostEqual(js_out["r1"]["revenue"], 150.0, places=2)
        self.assertFalse(js_out["r1"]["revenuePinned"])
        self.assertAlmostEqual(js_out["r2"]["revenue"], 199.5, places=2)
        self.assertTrue(js_out["r2"]["revenuePinned"])

    # ------------------------------------------------------------------ 2. Groups priority & manual preservation
    def test_groups_priority_ordering_and_manual_preservation(self):
        self._create_species("sheep_p2", "sheep_breeding")
        today = date(2026, 4, 10)
        bday = (today - timedelta(days=90)).isoformat()

        # Group 1 created first with higher priority number (lower precedence: 50)
        g_low_prio = self._ok(self.api.call("save_animal_group", ["sheep_p2", {
            "name": "Jeunes général",
            "is_manual": False,
            "priority": 50,
            "criteria": {"sex": "female"},
        }]))
        # Group 2 created second with lower priority number (higher precedence: 5)
        g_high_prio = self._ok(self.api.call("save_animal_group", ["sheep_p2", {
            "name": "Agnelles prioritaires",
            "is_manual": False,
            "priority": 5,
            "criteria": {"sex": "female", "min_age_days": 30, "max_age_days": 180},
        }]))
        # Manual group
        self._ok(self.api.call("save_animal_group", ["sheep_p2", {
            "name": "Quarantaine",
            "is_manual": True,
        }]))

        listed = self._ok(self.api.call("list_animal_groups", ["sheep_p2"]))
        self.assertEqual(listed[0]["id"], g_high_prio["id"])
        self.assertEqual(listed[1]["id"], g_low_prio["id"])

        a_auto = self._ok(self.api.call("save_species_animal", [{
            "animal_type_code": "sheep_p2",
            "tag_or_batch": "SH-AUTO-1",
            "sex": "female",
            "birth_or_stock_date": bday,
            "count": 1,
        }]))
        a_manual = self._ok(self.api.call("save_species_animal", [{
            "animal_type_code": "sheep_p2",
            "tag_or_batch": "SH-MAN-1",
            "sex": "female",
            "birth_or_stock_date": bday,
            "count": 1,
            "group_name": "Quarantaine",
        }]))
        a_adhoc = self._ok(self.api.call("save_species_animal", [{
            "animal_type_code": "sheep_p2",
            "tag_or_batch": "SH-ADHOC-1",
            "sex": "female",
            "birth_or_stock_date": bday,
            "count": 1,
            "group_name": "Lot Vétérinaire Spécial",
        }]))

        # Preview (apply_assignments=False) matches apply_assignments=True on priority winner & manual/ad-hoc preservation
        preview = fe.evaluate_animal_groups(self.db, "sheep_p2", apply_assignments=False, today=today)
        applied = fe.evaluate_animal_groups(self.db, "sheep_p2", apply_assignments=True, today=today)

        def _grp_tags(res: dict, gname: str) -> list[str]:
            grp = next(g for g in res["groups"] if g["name"] == gname)
            return sorted(a["tag_or_batch"] for a in grp["members"])

        self.assertEqual(_grp_tags(preview, "Agnelles prioritaires"), ["SH-AUTO-1"])
        self.assertEqual(_grp_tags(preview, "Jeunes général"), [])
        self.assertEqual(_grp_tags(preview, "Quarantaine"), ["SH-MAN-1"])
        self.assertEqual(_grp_tags(applied, "Agnelles prioritaires"), ["SH-AUTO-1"])
        self.assertEqual(_grp_tags(applied, "Jeunes général"), [])
        self.assertEqual(_grp_tags(applied, "Quarantaine"), ["SH-MAN-1"])

        row_auto = self.db.con.execute("SELECT group_name FROM species_animals WHERE id=?", (a_auto["id"],)).fetchone()
        row_man = self.db.con.execute("SELECT group_name FROM species_animals WHERE id=?", (a_manual["id"],)).fetchone()
        row_adhoc = self.db.con.execute("SELECT group_name FROM species_animals WHERE id=?", (a_adhoc["id"],)).fetchone()
        self.assertEqual(row_auto["group_name"], "Agnelles prioritaires")
        self.assertEqual(row_man["group_name"], "Quarantaine")
        self.assertEqual(row_adhoc["group_name"], "Lot Vétérinaire Spécial")

    # ------------------------------------------------------------------ 3. Genealogy validation
    def test_genealogy_validation_rules(self):
        self._create_species("sheep_gen", "sheep_breeding")
        self._create_species("goats_gen", "sheep_breeding")

        dam = self._ok(self.api.call("save_species_animal", [{
            "animal_type_code": "sheep_gen", "tag_or_batch": "EWE-01", "sex": "female", "count": 1,
        }]))
        sire = self._ok(self.api.call("save_species_animal", [{
            "animal_type_code": "sheep_gen", "tag_or_batch": "RAM-01", "sex": "male", "count": 1,
        }]))
        unknown_sex_parent = self._ok(self.api.call("save_species_animal", [{
            "animal_type_code": "sheep_gen", "tag_or_batch": "UNK-01", "sex": "", "count": 1,
        }]))
        other_sp_dam = self._ok(self.api.call("save_species_animal", [{
            "animal_type_code": "goats_gen", "tag_or_batch": "DOE-OTHER", "sex": "female", "count": 1,
        }]))

        # Valid child with blank-sex parent + external ref still allowed
        child = self._ok(self.api.call("save_species_animal", [{
            "animal_type_code": "sheep_gen",
            "tag_or_batch": "LAMB-01",
            "sex": "female",
            "count": 1,
            "dam_id": dam["id"],
            "sire_id": unknown_sex_parent["id"],
        }]))
        ext_child = self._ok(self.api.call("save_species_animal", [{
            "animal_type_code": "sheep_gen",
            "tag_or_batch": "LAMB-EXT",
            "sex": "female",
            "count": 1,
            "dam_ref": "EXT-FARM-99",
            "sire_id": sire["id"],
        }]))
        self.assertEqual(ext_child["dam_ref"], "EXT-FARM-99")

        # Self-parenting (by id and by ref)
        self.assertFalse(self.api.call("save_species_animal", [{
            "id": dam["id"], "animal_type_code": "sheep_gen", "tag_or_batch": "EWE-01",
            "sex": "female", "dam_id": dam["id"],
        }]).get("ok"))
        self.assertFalse(self.api.call("save_species_animal", [{
            "animal_type_code": "sheep_gen", "tag_or_batch": "SELF-TAG", "dam_ref": "SELF-TAG",
        }]).get("ok"))

        # Same parent as dam and sire
        self.assertFalse(self.api.call("save_species_animal", [{
            "animal_type_code": "sheep_gen", "tag_or_batch": "BAD-SAME",
            "dam_id": dam["id"], "sire_id": dam["id"],
        }]).get("ok"))

        # Cross-species parent links (by ID and by tag ref)
        self.assertFalse(self.api.call("save_species_animal", [{
            "animal_type_code": "sheep_gen", "tag_or_batch": "BAD-XSP1", "dam_id": other_sp_dam["id"],
        }]).get("ok"))
        self.assertFalse(self.api.call("save_species_animal", [{
            "animal_type_code": "sheep_gen", "tag_or_batch": "BAD-XSP2", "dam_ref": "DOE-OTHER",
        }]).get("ok"))

        # Unknown parent ID
        self.assertFalse(self.api.call("save_species_animal", [{
            "animal_type_code": "sheep_gen", "tag_or_batch": "BAD-MISS", "dam_id": 999999,
        }]).get("ok"))

        # Opposite-sex parent mismatch (male as dam, female as sire)
        self.assertFalse(self.api.call("save_species_animal", [{
            "animal_type_code": "sheep_gen", "tag_or_batch": "BAD-SEX1", "dam_id": sire["id"],
        }]).get("ok"))
        self.assertFalse(self.api.call("save_species_animal", [{
            "animal_type_code": "sheep_gen", "tag_or_batch": "BAD-SEX2", "sire_id": dam["id"],
        }]).get("ok"))

        # Sex-flipping an existing parent whose offspring link them as dam/sire
        self.assertFalse(self.api.call("save_species_animal", [{
            "id": dam["id"], "animal_type_code": "sheep_gen", "tag_or_batch": "EWE-01", "sex": "male",
        }]).get("ok"))

        # 2-node and 3-node ancestry cycles
        grandchild = self._ok(self.api.call("save_species_animal", [{
            "animal_type_code": "sheep_gen",
            "tag_or_batch": "LAMB-02",
            "sex": "female",
            "count": 1,
            "dam_id": child["id"],
        }]))
        # Direct 2-node cycle: dam -> child -> dam
        self.assertFalse(self.api.call("save_species_animal", [{
            "id": dam["id"], "animal_type_code": "sheep_gen", "tag_or_batch": "EWE-01",
            "sex": "female", "dam_id": child["id"],
        }]).get("ok"))
        # 3-node cycle: dam -> grandchild -> child -> dam
        self.assertFalse(self.api.call("save_species_animal", [{
            "id": dam["id"], "animal_type_code": "sheep_gen", "tag_or_batch": "EWE-01",
            "sex": "female", "dam_id": grandchild["id"],
        }]).get("ok"))

    # ------------------------------------------------------------------ 4. Configurable insemination threshold
    def test_configurable_insemination_threshold(self):
        self._create_species("goats_ia", "sheep_breeding")
        doe = self._ok(self.api.call("save_species_animal", [{
            "animal_type_code": "goats_ia", "tag_or_batch": "DOE-1", "sex": "female", "count": 1,
        }]))
        for idx in range(2):
            self._ok(self.api.call("save_animal_insemination", ["goats_ia", doe["id"], {
                "event_date": f"2026-03-0{idx + 1}",
                "straw_serial": f"PAIL-{idx + 1}",
                "straw_type": "standard",
                "is_fertile": False,
            }]))

        # Default threshold is 4 -> no alert at 2 attempts
        ov0 = self._ok(self.api.call("species_overview", ["goats_ia"]))
        self.assertEqual(ov0["kpis"]["ia_threshold"], 4)
        self.assertEqual(ov0["kpis"]["ia_repeat_alerts_count"], 0)

        # Lower threshold to 2 -> triggers alert everywhere
        self._ok(self.api.call("save_species_settings", ["goats_ia", {
            "alert_thresholds": {"insemination_max_attempts": 2},
        }]))
        list_res = self._ok(self.api.call("animal_inseminations", ["goats_ia", doe["id"]]))
        self.assertEqual(list_res["threshold"], 2)
        self.assertTrue(list_res["alert_repeat"])
        self.assertEqual(list_res["alerts"], ["ALERTE 2 INSÉMINATIONS"])

        ov1 = self._ok(self.api.call("species_overview", ["goats_ia"]))
        self.assertEqual(ov1["kpis"]["ia_threshold"], 2)
        self.assertEqual(ov1["kpis"]["ia_repeat_alerts_count"], 1)

        alerts1 = fe.species_insemination_alerts(self.db, "goats_ia")
        self.assertEqual(len(alerts1), 1)
        self.assertEqual(alerts1[0]["threshold"], 2)

        prof1 = self._ok(self.api.call("animal", ["goats_ia", doe["id"]]))
        self.assertEqual(prof1["summary"]["ia_threshold"], 2)
        self.assertTrue(prof1["summary"]["ia_alert_repeat"])
        self.assertEqual(prof1["summary"]["alerts"], ["ALERTE 2 INSÉMINATIONS"])

        # Clearing threshold resets back to default 4
        self._ok(self.api.call("save_species_settings", ["goats_ia", {
            "alert_thresholds": {"insemination_max_attempts": None},
        }]))
        ov2 = self._ok(self.api.call("species_overview", ["goats_ia"]))
        self.assertEqual(ov2["kpis"]["ia_threshold"], 4)
        self.assertEqual(ov2["kpis"]["ia_repeat_alerts_count"], 0)

    # ------------------------------------------------------------------ 5. Hardened sync_stage_health_tasks
    def test_sync_stage_health_tasks_update_repeat_and_cleanup(self):
        self._create_species("sheep_sync", "sheep_breeding")
        today = date(2026, 5, 1)
        lamb = self._ok(self.api.call("save_species_animal", [{
            "animal_type_code": "sheep_sync",
            "tag_or_batch": "S-01",
            "sex": "female",
            "birth_or_stock_date": (today - timedelta(days=45)).isoformat(),
            "count": 1,
        }]))
        manual_task_id = self._ok(self.api.call("save_species_task", [{
            "animal_type": "sheep_sync",
            "animal_id": lamb["id"],
            "title": "Soin manuel spécifique",
            "due_date": today.isoformat(),
        }]))
        manual_row = self.db.con.execute("SELECT * FROM care_tasks WHERE id=?", (manual_task_id,)).fetchone()
        self.assertIsNotNone(manual_row)
        self.assertNotEqual(manual_row["source"], "health_stage")

        self._ok(self.api.call("save_species_settings", ["sheep_sync", {
            "health_rules": {
                "stages": [{
                    "stage_key": "sevrage_vaccin",
                    "stage": "Sevrage",
                    "age_range_days": "30-90",
                    "vaccine_or_protocol": "Entérotoxémie D1",
                    "repeat_days": 30,
                    "notes": "Dose 2ml",
                }],
            },
        }]))

        r1 = fe.sync_stage_health_tasks(self.db, "sheep_sync", today=today)
        self.assertEqual(r1["created"], 1)
        auto_rows = [
            dict(r) for r in self.db.con.execute(
                "SELECT * FROM care_tasks WHERE animal_type='sheep_sync' AND source='health_stage'"
            ).fetchall()
        ]
        self.assertEqual(len(auto_rows), 1)
        self.assertEqual(auto_rows[0]["stage_key"], "sevrage_vaccin")
        self.assertEqual(auto_rows[0]["title"], "Sevrage : Entérotoxémie D1")

        # Update protocol & notes -> updates open task in place rather than duplicating
        self._ok(self.api.call("save_species_settings", ["sheep_sync", {
            "health_rules": {
                "stages": [{
                    "stage_key": "sevrage_vaccin",
                    "stage": "Sevrage",
                    "age_range_days": "30-150",
                    "vaccine_or_protocol": "Entérotoxémie D1+D2",
                    "repeat_days": 30,
                    "notes": "Dose 3ml",
                }],
            },
        }]))
        r2 = fe.sync_stage_health_tasks(self.db, "sheep_sync", today=today)
        self.assertEqual(r2["updated"], 1)
        self.assertEqual(r2["created"], 0)
        auto_after = self.db.con.execute(
            "SELECT * FROM care_tasks WHERE animal_type='sheep_sync' AND source='health_stage'"
        ).fetchall()
        self.assertEqual(len(auto_after), 1)
        self.assertEqual(auto_after[0]["title"], "Sevrage : Entérotoxémie D1+D2")
        self.assertEqual(auto_after[0]["details"], "Dose 3ml")

        # Mark task completed -> no duplicate before repeat_days, booster spawned on day+30
        self.db.con.execute("UPDATE care_tasks SET completed=1 WHERE id=?", (auto_after[0]["id"],))
        self.db.con.commit()
        r3_early = fe.sync_stage_health_tasks(self.db, "sheep_sync", today=today + timedelta(days=10))
        self.assertEqual(r3_early["created"], 0)

        r4_booster = fe.sync_stage_health_tasks(self.db, "sheep_sync", today=today + timedelta(days=30))
        self.assertEqual(r4_booster["created"], 1)

        # Marking animal sold cleans up open health_stage task while preserving completed + manual tasks
        self._ok(self.api.call("set_species_animal_status", [lamb["id"], "sold"]))
        r5_clean = fe.sync_stage_health_tasks(self.db, "sheep_sync", today=today + timedelta(days=31))
        self.assertGreaterEqual(r5_clean["cleaned"], 1)
        remaining = [
            dict(r) for r in self.db.con.execute(
                "SELECT * FROM care_tasks WHERE animal_type='sheep_sync' ORDER BY id ASC"
            ).fetchall()
        ]
        titles = {r["title"] for r in remaining}
        self.assertIn("Soin manuel spécifique", titles)
        self.assertEqual([r for r in remaining if r["source"] == "health_stage" and not r["completed"]], [])
        self.assertEqual(len([r for r in remaining if r["source"] == "health_stage" and r["completed"]]), 1)

    # ------------------------------------------------------------------ 6. Weight edit / same-day upsert / delete
    def test_weight_upsert_edit_and_delete(self):
        self._create_species("sheep_wt", "sheep_breeding")
        a1 = self._ok(self.api.call("save_species_animal", [{
            "animal_type_code": "sheep_wt", "tag_or_batch": "WT-01", "sex": "female", "count": 1,
        }]))
        a2 = self._ok(self.api.call("save_species_animal", [{
            "animal_type_code": "sheep_wt", "tag_or_batch": "WT-02", "sex": "female", "count": 1,
        }]))

        # Day 1 save then same-day upsert without id
        w1 = self._ok(self.api.call("save_species_weight", ["sheep_wt", {
            "animal_id": a1["id"], "day": "2026-04-01", "weight": 32.5, "notes": "Matin",
        }]))
        w1_dup = self._ok(self.api.call("save_species_weight", ["sheep_wt", {
            "animal_id": a1["id"], "day": "2026-04-01", "weight": 33.0, "notes": "Soir",
        }]))
        self.assertEqual(w1["weight_id"], w1_dup["weight_id"])
        self.assertAlmostEqual(w1_dup["animal"]["avg_weight_kg"], 33.0, places=2)

        # Day 2 weight becomes latest avg_weight_kg
        w2 = self._ok(self.api.call("save_species_weight", ["sheep_wt", {
            "animal_id": a1["id"], "day": "2026-04-15", "weight": 38.4,
        }]))
        self.assertAlmostEqual(w2["animal"]["avg_weight_kg"], 38.4, places=2)

        # Edit weight by id (also test moving across animal recomputes both)
        w2_edit = self._ok(self.api.call("save_species_weight", ["sheep_wt", {
            "id": w2["weight_id"], "animal_id": a2["id"], "day": "2026-04-15", "weight": 41.2, "notes": "Corrigé",
        }]))
        self.assertAlmostEqual(w2_edit["animal"]["avg_weight_kg"], 41.2, places=2)
        a1_after_move = self.db.con.execute("SELECT avg_weight_kg FROM species_animals WHERE id=?", (a1["id"],)).fetchone()
        self.assertAlmostEqual(a1_after_move["avg_weight_kg"], 33.0, places=2)

        # Delete weight via API recomputes avg_weight_kg to None when none remain
        del_res = self._ok(self.api.call("delete_species_weight", ["sheep_wt", w2["weight_id"]]))
        self.assertTrue(del_res["deleted"])
        self.assertIsNone(del_res["animal"]["avg_weight_kg"])

        # Add newer weight on a1, then delete it -> avg_weight_kg falls back to 33.0
        w3 = self._ok(self.api.call("save_species_weight", ["sheep_wt", {
            "animal_id": a1["id"], "day": "2026-04-20", "weight": 40.0,
        }]))
        del_a1 = self._ok(self.api.call("delete_species_weight", ["sheep_wt", w3["weight_id"]]))
        self.assertAlmostEqual(del_a1["animal"]["avg_weight_kg"], 33.0, places=2)


if __name__ == "__main__":
    unittest.main()
