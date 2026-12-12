"""P3 Verification: Gradual Cows Lego Migration, Legacy Cleanup, Addon & AI Harness Isolation."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from asstant import addon_sdk, ai_harness  # noqa: E402
from backend.core.db import DB  # noqa: E402
from backend.code_preload.default_values import animals as animals_defaults  # noqa: E402
from backend.code_preload import normalize_list_config  # noqa: E402
from services import farm_expansion as fe  # noqa: E402
from backend.agents import addons_loader  # noqa: E402
from backend.api import FarmApi  # noqa: E402


class P3LegoAndAddonTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="animals_farm_p3_"))
        self.db = DB(self.tmp / "p3_test.db")
        self.api = FarmApi(self.db, frontend="test")

    def tearDown(self):
        try:
            self.db.con.close()
        except Exception:
            pass
        shutil.rmtree(self.tmp, ignore_errors=True)

    # ------------------------------------------------------------------
    # 1. Cows Navigation Migration & Legacy Hooks Cleanup
    # ------------------------------------------------------------------
    def test_nav_migrated_routes_tools_and_dead_hooks_removed(self):
        node_script = r"""
const fs = require('fs');
const path = require('path');
const vm = require('vm');
const assert = require('assert');

const root = process.env.AF_ROOT;
const noop = () => {};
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
  localStorage: { getItem: () => null, setItem: noop },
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
        {
          code: 'cows',
          name_fr: 'Vaches',
          name_ar: 'الأبقار',
          icon: 'cow',
          enabled: 1,
          menu_items: [
            { route: 'species/cows/overview', kind: 'base', tab: 'dashboard', label_fr: 'Tableau de bord' },
            { route: 'herd', kind: 'base', tab: 'list', label_fr: 'Liste' },
            { route: 'health', kind: 'base', tab: 'health', label_fr: 'Santé' },
            { route: 'fodder', kind: 'base', tab: 'food', label_fr: 'Alimentation' },
            { route: 'species/cows/production', kind: 'base', tab: 'incomes_consumption', label_fr: 'Revenus et consommation' },
            { route: 'milk', kind: 'production', prod_key: 'milk', tab: 'incomes_consumption', label_fr: 'Lait' },
            { route: 'species/cows/groups', kind: 'module', module_key: 'groups', tab: 'groups', label_fr: 'Groupes' },
            { route: 'pens', kind: 'legacy', label_fr: 'Enclos' },
            { route: 'species/cows/settings', kind: 'base', tab: 'settings', label_fr: 'Paramètres' },
          ],
        },
      ],
      crop_types: [],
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
sandbox.FarmModuleCommon = sandbox.AppCommon;

const navCode = fs.readFileSync(path.join(root, 'frontend/app/nav.js'), 'utf8');
vm.runInNewContext(navCode, sandbox);

assert.strictEqual(sandbox.AppCommon.COW_SUB_ITEMS, undefined, 'COW_SUB_ITEMS should be removed');

const blocksCode = fs.readFileSync(path.join(root, 'frontend/shared/blocks.js'), 'utf8');
vm.runInNewContext(blocksCode, sandbox);
assert.strictEqual(sandbox.FarmLegoBlocks.renderCowsSectionBar('list'), '',
  'Cows quick navigation panel should not be rendered');

const tree = sandbox.AppCommon.buildNavTree();
const sysGrp = tree.find(g => g.key === 'Système');
assert.ok(sysGrp, 'Système group missing');
assert.ok(sysGrp.items.some(([id]) => id === 'tools'), 'tools should be reachable in Système nav group');

const checkRoute = (name, args) => {
  sandbox.AppCommon.GT.route = { name, args: args || [] };
  return sandbox.AppCommon.currentNavTarget();
};

