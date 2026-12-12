"""Safe Lego Addon Loader & Discovery (``backend/addons_loader.py``).

Discovers ``Addons/*/config.cfg``, validates manifests & sandboxed relative paths,
isolates backend execution with per-addon exception quarantine (a faulty addon
reports ``status='error'`` cleanly without crashing the server), and supports
enable / disable / remove and safe asset reading for both HTTP and Qt WebChannel.

Zero Qt imports.
"""
from __future__ import annotations

import configparser
import copy
import gc
import importlib
import importlib.util
import json
import re
import shutil
import sys
import threading
import traceback
from pathlib import Path
from typing import Any

from asstant.addon_sdk import AddonSDK, VALID_PERMISSIONS
from asstant.ai_harness import (
    ADDONS_ROOT,
    HarnessSecurityError,
    OFFICE_ROOT,
    force_rmtree,
    resolve_safe_path,
    validate_addon_id,
)

ALLOWED_ASSET_EXTS = frozenset({".js", ".css", ".html", ".json", ".svg", ".txt", ".md", ".csv"})
MAX_ASSET_BYTES = 256 * 1024
VALID_WIDGET_THEMES = ("glass", "forest", "surface")
_VALID_ACTION_RE = re.compile(r"^[a-zA-Z][a-zA-Z0-9_.-]{0,63}$")

_CACHE_LOCK = threading.RLock()
_MANIFEST_CACHE: dict[str, tuple[tuple[int, int], dict[str, Any]]] = {}
_MODULE_CACHE: dict[str, tuple[str, tuple[int, int], Any]] = {}


def _file_sig(path: Path) -> tuple[int, int]:
    st = path.stat()
    return (int(st.st_mtime_ns), int(st.st_size))


def invalidate_addon_cache(addon_id: str | None = None, *, unload_module: bool = False) -> None:
    """Clear manifest (and optionally backend module) caches for one or all addons."""
    with _CACHE_LOCK:
        if addon_id is None:
            _MANIFEST_CACHE.clear()
            if unload_module:
                for entry_key, (aid, _sig, _mod) in list(_MODULE_CACHE.items()):
                    mod_prefix = f"animals_farm_addon_{aid}"
                    for k in [m for m in list(sys.modules) if m == mod_prefix or m.startswith(mod_prefix + ".")]:
                        sys.modules.pop(k, None)
                    _MODULE_CACHE.pop(entry_key, None)
            else:
                _MODULE_CACHE.clear()
            return
        aid = validate_addon_id(addon_id)
        for cfg_key in list(_MANIFEST_CACHE):
            _sig, cached_manifest = _MANIFEST_CACHE[cfg_key]
            if cached_manifest.get("id") == aid:
                _MANIFEST_CACHE.pop(cfg_key, None)
        if unload_module:
            for entry_key, (cached_aid, _sig, _mod) in list(_MODULE_CACHE.items()):
                if cached_aid == aid:
                    _MODULE_CACHE.pop(entry_key, None)
            mod_prefix = f"animals_farm_addon_{aid}"
            for k in [m for m in list(sys.modules) if m == mod_prefix or m.startswith(mod_prefix + ".")]:
                sys.modules.pop(k, None)


def _normalize_theme(raw_theme: Any, *, slot: str = "", category: str = "") -> str:
    th = str(raw_theme or "").strip().lower()
    if th in VALID_WIDGET_THEMES:
        return th
    if "dashboard" in str(slot or "").lower() or str(category or "").strip().lower() == "widget":
        return "glass"
    return "surface"


def _parse_bool(raw: Any, default: bool = False) -> bool:
    if isinstance(raw, bool):
        return raw
    s = str(raw or "").strip().lower()
    if s in ("1", "true", "yes", "on", "oui"):
        return True
    if s in ("0", "false", "no", "off", "non", ""):
        return False
    return default


