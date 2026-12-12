"""Addon scaffolding, file validation, static verify, and isolated runtime test suite."""
from __future__ import annotations

import ast
import configparser
import importlib.util
import json
import py_compile
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import traceback
import uuid
from pathlib import Path
from typing import Any

from .config_sandbox import (
    ADDONS_ROOT,
    ALLOWED_ADDON_EXTS,
    MAX_WORKSPACE_FILE_BYTES,
    ROOT_DIR,
    TEMPLATES_ROOT,
    HarnessSecurityError,
    _default_addons_root,
    _default_office_root,
    force_rmtree,
    resolve_safe_path,
    validate_addon_id,
)

# ----------------------------------------------------------- Addon Scaffolding

VALID_WIDGET_THEMES = ("glass", "forest", "surface")


def normalize_widget_theme(raw_theme: str = "", *, slot: str = "", category: str = "") -> str:
    th = str(raw_theme or "").strip().lower()
    if th in VALID_WIDGET_THEMES:
        return th
    if "dashboard" in str(slot or "").lower() or str(category or "").strip().lower() == "widget":
        return "glass"
    return "surface"


def _resolve_templates_root(addons_root: Path | None = None) -> Path:
    if addons_root is not None:
        cand = Path(addons_root) / "_templates"
        if cand.is_dir():
            return cand
    default_addons = _default_addons_root()
    if (default_addons / "_templates").is_dir():
        return default_addons / "_templates"
    if (ADDONS_ROOT / "_templates").is_dir():
        return ADDONS_ROOT / "_templates"
    return TEMPLATES_ROOT


def list_addon_templates(addons_root: Path | None = None) -> dict[str, Any]:
    """List empty starter templates (widgets, themes, dynamic function panels)."""
    from backend.agents.addons_loader import discover_templates
    aroot = _default_addons_root(addons_root)
    data = discover_templates(addons_root=aroot)
    return {
        **data,
        "usage": {
            "animated_widget": "Widget animé tableau de bord (template='animated_widget', category='widget', slot='nav,dashboard').",
            "function_panel": "Panneau fonctionnel dynamique pour page existante (template='function_panel', category='panel', slot='page:<route>').",
            "page": "Nouvelle page / section autonome (template='page', category='tool', slot='nav').",
            "themes": "Modèles de thèmes dédiés dans Addons/_templates/themes/ (dont glass).",
        },
    }


def _apply_template_tokens(text: str, tokens: dict[str, str]) -> str:
    out = str(text)
    for k, v in tokens.items():
        out = out.replace(f"{{{k}}}", str(v))
    return out


_HANDLER_TEMPLATE = '''"""Backend handler for addon {addon_id}."""
from __future__ import annotations


def handle(action: str, params: dict, sdk) -> dict:
    # Generic helpers & defaults available via sdk.preload.backend and sdk.preload.default_values
    act = str(action or "summary").strip()
    if act == "summary":
        return {{
            "addon_id": "{addon_id}",
            "value": "—",
            "unit": "",
            "note": "",
            "metrics": [],
            "permissions": sorted(sdk.permissions),
        }}
    raise ValueError(f"Action inconnue : {{act}}")
'''

_WIDGET_JS_TEMPLATE = '''(function () {{
  'use strict';
  if (!window.GT || !GT.addons) return;
  GT.addons.register('{addon_id}', {{
    load: function (ctx) {{
      return ctx.call('summary', {{}});
    }},
    renderDashboard: function (ctx) {{
      var d = (ctx && ctx.data) || {{}};
      var meta = (ctx && ctx.addon) || {{}};
      var isAr = typeof I18N !== 'undefined' && I18N.lang === 'ar';
      var defaultMetrics = [
        {{ label: isAr ? 'المؤشر 1' : 'Indicateur 1', value: '—' }},
        {{ label: isAr ? 'المؤشر 2' : 'Indicateur 2', value: '—' }},
        {{ label: isAr ? 'الحالة' : 'État', value: isAr ? 'جاهز' : 'Prêt' }},
      ];
      return GT.addons.renderWidget({{
        addon: meta,
        theme: meta.theme || '{theme}',
        icon: meta.icon || '{icon}',
        heroValue: d.value != null ? d.value : '—',
        heroUnit: d.unit || '',
        heroNote: d.note || (isAr ? 'قالب أداة فارغ جاهز للتخصيص' : 'Modèle widget vide prêt à personnaliser'),
        metrics: (Array.isArray(d.metrics) && d.metrics.length) ? d.metrics : defaultMetrics,
        footLeft: 'v' + (meta.version || '1.0.0') + ' · ' + (meta.theme || '{theme}'),
      }});
    }},
    renderPage: function (host, data, ctx) {{
      var card = this.renderDashboard({{
        data: data || {{}},
        addon: (ctx && ctx.addon) || {{}},
      }});
      host.innerHTML = '<div class="gt-addon-page">' + card + '</div>';
    }},
  }});
}})();
'''

_WIDGET_CSS_TEMPLATE = '''/* Styles spécifiques optionnels — la typographie (--display, --body, --mono)
   et les thèmes (.gt-wcard.is-theme-glass / forest / surface) viennent de l'application. */
'''

_FRONTEND_JS_TEMPLATE = '''(function () {{
  'use strict';
  if (!window.GT || !GT.addons) return;
  var esc = (window.AppCommon && window.AppCommon.esc) || function (v) {{ return String(v == null ? '' : v); }};
  GT.addons.register('{addon_id}', {{
    load: function (_meta, ctx) {{
      return ctx.callAddon('summary', {{}});
    }},
    renderPage: function (host, data, ctx) {{
      var meta = (ctx && ctx.addon) || {{}};
      if (GT.preload && typeof GT.preload.widgetCard === 'function') {{
        host.innerHTML = '<div class="gt-addon-page">' + GT.preload.widgetCard({{
          addon: meta,
          theme: meta.theme || '{theme}',
          icon: meta.icon || '{icon}',
          title: meta.name || '{addon_id}',
          subtitle: 'v' + (meta.version || '1.0.0') + (meta.description ? ' · ' + meta.description : ''),
          bodyHtml: '<pre class="gt-addon-pre">' + esc(JSON.stringify(data || {{}}, null, 2)) + '</pre>',
        }}) + '</div>';
        return;
      }}
      host.innerHTML =
        '<div class="gt-addon-page"><div class="gt-wcard is-theme-' + esc(meta.theme || '{theme}') + '">'
        + '<div class="gt-wcard-head"><div class="gt-wcard-titles"><h2 class="gt-wcard-title">' + esc(meta.name || '{addon_id}') + '</h2>'
        + '<p class="gt-wcard-sub">v' + esc(meta.version || '1.0.0') + (meta.description ? ' · ' + esc(meta.description) : '') + '</p></div></div>'
        + '<pre class="gt-addon-pre">' + esc(JSON.stringify(data || {{}}, null, 2)) + '</pre>'
        + '</div></div>';
    }},
  }});
}})();
'''

