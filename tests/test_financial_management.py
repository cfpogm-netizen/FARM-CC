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
    assert.ok(hOv.includes('data-fm-tab="overview"'));
    assert.ok(hOv.includes('data-fm-tab="production"'));
    assert.ok(hOv.includes('data-fm-tab="ledger"'));
    assert.ok(hOv.includes('data-open-cost-drawer'));
    assert.ok(hOv.includes('fm-domain-grid'));
    assert.ok(hOv.includes('<svg'));
    assert.ok(hOv.includes('data-go="#/finance/cows"'));
    assert.ok(hOv.includes('data-go="#/finance/crops"'));
    assert.ok(hOv.includes('data-go="#/finance/operations"'));
    assert.ok(hOv.includes('data-go="#/finance/energy"'));
    assert.ok(hOv.includes('<div class="chart-donut"'));
    assert.ok(!hOv.includes('&lt;div') && !hOv.includes('&lt;svg'), `[${lang}] overview contains escaped HTML!`);
    assert.ok(hOv.includes(lang === 'ar' ? 'الإدارة المالية' : 'Gestion financière'));

    // Dedicated detail subpages
    for (const sp of ['cows', 'livestock', 'crops', 'operations', 'energy']) {
      const dSp = await sandbox.GT.pages.finance.load(sp);
      const hSp = sandbox.GT.pages.finance.view(dSp).s;
      assert.ok(hSp.includes('data-go="#/finance"'), `[${lang}] subpage ${sp} missing back link`);
      assert.ok(hSp.includes('<svg'), `[${lang}] subpage ${sp} missing chart SVG`);
      assert.ok(!hSp.includes('&lt;div') && !hSp.includes('&lt;svg'), `[${lang}] subpage ${sp} contains escaped HTML!`);
      assert.ok(hSp.includes('data-open-cost-drawer'), `[${lang}] subpage ${sp} missing drawer CTA`);
    }

    // Production & Species subtabs via #/costs/*
    for (const sub of ['all', 'general', 'cows', 'sheep', 'crop', 'overhead']) {
      const dC = await sandbox.GT.pages.costs.load(sub);
      const hC = sandbox.GT.pages.costs.view(dC).s;
      assert.ok(hC.includes(`data-cost-tab="${sub}"`), `[${lang}] missing cost subtab ${sub}`);
      assert.ok(hC.includes('aria-selected="true" data-cost-tab') || hC.includes(`aria-selected="true" data-cost-tab="${sub}"`), `[${lang}] ${sub} not active`);
    }

    // Ledger & Custom Costs / Payables (#/finance/ledger & #/finance/custom)
    const dLed = await sandbox.GT.pages.finance.load('ledger');
    const hLed = sandbox.GT.pages.finance.view(dLed).s;
    assert.ok(hLed.includes('id="tx-table"'));
    assert.ok(hLed.includes('id="cost-table"'));
    assert.ok(hLed.includes('id="pay-table"'));
    assert.ok(hLed.includes('data-cost-status-filter'));
    assert.ok(hLed.includes(lang === 'ar' ? 'إيراد' : 'Recette'));
    assert.ok(hLed.includes(lang === 'ar' ? 'مصروف' : 'Dépense'));

    const dCust = await sandbox.GT.pages.finance.load('custom');
    assert.strictEqual(dCust.costStatusFilter, 'custom');
  }

  // Verify Cost Drawer renders cleanly
  const dSample = await sandbox.GT.pages.finance.load();
  sandbox.FarmSections.Farm.FinancialManagement.drawer.open(dSample, { presetDomain: 'energy' });
  assert.ok(getEl('dlg').innerHTML.includes('fm-drawer-form'));
  assert.ok(getEl('dlg').innerHTML.includes('custom_category'));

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
