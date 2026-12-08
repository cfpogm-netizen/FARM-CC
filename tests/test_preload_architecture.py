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
  widgetCard: String(ui.widgetCard({{ title: 'Widget', heroValue: 42, metrics: [{{ label: 'A', value: 1 }}], animated: true, focusable: true, emptySlots: true, headerHtml: '<div>H</div>', footerHtml: '<div>F</div>' }})),
  functionPanel: String(ui.functionPanel({{}})),
  shapeBadge: String(ui.shapeBadge({{ shape: 'rectangle', length_m: 4, width_m: 3 }})),
  modeSelector: String(ui.modeSelector({{}})),
  headcountCard: String(ui.headcountCard({{}})),
  groupPartitionView: String(ui.groupPartitionView({{}})),
  criteriaConfigurator: String(ui.criteriaConfigurator({{}})),
  alertBanner: String(ui.alertBanner({{ title: 'Alert', message: 'Check required', severity: 'danger' }})),
  inseminationRecordsPanel: String(ui.inseminationRecordsPanel({{ emptyTitle: 'No records', fields: [{{ id: 'f-s', name: 'straw_serial', type: 'text', label: 'Serial', required: true }}] }})),
  subjectTag: String(ui.subjectTag({{ number: '104', href: '#/animal/demo/1', phase: 'open', size: 'sm', plain: 1 }})),
}};
for (const [k, html] of Object.entries(renderedEmpty)) {{
  if (!html || typeof html !== 'string' || !html.includes('<')) {{
    throw new Error('Block failed to render HTML: ' + k);
  }}
}}
const configuredMode = String(ui.modeSelector({{
  name: 'lm',
  selectedValue: 'number',
  options: [{{ value: 'number', label: 'Count' }}, {{ value: 'table', label: 'Table' }}],
  toggle: {{ attr: 'data-org', checked: true, label: 'Org' }},
}}));
if (!configuredMode.includes('sp-mode-grid') || !configuredMode.includes('data-org')) {{
  throw new Error('modeSelector failed with configured options: ' + configuredMode);
}}
const configuredHc = String(ui.headcountCard({{ count: 25, unit: 'units', deltas: [-1, 1] }}));
if (!configuredHc.includes('sp-headcount-card') || !configuredHc.includes('25')) {{
  throw new Error('headcountCard failed with configured options: ' + configuredHc);
}}
const configuredGrpView = String(ui.groupPartitionView({{
  groupingMode: 'conditional',
  modeLabel: 'Cond',
  buckets: [{{ id: 'b1', name: 'Batch A', headcount: 40, batch_count: 2, dimension: 'purpose', members: [{{ tag_or_batch: 'L1' }}] }}],
}}));
if (!configuredGrpView.includes('sp-group-grid') || !configuredGrpView.includes('Batch A')) {{
  throw new Error('groupPartitionView failed with configured buckets: ' + configuredGrpView);
}}
const configuredCrit = String(ui.criteriaConfigurator({{
  groupingMode: 'conditional',
  scalePresets: [{{ key: 's', label: 'Small', active: true }}],
  dimensions: [{{ key: 'purpose', label: 'Purpose', checked: true }}],
  optionSections: [{{ dimKey: 'purpose', dimLabel: 'Purpose', options: [{{ key: 'opt1', label_fr: 'Opt 1' }}] }}],
  customDimensions: [{{ key: 'zone', label_fr: 'Zone', options: [{{ key: 'z1', label_fr: 'Z1' }}] }}],
}}));
if (!configuredCrit.includes('sp-criteria-box') || !configuredCrit.includes('data-gc-opt-fr="purpose:0"') || !configuredCrit.includes('data-gc-cdim-fr="0"')) {{
  throw new Error('criteriaConfigurator failed with configured options: ' + configuredCrit);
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
        self.assertEqual(neutral["list_config"], {"display_mode": "table", "organization_enabled": False})
        self.assertEqual(neutral["groups_config"]["grouping_mode"], "none")

        # Generic list config normalizer, headcount planner, and list profile resolver
        lc = preload_backend.normalize_list_config({"display_mode": "count", "organization_enabled": True})
        self.assertEqual(lc, {"display_mode": "number", "organization_enabled": True})
        lc_grp = preload_backend.normalize_list_config({"display_mode": "flock"})
        self.assertEqual(lc_grp["display_mode"], "groups")
        hc_plan = preload_backend.plan_headcount_update(
            [{"id": 1, "tag_or_batch": "B1", "count": 5, "status": "active"}],
            delta=3,
        )
        self.assertEqual(hc_plan["previous_count"], 5)
        self.assertEqual(hc_plan["new_total"], 8)
        self.assertEqual(hc_plan["updates"], [{"id": 1, "count": 8}])
        prof = preload_backend.resolve_list_profile(
            "custom_entity",
            {"habitat_type": "pen"},
            {"display_mode": "number", "organization_enabled": True},
            profiles_by_code={"custom_entity": {"default_display_mode": "number", "habitat_title": "Zones"}},
        )
        self.assertEqual(prof["display_mode"], "number")
        self.assertTrue(prof["organization_enabled"])
        self.assertEqual(prof["habitat_title"], "Zones")

        # Generic groups config normalization & dynamic partitioning (unconditional + conditional + custom)
        gc = preload_backend.normalize_groups_config({
            "grouping_mode": "rules",
            "enabled_dimensions": ["purpose", "custom"],
            "custom_dimensions": [{"label_fr": "Zone", "options": [{"label_fr": "Nord"}, {"label_fr": "Sud"}]}],
        })
        self.assertEqual(gc["grouping_mode"], "conditional")
        self.assertEqual(gc["enabled_dimensions"], ["purpose", "custom"])
        self.assertEqual(gc["custom_dimensions"][0]["key"], "zone")

        sample_rows = [
            {"id": 1, "tag_or_batch": "R1", "status": "active", "count": 10, "production_purpose": "p_a", "group_name": "G1", "custom_attrs": {"zone": "nord"}},
            {"id": 2, "tag_or_batch": "R2", "status": "active", "count": 15, "production_purpose": "p_b", "group_name": "G1", "custom_attrs": {"zone": "sud"}},
        ]
        uncond_part = preload_backend.partition_entities_by_groups(sample_rows, groups_config={"grouping_mode": "unconditional"})
        self.assertEqual(uncond_part["total_active_headcount"], 25)
        self.assertEqual(len(uncond_part["active_buckets"]), 1)
        self.assertEqual(uncond_part["active_buckets"][0]["name"], "G1")

        cond_part = preload_backend.partition_entities_by_groups(sample_rows, groups_config=gc)
        dim_names = {b["dimension"] for b in cond_part["active_buckets"]}
        self.assertIn("purpose", dim_names)
        self.assertIn("custom:zone", dim_names)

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

        # Generic insemination validation & 4-attempt summary helpers
        v_ok = preload_backend.validate_insemination_entry({"event_date": "2026-04-01", "straw_serial": "LOT-99", "straw_type": "sexée"})
        self.assertEqual(v_ok["straw_serial"], "LOT-99")
        self.assertEqual(v_ok["straw_type"], "sexed")
        with self.assertRaises(ValueError):
            preload_backend.validate_insemination_entry({"event_date": "2026-04-01", "straw_serial": ""})
        summary4 = preload_backend.summarize_insemination_attempts(
            [{"event_date": f"2026-01-0{i}", "is_fertile": False} for i in range(1, 5)],
            threshold=preload_defaults.INSEMINATION_MAX_ATTEMPTS,
        )
        self.assertTrue(summary4["alert_triggered"])
        self.assertEqual(summary4["unsuccessful_count"], 4)

        node_bin = shutil.which("node")
        if node_bin:
            js_check = f"""
const fs = require('fs');
new Function(fs.readFileSync({json.dumps(str(ROOT_DIR / "preload" / "backend" / "helpers.js"))}, 'utf8'))();
const pb = globalThis.PreloadBackend;
const p = pb.computeProductionCalculation({{ quantity: 2, calculation_method: 'per_head', head_count: 4, unit_weight: 15, unit_price: 100, disposition: 'sold' }});
const h = pb.computeHarvestYield({{ area_harvested_ha: 2, yield_rate: 1000, moisture_pct: 20, loss_pct: 10, production_cost: 1000 }}, {{ moistureThresholdPct: 15 }});
const m = pb.computeMarginMetrics({{ units: 10, yieldPerUnit: 20, pricePerOutput: 50, costPerUnit: 400, periodDays: 30 }});
const nl = pb.normalizeListConfig({{ display_mode: 'count', organization_enabled: true }}, {{ display_mode: 'table' }}, {{ orgKey: 'organization_enabled' }});
const ng = pb.normalizeGroupsConfig({{ grouping_mode: 'conditional', enabled_dimensions: ['purpose', 'custom'], custom_dimensions: [{{ key: 'zone', label_fr: 'Zone', options: [{{ key: 'z1', label_fr: 'Z1' }}] }}] }});
const rows = [
  {{ tag_or_batch: 'LOT-1', status: 'active', count: 10, production_purpose: 'A', age_stage: 'S1', batch_cycle: 'C1', group_name: 'Grp 1', custom_attrs: {{ zone: 'z1' }} }},
  {{ tag_or_batch: 'LOT-2', status: 'closed', count: 5, production_purpose: 'B', age_stage: 'S2', batch_cycle: 'C2', group_name: 'Grp 2', custom_attrs: {{ zone: 'z2' }} }},
];
const fl = pb.filterListRows(rows, {{ q: 'lot-1', status: 'active', purpose: 'A', custom: {{ zone: 'z1' }} }});
const part = pb.partitionListByGroups(rows, ng, {{ includeInactive: false }});
const badIa = pb.validateInseminationInput({{ event_date: '2026-04-01', straw_serial: '' }});
const okIa = pb.validateInseminationInput({{ event_date: '2026-04-01', straw_serial: 'STR-12', straw_type: 'sexée' }});
const alIa = pb.evaluateInseminationAlert([
  {{ id: 1, event_date: '2026-01-01', is_fertile: false }},
  {{ id: 2, event_date: '2026-02-01', is_fertile: false }},
  {{ id: 3, event_date: '2026-03-01', is_fertile: false }},
  {{ id: 4, event_date: '2026-04-01', is_fertile: false }},
]);
if (p.computedValue !== 120 || p.revenue !== 12000) throw new Error('JS calc mismatch: ' + JSON.stringify(p));
if (h.netYieldKg !== 1710) throw new Error('JS harvest mismatch: ' + JSON.stringify(h));
if (m.margin !== 6000 || m.periodMargin !== 180000) throw new Error('JS margin mismatch: ' + JSON.stringify(m));
if (nl.display_mode !== 'number' || nl.organization_enabled !== true) throw new Error('JS normalizeListConfig mismatch: ' + JSON.stringify(nl));
if (fl.length !== 1 || fl[0].tag_or_batch !== 'LOT-1') throw new Error('JS filterListRows mismatch: ' + JSON.stringify(fl));
if (part.total_active_headcount !== 10 || !part.buckets.some(b => b.dimension === 'custom:zone' && b.value === 'z1')) throw new Error('JS partitionListByGroups mismatch: ' + JSON.stringify(part));
if (badIa.ok !== false || badIa.errorKey !== 'missing_serial') throw new Error('JS validateInseminationInput should require serial');
if (!okIa.ok || okIa.value.straw_type !== 'sexed') throw new Error('JS validateInseminationInput mismatch: ' + JSON.stringify(okIa));
if (!alIa.alertTriggered || alIa.unsuccessfulCount !== 4) throw new Error('JS evaluateInseminationAlert mismatch: ' + JSON.stringify(alIa));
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
        for builtin_id in ("farm_kpi_calculator", "weather_widget"):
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

    def test_list_mode_and_organization_reusable_for_other_animals(self):
        # Add a custom animal (rabbits) without touching preload/backend or preload/frontend code
        add_res = self.api.call("save_animal_type", [{
            "code": "rabbits",
            "name_fr": "Lapins",
            "name_ar": "الأرانب",
            "habitat_type": "pen",
            "unit_label": "têtes",
            "enabled": 1,
        }])
        self.assertTrue(add_res["ok"], add_res)

        # Default list_meta comes neutrally from preload/default_values via preload/backend
        settings = self.api.call("get_species_settings", ["rabbits"])["data"]
        self.assertEqual(settings["list_config"]["display_mode"], "table")
        self.assertFalse(settings["list_config"]["poultry_organization"])
        self.assertEqual(settings["list_meta"]["habitat_title"], "Enclos")

        # Switch rabbits to Number mode and update headcount via the generic endpoint
        saved = self.api.call("save_species_settings", [
            "rabbits",
            {"list_config": {"display_mode": "number", "poultry_organization": True}},
        ])["data"]
        self.assertEqual(saved["list_config"]["display_mode"], "number")
        self.assertTrue(saved["list_config"]["poultry_organization"])
        self.assertTrue(saved["list_meta"]["show_organization_option"])

        hc = self.api.call("set_species_headcount", ["rabbits", 18, None])["data"]
        self.assertEqual(hc["total_count"], 18)

        # Create a structured batch with custom division values (non-poultry)
        lot = self.api.call("save_species_animal", [{
            "animal_type_code": "rabbits",
            "tag_or_batch": "CLAPIER-1",
            "name": "Lot engraissement",
            "production_purpose": "chair",
            "age_stage": "sevrage",
            "count": 12,
        }])["data"]
        self.assertEqual(lot["production_purpose"], "chair")
        self.assertEqual(lot["age_stage"], "sevrage")

        # Toggling back to number/simple preserves all rows without deletion
        self.api.call("save_species_settings", [
            "rabbits",
            {"list_config": {"display_mode": "number", "poultry_organization": False}},
        ])
        overview = self.api.call("species_overview", ["rabbits"])["data"]
        self.assertEqual(overview["kpis"]["total_count"], 30)
        self.assertGreaterEqual(len(overview["animals"]), 2)


if __name__ == "__main__":
    unittest.main()
