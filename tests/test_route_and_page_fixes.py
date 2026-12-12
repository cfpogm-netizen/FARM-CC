"""Regression tests for multi-species subtitles, Cows redirects, rations alias,
settings/developer icon destructuring, and PageCommon split-page exports."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class RouteAndPageFixesTests(unittest.TestCase):
    def test_pages_routes_subtitles_redirects_and_exports(self):
        tmp_dir = Path(tempfile.mkdtemp(prefix="af_route_fixes_"))
        try:
            tmp_db = tmp_dir / "test.db"
            shutil.copy(ROOT / "Data" / "animals_farm.db", tmp_db)

            node_script = r"""
const fs = require('fs');
const path = require('path');
const vm = require('vm');
const assert = require('assert');
const { spawn } = require('child_process');

const root = process.env.AF_ROOT;
const dbPath = process.env.AF_TEST_DB;

const pyWorker = spawn('python3', ['-c', `
import json, sys
from backend.core.db import DB
from backend.api import FarmApi
api = FarmApi(DB(${JSON.stringify(dbPath)}), frontend="test")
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
  location: { protocol: 'http:', hash: '#/dashboard', href: 'http://127.0.0.1/#/dashboard' },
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

  // 1. PageCommon exports required by split pages
  for (const fn of ['exportRecords', 'exportRecordsXlsx', 'importCsv', 'icon']) {
    assert.strictEqual(typeof sandbox.PageCommon[fn], 'function', `PageCommon.${fn} must be a function`);
  }

  for (const lang of ['fr', 'ar']) {
    sandbox.I18N.setLang(lang);

    // 2. Cows dashboard & non-settings tabs must NOT show settings subtitle
    for (const tab of ['overview', 'dashboard', 'production', 'groups', 'genealogy', 'growth']) {
      const d = await sandbox.GT.pages.species.load('cows', tab);
      const htmlStr = sandbox.GT.pages.species.view(d, 'cows', tab).s;
      assert.ok(
        !htmlStr.includes('Configuration complète des vaches') && !htmlStr.includes('إعدادات الأبقار الكاملة'),
        `[${lang}] species/cows/${tab} leaked settings subtitle`
      );
    }

    // 2b. Cows settings MUST show settings subtitle
    {
      const d = await sandbox.GT.pages.species.load('cows', 'settings');
      const htmlStr = sandbox.GT.pages.species.view(d, 'cows', 'settings').s;
      const expectedSub = lang === 'ar' ? 'إعدادات الأبقار الكاملة' : 'Configuration complète des vaches';
      assert.ok(htmlStr.includes(expectedSub), `[${lang}] species/cows/settings missing settings subtitle`);
    }

    // 3. Cows redirect routes must NOT flash "Espèce introuvable" / "النوع غير موجود"
    for (const [tab, subKey] of [['list', undefined], ['health', undefined], ['nutrition', undefined], ['food', undefined], ['rations', undefined], ['habitats', undefined], ['tasks', undefined], ['production', 'milk']]) {
      const d = await sandbox.GT.pages.species.load('cows', tab, subKey);
      const htmlStr = sandbox.GT.pages.species.view(d, 'cows', tab, subKey).s;
      assert.ok(
        !htmlStr.includes('Espèce introuvable') && !htmlStr.includes('النوع غير موجود'),
        `[${lang}] species/cows/${tab} flashed species-not-found`
      );
    }

    // 4. Non-cows species rations tab must render nutrition content (not blank)
    for (const code of ['chicken', 'sheep', 'fish']) {
      const d = await sandbox.GT.pages.species.load(code, 'rations');
      const htmlStr = sandbox.GT.pages.species.view(d, code, 'rations').s;
      const expectedText = lang === 'ar' ? 'المستودع المركزي' : 'Entrepôt central';
      assert.ok(htmlStr.includes(expectedText), `[${lang}] species/${code}/rations rendered empty body`);
    }

    // 5. settings/developer must render without ReferenceError
    {
      const d = await sandbox.GT.pages.settings.load('developer');
      const htmlStr = sandbox.GT.pages.settings.view(d, 'developer').s;
      assert.ok(htmlStr.includes('data-go="#/developer"'), `[${lang}] settings/developer missing Studio link`);
    }

    // 6. Agricultural plan route must resolve to the dedicated page
    {
      assert.strictEqual(sandbox.GT.pages['agricultural-plan'], sandbox.GT.pages.agricultural_plan);
      const htmlStr = sandbox.GT.pages.agricultural_plan.view([]).s;
      assert.ok(htmlStr.includes('data-plan-form'), `[${lang}] agricultural plan missing form`);
      assert.ok(htmlStr.includes('data-plan-map'), `[${lang}] agricultural plan missing map`);
    }
  }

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
        finally:
            shutil.rmtree(tmp_dir, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
