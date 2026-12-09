"""Verification tests for modular sections/, unified Animals menu, preload/ freeze,
split webui/static/pages/, and backend Lego/template catalog & starters."""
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

import db as db_mod  # noqa: E402
from db import DB  # noqa: E402
from services import farm_expansion as fe  # noqa: E402
from webui import addons_loader  # noqa: E402
from webui.api import FarmApi  # noqa: E402


class SectionsAndLegoCatalogTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="af_sections_lego_"))
        self.db = DB(self.tmp / "test.db")
        self.api = FarmApi(self.db, frontend="test")

    def tearDown(self):
        try:
            self.db.con.close()
        except Exception:
            pass
        shutil.rmtree(self.tmp, ignore_errors=True)

    # ------------------------------------------------------------------
    # 1. sections/ modular layout & preload/ freeze
    # ------------------------------------------------------------------
    def test_sections_structure_and_frozen_preload(self):
        expected_files = [
            "sections/__init__.py",
            "sections/Animals/__init__.py",
            "sections/Animals/_shared/backend/queries.py",
            "sections/Animals/_shared/backend/calculations.py",
            "sections/Animals/_shared/backend/routes.py",
            "sections/Animals/_shared/frontend/bind.js",
            "sections/Animals/_shared/frontend/overview_view.js",
            "sections/Animals/_shared/frontend/settings_view.js",
            "sections/Animals/_shared/frontend/tabs_view.js",
            "sections/Animals/_shared/frontend/components/helpers.js",
            "sections/Animals/_shared/frontend/components/modal_forms.js",
            "sections/Animals/Cows/backend/queries.py",
            "sections/Animals/Cows/backend/calculations.py",
            "sections/Animals/Cows/backend/routes.py",
            "sections/Animals/Cows/frontend/dashboard.js",
            "sections/Animals/Cows/frontend/list.js",
            "sections/Animals/Cows/frontend/health.js",
            "sections/Animals/Cows/frontend/food.js",
            "sections/Animals/Cows/frontend/incomes_consumption.js",
            "sections/Animals/Cows/frontend/settings.js",
            "sections/Animals/Cows/frontend/components/cows_header.js",
            "sections/Animals/Sheep/backend/program.py",
            "sections/Animals/Sheep/frontend/sheep_program.js",
            "sections/Crops/backend/queries.py",
            "sections/Crops/backend/calculations.py",
            "sections/Crops/backend/routes.py",
            "sections/Crops/frontend/crop.js",
            "sections/Crops/frontend/forage.js",
            "sections/Crops/frontend/components/crop_bar.js",
        ]
        for rel in expected_files:
            self.assertTrue((ROOT / rel).is_file(), f"Missing modular section file: {rel}")

        # Python section imports & zero Qt imports in sections/
        import sections.Animals.Cows.backend.routes as cows_routes  # noqa: F401
        import sections.Crops.backend.routes as crops_routes  # noqa: F401
        for py_file in (ROOT / "sections").rglob("*.py"):
            src = py_file.read_text(encoding="utf-8")
            self.assertNotIn("PyQt", src, f"Qt import forbidden in {py_file}")

        # Frozen preload/ intact
        for rel in (
            "preload/__init__.py",
            "preload/default_values/__init__.py",
            "preload/backend/__init__.py",
            "preload/frontend/blocks.js",
        ):
            self.assertTrue((ROOT / rel).is_file(), f"preload/ must remain frozen & intact: {rel}")

    # ------------------------------------------------------------------
    # 2. Split pages & index.html script load order
    # ------------------------------------------------------------------
    def test_split_pages_and_index_html_wiring(self):
        index_html = (ROOT / "webui" / "static" / "index.html").read_text(encoding="utf-8")
        for rel in (
            "pages/settings.js",
            "pages/settings_connectivity.js",
            "pages/settings_ai_addons.js",
            "pages/settings_dev.js",
            "../../sections/Animals/Cows/frontend/dashboard.js",
            "../../sections/Animals/_shared/frontend/bind.js",
            "../../sections/Animals/Sheep/frontend/sheep_program.js",
            "../../sections/Crops/frontend/crop.js",
            "modules/species.js",
        ):
            self.assertIn(rel, index_html, f"index.html missing script: {rel}")

        self.assertLess(
            index_html.index("pages/settings.js"),
            index_html.index("pages/settings_connectivity.js"),
        )
        self.assertLess(
            index_html.index("../../sections/Animals/_shared/frontend/bind.js"),
            index_html.index("modules/species.js"),
        )

    # ------------------------------------------------------------------
    # 3. Unified Animals side menu (not hardcoded Cows silo)
    # ------------------------------------------------------------------
    def test_unified_animals_nav_menu_and_removable_cows(self):
        node_script = r"""
const fs = require('fs');
const path = require('path');
const vm = require('vm');
const assert = require('assert');

const root = process.env.AF_ROOT;
const noop = () => {};
const store = {};
const fakeEl = () => ({
  innerHTML: '',
  classList: { toggle: noop, add: noop, remove: noop, contains: () => false },
  setAttribute: noop,
  removeAttribute: noop,
  addEventListener: noop,
  querySelector: () => null,
  querySelectorAll: () => [],
  getBoundingClientRect: () => ({ left: 0, top: 0, width: 10, height: 10 }),
});

const sandbox = {
  console,
  CSS: { escape: (x) => String(x) },
  I18N: { lang: 'fr', t: (s) => s },
  Bridge: { call: async () => ({}), host: async () => ({}) },
  localStorage: {
    getItem: (k) => (k in store ? store[k] : null),
    setItem: (k, v) => { store[k] = String(v); },
  },
  window: { innerWidth: 1280, addEventListener: noop },
  document: { querySelector: fakeEl, querySelectorAll: () => [] },
  globalThis: null,
};
sandbox.globalThis = sandbox;
sandbox.AppCommon = {
  $: () => fakeEl(),
  $$: () => [],
  GT: {
    route: { name: 'dashboard', args: [] },
    meta: {
      animal_types: [
        { code: 'cows', name_fr: 'Vaches', name_ar: 'الأبقار', icon: 'cow', enabled: 1, menu_items: [] },
        { code: 'sheep', name_fr: 'Ovins', name_ar: 'الأغنام', icon: 'sheep', enabled: 1, menu_items: [] },
      ],
      crop_types: [{ code: 'wheat', name_fr: 'Blé', name_ar: 'قمح', icon: 'sprout', enabled: 1 }],
    },
    icon: () => ({ s: '<svg></svg>' }),
    theme: () => 'light',
    updateNav: noop,
    updateThemeButtons: noop,
    addons: { list: () => [] },
  },
  html: (strings, ...vals) => ({ s: String.raw({ raw: strings }, ...vals) }),
  parseRoute: () => sandbox.AppCommon.GT.route,
  raw: (s) => s,
  t: (s) => s,
  bindSearch: noop,
  observeTitlebar: noop,
  scheduleReport: noop,
};

vm.runInNewContext(fs.readFileSync(path.join(root, 'webui/static/app/nav.js'), 'utf8'), sandbox);

const tree = sandbox.AppCommon.buildNavTree();
const keys = JSON.parse(JSON.stringify(tree.map(g => g.key)));
assert.deepStrictEqual(keys, ['Pilotage', 'Animaux', 'Cultures', 'Gestion', 'Extensions', 'Système']);

const animGrp = tree.find(g => g.key === 'Animaux');
assert.ok(animGrp, 'Animaux group must exist');
assert.strictEqual(animGrp.subgroups.length, 2, 'Both cows and sheep belong under Animaux');
assert.strictEqual(animGrp.subgroups[0].code, 'cows');
assert.strictEqual(animGrp.subgroups[0].items.length, 6, '6 standardized tabs per animal');
assert.strictEqual(animGrp.subgroups[1].code, 'sheep');
assert.strictEqual(animGrp.subgroups[1].items.length, 6);

// Removing/disabling all animals removes cows cleanly instead of forcing a silo
sandbox.AppCommon.GT.meta.animal_types = [];
const emptyTree = sandbox.AppCommon.buildNavTree();
const emptyAnim = emptyTree.find(g => g.key === 'Animaux');
assert.strictEqual(emptyAnim.subgroups.length, 0);
assert.strictEqual(emptyAnim.items[0][0], 'settings/animals');
"""
        res = subprocess.run(
            ["node", "-e", node_script],
            env={**os.environ, "AF_ROOT": str(ROOT)},
            capture_output=True,
            text=True,
        )
        self.assertEqual(res.returncode, 0, res.stderr or res.stdout)

    # ------------------------------------------------------------------
    # 4. Backend Lego catalog, empty starters & glass theme placement
    # ------------------------------------------------------------------
    def _ok(self, res: dict):
        self.assertTrue(res.get("ok"), res)
        return res.get("result")

    def test_lego_catalog_tables_starters_and_rpc(self):
        for tbl in ("lego_block_types", "lego_templates", "lego_page_blocks"):
            self.assertIn(tbl, db_mod.TABLES)

        state = self._ok(self.api.call("lego_catalog_state"))
        type_codes = [bt["code"] for bt in state["block_types"]]
        self.assertEqual(
            set(type_codes),
            {
                "templates", "pages", "sections", "widgets",
                "calculation_panels", "charts", "tables", "forms", "addons",
            },
        )

        tpl_map = {t["template_key"]: t for t in state["templates"]}
        for bt in type_codes:
            self.assertTrue(
                any(t["block_type"] == bt and t["is_empty_starter"] for t in state["templates"]),
                f"Missing empty starter template for block type: {bt}",
            )

        for key in ("animated_widget", "function_panel", "theme_glass", "theme_starter"):
            self.assertIn(key, tpl_map)
            src_path = ROOT / tpl_map[key]["source_path"]
            self.assertTrue(src_path.is_dir(), f"Starter path missing on disk: {src_path}")

        # No duplicate glass addon outside Addons/_templates/themes/glass
        live_addons = addons_loader.discover_addons()
        self.assertFalse(any(a["id"] in ("glass", "widget_template_1") for a in live_addons))

        # Compose a page block from empty starter & delete it cleanly
        saved = self._ok(self.api.call("save_lego_page_block", [{
            "page_route": "dashboard",
            "block_key": "calc_starter_1",
            "block_type": "calculation_panels",
            "template_key": "function_panel",
            "theme": "glass",
            "layout_slot": "auto_adapt_container",
            "props": {"compact": False},
        }]))
        self.assertEqual(saved["block_key"], "calc_starter_1")
        self.assertEqual(saved["theme"], "glass")

        blocks = self._ok(self.api.call("list_lego_page_blocks", ["dashboard", True]))
        self.assertTrue(any(b["block_key"] == "calc_starter_1" for b in blocks))

        self.assertTrue(self._ok(self.api.call("delete_lego_page_block", ["calc_starter_1", "dashboard"])))
        self.assertEqual(self._ok(self.api.call("list_lego_page_blocks", ["dashboard", True])), [])


if __name__ == "__main__":
    unittest.main()