def parse_addon_config(cfg_path: Path, folder_name: str) -> dict[str, Any]:
    """Parse INI (or JSON fallback) ``config.cfg`` into a normalized manifest dict."""
    text = cfg_path.read_text(encoding="utf-8", errors="replace").strip()
    if not text:
        raise ValueError("config.cfg est vide.")

    if text.startswith("{"):
        raw = json.loads(text)
        if not isinstance(raw, dict):
            raise ValueError("config.cfg JSON invalide.")
        aid = validate_addon_id(raw.get("id") or folder_name)
        fe = raw.get("frontend") if isinstance(raw.get("frontend"), dict) else {}
        be = raw.get("backend") if isinstance(raw.get("backend"), dict) else {}
        dt = raw.get("data") if isinstance(raw.get("data"), dict) else {}
        perms_raw = raw.get("permissions") or raw.get("scopes") or []
        if isinstance(perms_raw, str):
            perms = [p.strip() for p in perms_raw.split(",") if p.strip()]
        else:
            perms = [str(p).strip() for p in perms_raw if str(p).strip()]
        slot_val = str(fe.get("slot") or raw.get("slot") or "nav").strip()
        cat_val = str(raw.get("category") or "tool").strip()
        return {
            "id": aid,
            "name": str(raw.get("name") or aid).strip(),
            "name_ar": str(raw.get("name_ar") or raw.get("name") or aid).strip(),
            "version": str(raw.get("version") or "1.0.0").strip(),
            "description": str(raw.get("description") or "").strip(),
            "description_ar": str(raw.get("description_ar") or raw.get("description") or "").strip(),
            "category": cat_val,
            "enabled": _parse_bool(raw.get("enabled"), False),
            "icon": str(raw.get("icon") or "tools").strip(),
            "theme": _normalize_theme(fe.get("theme") or raw.get("theme"), slot=slot_val, category=cat_val),
            "backend_entry": str(be.get("entry") or raw.get("backend_entry") or "backend/handler.py").strip(),
            "slot": slot_val,
            "route": str(fe.get("route") or f"addon/{aid}").strip(),
            "entry_js": str(fe.get("entry_js") or "").strip(),
            "entry_css": str(fe.get("entry_css") or "").strip(),
            "data_db": str(dt.get("db") or f"data/{aid}.db").strip(),
            "assets_dir": str(dt.get("assets_dir") or "assets").strip(),
            "permissions": [p for p in perms if p in VALID_PERMISSIONS],
            "format": "json",
        }

    cp = configparser.ConfigParser()
    cp.read_string(text)
    if not cp.has_section("addon"):
        raise ValueError("Section [addon] manquante dans config.cfg.")

    aid = validate_addon_id(cp.get("addon", "id", fallback=folder_name))
    if aid != folder_name.lower():
        raise ValueError(f"L'id « {aid} » doit correspondre au dossier « {folder_name} ».")

    raw_scopes = cp.get("permissions", "scopes", fallback="") if cp.has_section("permissions") else ""
    perms = [s.strip() for s in raw_scopes.split(",") if s.strip() and s.strip() in VALID_PERMISSIONS]

    cat_val = cp.get("addon", "category", fallback="tool").strip()
    slot_val = cp.get("frontend", "slot", fallback="nav").strip() if cp.has_section("frontend") else "nav"
    raw_theme = cp.get("frontend", "theme", fallback="").strip() if cp.has_section("frontend") else ""
    return {
        "id": aid,
        "name": cp.get("addon", "name", fallback=aid).strip(),
        "name_ar": cp.get("addon", "name_ar", fallback="").strip() or cp.get("addon", "name", fallback=aid).strip(),
        "version": cp.get("addon", "version", fallback="1.0.0").strip(),
        "description": cp.get("addon", "description", fallback="").strip(),
        "description_ar": cp.get("addon", "description_ar", fallback="").strip() or cp.get("addon", "description", fallback="").strip(),
        "category": cat_val,
        "enabled": _parse_bool(cp.get("addon", "enabled", fallback="false"), False),
        "icon": cp.get("addon", "icon", fallback="tools").strip(),
        "theme": _normalize_theme(raw_theme, slot=slot_val, category=cat_val),
        "backend_entry": cp.get("backend", "entry", fallback="backend/handler.py").strip() if cp.has_section("backend") else "backend/handler.py",
        "slot": slot_val,
        "route": cp.get("frontend", "route", fallback=f"addon/{aid}").strip() if cp.has_section("frontend") else f"addon/{aid}",
        "entry_js": cp.get("frontend", "entry_js", fallback="").strip() if cp.has_section("frontend") else "",
        "entry_css": cp.get("frontend", "entry_css", fallback="").strip() if cp.has_section("frontend") else "",
        "data_db": cp.get("data", "db", fallback=f"data/{aid}.db").strip() if cp.has_section("data") else f"data/{aid}.db",
        "assets_dir": cp.get("data", "assets_dir", fallback="assets").strip() if cp.has_section("data") else "assets",
        "permissions": perms,
        "format": "ini",
    }