_FRONTEND_CSS_TEMPLATE = '''.gt-addon-pre {
  background: var(--paper-2);
  border: 1px solid var(--line);
  border-radius: 8px;
  padding: 10px 12px;
  font-family: var(--mono);
  font-size: 12.5px;
  overflow-x: auto;
}
'''


def _format_config_cfg(
    *,
    addon_id: str,
    name: str,
    name_ar: str = "",
    version: str = "1.0.0",
    description: str = "",
    description_ar: str = "",
    category: str = "tool",
    enabled: bool = False,
    slot: str = "nav",
    icon: str = "tools",
    theme: str = "glass",
    scopes: list[str] | None = None,
) -> str:
    cp = configparser.ConfigParser()
    cp["addon"] = {
        "id": addon_id,
        "name": name or addon_id,
        "name_ar": name_ar or name or addon_id,
        "version": version or "1.0.0",
        "description": description or "",
        "description_ar": description_ar or description or "",
        "category": category or "tool",
        "enabled": "true" if enabled else "false",
        "icon": icon or "tools",
    }
    cp["backend"] = {"entry": "backend/handler.py"}
    cp["frontend"] = {
        "slot": slot or "nav",
        "route": f"addon/{addon_id}",
        "theme": normalize_widget_theme(theme, slot=slot, category=category),
        "entry_js": "frontend/index.js",
        "entry_css": "frontend/style.css",
    }
    cp["data"] = {
        "db": f"data/{addon_id}.db",
        "assets_dir": "assets",
    }
    clean_scopes = [str(s).strip() for s in (scopes or ["read_farm"]) if str(s).strip()]
    cp["permissions"] = {"scopes": ", ".join(clean_scopes)}
    from io import StringIO
    buf = StringIO()
    cp.write(buf)
    return buf.getvalue()


def scaffold_addon(
    addon_id: str,
    name: str,
    *,
    name_ar: str = "",
    description: str = "",
    description_ar: str = "",
    category: str = "tool",
    slot: str = "nav",
    icon: str = "tools",
    theme: str = "",
    scopes: list[str] | None = None,
    template: str = "",
    addons_root: Path | None = None,
) -> dict[str, Any]:
    """Create a disabled draft Lego addon skeleton inside ``Addons/<addon_id>/``."""
    aroot = _default_addons_root(addons_root)
    aid = validate_addon_id(addon_id)
    aroot.mkdir(parents=True, exist_ok=True)
    addon_dir = resolve_safe_path(aroot, aid)
    existing_dir: Path | None = None
    if addon_dir.exists():
        existing_dir = addon_dir
    else:
        for child in aroot.iterdir():
            if child.is_dir() and not child.is_symlink() and child.name.lower() == aid:
                existing_dir = resolve_safe_path(aroot, child.name)
                break
    if existing_dir is not None:
        if (existing_dir / "config.cfg").is_file():
            raise ValueError(f"L'addon « {aid} » existe déjà.")
        # Leftover/orphaned folder without config.cfg (e.g. partial uninstall): clean it up
        force_rmtree(existing_dir)
    for sub in ("frontend", "backend", "data", "assets"):
        (addon_dir / sub).mkdir(parents=True, exist_ok=True)

    cat_clean = str(category or "tool").strip()
    slot_clean = str(slot or "nav").strip()
    tpl_req = str(template or "").strip().lower()
    is_panel = (
        tpl_req in ("panel", "function_panel")
        or cat_clean.lower() in ("panel", "function_panel")
        or "page:" in slot_clean.lower()
    )
    is_widget = (not is_panel) and (
        tpl_req in ("widget", "animated_widget")
        or cat_clean.lower() == "widget"
        or "dashboard" in slot_clean.lower()
    )
    chosen_template = "function_panel" if is_panel else ("animated_widget" if is_widget else "page")
    icon_clean = str(icon or ("dashboard" if is_widget else "tools")).strip()
    theme_clean = normalize_widget_theme(theme, slot=slot_clean, category=cat_clean)
    name_clean = str(name or aid).strip()
    name_ar_clean = str(name_ar or "").strip() or name_clean
    desc_clean = str(description or "").strip()
    desc_ar_clean = str(description_ar or "").strip() or desc_clean
    clean_scopes = [str(s).strip() for s in (scopes or ["read_farm"]) if str(s).strip()]

    cfg_text = _format_config_cfg(
        addon_id=aid,
        name=name_clean,
        name_ar=name_ar_clean,
        description=desc_clean,
        description_ar=desc_ar_clean,
        category=cat_clean,
        enabled=False,  # always disabled until verified and approved by user
        slot=slot_clean,
        icon=icon_clean,
        theme=theme_clean,
        scopes=clean_scopes,
    )
    (addon_dir / "config.cfg").write_text(cfg_text, encoding="utf-8")

    troot = _resolve_templates_root(aroot)
    tpl_dir: Path | None = None
    if chosen_template == "function_panel":
        tpl_dir = troot / "panels" / "function_panel"
    elif chosen_template == "animated_widget":
        tpl_dir = troot / "widgets" / "animated_widget"

    tokens = {
        "addon_id": aid,
        "name": name_clean,
        "name_ar": name_ar_clean,
        "description": desc_clean,
        "description_ar": desc_ar_clean,
        "category": cat_clean,
        "slot": slot_clean,
        "icon": icon_clean,
        "theme": theme_clean,
        "scopes": ", ".join(clean_scopes),
    }

    init_src = tpl_dir / "backend" / "__init__.py" if tpl_dir else None
    handler_src = tpl_dir / "backend" / "handler.py" if tpl_dir else None
    js_src = tpl_dir / "frontend" / "index.js" if tpl_dir else None
    css_src = tpl_dir / "frontend" / "style.css" if tpl_dir else None

    (addon_dir / "backend" / "__init__.py").write_text(
        init_src.read_text(encoding="utf-8") if init_src and init_src.is_file() else "",
        encoding="utf-8",
    )
    if handler_src and handler_src.is_file():
        handler_text = _apply_template_tokens(handler_src.read_text(encoding="utf-8"), tokens)
    else:
        handler_text = _HANDLER_TEMPLATE.format(addon_id=aid)
    (addon_dir / "backend" / "handler.py").write_text(handler_text, encoding="utf-8")

    if js_src and js_src.is_file():
        js_text = _apply_template_tokens(js_src.read_text(encoding="utf-8"), tokens)
    else:
        js_tpl = _WIDGET_JS_TEMPLATE if is_widget else _FRONTEND_JS_TEMPLATE
        js_text = js_tpl.format(addon_id=aid, theme=theme_clean, icon=icon_clean)
    (addon_dir / "frontend" / "index.js").write_text(js_text, encoding="utf-8")

    if css_src and css_src.is_file():
        css_text = _apply_template_tokens(css_src.read_text(encoding="utf-8"), tokens)
    else:
        css_text = _WIDGET_CSS_TEMPLATE if is_widget else _FRONTEND_CSS_TEMPLATE
    (addon_dir / "frontend" / "style.css").write_text(css_text, encoding="utf-8")

    return {
        "created": True,
        "addon_id": aid,
        "enabled": False,
        "theme": theme_clean,
        "template": chosen_template,
        "path": f"Addons/{aid}",
        "files": [
            "config.cfg",
            "backend/__init__.py",
            "backend/handler.py",
            "frontend/index.js",
            "frontend/style.css",
        ],
    }