assert.strictEqual(checkRoute('species', ['cows']), 'species/cows/overview');
assert.strictEqual(checkRoute('species', ['cows', 'settings']), 'species/cows/settings');
assert.strictEqual(checkRoute('species', ['cows', 'list']), 'herd');
assert.strictEqual(checkRoute('species', ['cows', 'food']), 'fodder');
assert.strictEqual(checkRoute('species', ['cows', 'rations']), 'fodder');
assert.strictEqual(checkRoute('species', ['cows', 'habitats']), 'species/cows/groups');
assert.strictEqual(checkRoute('pens', []), 'species/cows/groups');
assert.strictEqual(checkRoute('ration', []), 'fodder');
assert.strictEqual(checkRoute('repro', []), 'herd');
assert.strictEqual(checkRoute('milk', []), 'milk');
assert.strictEqual(checkRoute('tools', []), 'tools');
"""
        res = subprocess.run(
            ["node", "-e", node_script],
            env={**os.environ, "AF_ROOT": str(ROOT)},
            capture_output=True,
            text=True,
        )
        self.assertEqual(res.returncode, 0, res.stderr or res.stdout)

        settings_js = (ROOT / "frontend" / "sections" / "system" / "settings.js").read_text(encoding="utf-8")
        shared_js = (ROOT / "frontend" / "shared" / "page_common.js").read_text(encoding="utf-8")
        self.assertNotIn("_phaseRulesView", settings_js)
        self.assertNotIn("_shapesGuideView", settings_js)
        self.assertNotIn("default_shape", settings_js)
        self.assertIn("'shapes'", shared_js)

    # ------------------------------------------------------------------
    # 2. Legacy Field Cleanup & Non-Destructive Shape Isolation
    # ------------------------------------------------------------------
    def test_organization_enabled_standard_and_legacy_alias_compat(self):
        self.assertEqual(animals_defaults.LIST_ORG_FLAG_KEY, "organization_enabled")
        for key in ("poultry_layers", "poultry_meat"):
            tpl = next(t for t in animals_defaults.SPECIES_TEMPLATES if t["key"] == key)
            self.assertIn("organization_enabled", tpl["patch"]["list_config"])
            self.assertNotIn("poultry_organization", tpl["patch"]["list_config"])

        # Legacy dict containing poultry_organization must still normalize cleanly to organization_enabled
        norm = normalize_list_config(
            {"display_mode": "groups", "poultry_organization": True},
            {"display_mode": "table", "organization_enabled": False},
            org_key="organization_enabled",
            org_aliases=("poultry_organization", "organization_enabled"),
        )
        self.assertEqual(norm["display_mode"], "groups")
        self.assertTrue(norm["organization_enabled"])
        self.assertNotIn("poultry_organization", norm)

        # JS helpers.js backward-compat check
        js_check = r"""
const fs = require('fs');
const path = require('path');
const vm = require('vm');
const assert = require('assert');
const sandbox = { globalThis: null };
sandbox.globalThis = sandbox;
vm.runInNewContext(fs.readFileSync(path.join(process.env.AF_ROOT, 'backend/code_preload/helpers.js'), 'utf8'), sandbox);
const { normalizeListConfig } = sandbox.PreloadBackend;
const res = normalizeListConfig({ display_mode: 'groups', poultry_organization: true }, { display_mode: 'table', organization_enabled: false });
assert.deepStrictEqual(JSON.parse(JSON.stringify(res)), { display_mode: 'groups', organization_enabled: true });
"""
        proc = subprocess.run(
            ["node", "-e", js_check],
            env={**os.environ, "AF_ROOT": str(ROOT)},
            capture_output=True,
            text=True,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr or proc.stdout)

    def test_save_animal_type_preserves_shape_when_ui_omits_it(self):
        created_pond = fe.save_animal_type(self.db, {
            "code": "trout",
            "name_fr": "Truites",
            "name_ar": "سلمون مرقط",
            "habitat_type": "pond",
            "unit_label": "poisson",
        })
        self.assertEqual(created_pond["default_shape"], "circle_oval")

        custom_pen = fe.save_animal_type(self.db, {
            "code": "goats_l",
            "name_fr": "Chèvres L",
            "habitat_type": "corral",
            "default_shape": "l_shape",
        })
        self.assertEqual(custom_pen["default_shape"], "l_shape")

        # Updating without default_shape must preserve the DB column value
        updated = fe.save_animal_type(self.db, {
            "code": "goats_l",
            "name_fr": "Chèvres L modifiées",
            "habitat_type": "corral",
        })
        self.assertEqual(updated["default_shape"], "l_shape")

    # ------------------------------------------------------------------
    # 3. Frontend & Backend Addon Isolation
    # ------------------------------------------------------------------
    def test_frontend_addon_lifecycle_cleanup_and_css_sandbox(self):
        node_script = r"""
const fs = require('fs');
const path = require('path');
const vm = require('vm');
const assert = require('assert');

const root = process.env.AF_ROOT;