def load_addon_manifest(addon_dir: Path) -> dict[str, Any]:
    """Validate an addon directory and resolve all declared relative paths safely."""
    cfg_path = addon_dir / "config.cfg"
    if not cfg_path.is_file():
        raise FileNotFoundError("Fichier config.cfg manquant.")
    cfg_key = str(cfg_path.resolve())
    sig = _file_sig(cfg_path)
    manifest: dict[str, Any] | None = None
    with _CACHE_LOCK:
        cached = _MANIFEST_CACHE.get(cfg_key)
        if cached and cached[0] == sig:
            manifest = copy.deepcopy(cached[1])
    if manifest is None:
        manifest = parse_addon_config(cfg_path, addon_dir.name)
        slots = [s.strip().lower() for s in str(manifest.get("slot") or "nav").split(",") if s.strip()]
        manifest["slots"] = slots or ["nav"]
        with _CACHE_LOCK:
            _MANIFEST_CACHE[cfg_key] = (sig, copy.deepcopy(manifest))
    # Validate all relative paths strictly inside addon_dir and check file presence
    for key in ("backend_entry", "entry_js", "entry_css", "data_db", "assets_dir"):
        rel = manifest.get(key) or ""
        if rel:
            resolve_safe_path(addon_dir, rel)
    if manifest["backend_entry"]:
        be = resolve_safe_path(addon_dir, manifest["backend_entry"])
        if not be.is_file():
            raise FileNotFoundError(f"Point d'entrée backend introuvable : {manifest['backend_entry']}")
    if manifest["entry_js"]:
        js = resolve_safe_path(addon_dir, manifest["entry_js"])
        if not js.is_file():
            raise FileNotFoundError(f"Script frontend introuvable : {manifest['entry_js']}")
    if manifest["entry_css"]:
        css = resolve_safe_path(addon_dir, manifest["entry_css"])
        if not css.is_file():
            raise FileNotFoundError(f"Feuille CSS introuvable : {manifest['entry_css']}")
    return copy.deepcopy(manifest)


def _load_backend_module(addon_id: str, entry_path: Path):
    mod_name = f"animals_farm_addon_{addon_id}"
    resolved_key = str(entry_path.resolve())
    sig = _file_sig(entry_path)
    with _CACHE_LOCK:
        cached = _MODULE_CACHE.get(resolved_key)
        if cached and cached[0] == addon_id and cached[1] == sig:
            mod = cached[2]
            if sys.modules.get(mod_name) is mod:
                return mod
        spec = importlib.util.spec_from_file_location(mod_name, str(entry_path))
        if spec is None or spec.loader is None:
            raise ImportError(f"Impossible de charger le module {entry_path.name}")
        mod = importlib.util.module_from_spec(spec)
        sys.modules[mod_name] = mod
        try:
            spec.loader.exec_module(mod)
            if not callable(getattr(mod, "handle", None)) and not isinstance(getattr(mod, "ACTIONS", None), dict):
                raise AttributeError("Le module backend doit définir handle(action, params, sdk) ou ACTIONS.")
        except Exception:
            sys.modules.pop(mod_name, None)
            _MODULE_CACHE.pop(resolved_key, None)
            raise
        _MODULE_CACHE[resolved_key] = (addon_id, sig, mod)
        return mod


