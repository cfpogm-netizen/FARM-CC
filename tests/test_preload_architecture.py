"""Tests for the 3-layer preload/ architecture (frontend, backend, default_values) and app wiring."""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import HTTPServer
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import logic  # noqa: E402
import preload  # noqa: E402
from asstant import addon_sdk, ai_harness  # noqa: E402
from db import DB  # noqa: E402
from preload import backend as preload_backend  # noqa: E402
from preload import default_values as preload_defaults  # noqa: E402
from preload import frontend as preload_frontend  # noqa: E402
from services import farm_expansion as fe  # noqa: E402
from services.farm_expansion import crops as fe_crops  # noqa: E402
from webui.api import FarmApi  # noqa: E402
from webui.dev_server import make_handler  # noqa: E402

_DOMAIN_TERMS_RE = re.compile(
    r"\b(cows|vache|vaches|heifer|calf|calves|sheep|mouton|moutons|camels|chameaux|"
    r"chicken|poulet|turkey|dinde|pigeons|fish|poisson|alfalfa|luzerne|barley|orge|"
    r"corn|ma[iï]s|sorghum|sorgho|tr[eè]fle)\b",
    re.IGNORECASE,
)


class TestPreloadArchitecture(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory(prefix="test_preload_")
        self.tmp_path = Path(self.tmp.name)
        self.db = DB(self.tmp_path / "farm.db")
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

    def test_preload_package_layout_and_domain_isolation(self):
        desc = preload.describe_preload()
        self.assertIn("frontend_blocks", desc)
        self.assertIn("backend_helpers", desc)
        self.assertIn("default_value_exports", desc)
        self.assertGreaterEqual(len(desc["frontend_blocks"]), 15)
        self.assertIn("build_neutral_settings", desc["backend_helpers"])
        self.assertIn("PRESET_ANIMAL_TYPES", desc["default_value_exports"])

        # Neither preload/frontend/ nor preload/backend/ may contain hardcoded species or crop names
        for sub in ("frontend", "backend"):
            for fp in sorted((ROOT_DIR / "preload" / sub).iterdir()):
                if fp.suffix in (".py", ".js") and fp.is_file():
                    text = fp.read_text(encoding="utf-8")
                    match = _DOMAIN_TERMS_RE.search(text)
                    self.assertIsNone(
                        match,
                        f"Found hardcoded domain term '{match.group(0) if match else ''}' in preload/{sub}/{fp.name}",
                    )

    def test_frontend_blank_blocks_in_node(self):
        node_bin = shutil.which("node")
        if not node_bin:
            self.skipTest("Node.js not available")

        js_script = f"""
const fs = require('fs');
new Function(fs.readFileSync({json.dumps(str(ROOT_DIR / "preload" / "frontend" / "blocks.js"))}, 'utf8'))();
const ui = globalThis.PreloadUI;
const expected = {json.dumps(sorted(preload_frontend.FRONTEND_UI_CATALOG.keys()))};
const catalogKeys = Object.keys(ui.CATALOG).sort();
if (JSON.stringify(catalogKeys) !== JSON.stringify(expected)) {{
  throw new Error('Catalog mismatch: ' + JSON.stringify(catalogKeys) + ' vs ' + JSON.stringify(expected));
}}
// Render every blank block with neutral empty args
const renderedEmpty = {{
  emptyState: String(ui.emptyState({{}})),
  head: String(ui.head({{}})),
  section: String(ui.section({{}})),
  panel: String(ui.panel({{}})),
  toolbar: String(ui.toolbar({{}})),
  tabs: String(ui.tabs({{ items: [{{ key: 'a', label: 'A' }}], active: 'a' }})),
  quickBar: String(ui.quickBar({{ items: [{{ key: 'a', label: 'A', route: 'x' }}], active: 'a' }})),
  kpiStrip: String(ui.kpiStrip({{ items: [{{ label: 'K', value: 12, unit: 'u' }}] }})),
  kpiCard: String(ui.kpiCard({{ items: [{{ label: 'M', value: 5 }}] }})),
  table: String(ui.table({{ columns: [{{ key: 'name', label: 'Name' }}], rows: [], emptyTitle: 'None' }})),
  formFields: String(ui.formFields({{ fields: [{{ name: 'x', label: 'X', type: 'number' }}], values: {{}} }})),
  calcPanel: String(ui.calcPanel({{ title: 'Calc', fields: [{{ name: 'q', label: 'Q', type: 'number' }}], results: [{{ label: 'R', value: 10 }}] }})),
  chartShell: String(ui.chartShell({{ emptyTitle: 'No data' }})),
  widgetCard: String(ui.widgetCard({{ title: 'Widget', heroValue: 42, metrics: [{{ label: 'A', value: 1 }}] }})),
  shapeBadge: String(ui.shapeBadge({{ shape: 'rectangle', length_m: 4, width_m: 3 }})),
}};
for (const [k, html] of Object.entries(renderedEmpty)) {{
  if (!html || typeof html !== 'string' || !html.includes('<')) {{
    throw new Error('Block failed to render HTML: ' + k);
  }}
}}
const composed = String(ui.panel({{
  title: 'Custom',
  body: ui.table({{
    columns: [{{ key: 'name', label: 'Item' }}, {{ key: 'qty', label: 'Qty', align: 'n' }}],
    rows: [{{ name: 'Row 1', qty: 9 }}],
  }}),
}}));
if (!composed.includes('Row 1') || !composed.includes('<table class="t">')) {{
  throw new Error('Nested Raw composition failed: ' + composed);
}}
process.stdout.write(JSON.stringify({{ ok: true, count: catalogKeys.length }}));
"""
        proc = subprocess.run([node_bin, "-e", js_script], capture_output=True, text=True, check=False)
        self.assertEqual(proc.returncode, 0, proc.stderr or proc.stdout)
        self.assertEqual(json.loads(proc.stdout)["count"], len(preload_frontend.FRONTEND_UI_CATALOG))

    def test_backend_neutral_helpers_python_and_js(self):
        # Neutral baseline settings have zero enabled types and zero modules
        neutral = preload_backend.build_neutral_settings("entity_x")
        self.assertEqual(neutral["animal_type_code"], "entity_x")
        self.assertEqual(neutral["production"]["enabled_types"], [])
        self.assertEqual(neutral["modules"], {})

        # Generic calculators work purely from supplied inputs
        prod = preload_backend.calculate_production_metrics(
            2, method="per_head", head_count=4, unit_weight=15, unit_price=100, disposition="sold"
        )
        self.assertEqual(prod["computed_value"], 120.0)
        self.assertEqual(prod["revenue_amount"], 12000.0)

        harvest = preload_backend.compute_yield_harvest(
            {"area_harvested_ha": 2, "yield_rate": 1000, "moisture_pct": 20, "loss_pct": 10, "production_cost": 1000},
            moisture_threshold_pct=15.0,
        )
        self.assertEqual(harvest["expected_yield_kg"], 2000.0)
        self.assertAlmostEqual(harvest["net_yield_kg"], 1710.0)

        self.assertAlmostEqual(preload_backend.period_gain_rate(4.0, 10.0, 30.0), 200.0)
        self.assertAlmostEqual(preload_backend.compute_habitat_volume(4, 5, 2, "rectangle"), 40.0)

        node_bin = shutil.which("node")
        if node_bin:
            js_check = f"""
const fs = require('fs');
new Function(fs.readFileSync({json.dumps(str(ROOT_DIR / "preload" / "backend" / "helpers.js"))}, 'utf8'))();
const pb = globalThis.PreloadBackend;
const p = pb.computeProductionCalculation({{ quantity: 2, calculation_method: 'per_head', head_count: 4, unit_weight: 15, unit_price: 100, disposition: 'sold' }});
const h = pb.computeHarvestYield({{ area_harvested_ha: 2, yield_rate: 1000, moisture_pct: 20, loss_pct: 10, production_cost: 1000 }}, {{ moistureThresholdPct: 15 }});
const m = pb.computeMarginMetrics({{ units: 10, yieldPerUnit: 20, pricePerOutput: 50, costPerUnit: 400, periodDays: 30 }});
if (p.computedValue !== 120 || p.revenue !== 12000) throw new Error('JS calc mismatch: ' + JSON.stringify(p));
if (h.netYieldKg !== 1710) throw new Error('JS harvest mismatch: ' + JSON.stringify(h));
if (m.margin !== 6000 || m.periodMargin !== 180000) throw new Error('JS margin mismatch: ' + JSON.stringify(m));
process.stdout.write('OK');
"""
            proc = subprocess.run([node_bin, "-e", js_check], capture_output=True, text=True, check=False)
            self.assertEqual(proc.returncode, 0, proc.stderr or proc.stdout)

    def test_default_values_reproduce_app_defaults_and_removable_cows(self):
        composed = preload_defaults.compose_app_defaults()
        self.assertEqual(logic.DEFAULT_SETTINGS, composed["default_settings"])
        self.assertEqual(fe.PRODUCTION_TYPES_CATALOG, preload_defaults.PRODUCTION_TYPES_CATALOG)
        self.assertEqual(fe_crops.CROP_DEFAULTS, preload_defaults.CROP_DEFAULTS)
        self.assertEqual(fe.PRESET_CROP_TYPES, preload_defaults.PRESET_CROP_TYPES)
        self.assertIn("porc", preload_defaults.FORBIDDEN_PORK_TOKENS)
        self.assertGreaterEqual(len(preload_defaults.CROP_GROWTH_STAGES), 3)
        self.assertGreaterEqual(len(preload_defaults.CROP_CARE_TYPES), 3)

        cows_preset = next(x for x in preload_defaults.PRESET_ANIMAL_TYPES if x["code"] == "cows")
        self.assertEqual(cows_preset["enabled"], 1)

        meta = self.api.call("meta")["data"]
        enabled_codes = [a["code"] for a in meta["animal_types"] if int(a.get("enabled") or 0) == 1]
        self.assertIn("cows", enabled_codes)

        # Cows stays removable without touching cows table rows
        self.db.insert("cows", {"number": "COW-PRELOAD-1", "race": "Holstein"})
        del_res = self.api.call("delete_animal_type", ["cows"])
        self.assertTrue(del_res["ok"])
        self.assertIsNotNone(self.db.con.execute("SELECT 1 FROM cows WHERE number='COW-PRELOAD-1'").fetchone())

    def test_dev_server_serves_only_safe_preload_js_assets(self):
        handler_cls = make_handler(self.api)
        srv = HTTPServer(("127.0.0.1", 0), handler_cls)
        port = srv.server_address[1]
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            for path in ("/preload/frontend/blocks.js", "/preload/backend/helpers.js"):
                with urllib.request.urlopen(f"http://127.0.0.1:{port}{path}", timeout=5) as resp:
                    self.assertEqual(resp.status, 200)
                    body = resp.read().decode("utf-8")
                    self.assertGreater(len(body), 500)

            for blocked in (
                "/preload/backend/utils.py",
                "/preload/default_values/animals.py",
                "/preload/frontend/__init__.py",
                "/preload/frontend/../server.ts",
            ):
                with self.assertRaises(urllib.error.HTTPError) as ctx:
                    urllib.request.urlopen(f"http://127.0.0.1:{port}{blocked}", timeout=5)
                self.assertEqual(ctx.exception.code, 404, f"Expected 404 for {blocked}")
        finally:
            srv.shutdown()
            srv.server_close()

    def test_addon_sdk_and_ai_harness_compose_with_preload(self):
        # Built-in sample widget & calculator pass test_addon cleanly
        for builtin_id in ("farm_kpi_calculator", "widget_template_1"):
            if (ROOT_DIR / "Addons" / builtin_id).is_dir():
                res = ai_harness.test_addon(builtin_id, core_db=self.db)
                self.assertTrue(res["ok"], f"{builtin_id} failed test_addon: {res}")

        # New scaffolded addon composes sdk.preload + GT.preload
        addons = self.tmp_path / "Addons"
        ai_harness.scaffold_addon(
            "lego_crop_calc",
            "Simulateur Fourrage",
            name_ar="محاكي الأعلاف",
            category="calculator",
            slot="nav,dashboard",
            addons_root=addons,
        )
        ai_harness.write_addon_file(
            "lego_crop_calc",
            "backend/handler.py",
            """from __future__ import annotations

def handle(action: str, params: dict, sdk) -> dict:
    if str(action or 'summary') == 'summary':
        yield_info = sdk.preload.backend.compute_yield_harvest(
            {'area_harvested_ha': 3, 'yield_rate': 5000, 'moisture_pct': 18, 'loss_pct': 5},
            moisture_threshold_pct=sdk.preload.default_values.CROP_DEFAULTS['moisture_threshold_pct'],
        )
        return {
            'addon_id': sdk.addon_id,
            'value': yield_info['net_yield_kg'],
            'unit': 'kg',
            'note': 'Composé via sdk.preload',
            'blocks_available': len(sdk.preload.list_ui_blocks()),
            'metrics': [{'label': 'Attendu', 'value': str(yield_info['expected_yield_kg'])}],
        }
    raise ValueError(action)
""",
            addons_root=addons,
        )
        ai_harness.write_addon_file(
            "lego_crop_calc",
            "frontend/index.js",
            """(function () {
  'use strict';
  if (!window.GT || !GT.addons) return;
  GT.addons.register('lego_crop_calc', {
    load: function (ctx) { return ctx.call('summary', {}); },
    renderDashboard: function (ctx) {
      var d = (ctx && ctx.data) || {};
      return GT.addons.renderWidget({
        addon: ctx.addon,
        heroValue: d.value != null ? d.value : '—',
        heroUnit: d.unit || 'kg',
        metrics: d.metrics || [],
      });
    },
    renderPage: function (host, data, ctx) {
      var ui = ctx.preload || GT.preload;
      var pb = ctx.preloadBackend || GT.preloadBackend;
      var calc = pb.computeHarvestYield({ area_harvested_ha: 2, yield_rate: 4000 });
      host.innerHTML = String(ui.panel({
        title: (ctx.addon && ctx.addon.name) || 'lego_crop_calc',
        body: ui.kpiStrip({ items: [{ label: 'Net', value: calc.netYieldKg, unit: 'kg' }] }),
      }));
    },
  });
})();
""",
            addons_root=addons,
        )
        res = ai_harness.test_addon("lego_crop_calc", addons_root=addons, core_db=self.db)
        self.assertTrue(res["ok"], f"Scaffolded preload addon failed: {res}")


if __name__ == "__main__":
    unittest.main()
