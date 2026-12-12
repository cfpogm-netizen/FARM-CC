"""Tests for the technician-first Bureau IA (AI Office) backend and frontend rendering."""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

SERVER_DIR = Path(__file__).resolve().parent.parent
if str(SERVER_DIR) not in sys.path:
    sys.path.insert(0, str(SERVER_DIR))

from asstant import ai_harness, ai_providers  # noqa: E402
from backend.core.db import DB  # noqa: E402
from backend.api import FarmApi  # noqa: E402


class TestAiOfficeTechnicianUI(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory(prefix="test_office_ui_")
        self.tmp_path = Path(self.tmp.name)
        self.office_dir = self.tmp_path / "ai_office"
        self.office_dir.mkdir(parents=True, exist_ok=True)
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

    def test_real_office_workspace_files_preserved_and_filtered(self):
        real_root = ai_harness.OFFICE_ROOT
        self.assertTrue((real_root / "README.md").is_file())
        self.assertTrue((real_root / "daily_briefings" / "bienvenue.md").is_file())
        self.assertTrue((real_root / "accounting_notes" / "comptable_ia.md").is_file())

        visible = ai_harness.list_office_files(
            office_root=real_root,
            include_agent_history=False,
            include_system=False,
        )
        paths = {f["path"] for f in visible}
        self.assertNotIn("README.md", paths)
        self.assertNotIn("daily_briefings/bienvenue.md", paths)
        self.assertFalse(any(p.startswith("history_agent/") for p in paths))
        self.assertIn("accounting_notes/comptable_ia.md", paths)
        acct = next(f for f in visible if f["path"] == "accounting_notes/comptable_ia.md")
        self.assertEqual(acct["title"], "Note IA")
        self.assertEqual(acct["service"], "accounting")

    def test_system_filtering_human_metadata_and_technician_notes(self):
        (self.office_dir / "README.md").write_text("# Internal README\nDocs", encoding="utf-8")
        (self.office_dir / "daily_briefings").mkdir(parents=True, exist_ok=True)
        (self.office_dir / "daily_briefings" / "bienvenue.md").write_text("# Bienvenue\nAddons/foo/bar.py", encoding="utf-8")
        (self.office_dir / "history_agent").mkdir(parents=True, exist_ok=True)
        (self.office_dir / "history_agent" / "agent_edit.md").write_text("# Diff\n```diff\n@@ -1 +1 @@\n```", encoding="utf-8")
        (self.office_dir / "analysis").mkdir(parents=True, exist_ok=True)
        (self.office_dir / "analysis" / "soil_lab_20260401.md").write_text(
            "# Bilan hydrique et NPK — Parcelle Nord\n\n"
            "Voir aussi `Addons/soil_driver/handler.py` et `analysis/soil_lab.md`.\n\n"
            "| Indicateur | Valeur |\n| --- | --- |\n| Azote (N) | 42 ppm |\n\n"
            "> Action recommandée : irriguer 25 minutes demain matin.\n\n"
            "```diff\n@@ -1,2 +1,2 @@\n-old\n+new\n```\n",
            encoding="utf-8",
        )

        with patch.object(ai_harness, "OFFICE_ROOT", self.office_dir):
            created = self._ok(self.api.call(
                "office_create_note",
                ["Vérifier salinité Parcelle Nord", "EC élevée après fertigation.", "soil", "urgent"],
            ))
            self.assertTrue(created["path"].startswith("technician_notes/"))
            self.assertTrue(created["path"].endswith(".md"))
            self.assertEqual(created["service"], "soil")
            self.assertEqual(created["author_role"], "technician")
            self.assertEqual(created["priority"], "urgent")
            self.assertTrue((self.office_dir / created["path"]).is_file())

            # Arabic technician note title works cleanly without colliding
            created_ar = self._ok(self.api.call(
                "office_create_note",
                ["فحص رطوبة التربة في القطاع الشمالي", "يرجى مراجعة قياسات الرطوبة بعد الري.", "soil", "normal"],
            ))
            self.assertTrue(created_ar["path"].startswith("technician_notes/"))
            self.assertNotEqual(created["path"], created_ar["path"])

            listed = self._ok(self.api.call("office_list", [None, None, False]))
            files = listed["files"]
            paths = {f["path"] for f in files}
            self.assertEqual(len(files), 3)
            self.assertIn("analysis/soil_lab_20260401.md", paths)
            self.assertNotIn("README.md", paths)
            self.assertNotIn("daily_briefings/bienvenue.md", paths)

            soil_rep = next(f for f in files if f["path"] == "analysis/soil_lab_20260401.md")
            self.assertEqual(soil_rep["title"], "Bilan hydrique et NPK — Parcelle Nord")
            self.assertEqual(soil_rep["service"], "soil")
            for forbidden in (".md", "Addons/", "analysis/", "README", "bienvenue"):
                self.assertNotIn(forbidden, soil_rep["preview"])

            doc = self._ok(self.api.call("office_read", ["analysis/soil_lab_20260401.md"]))
            self.assertNotIn("Addons/", doc["clean_content"])
            self.assertNotIn("diff --git", doc["clean_content"])
            self.assertNotIn("@@", doc["clean_content"])
            self.assertIn("Azote (N)", doc["clean_content"])

            # Verify AI agent context includes recent technician notes
            notes_for_ai = ai_harness.list_technician_notes_for_ai(office_root=self.office_dir)
            self.assertGreaterEqual(len(notes_for_ai), 2)
            ctx = ai_providers.build_farm_context(self.db, self.api)
            self.assertTrue(any(n["title"] == "Vérifier salinité Parcelle Nord" for n in ctx["technician_notes"]))

            # System files remain protected against deletion
            for protected in ("README.md", "daily_briefings/bienvenue.md", "history_agent/agent_edit.md"):
                with self.assertRaises(ai_harness.HarnessSecurityError):
                    ai_harness.delete_office_file(protected, office_root=self.office_dir)

            # Technician notes can be deleted cleanly
            del_res = self._ok(self.api.call("office_delete", [created["path"]]))
            self.assertTrue(del_res["deleted"])

    def test_frontend_office_renders_zero_it_jargon_in_fr_and_ar(self):
        script = r"""
const fs = require('fs');
const vm = require('vm');
const path = require('path');

const i18nCode = fs.readFileSync(path.join(process.cwd(), 'frontend/i18n.js'), 'utf8');
const officeCode = fs.readFileSync(path.join(process.cwd(), 'frontend/sections/extensions/office.js'), 'utf8');

function runLang(lang) {
  const ctx = {
    globalThis: null,
    window: {},
    localStorage: { getItem: () => null, setItem: () => {} },
    navigator: { language: lang },
    document: { documentElement: { setAttribute: () => {} } },
    console,
  };
  ctx.globalThis = ctx;
  ctx.window = ctx;
  vm.createContext(ctx);
  vm.runInContext(i18nCode, ctx);
  ctx.I18N.lang = lang;

  const esc = s => String(s == null ? '' : s)
    .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  class RawHtml { constructor(s) { this.s = String(s); } toString() { return this.s; } }
  const raw = s => new RawHtml(s);
  const html = (strings, ...vals) => {
    let out = '';
    for (let i = 0; i < strings.length; i++) {
      out += strings[i];
      if (i < vals.length) {
        const v = vals[i];
        if (Array.isArray(v)) out += v.map(x => (x instanceof RawHtml ? x.s : esc(x))).join('');
        else if (v instanceof RawHtml) out += v.s;
        else out += esc(v);
      }
    }
    return raw(out);
  };
  const t = (k, vars) => ctx.I18N.t(k, vars);

  ctx.PageCommon = {
    html, raw, esc, t,
    fmt: { int: n => String(n), date: s => String(s || '') },
    $: () => null,
    $$: () => [],
    icon: name => raw(`<svg data-icon="${esc(name)}"></svg>`),
    P: {},
    call: async () => ({}),
    head: (title, sub, acts) => html`<header><h1>${title}</h1><p>${sub}</p><div>${acts}</div></header>`,
  };
  ctx.GT = { refresh: () => {}, rerender: () => {}, form: () => {}, confirm: async () => true, toast: () => {}, error: () => {} };

  vm.runInContext(officeCode, ctx);

  const sample = {
    services: ['soil', 'daily', 'accounting', 'equipment', 'technician', 'general'],
    files: [
      {
        path: 'analysis/soil_lab_20260401.md',
        name: 'soil_lab_20260401.md',
        service: 'soil',
        title: 'Bilan hydrique — Parcelle Nord',
        author_role: 'ai',
        priority: 'normal',
        date_iso: '2026-04-01',
        preview: 'Azote 42 ppm · Humidité optimale après irrigation.',
        size_bytes: 2048,
      },
      {
        path: 'technician_notes/note_20260402_001.md',
        name: 'note_20260402_001.md',
        service: 'soil',
        title: 'Contrôle salinité secteur B',
        author_role: 'technician',
        priority: 'urgent',
        date_iso: '2026-04-02',
        preview: 'Vérifier la conductivité électrique avant le prochain cycle.',
        size_bytes: 1024,
      },
    ],
    activeDoc: {
      path: 'analysis/soil_lab_20260401.md',
      name: 'soil_lab_20260401.md',
      service: 'soil',
      title: 'Bilan hydrique — Parcelle Nord',
      author_role: 'ai',
      priority: 'normal',
      date_iso: '2026-04-01',
      clean_content: '## Synthèse\n\n| Élément | Valeur |\n| --- | --- |\n| Azote (N) | 42 ppm |\n\n> Irriguer demain matin pendant 25 min.',
    },
  };

  const rendered = String(ctx.PageCommon.P.office.view(sample));
  return { title: ctx.PageCommon.P.office.title(), html: rendered };
}

console.log(JSON.stringify({ fr: runLang('fr'), ar: runLang('ar') }));
"""
        proc = subprocess.run(
            ["node", "-e", script],
            cwd=str(SERVER_DIR),
            capture_output=True,
            text=True,
            check=True,
        )
        out = json.loads(proc.stdout)
        forbidden = [
            ".md",
            "README",
            "bienvenue",
            "Addons/",
            "asstant/",
            "daily_briefings/",
            "accounting_notes/",
            "hardware_guides/",
            "history_agent/",
            "technician_notes/",
            " Ko",
            "[object Object]",
            "undefined",
        ]
        import re
        for lang_code in ("fr", "ar"):
            rendered = out[lang_code]["html"]
            visible_text = re.sub(r"<[^>]+>", " ", rendered)
            self.assertIn("Bilan hydrique — Parcelle Nord", visible_text)
            self.assertIn("Contrôle salinité secteur B", visible_text)
            self.assertIn("Azote (N)", visible_text)
            for bad in forbidden:
                self.assertNotIn(bad, visible_text, f"Forbidden token {bad!r} leaked in visible {lang_code} UI")
                self.assertNotIn(bad, out[lang_code]["title"], f"Forbidden token {bad!r} in {lang_code} title")
        self.assertIn("Laisser une note à l’IA", out["fr"]["html"])
        self.assertIn("ترك ملاحظة للذكاء الاصطناعي", out["ar"]["html"])
        self.assertEqual(out["fr"]["title"], "Bureau IA")
        self.assertEqual(out["ar"]["title"], "مكتب الذكاء الاصطناعي")


if __name__ == "__main__":
    unittest.main()