def discover_addons(addons_root: Path | None = None, *, preload_enabled: bool = False) -> list[dict[str, Any]]:
    """Safely discover all addons under ``Addons/*/config.cfg``."""
    aroot = addons_root or ADDONS_ROOT
    if not aroot.is_dir():
        return []
    addons: list[dict[str, Any]] = []
    for folder in sorted(aroot.iterdir(), key=lambda p: p.name.lower()):
        if not folder.is_dir() or folder.name.startswith((".", "_")):
            continue
        cfg_file = folder / "config.cfg"
        if not cfg_file.is_file():
            continue
        try:
            manifest = load_addon_manifest(folder)
            status = "enabled" if manifest["enabled"] else "disabled"
            err_msg = ""
            if preload_enabled and manifest["enabled"] and manifest.get("backend_entry"):
                be_path = resolve_safe_path(folder, manifest["backend_entry"])
                _load_backend_module(manifest["id"], be_path)
            addons.append({
                **manifest,
                "status": status,
                "error": err_msg,
                "folder": folder.name,
            })
        except Exception as exc:  # noqa: BLE001 - fault isolation: faulty addon never crashes host
            addons.append({
                "id": folder.name.lower(),
                "name": folder.name,
                "name_ar": folder.name,
                "version": "—",
                "description": "",
                "description_ar": "",
                "category": "tool",
                "enabled": False,
                "icon": "warn",
                "slots": [],
                "route": f"addon/{folder.name.lower()}",
                "entry_js": "",
                "entry_css": "",
                "permissions": [],
                "status": "error",
                "error": str(exc),
                "folder": folder.name,
            })
    return addons


def discover_templates(addons_root: Path | None = None) -> dict[str, list[dict[str, Any]]]:
    """List available starter templates under ``Addons/_templates/{widgets,themes,panels}``."""
    aroot = addons_root or ADDONS_ROOT
    troot = aroot / "_templates"
    if not troot.is_dir():
        fallback = Path(__file__).resolve().parent.parent.parent / "Addons" / "_templates"
        if fallback.is_dir():
            troot = fallback
    out: dict[str, list[dict[str, Any]]] = {"widgets": [], "themes": [], "panels": []}
    if not troot.is_dir():
        return out

    for kind in ("widgets", "panels"):
        kdir = troot / kind
        if not kdir.is_dir():
            continue
        for folder in sorted(kdir.iterdir(), key=lambda p: p.name.lower()):
            if not folder.is_dir() or folder.name.startswith("."):
                continue
            files = sorted(
                p.relative_to(folder).as_posix()
                for p in folder.rglob("*")
                if p.is_file()
            )
            out[kind].append({
                "id": folder.name,
                "kind": kind[:-1],
                "path": f"Addons/_templates/{kind}/{folder.name}",
                "has_config": (folder / "config.cfg").is_file(),
                "has_frontend": (folder / "frontend" / "index.js").is_file(),
                "has_backend": (folder / "backend" / "handler.py").is_file(),
                "files": files,
            })

    themes_dir = troot / "themes"
    if themes_dir.is_dir():
        for folder in sorted(themes_dir.iterdir(), key=lambda p: p.name.lower()):
            if not folder.is_dir() or folder.name.startswith("."):
                continue
            meta_file = folder / "theme.json"
            meta: dict[str, Any] = {}
            if meta_file.is_file():
                try:
                    loaded = json.loads(meta_file.read_text(encoding="utf-8"))
                    if isinstance(loaded, dict):
                        meta = loaded
                except Exception:
                    meta = {}
            out["themes"].append({
                "id": str(meta.get("id") or folder.name),
                "folder": folder.name,
                "name": str(meta.get("name") or folder.name),
                "name_ar": str(meta.get("name_ar") or meta.get("name") or folder.name),
                "description": str(meta.get("description") or ""),
                "css_class": str(meta.get("css_class") or f"is-theme-{folder.name}"),
                "supports_light_dark": bool(meta.get("supports_light_dark", True)),
                "is_starter": folder.name.startswith("_"),
                "path": f"Addons/_templates/themes/{folder.name}",
                "has_css": (folder / "theme.css").is_file(),
            })
    return out