def _is_addon_currently_enabled(addon_dir: Path) -> bool:
    from backend.agents.addons_loader import parse_addon_config
    cfg_path = addon_dir / "config.cfg"
    if not cfg_path.is_file():
        return False
    try:
        meta = parse_addon_config(cfg_path, addon_dir.name)
        return bool(meta.get("enabled"))
    except Exception:
        return True  # fail closed if unreadable


def write_addon_file(
    addon_id: str,
    rel_path: str,
    content: str,
    *,
    allow_live_edit: bool = False,
    addons_root: Path | None = None,
) -> dict[str, Any]:
    aroot = _default_addons_root(addons_root)
    aid = validate_addon_id(addon_id)
    addon_dir = resolve_safe_path(aroot, aid)
    if not addon_dir.is_dir():
        raise FileNotFoundError(f"Addon introuvable : {aid} (créez-le d'abord avec addon_scaffold).")

    target = resolve_safe_path(addon_dir, rel_path)
    ext = target.suffix.lower()
    if ext not in ALLOWED_ADDON_EXTS:
        raise HarnessSecurityError(f"Extension non autorisée dans Addons/ : {ext or '(aucune)'}")
    rel_clean = target.relative_to(addon_dir.resolve()).as_posix()

    if _is_addon_currently_enabled(addon_dir) and not allow_live_edit:
        raise HarnessSecurityError(
            f"L'addon « {aid} » est actuellement activé : désactivez-le ou demandez confirmation avant modification."
        )

    text = str(content or "")
    if len(text.encode("utf-8")) > MAX_WORKSPACE_FILE_BYTES:
        raise HarnessSecurityError("Fichier trop volumineux (max 256 Ko).")

    # Prevent silently flipping enabled=true inside config.cfg during draft writes
    if rel_clean == "config.cfg" and not allow_live_edit:
        text = re.sub(r"(?im)^(\s*enabled\s*=\s*)(true|1|yes|on)\s*$", r"\1false", text)

    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")
    return {
        "written": True,
        "addon_id": aid,
        "path": f"Addons/{aid}/{rel_clean}",
        "size_bytes": len(text.encode("utf-8")),
    }


def read_addon_file(addon_id: str, rel_path: str, addons_root: Path | None = None) -> dict[str, Any]:
    aroot = _default_addons_root(addons_root)
    aid = validate_addon_id(addon_id)
    addon_dir = resolve_safe_path(aroot, aid)
    if not addon_dir.is_dir():
        raise FileNotFoundError(f"Addon introuvable : {aid}")
    target = resolve_safe_path(addon_dir, rel_path)
    if not target.is_file():
        raise FileNotFoundError(f"Fichier introuvable : Addons/{aid}/{rel_path}")
    return {
        "addon_id": aid,
        "path": target.relative_to(addon_dir.resolve()).as_posix(),
        "content": target.read_text(encoding="utf-8", errors="replace"),
    }


