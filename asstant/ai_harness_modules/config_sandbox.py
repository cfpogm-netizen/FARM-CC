"""Core configuration, path sandboxing, build lock, and durable schema for AI Harness."""
from __future__ import annotations

import gc
import os
import re
import shutil
import stat
import sys
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

# /app/applet/asstant/ai_harness_modules/config_sandbox.py -> parent^3 == /app/applet
ROOT_DIR = Path(__file__).resolve().parent.parent.parent
OFFICE_ROOT = ROOT_DIR / "asstant" / "ai_office"
ADDONS_ROOT = ROOT_DIR / "Addons"
TEMPLATES_ROOT = ADDONS_ROOT / "_templates"
DOWNLOADS_ROOT = ROOT_DIR / "downloads"

OFFICE_CATEGORIES: tuple[str, ...] = (
    "daily_briefings",
    "accounting_notes",
    "hardware_guides",
    "analysis",
    "technician_notes",
)
HISTORY_AGENT_DIR = "history_agent"

OFFICE_SERVICE_KEYS: tuple[str, ...] = (
    "soil",
    "daily",
    "accounting",
    "equipment",
    "technician",
    "general",
)

_SYSTEM_OFFICE_FILENAMES = frozenset({
    "readme.md",
    "bienvenue.md",
    "system.md",
    "instructions.md",
    "prompt.md",
    "claude.md",
    "agents.md",
})

ADDON_ID_RE = re.compile(r"^[a-z][a-z0-9_]{1,40}$")
ALLOWED_ADDON_EXTS = frozenset({
    ".py", ".js", ".css", ".html", ".cfg", ".json", ".md", ".txt", ".csv", ".svg",
})
MAX_WORKSPACE_FILE_BYTES = 256 * 1024

_HARDWARE_PACKAGES: tuple[tuple[str, str, str], ...] = (
    ("serial", "pyserial", "Communication série RS-232 / USB-Serial (balances, lecteurs RFID COM)"),
    ("minimalmodbus", "minimalmodbus", "Capteurs & automates industriels Modbus RTU"),
    ("hid", "hidapi", "Lecteurs USB HID (scanners code-barres / boucles)"),
    ("paho.mqtt.client", "paho-mqtt", "Capteurs IoT locaux via broker MQTT"),
    ("usb.core", "pyusb", "Accès USB bas niveau (avec libusb)"),
)


def _facade_attr(name: str, fallback: Path) -> Path:
    mod = sys.modules.get("asstant.ai_harness")
    if mod is not None and hasattr(mod, name):
        val = getattr(mod, name)
        if val is not None:
            return Path(val)
    return fallback


def _default_office_root(office_root: Path | None = None) -> Path:
    return Path(office_root) if office_root is not None else _facade_attr("OFFICE_ROOT", OFFICE_ROOT)


def _default_addons_root(addons_root: Path | None = None) -> Path:
    return Path(addons_root) if addons_root is not None else _facade_attr("ADDONS_ROOT", ADDONS_ROOT)


def _default_downloads_root(downloads_root: Path | None = None) -> Path:
    return Path(downloads_root) if downloads_root is not None else _facade_attr("DOWNLOADS_ROOT", DOWNLOADS_ROOT)


def _utcnow_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


# --------------------------------------------------- Live Agent Build Lock

_BUILD_LOCK = threading.Lock()
_BUILD_STATE: dict[str, Any] = {
    "active": False,
    "turn_id": "",
    "addon_id": "",
    "phase": "",
    "summary": "",
    "started_at": "",
    "updated_at": "",
}