class FakeElement {
  constructor(tag) {
    this.tagName = String(tag || 'div').toUpperCase();
    this.children = [];
    this.parentNode = null;
    this.attrs = {};
    this.style = {};
    this._listeners = {};
    this._innerHTML = '';
    this.className = '';
    const cls = new Set();
    this.classList = {
      add: (...xs) => xs.forEach(x => cls.add(x)),
      remove: (...xs) => xs.forEach(x => cls.delete(x)),
      contains: (x) => cls.has(x),
      toggle: (x, f) => {
        if (typeof f === 'boolean') { f ? cls.add(x) : cls.delete(x); return f; }
        if (cls.has(x)) { cls.delete(x); return false; }
        cls.add(x); return true;
      },
    };
  }
  setAttribute(k, v) { this.attrs[k] = String(v); }
  getAttribute(k) { return k in this.attrs ? this.attrs[k] : null; }
  appendChild(child) {
    child.parentNode = this;
    this.children.push(child);
    return child;
  }
  insertBefore(child, ref) {
    child.parentNode = this;
    const idx = ref ? this.children.indexOf(ref) : -1;
    if (idx >= 0) this.children.splice(idx, 0, child);
    else this.children.push(child);
    return child;
  }
  remove() {
    if (this.parentNode) {
      const i = this.parentNode.children.indexOf(this);
      if (i >= 0) this.parentNode.children.splice(i, 1);
      this.parentNode = null;
    }
  }
  contains(node) {
    if (node === this) return true;
    return this.children.some(c => c.contains(node));
  }
  set innerHTML(v) { this._innerHTML = String(v || ''); this.children = []; }
  get innerHTML() { return this._innerHTML; }
  addEventListener(type, fn) { (this._listeners[type] = this._listeners[type] || []).push(fn); }
  removeEventListener(type, fn) {
    const arr = this._listeners[type] || [];
    const idx = arr.indexOf(fn);
    if (idx >= 0) arr.splice(idx, 1);
  }
  querySelector(sel) {
    const m = sel.match(/^\[data-addon-page="([^"]+)"\]$/);
    if (m) return this._find(el => el.attrs['data-addon-page'] === m[1]);
    return null;
  }
  querySelectorAll() { return []; }
  _find(pred) {
    for (const c of this.children) {
      if (pred(c)) return c;
      const deep = c._find(pred);
      if (deep) return deep;
    }
    return null;
  }
}

const head = new FakeElement('head');
const body = new FakeElement('body');
const mainEl = new FakeElement('main');
mainEl.attrs.id = 'main';
body.appendChild(mainEl);
const slotEl = new FakeElement('div');
mainEl.appendChild(slotEl);

const addonCalls = {};
const sandbox = {
  console,
  setTimeout,
  clearTimeout,
  setInterval,
  clearInterval,
  AbortController,
  I18N: { lang: 'fr', t: (s) => s },
  window: { addEventListener: () => {} },
  location: { hash: '#/dashboard' },
  Bridge: {
    call: async (name, _id, argPath) => {
      if (name === 'addon_list') {
        return {
          addons: [{
            id: 'wx_demo',
            name: 'Météo',
            enabled: true,
            status: 'enabled',
            slots: ['dashboard'],
            entry_js: 'frontend/index.js',
            entry_css: 'frontend/style.css',
          }],
        };
      }
      if (name === 'addon_asset') {
        if (String(argPath || '').endsWith('.css')) {
          return { content: ':root { --x: 1; } .card, body .title { color: red; } @keyframes fade { from { opacity: 0; } to { opacity: 1; } }' };
        }
        return { content: '' };
      }
      return {};
    },
  },
  document: {
    head,
    body,
    createElement: (tag) => new FakeElement(tag),
    querySelector: (sel) => {
      if (sel === '#main') return mainEl;
      const m = sel.match(/^style\[data-addon-css="([^"]+)"\]$/);
      if (m) return head.children.find(el => el.attrs['data-addon-css'] === m[1]) || null;
      return null;
    },
    querySelectorAll: () => [],
  },
  globalThis: null,
};
sandbox.globalThis = sandbox;
sandbox.AppCommon = {
  $: (sel, root) => (root ? root.querySelector(sel) : sandbox.document.querySelector(sel)),
  $$: () => [],
  GT: { pages: {}, meta: {}, updateNav: () => {} },
  esc: (s) => String(s || ''),
  html: (strings, ...vals) => ({ s: String.raw({ raw: strings }, ...vals) }),
  t: (s) => s,
  enhanceTables: () => {},
  ensureTableObserver: () => {},
  nextPaint: async () => {},
  tableSortState: new Map(),
};