def verify_addon(addon_id: str, addons_root: Path | None = None) -> dict[str, Any]:
    """Validate manifest, Python syntax/AST, JSON assets, and JS syntax (if Node available)."""
    from backend.agents.addons_loader import load_addon_manifest

    aroot = _default_addons_root(addons_root)
    aid = validate_addon_id(addon_id)
    addon_dir = resolve_safe_path(aroot, aid)
    if not addon_dir.is_dir():
        return {"ok": False, "addon_id": aid, "errors": [f"Addon introuvable : {aid}"], "warnings": [], "checks": []}

    errors: list[str] = []
    warnings: list[str] = []
    checks: list[dict[str, Any]] = []

    try:
        manifest = load_addon_manifest(addon_dir)
        checks.append({"check": "manifest", "ok": True, "detail": f"id={manifest['id']} v{manifest['version']}"})
    except Exception as exc:
        errors.append(f"config.cfg : {exc}")
        checks.append({"check": "manifest", "ok": False, "detail": str(exc)})
        manifest = None

    # Check Python files syntax & compile
    for py_file in sorted(addon_dir.rglob("*.py")):
        rel = py_file.relative_to(addon_dir).as_posix()
        try:
            src = py_file.read_text(encoding="utf-8")
            ast.parse(src, filename=str(py_file))
            py_compile.compile(str(py_file), doraise=True)
            checks.append({"check": f"python:{rel}", "ok": True})
        except Exception as exc:
            errors.append(f"Syntaxe Python ({rel}) : {exc}")
            checks.append({"check": f"python:{rel}", "ok": False, "detail": str(exc)})

    # Check JSON files
    for json_file in sorted(addon_dir.rglob("*.json")):
        rel = json_file.relative_to(addon_dir).as_posix()
        try:
            json.loads(json_file.read_text(encoding="utf-8"))
            checks.append({"check": f"json:{rel}", "ok": True})
        except Exception as exc:
            errors.append(f"JSON invalide ({rel}) : {exc}")
            checks.append({"check": f"json:{rel}", "ok": False, "detail": str(exc)})

    # Node.js syntax + non-module script-body check for JS files (loaded via new Function)
    node_bin = shutil.which("node")
    js_files = sorted(addon_dir.rglob("*.js"))
    if js_files:
        entry_js_rel = (manifest.get("entry_js") if manifest else "") or "frontend/index.js"
        if node_bin:
            for js_file in js_files:
                rel = js_file.relative_to(addon_dir).as_posix()
                try:
                    proc = subprocess.run(
                        [
                            node_bin,
                            "-e",
                            "const fs=require('fs');const s=fs.readFileSync(process.argv[1],'utf8');"
                            "new Function('GT','AC','Bridge','I18N',s);",
                            str(js_file),
                        ],
                        capture_output=True, text=True, timeout=8, check=False,
                    )
                    if proc.returncode == 0:
                        checks.append({"check": f"js:{rel}", "ok": True})
                    else:
                        raw_err = (proc.stderr or proc.stdout or "syntax error").strip().splitlines()
                        msg = (raw_err[0] if len(raw_err) == 1 else " | ".join(raw_err[-3:]))[:220]
                        errors.append(f"Syntaxe JS ({rel}) : {msg} — utilisez GT.addons.register(...) sans import/export.")
                        checks.append({"check": f"js:{rel}", "ok": False, "detail": msg})
                except Exception as exc:
                    warnings.append(f"Vérification JS ignorée ({rel}) : {exc}")
        else:
            for js_file in js_files:
                rel = js_file.relative_to(addon_dir).as_posix()
                src_js = js_file.read_text(encoding="utf-8", errors="replace")
                if re.search(r"(?m)^\s*(export|import)\b", src_js):
                    msg = "Les mots-clés ES module (import/export) ne sont pas pris en charge ; utilisez GT.addons.register(...)."
                    errors.append(f"Syntaxe JS ({rel}) : {msg}")
                    checks.append({"check": f"js:{rel}", "ok": False, "detail": msg})
            if not errors:
                warnings.append("Node.js absent : vérification syntaxique JS complète ignorée.")

        entry_js_path = resolve_safe_path(addon_dir, entry_js_rel)
        if entry_js_path.is_file():
            entry_src = entry_js_path.read_text(encoding="utf-8", errors="replace")
            if "GT.addons.register" not in entry_src:
                msg = f"{entry_js_rel} doit enregistrer l'addon via GT.addons.register('{aid}', {{ ... }})."
                errors.append(msg)
                checks.append({"check": "js:register", "ok": False, "detail": msg})
            else:
                checks.append({"check": "js:register", "ok": True})

    if manifest and manifest.get("backend_entry"):
        entry_path = resolve_safe_path(addon_dir, manifest["backend_entry"])
        if entry_path.is_file():
            src = entry_path.read_text(encoding="utf-8", errors="replace")
            if "def handle(" not in src and "ACTIONS" not in src:
                warnings.append("Le module backend ne définit pas encore de fonction handle(action, params, sdk).")

    return {
        "ok": len(errors) == 0,
        "addon_id": aid,
        "errors": errors,
        "warnings": warnings,
        "checks": checks,
    }


# ------------------------------------------------ Automated Code Testing Suite