def set_build_state(
    active: bool,
    *,
    turn_id: str = "",
    addon_id: str = "",
    phase: str = "",
    summary: str = "",
) -> dict[str, Any]:
    """Thread-safe update of the workspace build lock status."""
    now = _utcnow_iso()
    with _BUILD_LOCK:
        if active:
            started = _BUILD_STATE["started_at"] if (_BUILD_STATE["active"] and _BUILD_STATE["turn_id"] == turn_id) else now
            _BUILD_STATE.update({
                "active": True,
                "turn_id": str(turn_id or ""),
                "addon_id": str(addon_id or _BUILD_STATE.get("addon_id") or ""),
                "phase": str(phase or "building"),
                "summary": str(summary or _BUILD_STATE.get("summary") or "")[:240],
                "started_at": started,
                "updated_at": now,
            })
        else:
            _BUILD_STATE.update({
                "active": False,
                "turn_id": "",
                "addon_id": "",
                "phase": "",
                "summary": "",
                "started_at": "",
                "updated_at": now,
            })
        return dict(_BUILD_STATE)


def clear_build_state(turn_id: str | None = None) -> dict[str, Any]:
    """Always safe cleanup of build lock (scoped to turn_id if provided)."""
    with _BUILD_LOCK:
        if turn_id is not None and _BUILD_STATE.get("turn_id") and _BUILD_STATE.get("turn_id") != turn_id:
            return dict(_BUILD_STATE)
        _BUILD_STATE.update({
            "active": False,
            "turn_id": "",
            "addon_id": "",
            "phase": "",
            "summary": "",
            "started_at": "",
            "updated_at": _utcnow_iso(),
        })
        return dict(_BUILD_STATE)


def get_build_state() -> dict[str, Any]:
    """Fast, zero-SQLite snapshot of whether the agent is currently building/testing."""
    with _BUILD_LOCK:
        return dict(_BUILD_STATE)


# ------------------------------------------------------------------ Sandboxing

class HarnessSecurityError(ValueError):
    """Raised when a path or addon identifier violates sandbox boundaries."""


def validate_addon_id(addon_id: str) -> str:
    aid = str(addon_id or "").strip().lower()
    if not ADDON_ID_RE.fullmatch(aid):
        raise HarnessSecurityError(
            "Identifiant addon invalide (utilisez 2 à 41 caractères : a-z, 0-9, _, commençant par une lettre)."
        )
    return aid


def resolve_safe_path(root: Path, rel_path: str) -> Path:
    """Resolve ``rel_path`` strictly inside ``root`` without traversal or symlink escape."""
    raw = str(rel_path or "").strip().replace("\\", "/")
    if not raw or "\x00" in raw:
        raise HarnessSecurityError("Chemin relatif vide ou invalide.")
    if raw.startswith("/") or (len(raw) >= 2 and raw[1] == ":"):
        raise HarnessSecurityError("Les chemins absolus sont interdits hors du bac à sable.")
    parts = [p for p in raw.split("/") if p and p != "."]
    if not parts or any(p == ".." for p in parts):
        raise HarnessSecurityError("Traversée de répertoire interdite (..).")
    root_resolved = root.resolve()
    candidate = root_resolved.joinpath(*parts)
    # Check each existing ancestor for symlink escape
    cur = root_resolved
    for part in parts[:-1]:
        cur = cur / part
        if cur.exists():
            if cur.is_symlink() or not cur.resolve().is_relative_to(root_resolved):
                raise HarnessSecurityError("Lien symbolique sortant du bac à sable interdit.")
    if candidate.exists() and (candidate.is_symlink() or not candidate.resolve().is_relative_to(root_resolved)):
        raise HarnessSecurityError("Cible hors du bac à sable.")
    resolved = candidate.resolve()
    if not resolved.is_relative_to(root_resolved):
        raise HarnessSecurityError("La cible sort du bac à sable autorisé.")
    return resolved


def _clear_readonly_and_retry(func, path, _exc_info) -> None:
    try:
        os.chmod(path, stat.S_IWRITE | stat.S_IRUSR | (stat.S_IXUSR if os.path.isdir(path) else 0))
    except OSError:
        pass
    func(path)