vm.runInNewContext(fs.readFileSync(path.join(root, 'frontend/app/addons.js'), 'utf8'), sandbox);
vm.runInNewContext(fs.readFileSync(path.join(root, 'frontend/app/router.js'), 'utf8'), sandbox);

const GT = sandbox.AppCommon.GT;

// 1) CSS scoping isolates :root, body, and selectors inside [data-addon-sandbox="wx_demo"] while keeping @keyframes
const scopedCss = GT.addons.scopeCss(
  'wx_demo',
  ':root { --x: 1; } .card, body .title { color: red; } @media (max-width: 600px) { .card { padding: 4px; } } @keyframes fade { from { opacity: 0; } to { opacity: 1; } }'
);
assert.ok(scopedCss.includes('[data-addon-sandbox="wx_demo"] { --x: 1; }'), scopedCss);
assert.ok(scopedCss.includes('[data-addon-sandbox="wx_demo"] .card, [data-addon-sandbox="wx_demo"] .title { color: red; }'), scopedCss);
assert.ok(scopedCss.includes('@media (max-width: 600px) {\n[data-addon-sandbox="wx_demo"] .card { padding: 4px; }'), scopedCss);
assert.ok(scopedCss.includes('@keyframes fade { from { opacity: 0; } to { opacity: 1; } }'), scopedCss);

let unmounted = 0;
let cleanupRan = 0;
let intervalTicks = 0;
const btnTarget = new FakeElement('button');