_NODE_FRONTEND_TEST_RUNNER = r"""
const fs = require('fs');
const path = require('path');
const jsPath = process.argv[1];
const aid = process.argv[2];
const meta = JSON.parse(process.argv[3] || '{}');
const sampleData = JSON.parse(process.argv[4] || '{}');
const repoRoot = process.argv[5] || process.cwd();
const code = fs.readFileSync(jsPath, 'utf8');
const preloadBackendPath = path.join(repoRoot, 'backend', 'code_preload', 'helpers.js');
const preloadUiPath = path.join(repoRoot, 'frontend', 'ui_preload', 'blocks.js');
const preloadBackendCode = fs.existsSync(preloadBackendPath) ? fs.readFileSync(preloadBackendPath, 'utf8') : '';
const preloadUiCode = fs.existsSync(preloadUiPath) ? fs.readFileSync(preloadUiPath, 'utf8') : '';

function Raw(s) { this.s = String(s == null ? '' : s); }
Raw.prototype.toString = function () { return this.s; };
const ESC = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' };
const esc = s => String(s == null ? '' : s).replace(/[&<>"']/g, c => ESC[c]);
const raw = s => new Raw(s);
const val = v => v instanceof Raw ? v.s : Array.isArray(v) ? v.map(val).join('') : esc(v);
const html = (strs, ...vals) => new Raw(strs.reduce((o, s, i) => o + s + (i < vals.length ? val(vals[i]) : ''), ''));

function makeEl(tag) {
  const el = {
    tagName: String(tag || 'DIV').toUpperCase(),
    _html: '',
    textContent: '',
    value: '',
    checked: false,
    dataset: {},
    style: {},
    classList: { add() {}, remove() {}, toggle() {}, contains() { return false; } },
    setAttribute() {},
    getAttribute() { return ''; },
    addEventListener() {},
    removeEventListener() {},
    appendChild(ch) { return ch; },
    insertAdjacentElement() {},
    remove() {},
    querySelector() { return makeEl('div'); },
    querySelectorAll() { return []; },
  };
  Object.defineProperty(el, 'innerHTML', {
    get() { return this._html; },
    set(v) { this._html = String(v == null ? '' : v); },
  });
  return el;
}

const docStub = {
  head: makeEl('head'),
  body: makeEl('body'),
  documentElement: { lang: 'fr', dir: 'ltr', setAttribute() {} },
  createElement(tag) { return makeEl(tag); },
  getElementById() { return null; },
  querySelector() { return null; },
  querySelectorAll() { return []; },
  addEventListener() {},
  removeEventListener() {},
};

async function runForLang(lang) {
  const registry = Object.create(null);
  const I18N = {
    lang,
    t: (k, v) => {
      let s = String(k == null ? '' : k);
      if (v) s = s.replace(/\{(\w+)\}/g, (m, n) => (v[n] == null ? m : v[n]));
      return s;
    },
    dual: k => String(k == null ? '' : k),
  };
  const t = (k, v) => I18N.t(k, v);
  const dual = (k) => I18N.dual(k);
  const fmt = {
    parse: (s) => (s ? new Date(String(s)) : null),
    today: () => new Date('2026-01-01T00:00:00Z'),
    days: () => 0,
    num: (n) => (n == null || Number.isNaN(Number(n)) ? '—' : String(n)),
    int: (n) => (n == null || Number.isNaN(Number(n)) ? '—' : String(Math.round(Number(n)))),
    date: (s) => String(s || '—'),
    dayMonth: (s) => String(s || '—'),
    long: (s) => String(s || '—'),
    rel: (n) => String(n == null ? '—' : n),
    late: (n) => String(n == null ? '—' : n),
  };
  const GT = {
    esc, raw, html, t, dual, fmt,
    meta: { today: '2026-01-01', farm_name: 'Test Farm' },
    pages: {},
    ui: {},
    cache: {},
    $: () => null,
    $$: () => [],
    icon: (name) => raw('<svg data-ic="' + esc(name || 'tools') + '"></svg>'),
    head: (title, sub, act) => html`<div class="page-head"><h1>${title}</h1><div>${sub || ''}</div><div>${act || ''}</div></div>`,
    section: (title, body, aside) => html`<section><h2>${title}${aside || ''}</h2>${body || ''}</section>`,
    empty: (title, text) => html`<div class="empty-state"><b>${title}</b>${text || ''}</div>`,
    phasePill: (p) => html`<span class="pill">${p || ''}</span>`,
    alertPills: (l) => (l || []).map(a => html`<span class="pill red">${a}</span>`),
    tag: (r) => html`<a class="tag">${(r && r.number) || ''}</a>`,
    rerender() {},
    toast() {},
    error() {},
    addons: {
      THEMES: ['glass', 'forest', 'surface'],
      normalizeTheme: (th) => (['glass', 'forest', 'surface'].includes(String(th || '').toLowerCase()) ? String(th).toLowerCase() : 'glass'),
      titleOf: (a) => (lang === 'ar' ? (a.name_ar || a.name || a.id) : (a.name || a.name_ar || a.id)),
      animateCard() {},
      register(id, def) {
        if (!id || !def || typeof def !== 'object') throw new Error('GT.addons.register attend un objet valide');
        registry[String(id)] = def;
      },
      renderFunctionPanel(opts) {
        if (!opts || typeof opts !== 'object' || Array.isArray(opts) || opts.tagName || opts.nodeType) {
          throw new Error('GT.addons.renderFunctionPanel(opts) attend un objet { addon: ctx.addon, title, body, ... }.');
        }
        if (GT.preload && typeof GT.preload.functionPanel === 'function') {
          return String(GT.preload.functionPanel(opts));
        }
        const addon = opts.addon || null;
        const title = String(opts.title != null ? opts.title : (addon ? GT.addons.titleOf(addon) : 'Panneau'));
        const body = opts.body ? (typeof opts.body === 'object' && typeof opts.body.s === 'string' ? opts.body.s : String(opts.body)) : '';
        return '<section class="gt-fn-panel is-theme-' + esc(opts.theme || 'surface') + '"><div class="gt-fn-panel-head"><h3 class="gt-fn-panel-title">' + esc(title) + '</h3></div><div class="gt-fn-panel-body">' + body + '</div></section>';
      },
      renderWidget(opts) {
        if (arguments.length !== 1) {
          throw new Error('GT.addons.renderWidget(opts) prend UN SEUL argument objet { addon: ctx.addon, theme, icon, heroValue, heroUnit, metrics } — ne passez pas ctx.host ou un second argument.');
        }
        if (!opts || typeof opts !== 'object' || Array.isArray(opts) || opts.tagName || opts.nodeType) {
          throw new Error('GT.addons.renderWidget(opts) : opts invalide (vous avez probablement passé ctx.host qui est undefined). Passez GT.addons.renderWidget({ addon: ctx.addon, ... }).');
        }
        const o = opts;
        const addon = o.addon || null;
        const title = String(o.title != null ? o.title : (addon ? GT.addons.titleOf(addon) : 'Addon'));
        if (!addon && o.title == null) {
          throw new Error('GT.addons.renderWidget(opts) doit inclure addon: ctx.addon ou title.');
        }
        if (title === 'Addon' && String(meta.name || '') !== 'Addon') {
          throw new Error('GT.addons.renderWidget(opts) a résolu le titre générique "Addon" — passez addon: ctx.addon.');
        }
        const heroVal = o.heroValue != null ? String(o.heroValue).trim() : '';
        const heroNote = o.heroNote != null ? String(o.heroNote).trim() : '';
        const metrics = Array.isArray(o.metrics) ? o.metrics : [];
        const bodyHtml = o.bodyHtml ? String(o.bodyHtml).trim() : '';
        if (heroVal === '' && heroNote === '' && metrics.length === 0 && bodyHtml === '') {
          throw new Error('GT.addons.renderWidget(opts) est vide : fournissez heroValue, heroNote, metrics ou bodyHtml.');
        }
        const metricsHtml = metrics.map(m => '<div>' + esc((m && m.label) || '') + ': ' + esc((m && m.value != null) ? m.value : '') + '</div>').join('');
        return '<section class="gt-wcard is-theme-' + esc(o.theme || 'glass') + '"><h3 class="gt-wcard-title">' + esc(title) + '</h3><div>' + esc(heroVal || heroNote) + '</div>' + metricsHtml + bodyHtml + '</section>';
      },
    },
  };
  const calledActions = [];
  const Bridge = {
    call: async (method, targetAid, actName) => {
      if (method === 'addon_call') {
        if (actName) calledActions.push(String(actName));
        return { addon_id: aid, action: actName || 'summary', result: sampleData };
      }
      return {};
    },
  };
  const AC = { GT, esc, raw, html, t, dual, fmt, $: () => null, $$: () => [] };
  globalThis.window = globalThis;
  globalThis.globalThis = globalThis;
  globalThis.document = docStub;
  globalThis.GT = GT;
  globalThis.AC = AC;
  globalThis.AppCommon = AC;
  globalThis.Bridge = Bridge;
  globalThis.I18N = I18N;
  if (preloadBackendCode) {
    new Function(preloadBackendCode)();
  }
  if (preloadUiCode) {
    new Function(preloadUiCode)();
  }
  GT.preload = globalThis.PreloadUI || {};
  GT.preloadBackend = globalThis.PreloadBackend || {};
  AC.PreloadUI = GT.preload;
  AC.PreloadBackend = GT.preloadBackend;

  const fn = new Function('GT', 'AC', 'Bridge', 'I18N', code);
  fn(GT, AC, Bridge, I18N);

  const def = registry[aid];
  if (!def) {
    throw new Error(`L'addon "${aid}" ne s'est pas enregistré via GT.addons.register('${aid}', ...)`);
  }

  const ctxCall = async (act) => {
    if (act) calledActions.push(String(act));
    return sampleData;
  };
  const ctx = {
    meta, addon: meta, data: sampleData, Bridge, GT, I18N, t,
    preload: GT.preload, preloadBackend: GT.preloadBackend,
    call: ctxCall, callAddon: ctxCall, root: makeEl('main'),
  };

  let loaded = sampleData;
  if (typeof def.load === 'function') {
    const outLoad = def.load.length <= 1 ? await def.load(ctx) : await def.load(meta, ctx);
    if (outLoad !== undefined && outLoad !== null) loaded = outLoad;
  }
  const ctxLoaded = Object.assign({}, ctx, { data: loaded });
  const slots = Array.isArray(meta.slots) ? meta.slots : ['nav'];
  const outputs = {};

  if (slots.includes('dashboard') && typeof def.renderDashboard !== 'function') {
    throw new Error('Slot "dashboard" déclaré mais renderDashboard(ctx) est manquant.');
  }
  if (typeof def.renderDashboard === 'function') {
    const wrap = makeEl('div');
    const out = def.renderDashboard.length <= 1 ? def.renderDashboard(ctxLoaded) : def.renderDashboard(wrap, ctxLoaded);
    const str = out && typeof out === 'object' && typeof out.s === 'string' ? out.s : (typeof out === 'string' ? out : wrap.innerHTML);
    const trimmed = String(str || '').trim();
    if (!trimmed) throw new Error('renderDashboard(ctx) a retourné une sortie vide.');
    if (/<h3[^>]*class=["'][^"']*gt-wcard-title[^"']*["'][^>]*>\s*Addon\s*<\/h3>/i.test(trimmed) && String(meta.name || '') !== 'Addon') {
      throw new Error('renderDashboard(ctx) a rendu le titre générique "Addon" — vérifiez GT.addons.renderWidget({ addon: ctx.addon, ... }).');
    }
    outputs.dashboard_len = trimmed.length;
  }

  const pageSlot = slots.find(s => s.startsWith('page:')) || '';
  if (typeof def.renderPanel === 'function') {
    const outP = await def.renderPanel(pageSlot || 'page:dashboard', ctxLoaded, makeEl('div'));
    const strP = outP && typeof outP === 'object' && typeof outP.s === 'string' ? outP.s : String(outP || '');
    if (!strP.trim()) throw new Error('renderPanel(slotName, ctx) a retourné une sortie vide.');
    outputs.panel_len = strP.length;
  }

  if (typeof def.renderPage === 'function') {
    const host = makeEl('div');
    await def.renderPage(host, loaded, ctxLoaded);
    if (!host.innerHTML || !host.innerHTML.trim()) throw new Error('renderPage(host, data, ctx) n\'a pas rempli host.innerHTML.');
    outputs.page_len = host.innerHTML.length;
  } else if (typeof def.renderSpecies === 'function') {
    const out = await def.renderSpecies(ctxLoaded);
    const str = out && typeof out === 'object' && typeof out.s === 'string' ? out.s : String(out || '');
    if (!str.trim()) throw new Error('renderSpecies(ctx) a retourné une sortie vide.');
    outputs.species_len = str.length;
  } else if (typeof def.renderSlot === 'function') {
    const out = await def.renderSlot(pageSlot || 'species', ctxLoaded);
    const str = out && typeof out === 'object' && typeof out.s === 'string' ? out.s : String(out || '');
    if (!str.trim()) throw new Error('renderSlot(slotName, ctx) a retourné une sortie vide.');
    outputs.slot_len = str.length;
  } else if (typeof def.render === 'function') {
    const out = def.render(ctxLoaded);
    const str = out && typeof out === 'object' && typeof out.s === 'string' ? out.s : String(out || '');
    if (!str.trim()) throw new Error('render(ctx) a retourné une sortie vide.');
    outputs.page_len = str.length;
  } else if (slots.includes('nav') && typeof def.renderDashboard !== 'function') {
    throw new Error('Slot "nav" déclaré mais ni renderPage(host, data, ctx) ni render(ctx) n\'est défini.');
  } else if (slots.some(s => ['species', 'species_overview', 'species_tab'].includes(s)) && typeof def.renderDashboard !== 'function') {
    throw new Error('Slot espèce déclaré mais renderSpecies / renderSlot / renderPage / render est manquant.');
  } else if (pageSlot && typeof def.renderPanel !== 'function' && typeof def.renderDashboard !== 'function') {
    throw new Error('Slot page ("' + pageSlot + '") déclaré mais renderPanel(slotName, ctx) ou renderSlot(slotName, ctx) est manquant.');
  }
  if (typeof def.bind === 'function') {
    await def.bind(makeEl('main'), ctxLoaded);
  }
  return { lang, ok: true, outputs, called_actions: Array.from(new Set(calledActions)) };
}

(async () => {
  const results = [];
  const allActions = new Set();
  for (const l of ['fr', 'ar']) {
    const res = await runForLang(l);
    results.push(res);
    (res.called_actions || []).forEach(a => allActions.add(a));
  }
  process.stdout.write(JSON.stringify({ ok: true, langs: results, called_actions: Array.from(allActions) }));
})().catch((err) => {
  process.stderr.write((err && (err.stack || err.message)) || String(err));
  process.exit(1);
});
"""