def force_rmtree(target: Path, *, retries: int = 4, delay: float = 0.06) -> None:
    """Recursively remove ``target`` directory, clearing read-only bits and retrying on locks."""
    if not target.exists() and not target.is_symlink():
        return
    last_err: Exception | None = None
    for attempt in range(max(1, retries)):
        try:
            gc.collect()
            if target.is_symlink() or target.is_file():
                try:
                    os.chmod(target, stat.S_IWRITE | stat.S_IRUSR)
                except OSError:
                    pass
                target.unlink(missing_ok=True)
            else:
                if sys.version_info >= (3, 12):
                    shutil.rmtree(
                        target,
                        onexc=lambda fn, p, _e: _clear_readonly_and_retry(fn, p, None),
                    )
                else:
                    shutil.rmtree(target, onerror=_clear_readonly_and_retry)
        except OSError as exc:
            last_err = exc
        if not target.exists() and not target.is_symlink():
            return
        if attempt + 1 < retries:
            time.sleep(delay)
    if target.exists() or target.is_symlink():
        raise RuntimeError(
            f"Impossible de supprimer complètement le dossier « {target.name} »"
            + (f" ({last_err})" if last_err else ".")
        )


# ------------------------------------------------------------- Durable Schema

def ensure_harness_schema(db) -> None:
    con = db.con
    con.execute(
        "CREATE TABLE IF NOT EXISTS ai_harness_turns("
        "id TEXT PRIMARY KEY,"
        "session_id TEXT NOT NULL,"
        "provider TEXT NOT NULL DEFAULT '',"
        "user_prompt TEXT NOT NULL DEFAULT '',"
        "status TEXT NOT NULL DEFAULT 'running',"
        "reply TEXT NOT NULL DEFAULT '',"
        "datasets_used TEXT NOT NULL DEFAULT '[]',"
        "created_at TEXT NOT NULL,"
        "updated_at TEXT NOT NULL)"
    )
    con.execute(
        "CREATE INDEX IF NOT EXISTS idx_ai_harness_turns_session "
        "ON ai_harness_turns(session_id, created_at)"
    )
    con.execute(
        "CREATE TABLE IF NOT EXISTS ai_harness_steps("
        "id INTEGER PRIMARY KEY AUTOINCREMENT,"
        "turn_id TEXT NOT NULL,"
        "step_index INTEGER NOT NULL,"
        "stage TEXT NOT NULL DEFAULT 'execute',"
        "tool_name TEXT NOT NULL,"
        "args_json TEXT NOT NULL DEFAULT '{}',"
        "status TEXT NOT NULL DEFAULT 'ok',"
        "result_json TEXT NOT NULL DEFAULT '{}',"
        "error_text TEXT NOT NULL DEFAULT '',"
        "requires_approval INTEGER NOT NULL DEFAULT 0,"
        "created_at TEXT NOT NULL)"
    )
    con.execute(
        "CREATE INDEX IF NOT EXISTS idx_ai_harness_steps_turn "
        "ON ai_harness_steps(turn_id, step_index, id)"
    )
    con.execute(
        "CREATE TABLE IF NOT EXISTS ai_harness_approvals("
        "id TEXT PRIMARY KEY,"
        "session_id TEXT NOT NULL,"
        "turn_id TEXT NOT NULL,"
        "tool_name TEXT NOT NULL,"
        "args_json TEXT NOT NULL DEFAULT '{}',"
        "summary TEXT NOT NULL DEFAULT '',"
        "status TEXT NOT NULL DEFAULT 'pending',"
        "result_json TEXT NOT NULL DEFAULT '',"
        "resolved_at TEXT NOT NULL DEFAULT '',"
        "created_at TEXT NOT NULL)"
    )
    con.execute(
        "CREATE INDEX IF NOT EXISTS idx_ai_harness_approvals_status "
        "ON ai_harness_approvals(status, created_at)"
    )
    con.commit()