def call_addon(
    addon_id: str,
    action: str,
    params: dict[str, Any] | None,
    *,
    core_db: Any,
    api: Any | None = None,
    addons_root: Path | None = None,
    office_root: Path | None = None,
) -> dict[str, Any]:
    """Execute an enabled addon's backend action inside an isolated SDK & error boundary."""
    aroot = addons_root or ADDONS_ROOT
    oroot = office_root or OFFICE_ROOT
    aid = validate_addon_id(addon_id)
    addon_dir = resolve_safe_path(aroot, aid)
    if not addon_dir.is_dir():
        raise FileNotFoundError(f"Addon introuvable : {aid}")
    manifest = load_addon_manifest(addon_dir)
    if not manifest["enabled"]:
        raise ValueError(f"L'addon « {aid} » est désactivé.")

    act = str(action if action is not None else "summary").strip() or "summary"
    if not _VALID_ACTION_RE.match(act):
        raise ValueError(f"Action addon invalide : {act}")
    if params is not None and not isinstance(params, dict):
        raise ValueError("Paramètres d'action invalides (objet JSON attendu).")

    be_path = resolve_safe_path(addon_dir, manifest["backend_entry"])
    data_db_path = resolve_safe_path(addon_dir, manifest["data_db"] or f"data/{aid}.db")
    assets_dir = resolve_safe_path(addon_dir, manifest["assets_dir"] or "assets")

    sdk = AddonSDK(
        addon_id=aid,
        addon_dir=addon_dir,
        data_db_path=data_db_path,
        assets_dir=assets_dir,
        permissions=frozenset(manifest.get("permissions") or []),
        core_db=core_db,
        api=api,
        office_root=oroot,
    )
    try:
        mod = _load_backend_module(aid, be_path)
        payload = dict(params) if isinstance(params, dict) else {}
        if callable(getattr(mod, "handle", None)):
            res = mod.handle(act, payload, sdk)
        else:
            actions = getattr(mod, "ACTIONS", {})
            if act not in actions or not callable(actions[act]):
                raise ValueError(f"Action inconnue : {act}")
            res = actions[act](payload, sdk)
        return {"addon_id": aid, "action": act, "result": res}
    except Exception as exc:
        tb = traceback.format_exc(limit=2)
        raise RuntimeError(f"Erreur addon {aid}: {exc}") from exc


def set_addon_enabled(addon_id: str, enabled: bool, addons_root: Path | None = None) -> dict[str, Any]:
    aroot = addons_root or ADDONS_ROOT
    aid = validate_addon_id(addon_id)
    addon_dir = resolve_safe_path(aroot, aid)
    if not addon_dir.is_dir():
        raise FileNotFoundError(f"Addon introuvable : {aid}")
    manifest = load_addon_manifest(addon_dir)
    cfg_path = addon_dir / "config.cfg"
    text = cfg_path.read_text(encoding="utf-8")
    if manifest["format"] == "json":
        doc = json.loads(text)
        doc["enabled"] = bool(enabled)
        cfg_path.write_text(json.dumps(doc, indent=2, ensure_ascii=False), encoding="utf-8")
    else:
        cp = configparser.ConfigParser()
        cp.read_string(text)
        if not cp.has_section("addon"):
            cp.add_section("addon")
        cp.set("addon", "enabled", "true" if enabled else "false")
        from io import StringIO
        buf = StringIO()
        cp.write(buf)
        cfg_path.write_text(buf.getvalue(), encoding="utf-8")
    invalidate_addon_cache(aid, unload_module=False)
    return {"addon_id": aid, "enabled": bool(enabled)}