def _check_css_syntax(css_text: str) -> str | None:
    """Quick structural validation of CSS braces & block comments (ignores strings)."""
    in_comment = False
    in_str: str | None = None
    depth = 0
    i = 0
    n = len(css_text)
    while i < n:
        ch = css_text[i]
        nxt = css_text[i + 1] if i + 1 < n else ""
        if in_comment:
            if ch == "*" and nxt == "/":
                in_comment = False
                i += 2
                continue
        elif in_str:
            if ch == "\\":
                i += 2
                continue
            if ch == in_str:
                in_str = None
        else:
            if ch == "/" and nxt == "*":
                in_comment = True
                i += 2
                continue
            if ch in ('"', "'"):
                in_str = ch
            elif ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth < 0:
                    return "Accolade fermante '}' en trop dans le CSS."
        i += 1
    if in_comment:
        return "Commentaire CSS '/*' non fermé."
    if depth != 0:
        return "Accolades '{' / '}' déséquilibrées dans le CSS."
    return None


def _create_isolated_empty_farm_db(tmp_dir: Path) -> Any:
    """Minimal read-only SQLite DB stub for standalone addon testing when core_db=None."""
    db_path = tmp_dir / "_stub_farm.db"
    con = sqlite3.connect(str(db_path))
    con.row_factory = sqlite3.Row
    con.executescript(
        "CREATE TABLE IF NOT EXISTS cows(id INTEGER PRIMARY KEY, number TEXT, race TEXT, phase TEXT, barn TEXT, active INTEGER DEFAULT 1);"
        "CREATE TABLE IF NOT EXISTS heifers(id INTEGER PRIMARY KEY, number TEXT, race TEXT, phase TEXT, active INTEGER DEFAULT 1);"
        "CREATE TABLE IF NOT EXISTS calves(id INTEGER PRIMARY KEY, number TEXT, active INTEGER DEFAULT 1);"
        "CREATE TABLE IF NOT EXISTS milk(id INTEGER PRIMARY KEY, day TEXT, lactating INTEGER, delivered REAL, calves_milk REAL, self_milk REAL, worker TEXT, barn TEXT);"
        "CREATE TABLE IF NOT EXISTS fodder(id INTEGER PRIMARY KEY, name TEXT, stock_kg REAL, price REAL);"
        "CREATE TABLE IF NOT EXISTS finance(id INTEGER PRIMARY KEY, day TEXT, kind TEXT, amount REAL, category TEXT, note TEXT);"
        "CREATE TABLE IF NOT EXISTS tasks(id INTEGER PRIMARY KEY, title TEXT, due_date TEXT, done INTEGER DEFAULT 0);"
        "CREATE TABLE IF NOT EXISTS alerts(id INTEGER PRIMARY KEY, cow_number TEXT, kind TEXT, resolved INTEGER DEFAULT 0);"
        "CREATE TABLE IF NOT EXISTS animals_species(id INTEGER PRIMARY KEY, kind TEXT, name TEXT, count INTEGER DEFAULT 0);"
        "CREATE TABLE IF NOT EXISTS warehouse_items(id INTEGER PRIMARY KEY, name TEXT, qty REAL DEFAULT 0, unit TEXT);"
        "CREATE TABLE IF NOT EXISTS parcels(id INTEGER PRIMARY KEY, name TEXT, area_ha REAL DEFAULT 0, stage TEXT);"
        "CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT);"
    )
    con.commit()

    class _StubDB:
        def __init__(self, connection):
            self.con = connection

        def settings(self) -> dict[str, Any]:
            return {"farm_name": "Test Farm"}

    return _StubDB(con), con