(async () => {
  await GT.addons.init();
  GT.addons.register('wx_demo', {
    load: async () => ({ temp: 24 }),
    renderDashboard: (ctx) => ({ s: `<div class="wx-box">${ctx.data.temp}</div>` }),
    bind: (sandboxEl, ctx) => {
      assert.strictEqual(sandboxEl.getAttribute('data-addon-sandbox'), 'wx_demo');
      assert.ok(ctx.signal && ctx.signal.aborted === false);
      ctx.on(btnTarget, 'click', () => { addonCalls.clicked = true; });
      ctx.setInterval(() => { intervalTicks++; }, 5000);
      ctx.onCleanup(() => { cleanupRan++; });
    },
    unmount: (sandboxEl, ctx) => {
      assert.strictEqual(sandboxEl.getAttribute('data-addon-sandbox'), 'wx_demo');
      assert.ok(ctx);
      unmounted++;
    },
  });

  GT.addons.mountDashboard(slotEl, mainEl);
  await new Promise(r => setTimeout(r, 25));

  assert.strictEqual(slotEl.children.length, 1);
  const outerCard = slotEl.children[0];
  assert.strictEqual(outerCard.className, 'gt-addon-dash-card');
  assert.strictEqual(outerCard.children[0].className, 'gt-addon-sandbox');
  assert.strictEqual(outerCard.children[0].getAttribute('data-addon-sandbox'), 'wx_demo');
  assert.strictEqual((btnTarget._listeners.click || []).length, 1);

  // Router unmountActive clears mounted addons inside #main
  sandbox.AppCommon.unmountActive(mainEl);
  assert.strictEqual(unmounted, 1, 'unmount hook must run');
  assert.strictEqual(cleanupRan, 1, 'onCleanup hook must run');
  assert.strictEqual(intervalTicks, 0);
})().catch(err => { console.error(err); process.exit(1); });
"""
        res = subprocess.run(
            ["node", "-e", node_script],
            env={**os.environ, "AF_ROOT": str(ROOT)},
            capture_output=True,
            text=True,
        )
        self.assertEqual(res.returncode, 0, res.stderr or res.stdout)

    def test_backend_addon_cache_invalidation_and_sdk_hardening(self):
        aroot = self.tmp / "Addons"
        adir = aroot / "p3_sensor"
        (adir / "backend").mkdir(parents=True)
        (adir / "data").mkdir(parents=True)
        (adir / "assets").mkdir(parents=True)

        cfg_path = adir / "config.cfg"
        cfg_path.write_text(
            json.dumps({
                "id": "p3_sensor",
                "name": "Capteur P3",
                "enabled": True,
                "backend": {"entry": "backend/handler.py"},
                "permissions": ["read_farm", "not_a_real_scope"],
            }),
            encoding="utf-8",
        )
        handler_path = adir / "backend" / "handler.py"
        handler_path.write_text(
            "LOAD_VERSION = 1\n"
            "def handle(action, params, sdk):\n"
            "    if action == 'ver':\n"
            "        return {'v': LOAD_VERSION, 'perms': sorted(sdk.permissions)}\n"
            "    return {'action': action}\n",
            encoding="utf-8",
        )

        r1 = addons_loader.call_addon("p3_sensor", "ver", {}, core_db=self.db, api=self.api, addons_root=aroot)
        self.assertEqual(r1["result"], {"v": 1, "perms": ["read_farm"]})

        # Same handler file hits module cache
        mod_a = addons_loader._load_backend_module("p3_sensor", handler_path)
        mod_b = addons_loader._load_backend_module("p3_sensor", handler_path)
        self.assertIs(mod_a, mod_b)

        # Mutate handler -> mtime/size changes -> automatically reloads
        handler_path.write_text(
            "LOAD_VERSION = 2\n"
            "def handle(action, params, sdk):\n"
            "    return {'v': LOAD_VERSION}\n",
            encoding="utf-8",
        )
        r2 = addons_loader.call_addon("p3_sensor", "ver", {}, core_db=self.db, api=self.api, addons_root=aroot)
        self.assertEqual(r2["result"]["v"], 2)

        # Invalid action names / non-dict params rejected
        with self.assertRaises(ValueError):
            addons_loader.call_addon("p3_sensor", "__import__", {}, core_db=self.db, api=self.api, addons_root=aroot)
        with self.assertRaises(ValueError):
            addons_loader.call_addon("p3_sensor", "ver", ["bad"], core_db=self.db, api=self.api, addons_root=aroot)

        # SDK DB / SQL / path boundaries
        sdk = addon_sdk.AddonSDK(
            addon_id="p3_sensor",
            addon_dir=adir,
            data_db_path=adir / "data" / "p3_sensor.db",
            assets_dir=adir / "assets",
            permissions=frozenset({"read_farm", "bogus_perm"}),
            core_db=self.db,
            api=self.api,
        )
        self.assertEqual(sdk.permissions, frozenset({"read_farm"}))
        with self.assertRaises(addon_sdk.AddonPermissionError):
            sdk.farm.select("SELECT name FROM sqlite_master")
        with self.assertRaises(addon_sdk.AddonPermissionError):
            sdk.farm.select("SELECT * FROM ai_providers")
        with self.assertRaises(ai_harness.HarnessSecurityError):
            sdk.db.execute("ATTACH DATABASE '/tmp/other.db' AS ext")
        with self.assertRaises(ai_harness.HarnessSecurityError):
            addon_sdk.AddonSDK(
                addon_id="p3_sensor",
                addon_dir=adir,
                data_db_path=self.tmp / "escape.db",
                assets_dir=adir / "assets",
                permissions=frozenset(),
                core_db=self.db,
            )

        # Remove clears cache & sys.modules cleanly
        addons_loader.remove_addon("p3_sensor", addons_root=aroot)
        self.assertNotIn("animals_farm_addon_p3_sensor", sys.modules)

    # ------------------------------------------------------------------
    # 4. AI Harness Approval Allowlist for list_config & groups_config
    # ------------------------------------------------------------------
    def test_ai_harness_allows_list_config_and_groups_config(self):
        self.api.call("toggle_animal_type", ["chicken", True])
        ex, _steps = ai_harness.make_harness_executor(
            self.db,
            self.api,
            addons_root=self.tmp / "addons",
            office_root=self.tmp / "office",
        )
        res = ex("species_configure_settings", {
            "code": "chicken",
            "settings_patch": {
                "list_config": {"display_mode": "groups", "organization_enabled": True},
                "groups_config": {"grouping_mode": "conditional", "enabled_dimensions": ["housing", "batch_cycle"]},
            },
            "summary": "Activer le suivi par groupes sur poulets",
        })
        self.assertEqual(res["status"], "approval_required", res)
        apr_id = res["approval"]["approval_id"]

        resolved = ai_harness.resolve_approval_request(
            self.db,
            apr_id,
            "approve",
            addons_root=self.tmp / "addons",
            office_root=self.tmp / "office",
        )
        self.assertEqual(resolved["status"], "approved", resolved)
        cfg = fe.get_species_settings(self.db, "chicken")
        self.assertEqual(cfg["list_config"]["display_mode"], "groups")
        self.assertTrue(cfg["list_config"]["organization_enabled"])
        self.assertEqual(cfg["groups_config"]["grouping_mode"], "conditional")
        self.assertEqual(cfg["groups_config"]["enabled_dimensions"], ["housing", "batch_cycle"])


if __name__ == "__main__":
    unittest.main()