def set_addon_theme(addon_id: str, theme: str, addons_root: Path | None = None) -> dict[str, Any]:
    aroot = addons_root or ADDONS_ROOT
    aid = validate_addon_id(addon_id)
    th = str(theme or "").strip().lower()
    if th not in VALID_WIDGET_THEMES:
        raise ValueError(f"Thème widget invalide : {theme} (attendu : {', '.join(VALID_WIDGET_THEMES)}).")
    addon_dir = resolve_safe_path(aroot, aid)
    if not addon_dir.is_dir():
        raise FileNotFoundError(f"Addon introuvable : {aid}")
    manifest = load_addon_manifest(addon_dir)
    cfg_path = addon_dir / "config.cfg"
    text = cfg_path.read_text(encoding="utf-8")
    if manifest["format"] == "json":
        doc = json.loads(text)
        fe = doc.get("frontend") if isinstance(doc.get("frontend"), dict) else {}
        fe["theme"] = th
        doc["frontend"] = fe
        cfg_path.write_text(json.dumps(doc, indent=2, ensure_ascii=False), encoding="utf-8")
    else:
        cp = configparser.ConfigParser()
        cp.read_string(text)
        if not cp.has_section("frontend"):
            cp.add_section("frontend")
        cp.set("frontend", "theme", th)
        from io import StringIO
        buf = StringIO()
        cp.write(buf)
        cfg_path.write_text(buf.getvalue(), encoding="utf-8")
    invalidate_addon_cache(aid, unload_module=False)
    return {"addon_id": aid, "theme": th}


def remove_addon(addon_id: str, addons_root: Path | None = None) -> dict[str, Any]:
    aroot = addons_root or ADDONS_ROOT
    aid = validate_addon_id(addon_id)
    addon_dir = resolve_safe_path(aroot, aid)
    if not addon_dir.exists() and aroot.is_dir():
        for child in aroot.iterdir():
            if child.is_dir() and not child.is_symlink() and child.name.lower() == aid:
                addon_dir = resolve_safe_path(aroot, child.name)
                break
    if not addon_dir.exists():
        raise FileNotFoundError(f"Addon introuvable : {aid}")
    invalidate_addon_cache(aid, unload_module=True)
    importlib.invalidate_caches()
    gc.collect()
    force_rmtree(addon_dir)
    return {"removed": True, "addon_id": aid, "path": f"Addons/{addon_dir.name}"}


def read_addon_asset(addon_id: str, rel_path: str, addons_root: Path | None = None) -> dict[str, Any]:
    aroot = addons_root or ADDONS_ROOT
    aid = validate_addon_id(addon_id)
    addon_dir = resolve_safe_path(aroot, aid)
    if not addon_dir.is_dir():
        raise FileNotFoundError(f"Addon introuvable : {aid}")
    target = resolve_safe_path(addon_dir, rel_path)
    if not target.is_file():
        raise FileNotFoundError(f"Fichier introuvable : {rel_path}")
    ext = target.suffix.lower()
    if ext not in ALLOWED_ASSET_EXTS:
        raise HarnessSecurityError(f"Type de fichier non servi : {ext}")
    raw = target.read_bytes()
    if len(raw) > MAX_ASSET_BYTES:
        raise HarnessSecurityError("Ressource addon trop volumineuse.")
    return {
        "addon_id": aid,
        "path": target.relative_to(addon_dir.resolve()).as_posix(),
        "ext": ext,
        "content": raw.decode("utf-8", errors="replace"),
    }