def test_addon(
    addon_id: str,
    *,
    addons_root: Path | None = None,
    core_db: Any = None,
    office_root: Path | None = None,
) -> dict[str, Any]:
    """Automated Code Testing Suite for an addon (static verify + isolated backend & frontend runtime tests)."""
    from backend.agents.addons_loader import load_addon_manifest
    from asstant.addon_sdk import AddonSDK

    aroot = _default_addons_root(addons_root)
    _ = _default_office_root(office_root)
    aid = validate_addon_id(addon_id)

    ver = verify_addon(aid, addons_root=aroot)
    errors: list[str] = list(ver.get("errors") or [])
    warnings: list[str] = list(ver.get("warnings") or [])
    checks: list[dict[str, Any]] = list(ver.get("checks") or [])

    addon_dir = resolve_safe_path(aroot, aid)
    if not addon_dir.is_dir():
        return {
            "ok": False,
            "addon_id": aid,
            "backend_ok": False,
            "frontend_ok": False,
            "checks": checks,
            "errors": errors or [f"Addon introuvable : {aid}"],
            "warnings": warnings,
        }

    manifest = None
    try:
        manifest = load_addon_manifest(addon_dir)
    except Exception as exc:
        if not any("config.cfg" in e for e in errors):
            errors.append(f"config.cfg : {exc}")
        return {
            "ok": False,
            "addon_id": aid,
            "backend_ok": False,
            "frontend_ok": False,
            "checks": checks,
            "errors": errors,
            "warnings": warnings,
        }

    # CSS structural check
    entry_css_rel = manifest.get("entry_css") or ""
    if entry_css_rel:
        css_path = resolve_safe_path(addon_dir, entry_css_rel)
        if css_path.is_file():
            css_err = _check_css_syntax(css_path.read_text(encoding="utf-8", errors="replace"))
            if css_err:
                errors.append(f"CSS ({entry_css_rel}) : {css_err}")
                checks.append({"check": f"test:css:{entry_css_rel}", "ok": False, "detail": css_err})
            else:
                checks.append({"check": f"test:css:{entry_css_rel}", "ok": True})

    # Backend isolated runtime execution
    backend_ok = True
    sample_summary: dict[str, Any] = {}
    be_rel = manifest.get("backend_entry") or ""
    if be_rel and not any(c.get("check", "").startswith("python:") and not c.get("ok") for c in checks):
        be_path = resolve_safe_path(addon_dir, be_rel)
        tmp_mod_name = f"_gt_test_addon_{aid}_{uuid.uuid4().hex[:8]}"
        with tempfile.TemporaryDirectory(prefix=f"gt_test_{aid}_") as tmp_str:
            tmp_dir = Path(tmp_str)
            stub_db = None
            stub_con = None
            eff_core_db = core_db
            if eff_core_db is None:
                stub_db, stub_con = _create_isolated_empty_farm_db(tmp_dir)
                eff_core_db = stub_db
            assets_dir = resolve_safe_path(addon_dir, manifest.get("assets_dir") or "assets")
            sdk = AddonSDK(
                addon_id=aid,
                addon_dir=addon_dir,
                data_db_path=tmp_dir / f"{aid}.db",
                assets_dir=assets_dir,
                permissions=frozenset(manifest.get("permissions") or []),
                core_db=eff_core_db,
                api=None,
                office_root=tmp_dir / "office",
                sandbox_data_root=tmp_dir,
            )
            try:
                spec = importlib.util.spec_from_file_location(tmp_mod_name, str(be_path))
                if spec is None or spec.loader is None:
                    raise ImportError(f"Impossible de charger {be_rel}")
                mod = importlib.util.module_from_spec(spec)
                sys.modules[tmp_mod_name] = mod
                spec.loader.exec_module(mod)

                has_handle = callable(getattr(mod, "handle", None))
                actions_map = getattr(mod, "ACTIONS", None)
                if not has_handle and not isinstance(actions_map, dict):
                    raise AttributeError("Le backend doit définir handle(action, params, sdk) ou ACTIONS.")

                if has_handle:
                    out = mod.handle("summary", {}, sdk)
                else:
                    act_name = "summary" if "summary" in actions_map else next(iter(actions_map), "")
                    if not act_name or not callable(actions_map.get(act_name)):
                        raise ValueError("Aucune action appelable trouvée dans ACTIONS.")
                    out = actions_map[act_name]({}, sdk)

                # Result must be strictly JSON serializable
                json.dumps(out, ensure_ascii=False)
                if isinstance(out, dict):
                    sample_summary = out
                checks.append({"check": "test:backend_runtime", "ok": True, "detail": "action summary OK"})
            except Exception as exc:
                backend_ok = False
                tb_lines = [line.strip() for line in traceback.format_exc(limit=3).strip().splitlines() if line.strip()]
                detail = f"{exc} ({tb_lines[-1] if tb_lines else ''})"
                errors.append(f"Test backend ({be_rel}) : {detail}")
                checks.append({"check": "test:backend_runtime", "ok": False, "detail": detail[:220]})
            finally:
                sys.modules.pop(tmp_mod_name, None)
                if stub_con is not None:
                    try:
                        stub_con.close()
                    except Exception:
                        pass
    elif any(c.get("check", "").startswith("python:") and not c.get("ok") for c in checks):
        backend_ok = False

    # Frontend isolated Node.js DOM/hook runtime execution (FR + AR)
    frontend_ok = True
    entry_js_rel = manifest.get("entry_js") or ""
    if entry_js_rel and not any(c.get("check", "").startswith("js:") and not c.get("ok") for c in checks):
        entry_js_path = resolve_safe_path(addon_dir, entry_js_rel)
        node_bin = shutil.which("node")
        if node_bin and entry_js_path.is_file():
            meta_payload = {
                "id": manifest["id"],
                "name": manifest["name"],
                "name_ar": manifest["name_ar"],
                "version": manifest["version"],
                "description": manifest["description"],
                "description_ar": manifest["description_ar"],
                "category": manifest["category"],
                "icon": manifest["icon"],
                "theme": manifest["theme"],
                "slots": manifest["slots"],
                "slot": manifest["slot"],
            }
            try:
                proc = subprocess.run(
                    [
                        node_bin,
                        "-e",
                        _NODE_FRONTEND_TEST_RUNNER,
                        str(entry_js_path),
                        aid,
                        json.dumps(meta_payload, ensure_ascii=False),
                        json.dumps(sample_summary, ensure_ascii=False, default=str),
                        str(ROOT_DIR),
                    ],
                    capture_output=True,
                    text=True,
                    timeout=10,
                    check=False,
                )
                if proc.returncode == 0:
                    checks.append({"check": "test:frontend_runtime", "ok": True, "detail": "FR+AR render OK"})
                    # Verify every backend action invoked during frontend load/render also works in backend/handler.py
                    try:
                        node_out = json.loads(proc.stdout or "{}")
                        called_actions = [str(x).strip() for x in (node_out.get("called_actions") or []) if str(x).strip()]
                    except Exception:
                        called_actions = []
                    extra_actions = [x for x in called_actions if x != "summary"]
                    if extra_actions and backend_ok and be_rel:
                        be_path = resolve_safe_path(addon_dir, be_rel)
                        par_mod_name = f"_gt_test_par_{aid}_{uuid.uuid4().hex[:8]}"
                        with tempfile.TemporaryDirectory(prefix=f"gt_par_{aid}_") as ptmp_str:
                            ptmp_dir = Path(ptmp_str)
                            pstub_db = None
                            pstub_con = None
                            peff_core = core_db
                            if peff_core is None:
                                pstub_db, pstub_con = _create_isolated_empty_farm_db(ptmp_dir)
                                peff_core = pstub_db
                            psdk = AddonSDK(
                                addon_id=aid,
                                addon_dir=addon_dir,
                                data_db_path=ptmp_dir / f"{aid}.db",
                                assets_dir=resolve_safe_path(addon_dir, manifest.get("assets_dir") or "assets"),
                                permissions=frozenset(manifest.get("permissions") or []),
                                core_db=peff_core,
                                api=None,
                                office_root=ptmp_dir / "office",
                                sandbox_data_root=ptmp_dir,
                            )
                            try:
                                pspec = importlib.util.spec_from_file_location(par_mod_name, str(be_path))
                                pmod = importlib.util.module_from_spec(pspec)
                                sys.modules[par_mod_name] = pmod
                                pspec.loader.exec_module(pmod)
                                for act_name in extra_actions:
                                    try:
                                        if callable(getattr(pmod, "handle", None)):
                                            pout = pmod.handle(act_name, {}, psdk)
                                        else:
                                            amap = getattr(pmod, "ACTIONS", {})
                                            if act_name not in amap or not callable(amap[act_name]):
                                                raise ValueError(f"Action inconnue : {act_name}")
                                            pout = amap[act_name]({}, psdk)
                                        json.dumps(pout, ensure_ascii=False)
                                        checks.append({"check": f"test:parity:{act_name}", "ok": True})
                                    except Exception as exc:  # noqa: BLE001
                                        backend_ok = False
                                        frontend_ok = False
                                        msg = f"Test parité frontend/backend : l'action '{act_name}' appelée par {entry_js_rel} échoue côté backend ({exc})."
                                        errors.append(msg)
                                        checks.append({"check": f"test:parity:{act_name}", "ok": False, "detail": str(exc)[:200]})
                            finally:
                                sys.modules.pop(par_mod_name, None)
                                if pstub_con is not None:
                                    try:
                                        pstub_con.close()
                                    except Exception:
                                        pass
                else:
                    frontend_ok = False
                    raw_lines = (proc.stderr or proc.stdout or "runtime error").strip().splitlines()
                    msg = (raw_lines[0] if len(raw_lines) == 1 else " | ".join(raw_lines[:3]))[:240]
                    errors.append(f"Test frontend ({entry_js_rel}) : {msg}")
                    checks.append({"check": "test:frontend_runtime", "ok": False, "detail": msg})
            except Exception as exc:
                warnings.append(f"Test frontend Node ignoré : {exc}")
        elif not node_bin:
            warnings.append("Node.js absent : exécution runtime frontend ignorée.")
    elif any(c.get("check", "").startswith("js:") and not c.get("ok") for c in checks):
        frontend_ok = False

    return {
        "ok": len(errors) == 0,
        "addon_id": aid,
        "backend_ok": backend_ok,
        "frontend_ok": frontend_ok,
        "checks": checks,
        "errors": errors,
        "warnings": warnings,
    }
