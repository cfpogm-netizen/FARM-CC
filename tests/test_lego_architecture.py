"""Tests for the Lego multi-species architecture, templates, groups, genealogy, growth, and AI harness species tools."""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import patch

SERVER_DIR = Path(__file__).resolve().parent.parent
if str(SERVER_DIR) not in sys.path:
    sys.path.insert(0, str(SERVER_DIR))

from asstant import ai_harness  # noqa: E402
from backend.core.db import DB  # noqa: E402
from services import farm_expansion as fe  # noqa: E402
from backend.api import FarmApi  # noqa: E402


class TestLegoArchitecture(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory(prefix="test_lego_")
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

    def test_universal_defaults_and_non_destructive_cows_removal(self):
        # 1. Brand-new species starts neutral with 6 core menu items, no productions, no modules.
        self._ok(self.api.call("save_animal_type", [{
            "code": "quails", "name_fr": "Cailles", "name_ar": "السمان",
            "icon": "bird", "enabled": True, "habitat_type": "coop",
        }]))
        meta = self._ok(self.api.call("meta"))
        quails = next(a for a in meta["animal_types"] if a["code"] == "quails")
        self.assertEqual(
            [m["key"] for m in quails["menu_items"]],
            ["overview", "habitats", "nutrition", "health", "tasks", "settings"],
        )
        qset = self._ok(self.api.call("get_species_settings", ["quails"]))
        self.assertEqual(qset["production"]["enabled_types"], [])
        self.assertTrue(all(v is False for v in qset["modules"].values()))

        # 2. Deleting cows from catalog preserves underlying cow data in cows table.
        self.db.insert("cows", {"number": "COW-KEEP-1", "race": "Holstein"})
        self.assertTrue(self._ok(self.api.call("delete_animal_type", ["cows"])))
        meta_after = self._ok(self.api.call("meta"))
        self.assertFalse(any(a["code"] == "cows" for a in meta_after["animal_types"]))
        row = self.db.con.execute("SELECT * FROM cows WHERE number='COW-KEEP-1'").fetchone()
        self.assertIsNotNone(row)

    def test_templates_and_cloning_replace_and_merge(self):
        tpls = self._ok(self.api.call("list_species_templates"))
        keys = [tp["key"] for tp in tpls]
        for expected in ("standard", "dairy_cattle", "sheep_breeding", "poultry_layers", "poultry_meat", "aquaculture", "apiculture"):
            self.assertIn(expected, keys)

        # Creating a species directly with a template_key applies its settings immediately.
        self._ok(self.api.call("save_animal_type", [{
            "code": "hens", "name_fr": "Poules pondeuses", "name_ar": "دجاج بياض",
            "icon": "chicken", "enabled": True, "habitat_type": "coop",
            "template_key": "poultry_layers",
        }]))
        hset = self._ok(self.api.call("get_species_settings", ["hens"]))
        self.assertIn("eggs", hset["production"]["enabled_types"])
        self.assertTrue(hset["modules"]["habitats"])

        # Applying aquaculture template in merge mode keeps eggs + adds fish productions/characteristics.
        self._ok(self.api.call("apply_species_template", ["hens", "aquaculture", "merge", ""]))
        hset_merged = self._ok(self.api.call("get_species_settings", ["hens"]))
        self.assertIn("eggs", hset_merged["production"]["enabled_types"])
        self.assertIn("live_production", hset_merged["production"]["enabled_types"])
        self.assertTrue(hset_merged["modules"]["growth"])

        # Replace mode cleanly resets back to sheep_breeding.
        self._ok(self.api.call("apply_species_template", ["hens", "sheep_breeding", "replace", ""]))
        hset_rep = self._ok(self.api.call("get_species_settings", ["hens"]))
        self.assertNotIn("eggs", hset_rep["production"]["enabled_types"])
        self.assertTrue(hset_rep["modules"]["sheep_program"])
        self.assertTrue(hset_rep["modules"]["genealogy"])

        # Creating a species via clone_from copies another species' settings.
        self._ok(self.api.call("save_animal_type", [{
            "code": "hens_clone", "name_fr": "Clone", "name_ar": "نسخة",
            "icon": "sheep", "enabled": True, "habitat_type": "pen",
            "clone_from": "hens",
        }]))
        cset = self._ok(self.api.call("get_species_settings", ["hens_clone"]))
        self.assertTrue(cset["modules"]["sheep_program"])
        self.assertEqual(cset["production"]["enabled_types"], hset_rep["production"]["enabled_types"])

    def test_characteristics_and_dashboard_season_and_task_alerts(self):
        cur_month = self.api.today.month
        self._ok(self.api.call("save_animal_type", [{
            "code": "apibee", "name_fr": "Abeilles Saison", "name_ar": "نحل",
            "icon": "hive", "enabled": True, "habitat_type": "pen",
        }]))
        self._ok(self.api.call("save_species_settings", ["apibee", {
            "characteristics": {
                "activity_seasonal": True,
                "activity_season_months": [cur_month],
                "traits": [{"label_fr": "Rusticité", "label_ar": "تحمل", "value": "élevée"}],
                "notes": "Suivi printanier",
            },
        }]))
        self._ok(self.api.call("save_species_task", [{
            "animal_type": "apibee",
            "animal_id": 0,
            "title": "Contrôle Varroa",
            "due_date": (self.api.today - timedelta(days=1)).isoformat(),
        }]))
        ov = self._ok(self.api.call("species_overview", ["apibee"]))
        self.assertIn("characteristics_summary", ov)
        self.assertTrue(any(b["active_now"] for b in ov["characteristics_summary"]["badges"]))

        dash = self._ok(self.api.call("farm_dashboard"))
        card = next(c for c in dash["species_cards"] if c["code"] == "apibee")
        self.assertEqual(card["characteristics"]["current_month"], cur_month)
        kinds = {a["kind"] for a in dash["alerts"]}
        self.assertIn("characteristics_season", kinds)
        self.assertIn("species_task", kinds)

    def test_production_calculation_rules_and_nullable_prefs(self):
        self._ok(self.api.call("save_animal_type", [{
            "code": "ducks", "name_fr": "Canards", "name_ar": "بط",
            "icon": "bird", "enabled": True, "habitat_type": "coop",
        }]))
        # Enable eggs with unit_weight + default_price, then clear unit_weight to None.
        self._ok(self.api.call("save_species_settings", ["ducks", {
            "production": {
                "enabled_types": ["eggs", "meat"],
                "type_prefs": {
                    "eggs": {"calculation_method": "unit_weight", "unit_weight": 0.06, "default_price": 15},
                },
            },
        }]))
        self._ok(self.api.call("save_species_settings", ["ducks", {
            "production": {
                "type_prefs": {"eggs": {"unit_weight": ""}},
            },
        }]))
        dset = self._ok(self.api.call("get_species_settings", ["ducks"]))
        self.assertIsNone(dset["production"]["type_prefs"]["eggs"]["unit_weight"])

        # per_head with head_count=4, quantity=2, unit_weight=15, unit_price=100 => computed_value=120, revenue=12000
        row_ph = self._ok(self.api.call("save_species_production", [{
            "animal_type_code": "ducks",
            "log_date": self.api.today.isoformat(),
            "metric_type": "Viande",
            "disposition": "sold",
            "calculation_method": "per_head",
            "quantity": 2,
            "head_count": 4,
            "unit_weight": 15,
            "unit_price": 100,
        }]))
        self.assertAlmostEqual(row_ph["computed_value"], 120.0)
        self.assertAlmostEqual(row_ph["revenue_amount"], 12000.0)

        # fixed with quantity=5, unit_weight=8, unit_price=200 => computed_value=8, revenue=1600
        row_fx = self._ok(self.api.call("save_species_production", [{
            "animal_type_code": "ducks",
            "log_date": self.api.today.isoformat(),
            "metric_type": "Viande",
            "disposition": "sold",
            "calculation_method": "fixed",
            "quantity": 5,
            "unit_weight": 8,
            "unit_price": 200,
        }]))
        self.assertAlmostEqual(row_fx["computed_value"], 8.0)
        self.assertAlmostEqual(row_fx["revenue_amount"], 1600.0)

    def test_animal_groups_conditional_and_manual_preservation(self):
        self._ok(self.api.call("save_animal_type", [{
            "code": "goats_grp", "name_fr": "Chèvres", "name_ar": "ماعز",
            "icon": "goat", "enabled": True, "habitat_type": "pen",
        }]))
        pen = self._ok(self.api.call("save_habitat", [{
            "animal_type_code": "goats_grp", "code": "G-P1", "name": "Parc 1", "capacity": 30,
        }]))
        old_birth = (self.api.today - timedelta(days=120)).isoformat()
        young_birth = (self.api.today - timedelta(days=30)).isoformat()
        a1 = self._ok(self.api.call("save_species_animal", [{
            "animal_type_code": "goats_grp", "tag_or_batch": "G-01",
            "sex": "Femelle", "breed": "Alpine", "avg_weight_kg": 42.0,
            "birth_or_stock_date": old_birth, "pen_id": pen["id"], "count": 1,
        }]))
        a2 = self._ok(self.api.call("save_species_animal", [{
            "animal_type_code": "goats_grp", "tag_or_batch": "G-02",
            "sex": "Mâle", "breed": "Alpine", "avg_weight_kg": 18.0,
            "birth_or_stock_date": young_birth, "pen_id": pen["id"], "count": 1,
            "group_name": "VIP Manuel",
        }]))

        self._ok(self.api.call("save_animal_group", ["goats_grp", {
            "name": "VIP Manuel", "is_manual": True,
        }]))
        cond = self._ok(self.api.call("save_animal_group", ["goats_grp", {
            "name": "Femelles > 30kg",
            "is_manual": False,
            "criteria": {"sex": "Femelle", "min_weight_kg": 30, "min_age_days": 60, "pen_id": pen["id"]},
        }]))
        ev = self._ok(self.api.call("evaluate_animal_groups", ["goats_grp", True]))
        by_name = {g["name"]: g for g in ev["groups"]}
        self.assertEqual([m["id"] for m in by_name["Femelles > 30kg"]["members"]], [a1["id"]])
        self.assertEqual([m["id"] for m in by_name["VIP Manuel"]["members"]], [a2["id"]])
        self.assertEqual(ev["ungrouped_animals"], [])

        # Deleting conditional group clears its group_name cleanly.
        self.assertTrue(self._ok(self.api.call("delete_animal_group", ["goats_grp", cond["id"]])))
        self.assertEqual(len(self._ok(self.api.call("list_animal_groups", ["goats_grp"]))), 1)

    def test_genealogy_inbreeding_growth_and_stage_health_tasks(self):
        self._ok(self.api.call("save_animal_type", [{
            "code": "rabbits", "name_fr": "Lapins", "name_ar": "أرانب",
            "icon": "paw", "enabled": True, "habitat_type": "pen",
        }]))
        ancestor = self._ok(self.api.call("save_species_animal", [{
            "animal_type_code": "rabbits", "tag_or_batch": "ANC-0", "sex": "Mâle",
        }]))
        dam = self._ok(self.api.call("save_species_animal", [{
            "animal_type_code": "rabbits", "tag_or_batch": "MERE-1", "sex": "Femelle",
            "sire_id": ancestor["id"],
        }]))
        sire = self._ok(self.api.call("save_species_animal", [{
            "animal_type_code": "rabbits", "tag_or_batch": "PERE-1", "sex": "Mâle",
            "sire_ref": "ANC-0",
        }]))
        birth_45d = (self.api.today - timedelta(days=45)).isoformat()
        kid = self._ok(self.api.call("save_species_animal", [{
            "animal_type_code": "rabbits", "tag_or_batch": "LAP-45",
            "dam_id": dam["id"], "sire_id": sire["id"],
            "birth_or_stock_date": birth_45d,
            "bw_kg": 0.1, "w30_kg": 0.7, "w90_kg": 2.5,
        }]))

        # 3-gen pedigree & shared-ancestor inbreeding detection
        gen = self._ok(self.api.call("species_genealogy", ["rabbits", kid["id"]]))
        self.assertTrue(gen["inbreeding"]["detected"])
        self.assertIn("ANC-0", [x["tag_or_batch"] for x in gen["inbreeding"]["shared_ancestors"]])
        gen_anc = self._ok(self.api.call("species_genealogy", ["rabbits", ancestor["id"]]))
        self.assertGreaterEqual(len(gen_anc["offspring"]), 2)

        # Growth weight logging & GMQ calculations
        wres = self._ok(self.api.call("save_species_weight", ["rabbits", {
            "animal_id": kid["id"], "day": self.api.today.isoformat(), "weight": 1.45, "notes": "Contrôle",
        }]))
        self.assertAlmostEqual(float(wres["animal"]["avg_weight_kg"]), 1.45)
        gr = self._ok(self.api.call("species_growth_summary", ["rabbits"]))
        krow = next(x for x in gr["animals"] if x["id"] == kid["id"])
        self.assertAlmostEqual(krow["gmq_0_30_g"], 20.0)
        self.assertAlmostEqual(krow["gmq_30_90_g"], 30.0)

        # Stage health tasks generation (non-duplicate)
        self._ok(self.api.call("save_species_settings", ["rabbits", {
            "health_rules": {
                "stages": [
                    {"stage": "Sevrage", "age_range_days": "30-60", "vaccine_or_protocol": "Anticoccidien"},
                ],
            },
        }]))
        sync1 = self._ok(self.api.call("sync_stage_health_tasks", ["rabbits"]))
        self.assertEqual(sync1["created"], 1)
        sync2 = self._ok(self.api.call("sync_stage_health_tasks", ["rabbits"]))
        self.assertEqual(sync2["created"], 0)
        self.assertEqual(sync2["skipped"], 1)

    def test_ai_harness_exposes_and_executes_species_tools_with_approval(self):
        office = self.tmp_path / "ai_office"
        addons = self.tmp_path / "Addons"
        office.mkdir()
        addons.mkdir()

        tool_names = {t["function"]["name"] for t in ai_harness.harness_tool_definitions()}
        for req in ("species_apply_template", "species_configure_settings", "species_manage_group"):
            self.assertIn(req, tool_names)

        # Verify record_agent_code_edit no longer crashes with TypeError on join(lines).
        entry = ai_harness.record_agent_code_edit(
            action="test_edit", addon_id="good_calc", status="ok",
            summary="No crash", db=self.db, office_root=office,
        )
        self.assertIsNotNone(entry)
        self.assertTrue(entry.get("recorded"))
        self.assertTrue((office / entry["addon_log"]).is_file())

        # Create species & run Stage 1 approval-gated execution for species_apply_template & species_manage_group.
        self._ok(self.api.call("save_animal_type", [{
            "code": "camels", "name_fr": "Chameaux", "name_ar": "جمال",
            "icon": "paw", "enabled": True, "habitat_type": "pen",
        }]))
        with patch.object(ai_harness, "OFFICE_ROOT", office), patch.object(ai_harness, "ADDONS_ROOT", addons):
            executor, tracker = ai_harness.make_harness_executor(
                self.db,
                self.api,
                session_id="sess-lego",
                turn_id="trn-lego",
                office_root=office,
                addons_root=addons,
            )
            r1 = executor("species_apply_template", {"code": "camels", "template_key": "dairy_cattle", "mode": "replace"})
            r2 = executor("species_configure_settings", {"code": "camels", "settings_patch": {"modules": {"groups": True}}})
            r3 = executor("species_manage_group", {"action": "create", "code": "camels", "name": "Chamelles laitières", "criteria": {"sex": "Femelle"}})
            self.assertEqual(r1["status"], "approval_required")
            self.assertEqual(r2["status"], "approval_required")
            self.assertEqual(r3["status"], "approval_required")
            self.assertEqual(len(tracker["pending_approvals"]), 3)
            for apr in tracker["pending_approvals"]:
                resolved = ai_harness.resolve_approval_request(
                    self.db, apr["approval_id"], "approve", office_root=office, addons_root=addons,
                )
                self.assertEqual(resolved["status"], "approved")

        cam_set = self._ok(self.api.call("get_species_settings", ["camels"]))
        self.assertIn("milk", cam_set["production"]["enabled_types"])
        self.assertTrue(cam_set["modules"]["groups"])
        grps = self._ok(self.api.call("list_animal_groups", ["camels"]))
        self.assertEqual([g["name"] for g in grps], ["Chamelles laitières"])

    def test_menu_deduplication_and_cows_legacy_projection(self):
        # 1. Enabling all modules on cows must never produce duplicate visible routes.
        self._ok(self.api.call("save_species_settings", ["cows", {
            "modules": {
                "resting_place": True, "groups": True, "genealogy": True,
                "growth": True, "habitats": True, "rations": True,
                "phase_rules": True, "tasks": True,
            },
            "production": {"enabled_types": ["milk", "meat"]},
        }]))
        meta = self._ok(self.api.call("meta"))
        cows = next(a for a in meta["animal_types"] if a["code"] == "cows")
        visible_routes = [m["route"] for m in cows["menu_items"] if m.get("kind") != "legacy"]
        self.assertEqual(len(visible_routes), len(set(visible_routes)), f"Duplicate routes: {visible_routes}")
        # Base items still map cleanly and sheep keeps canonical base labels
        sheep = next(a for a in meta["animal_types"] if a["code"] == "sheep")
        sheep_base = [m for m in sheep["menu_items"] if m.get("kind") == "base"]
        self.assertEqual([m["label_fr"] for m in sheep_base[:2]], ["Tableau de bord", "Liste"])

        # 2. Legacy cows/heifers/calves project read-only across overview, groups, genealogy, and growth.
        pen_id = self.db.insert("pens", {"code": "C-P1", "name": "Stabulation", "capacity": 20, "animal_type_code": "cows"})
        self.db.insert("cows", {"number": "COW-LEGACY-1", "race": "Holstein"})
        cow_anim_id = self.db.insert("animals", {"number": "COW-LEGACY-1", "sex": "F", "current_pen_id": pen_id})
        self.db.insert("calves", {"number": "CALF-LEGACY-1", "sex": "F", "mother": "COW-LEGACY-1", "birth": self.api.today.isoformat()})
        self.db.insert("animals", {"number": "CALF-LEGACY-1", "sex": "F", "dam_id": cow_anim_id, "current_pen_id": pen_id})

        self._ok(self.api.call("save_animal_group", ["cows", {
            "name": "Femelles bovines", "is_manual": False, "criteria": {"sex": "Femelle"},
        }]))
        ov = self._ok(self.api.call("species_overview", ["cows"]))
        tags = {a["tag_or_batch"] for a in ov["animals"]}
        self.assertIn("COW-LEGACY-1", tags)
        self.assertIn("CALF-LEGACY-1", tags)
        ev = self._ok(self.api.call("evaluate_animal_groups", ["cows", True]))
        self.assertEqual(ev["groups"][0]["members_count"], 2)
        gen = self._ok(self.api.call("species_genealogy", ["cows"]))
        self.assertIsNotNone(gen["pedigree"])
        gr = self._ok(self.api.call("species_growth_summary", ["cows"]))
        self.assertGreaterEqual(len(gr["animals"]), 2)
        # Confirm species_animals remains clean (projection is read-only)
        sa_cnt = self.db.con.execute("SELECT COUNT(*) FROM species_animals WHERE animal_type_code='cows'").fetchone()[0]
        self.assertEqual(sa_cnt, 0)


if __name__ == "__main__":
    unittest.main()
