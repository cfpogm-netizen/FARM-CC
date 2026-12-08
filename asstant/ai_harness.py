"""AI Harness (inspired by deepseek-harness) — Core-protected agent tools & lifecycle.

Provides a core-protected execution harness around the existing farm AI providers:
  * Strict path sandboxing: write access is restricted ONLY to
    ``asstant/ai_office/`` (Markdown workspace) and ``Addons/<addon_id>/``
    (modular Lego addons). Core Python/JS/SQLite files cannot be mutated.
  * Durable lifecycle logging: ``Session -> Turn -> Step`` + ``Approvals`` stored
    in SQLite (``ai_harness_turns``, ``ai_harness_steps``, ``ai_harness_approvals``).
  * 3-stage tool pipeline: ``pre_execute -> execute -> post_execute`` with schema
    validation, safety/permission checks, and explicit confirmation gates before
    enabling generated code or hardware addons.
  * Two-layer Hardware & Driver pattern:
    - Read-only port/package probing (``probe_hardware``); never silently executes
      kernel driver installers or arbitrary ``pip install``.
    - User-space protocol adapters built inside ``Addons/<addon_id>/`` + setup
      instructions saved in ``asstant/ai_office/hardware_guides/``.

Zero Qt imports.
"""
from __future__ import annotations

import ast
import configparser
import difflib
import gc
import glob
import importlib.util
import json
import os
import platform
import py_compile
import re
import shutil
import sqlite3
import stat
import subprocess
import sys
import tempfile
import threading
import time
import traceback
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

ROOT_DIR = Path(__file__).resolve().parent.parent
OFFICE_ROOT = ROOT_DIR / "asstant" / "ai_office"
ADDONS_ROOT = ROOT_DIR / "Addons"
TEMPLATES_ROOT = ADDONS_ROOT / "_templates"

OFFICE_CATEGORIES: tuple[str, ...] = (
    "daily_briefings",
    "accounting_notes",
    "hardware_guides",
    "analysis",
)
HISTORY_AGENT_DIR = "history_agent"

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


# ---------------------------------------------------------- AI Office helpers

def ensure_office_workspace(office_root: Path | None = None) -> Path:
    root = office_root or OFFICE_ROOT
    root.mkdir(parents=True, exist_ok=True)
    for cat in OFFICE_CATEGORIES:
        (root / cat).mkdir(parents=True, exist_ok=True)
    (root / HISTORY_AGENT_DIR).mkdir(parents=True, exist_ok=True)
    return root


def _extract_md_title(content: str, fallback: str) -> str:
    for line in str(content or "").splitlines():
        s = line.strip()
        if s.startswith("#"):
            title = s.lstrip("#").strip()
            if title:
                return title[:120]
    return fallback


def list_office_files(
    office_root: Path | None = None,
    category: str | None = None,
    *,
    include_agent_history: bool = False,
) -> list[dict[str, Any]]:
    root = ensure_office_workspace(office_root)
    cat_filter = str(category or "").strip().lower()
    if cat_filter == HISTORY_AGENT_DIR and not include_agent_history:
        return []
    files: list[dict[str, Any]] = []
    root_res = root.resolve()
    for p in sorted(root_res.rglob("*.md")):
        if not p.is_file() or p.is_symlink():
            continue
        rel = p.relative_to(root_res).as_posix()
        parts = rel.split("/")
        cat = parts[0] if len(parts) > 1 else "root"
        if cat == HISTORY_AGENT_DIR and not include_agent_history:
            continue
        if cat_filter and cat != cat_filter:
            continue
        try:
            text = p.read_text(encoding="utf-8", errors="replace")
            stat = p.stat()
            updated = datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        except OSError:
            continue
        files.append({
            "path": rel,
            "name": p.name,
            "category": cat,
            "title": _extract_md_title(text, p.stem),
            "size_bytes": len(text.encode("utf-8")),
            "updated_at": updated,
            "preview": text[:180].strip(),
        })
    files.sort(key=lambda f: (0 if f["category"] != "root" else 1, f["updated_at"]), reverse=False)
    files.sort(key=lambda f: f["updated_at"], reverse=True)
    return files


def read_office_file(rel_path: str, office_root: Path | None = None) -> dict[str, Any]:
    root = ensure_office_workspace(office_root)
    rel = str(rel_path or "").strip()
    if not rel.lower().endswith(".md"):
        raise HarnessSecurityError("Seuls les fichiers Markdown (.md) sont accessibles dans AI Office.")
    target = resolve_safe_path(root, rel)
    if not target.is_file():
        raise FileNotFoundError(f"Note introuvable : {rel}")
    content = target.read_text(encoding="utf-8", errors="replace")
    stat = target.stat()
    rel_clean = target.relative_to(root.resolve()).as_posix()
    cat = rel_clean.split("/")[0] if "/" in rel_clean else "root"
    return {
        "path": rel_clean,
        "name": target.name,
        "category": cat,
        "title": _extract_md_title(content, target.stem),
        "content": content,
        "size_bytes": len(content.encode("utf-8")),
        "updated_at": datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }


def write_office_file(rel_path: str, content: str, *, category: str | None = None,
                      append: bool = False, office_root: Path | None = None) -> dict[str, Any]:
    root = ensure_office_workspace(office_root)
    raw_rel = str(rel_path or "").strip().replace("\\", "/").lstrip("/")
    if not raw_rel:
        raise HarnessSecurityError("Nom de fichier requis.")
    ext = Path(raw_rel).suffix.lower()
    if ext and ext != ".md":
        raise HarnessSecurityError("Seuls les fichiers Markdown (.md) peuvent être créés dans AI Office.")
    if not ext:
        raw_rel += ".md"
    if "/" not in raw_rel:
        cat = str(category or "analysis").strip().lower()
        if cat not in OFFICE_CATEGORIES:
            cat = "analysis"
        raw_rel = f"{cat}/{raw_rel}"
    target = resolve_safe_path(root, raw_rel)
    text = str(content or "")
    if len(text.encode("utf-8")) > MAX_WORKSPACE_FILE_BYTES:
        raise HarnessSecurityError("Le fichier dépasse la taille maximale autorisée (256 Ko).")
    target.parent.mkdir(parents=True, exist_ok=True)
    if append and target.is_file():
        prev = target.read_text(encoding="utf-8", errors="replace")
        final_text = (prev.rstrip() + "\n\n" + text.lstrip()) if prev.strip() else text
    else:
        final_text = text
    target.write_text(final_text, encoding="utf-8")
    rel_clean = target.relative_to(root.resolve()).as_posix()
    return {
        "written": True,
        "path": rel_clean,
        "title": _extract_md_title(final_text, target.stem),
        "size_bytes": len(final_text.encode("utf-8")),
        "updated_at": _utcnow_iso(),
    }


def delete_office_file(rel_path: str, office_root: Path | None = None) -> dict[str, Any]:
    root = ensure_office_workspace(office_root)
    rel = str(rel_path or "").strip().replace("\\", "/")
    if rel.upper() == "README.MD":
        raise HarnessSecurityError("Le fichier README.md d'AI Office est protégé.")
    if rel.lower().startswith(f"{HISTORY_AGENT_DIR}/"):
        raise HarnessSecurityError("L'historique des modifications de l'agent (history_agent) est protégé.")
    if not rel.lower().endswith(".md"):
        raise HarnessSecurityError("Seuls les fichiers .md peuvent être supprimés ici.")
    target = resolve_safe_path(root, rel)
    if not target.is_file():
        raise FileNotFoundError(f"Note introuvable : {rel}")
    target.unlink()
    return {"deleted": True, "path": rel}


# ------------------------------------------- Agent Code Edit History (Office)

_MAX_HISTORY_ENTRY_CHARS = 24000


def _read_addon_file_text_safe(addon_dir: Path, rel_path: str) -> str | None:
    try:
        target = resolve_safe_path(addon_dir, rel_path)
        if target.is_file():
            return target.read_text(encoding="utf-8", errors="replace")
    except Exception:
        pass
    return None


def _turn_context(db, turn_id: str) -> dict[str, str]:
    if not db or not turn_id:
        return {}
    try:
        ensure_harness_schema(db)
        row = db.con.execute(
            "SELECT session_id, provider, user_prompt, status FROM ai_harness_turns WHERE id=?",
            (str(turn_id),),
        ).fetchone()
        if row:
            return {
                "session_id": str(row["session_id"] or ""),
                "provider": str(row["provider"] or ""),
                "user_prompt": str(row["user_prompt"] or ""),
                "turn_status": str(row["status"] or ""),
            }
    except Exception:
        pass
    return {}


def _append_capped_markdown(path: Path, header: str, entry: str, *, max_bytes: int = MAX_WORKSPACE_FILE_BYTES) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_file():
        prev = path.read_text(encoding="utf-8", errors="replace")
    else:
        prev = header.rstrip() + "\n"
    combined = prev.rstrip() + "\n\n" + entry.lstrip()
    raw_bytes = combined.encode("utf-8")
    if len(raw_bytes) > max_bytes:
        # Keep header + newest entries within max_bytes boundary cleanly on section breaks
        sections = combined.split("\n## ")
        head = sections[0]
        kept: list[str] = []
        budget = max_bytes - len(head.encode("utf-8")) - 256
        for sec in reversed(sections[1:]):
            chunk = "\n## " + sec
            clen = len(chunk.encode("utf-8"))
            if clen <= budget:
                kept.append(chunk)
                budget -= clen
            else:
                break
        if kept:
            combined = head.rstrip() + "\n\n*(anciens enregistrements tronqués pour respecter 256 Ko)*\n" + "".join(reversed(kept))
        else:
            combined = (head.rstrip() + "\n\n" + entry[:max(2000, max_bytes // 2)]).encode("utf-8", errors="ignore")[:max_bytes].decode("utf-8", errors="ignore")
    path.write_text(combined.rstrip() + "\n", encoding="utf-8")


def _build_unified_diff_block(
    *,
    addon_id: str,
    rel_path: str,
    old_text: str | None,
    new_text: str | None,
) -> tuple[str, int, int]:
    target_label = f"Addons/{addon_id}/{rel_path}"
    if old_text is None and new_text is None:
        return "", 0, 0
    old_lines = (old_text or "").splitlines()
    new_lines = (new_text or "").splitlines()
    from_name = "/dev/null" if old_text is None else f"a/{target_label}"
    to_name = "/dev/null" if new_text is None else f"b/{target_label}"
    diff_lines = list(difflib.unified_diff(old_lines, new_lines, fromfile=from_name, tofile=to_name, lineterm=""))
    added = sum(1 for ln in diff_lines if ln.startswith("+") and not ln.startswith("+++"))
    removed = sum(1 for ln in diff_lines if ln.startswith("-") and not ln.startswith("---"))
    if not diff_lines:
        return "_Aucun changement de contenu (réécriture identique)._", 0, 0
    body = "\n".join(diff_lines)
    if len(body) > _MAX_HISTORY_ENTRY_CHARS:
        body = body[:_MAX_HISTORY_ENTRY_CHARS] + "\n... (diff tronqué)"
    return f"```diff\n{body}\n```", added, removed


def record_agent_code_edit(
    *,
    action: str,
    addon_id: str,
    status: str = "applied",
    rel_path: str = "",
    old_content: str | None = None,
    new_content: str | None = None,
    files_created: list[dict[str, str]] | None = None,
    session_id: str = "",
    turn_id: str = "",
    provider: str = "",
    user_prompt: str = "",
    approval_id: str = "",
    summary: str = "",
    verification: dict[str, Any] | None = None,
    db: Any = None,
    office_root: Path | None = None,
) -> dict[str, Any] | None:
    """Persist a detailed Markdown audit entry in ``asstant/ai_office/history_agent/``."""
    try:
        oroot = ensure_office_workspace(office_root)
        hist_dir = oroot / HISTORY_AGENT_DIR
        hist_dir.mkdir(parents=True, exist_ok=True)

        aid = validate_addon_id(addon_id)
        ts = _utcnow_iso()
        ctx = _turn_context(db, turn_id)
        eff_session = str(session_id or ctx.get("session_id") or "")
        eff_provider = str(provider or ctx.get("provider") or "")
        eff_prompt = str(user_prompt or ctx.get("user_prompt") or "").strip()
        if len(eff_prompt) > 600:
            eff_prompt = eff_prompt[:600] + "…"

        rel_clean = str(rel_path or "").strip().replace("\\", "/")
        old_bytes = len((old_content or "").encode("utf-8")) if old_content is not None else 0
        new_bytes = len((new_content or "").encode("utf-8")) if new_content is not None else 0

        lines = [
            f"## [{ts}] `{action}` — `{aid}` ({status})",
            "",
            f"- **Addon** : `{aid}`",
        ]
        if rel_clean:
            lines.append(f"- **Fichier** : `Addons/{aid}/{rel_clean}`")
        if eff_provider or eff_session or turn_id:
            lines.append(
                f"- **Contexte agent** : provider=`{eff_provider or '—'}` · session=`{eff_session or '—'}` · turn=`{turn_id or '—'}`"
            )
        if approval_id:
            lines.append(f"- **Approbation** : `{approval_id}` ({status})")
        if summary:
            lines.append(f"- **Résumé** : {summary.strip()}")
        if eff_prompt:
            lines.append(f"- **Demande initiale** : {eff_prompt.replace(chr(10), ' ')}")

        diff_summary = ""
        if files_created:
            lines.append(f"- **Fichiers créés ({len(files_created)})** : " + ", ".join(f"`{f['path']}`" for f in files_created))
            if verification:
                ver_errs = verification.get("errors") or []
                lines.append(f"- **Vérification** : {'OK' if verification.get('ok') else 'Erreurs: ' + '; '.join(ver_errs)}")
            lines.append("")
            for fc in files_created:
                fpath = str(fc.get("path") or "")
                fcontent = str(fc.get("content") or "")
                block, added, _ = _build_unified_diff_block(
                    addon_id=aid, rel_path=fpath, old_text=None, new_text=fcontent,
                )
                lines.append(f"### Nouveau fichier `Addons/{aid}/{fpath}` (+{added} lignes, {len(fcontent.encode('utf-8'))} octets)")
                lines.append("")
                lines.append(block)
                lines.append("")
            diff_summary = f"{len(files_created)} fichier(s) créé(s)"
        elif new_content is not None or old_content is not None:
            block, added, removed = _build_unified_diff_block(
                addon_id=aid, rel_path=rel_clean or "unknown", old_text=old_content, new_text=new_content,
            )
            lines.append(f"- **Volume** : {old_bytes} -> {new_bytes} octets (+{added} / -{removed} lignes)")
            if verification:
                ver_errs = verification.get("errors") or []
                lines.append(f"- **Vérification** : {'OK' if verification.get('ok') else 'Erreurs: ' + '; '.join(ver_errs)}")
            lines.append("")
            lines.append(block)
            diff_summary = f"+{added}/-{removed} lignes ({old_bytes}->{new_bytes} o)"
        else:
            if verification:
                ver_errs = verification.get("errors") or []
                lines.append(f"- **Vérification / Tests** : {'OK' if verification.get('ok') else 'Erreurs: ' + '; '.join(ver_errs)}")
            diff_summary = summary or status

        detail_entry = "\n".join(lines).rstrip() + "\n"
        addon_log_path = resolve_safe_path(hist_dir, f"{aid}.md")
        _append_capped_markdown(
            addon_log_path,
            f"# Historique détaillé des modifications — `{aid}`\n\nJournal réservé à l'agent (non affiché dans l'interface utilisateur).\n",
            detail_entry,
        )

        # Master chronological index in history_agent/history_agent.md
        idx_lines = [
            f"## [{ts}] `{aid}` · `{action}` ({status})",
            f"- **Cible** : `{f'Addons/{aid}/{rel_clean}' if rel_clean else f'Addons/{aid}'}`",
            f"- **Détails** : {diff_summary or status}",
            f"- **Contexte** : provider=`{eff_provider or '—'}` · turn=`{turn_id or '—'}`" + (f" · approval=`{approval_id}`" if approval_id else ""),
            f"- **Journal complet** : `history_agent/{aid}.md`",
        ]
        if eff_prompt:
            idx_lines.append(f"- **Prompt** : {eff_prompt[:220].replace(chr(10), ' ')}")
        master_path = resolve_safe_path(hist_dir, "history_agent.md")
        _append_capped_markdown(
            master_path,
            "# Agent Code Edit History (`history_agent`)\n\nJournal détaillé des modifications effectuées par l'agent dans le code (usage développeur via l'agent).\n",
            "\n".join(idx_lines) + "\n",
        )
        return {
            "recorded": True,
            "addon_log": f"{HISTORY_AGENT_DIR}/{aid}.md",
            "master_log": f"{HISTORY_AGENT_DIR}/history_agent.md",
        }
    except Exception:
        return None


def read_agent_edit_history(
    db: Any = None,
    *,
    addon_id: str | None = None,
    include_turns: bool = True,
    limit: int = 10,
    office_root: Path | None = None,
) -> dict[str, Any]:
    """Read detailed edit logs from ``asstant/ai_office/history_agent/`` and harness turns for the agent."""
    oroot = ensure_office_workspace(office_root)
    files = list_office_files(office_root=oroot, category=HISTORY_AGENT_DIR, include_agent_history=True)
    aid = validate_addon_id(addon_id) if (addon_id and str(addon_id).strip()) else ""

    documents: list[dict[str, Any]] = []
    char_budget = 28000
    target_files = files
    if aid:
        target_files = [
            f for f in files
            if f["name"] in (f"{aid}.md", "history_agent.md")
        ]
    for f in target_files:
        if char_budget <= 0:
            break
        try:
            doc = read_office_file(f["path"], office_root=oroot)
            content = doc["content"]
            if len(content) > char_budget:
                content = "…(historique ancien tronqué)\n\n" + content[-char_budget:]
            char_budget -= len(content)
            documents.append({
                "path": doc["path"],
                "title": doc["title"],
                "updated_at": doc["updated_at"],
                "content": content,
            })
        except Exception:
            continue

    harness_info: dict[str, Any] = {}
    if include_turns and db is not None:
        state = list_harness_state(db, limit=max(1, min(int(limit or 10), 30)))
        turns = state.get("turns") or []
        approvals = state.get("approvals") or []
        if aid:
            turns = [
                tr for tr in turns
                if aid in (tr.get("user_prompt") or "").lower()
                or any(aid in str(s) for s in (tr.get("steps") or []))
            ]
            approvals = [
                ap for ap in approvals
                if aid in (ap.get("summary") or "").lower()
            ]
        harness_info = {"turns": turns, "approvals": approvals}

    return {
        "history_dir": f"asstant/ai_office/{HISTORY_AGENT_DIR}",
        "addon_id": aid or None,
        "files": [f["path"] for f in files],
        "documents": documents,
        **harness_info,
    }


# ----------------------------------------------------------- Hardware Probing

def probe_hardware(addons_root: Path | None = None) -> dict[str, Any]:
    """Read-only hardware, serial port, and device library probe.

    Never executes external installers or modifies system state.
    """
    aroot = addons_root or ADDONS_ROOT
    sys_name = platform.system()
    packages: list[dict[str, Any]] = []
    for mod_name, pkg_name, purpose in _HARDWARE_PACKAGES:
        try:
            installed = importlib.util.find_spec(mod_name) is not None
        except (ImportError, ValueError):
            installed = False
        packages.append({
            "module": mod_name,
            "package": pkg_name,
            "installed": installed,
            "purpose": purpose,
        })

    ports: list[dict[str, Any]] = []
    seen_devs: set[str] = set()
    try:
        import serial.tools.list_ports as list_ports  # type: ignore
        for p in list_ports.comports():
            dev = str(getattr(p, "device", "") or "")
            if not dev or dev in seen_devs:
                continue
            seen_devs.add(dev)
            ports.append({
                "device": dev,
                "description": str(getattr(p, "description", "") or ""),
                "hwid": str(getattr(p, "hwid", "") or ""),
                "kind": "serial",
            })
    except Exception:
        pass

    if os.name == "posix":
        for pattern, kind in (
            ("/dev/ttyUSB*", "usb_serial"),
            ("/dev/ttyACM*", "usb_acm"),
            ("/dev/hidraw*", "usb_hid"),
            ("/dev/rfcomm*", "bluetooth_serial"),
        ):
            for dev in sorted(glob.glob(pattern)):
                if dev not in seen_devs:
                    seen_devs.add(dev)
                    ports.append({"device": dev, "description": kind, "hwid": "", "kind": kind})

    watch_folders: list[dict[str, Any]] = []
    if aroot.is_dir():
        for folder in sorted(aroot.iterdir()):
            if not folder.is_dir():
                continue
            assets = folder / "assets"
            if assets.is_dir():
                sample_files = [f.name for f in sorted(assets.iterdir()) if f.is_file()][:10]
                watch_folders.append({
                    "addon_id": folder.name,
                    "path": f"Addons/{folder.name}/assets",
                    "files": sample_files,
                })

    driver_pkgs_map = {str(p["package"]): bool(p["installed"]) for p in packages}
    return {
        "platform": sys_name,
        "machine": platform.machine(),
        "python": sys.version.split()[0],
        "ports": ports,
        "serial_ports": ports,
        "packages": packages,
        "driver_packages": driver_pkgs_map,
        "addon_asset_folders": watch_folders,
        "driver_policy": (
            "Les pilotes noyau OS (.inf/.sys/Windows) doivent être installés par l'utilisateur ; "
            "l'agent crée ensuite des adaptateurs applicatifs sûrs dans Addons/<device_id>/ "
            "(série COM, Modbus, HID clavier, CSV ou HTTP/MQTT local) et écrit les instructions "
            "dans asstant/ai_office/hardware_guides/."
        ),
    }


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
    if (ADDONS_ROOT / "_templates").is_dir():
        return ADDONS_ROOT / "_templates"
    return TEMPLATES_ROOT


def list_addon_templates(addons_root: Path | None = None) -> dict[str, Any]:
    """List empty starter templates (widgets, themes, dynamic function panels)."""
    from webui.addons_loader import discover_templates
    data = discover_templates(addons_root=addons_root)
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
    aroot = addons_root or ADDONS_ROOT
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
    from webui.addons_loader import parse_addon_config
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
    aroot = addons_root or ADDONS_ROOT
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
    aroot = addons_root or ADDONS_ROOT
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
    from webui.addons_loader import load_addon_manifest

    aroot = addons_root or ADDONS_ROOT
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
const preloadBackendPath = path.join(repoRoot, 'preload', 'backend', 'helpers.js');
const preloadUiPath = path.join(repoRoot, 'preload', 'frontend', 'blocks.js');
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
    """Automated Code Testing Suite for an addon (static verify + isolated backend & frontend runtime tests).

    Executes backend handler against an isolated temporary SQLite DB (never mutating real addon data
    or core farm tables) and runs frontend JS inside Node.js for both FR and AR locales.
    """
    from webui.addons_loader import load_addon_manifest
    from asstant.addon_sdk import AddonSDK

    aroot = addons_root or ADDONS_ROOT
    oroot = office_root or OFFICE_ROOT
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


# --------------------------------------------------- Harness Tool Definitions

def harness_tool_definitions() -> list[dict[str, Any]]:
    """Tool declarations for the AI Harness (compatible OpenAI, Gemini & Claude)."""
    return [
        {
            "type": "function",
            "function": {
                "name": "get_farm_catalog",
                "description": "Liste les datasets de données de la ferme disponibles (catalogue, lecture seule).",
                "parameters": {"type": "object", "properties": {}, "additionalProperties": False},
            },
        },
        {
            "type": "function",
            "function": {
                "name": "get_farm_snapshot",
                "description": "Récapitulatif borné des datasets de la ferme (troupeau, lait, aliments, finances, santé).",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "categories": {"type": "array", "items": {"type": "string"},
                                       "description": "Optionnel : limiter à certaines catégories."},
                        "per_dataset_limit": {"type": "integer", "description": "Lignes par dataset (défaut 8)."},
                    },
                    "additionalProperties": False,
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "query_farm_datasets",
                "description": "Consulte des datasets précis de la ferme (tri/filtres plafonnés, lecture seule).",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "requests": {
                            "type": "array",
                            "items": {
                                "type": "object",
                                "properties": {
                                    "dataset_id": {"type": "string"},
                                    "limit": {"type": "integer"},
                                    "fields": {"type": "array", "items": {"type": "string"}},
                                    "sort": {
                                        "type": "array",
                                        "items": {
                                            "type": "object",
                                            "properties": {
                                                "field": {"type": "string"},
                                                "dir": {"type": "string", "enum": ["asc", "desc"]},
                                            },
                                            "required": ["field"],
                                        },
                                    },
                                },
                                "required": ["dataset_id"],
                            },
                        },
                    },
                    "required": ["requests"],
                    "additionalProperties": False,
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "office_list",
                "description": "Liste les notes Markdown (.md) de l'espace AI Office (asstant/ai_office/, y compris history_agent).",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "category": {"type": "string",
                                     "description": "Optionnel : daily_briefings, accounting_notes, hardware_guides, analysis ou history_agent."},
                    },
                    "additionalProperties": False,
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "office_read",
                "description": "Lit le contenu d'une note Markdown dans AI Office.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "path": {"type": "string", "description": "Chemin relatif (ex: accounting_notes/marge_mai.md)."},
                    },
                    "required": ["path"],
                    "additionalProperties": False,
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "office_write",
                "description": "Crée ou met à jour une note Markdown (.md) dans AI Office (bilans, notes comptables, guides pilotes).",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "path": {"type": "string", "description": "Nom ou chemin relatif .md (ex: accounting_notes/bilan.md)."},
                        "category": {"type": "string",
                                     "description": "Catégorie par défaut si aucun dossier précisé (daily_briefings, accounting_notes, hardware_guides, analysis)."},
                        "content": {"type": "string", "description": "Contenu Markdown complet."},
                        "append": {"type": "boolean", "description": "Ajouter à la fin au lieu d'écraser (défaut false)."},
                    },
                    "required": ["path", "content"],
                    "additionalProperties": False,
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "hardware_probe",
                "description": "Inspecte en lecture seule les ports série/USB/HID détectés et paquets matériels Python installés.",
                "parameters": {"type": "object", "properties": {}, "additionalProperties": False},
            },
        },
        {
            "type": "function",
            "function": {
                "name": "addon_list",
                "description": "Liste tous les addons Lego installés dans Addons/ avec statut, permissions et erreurs éventuelles.",
                "parameters": {"type": "object", "properties": {}, "additionalProperties": False},
            },
        },
        {
            "type": "function",
            "function": {
                "name": "addon_list_templates",
                "description": "Liste les modèles de départ vides dans Addons/_templates/ : widgets animés (animated_widget), panneaux fonctionnels dynamiques (function_panel) et thèmes (dont glass).",
                "parameters": {"type": "object", "properties": {}, "additionalProperties": False},
            },
        },
        {
            "type": "function",
            "function": {
                "name": "addon_scaffold",
                "description": "Crée un nouvel addon Lego (désactivé par défaut) dans Addons/<addon_id>/ à partir des modèles vides Addons/_templates/ (widget animé, panneau fonctionnel pour page existante, ou page autonome).",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "addon_id": {"type": "string", "description": "Identifiant snake_case (ex: balance_serial ou weather_widget)."},
                        "name": {"type": "string", "description": "Nom affiché en français."},
                        "name_ar": {"type": "string", "description": "Nom affiché en arabe."},
                        "description": {"type": "string", "description": "Description courte."},
                        "category": {"type": "string", "description": "calculator, driver, widget, panel, report ou tool."},
                        "slot": {"type": "string", "description": "Emplacement UI : nav (page), dashboard (widget), page:<route> (panneau dynamique dans une page existante : page:herd, page:milk, page:fodder, page:forage, page:finance, page:alerts, page:reports, page:settings), species, species_overview, species_tab."},
                        "template": {"type": "string", "enum": ["animated_widget", "function_panel", "page"],
                                     "description": "Modèle de départ : animated_widget (carte animée), function_panel (panneau dynamique dans page existante), ou page (nouvelle page autonome)."},
                        "theme": {"type": "string", "enum": ["glass", "forest", "surface"],
                                  "description": "Thème visuel unifié : glass (verre dépoli, défaut widget), forest (conifère foncé) ou surface (papier clair, défaut panneau)."},
                        "icon": {"type": "string", "description": "Icône SVG de l'app (dashboard, sun, milk, herd, tools, growth, tasks, drop, scale)."},
                        "scopes": {"type": "array", "items": {"type": "string"},
                                   "description": "Permissions : read_farm, read_serial, write_office."},
                    },
                    "required": ["addon_id", "name"],
                    "additionalProperties": False,
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "addon_read_file",
                "description": "Lit un fichier existant dans Addons/<addon_id>/ (ex: frontend/index.js, backend/handler.py, config.cfg) pour inspecter ou corriger un addon.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "addon_id": {"type": "string"},
                        "path": {"type": "string", "description": "Chemin relatif dans l'addon (ex: frontend/index.js)."},
                    },
                    "required": ["addon_id", "path"],
                    "additionalProperties": False,
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "addon_write_file",
                "description": (
                    "Écrit un fichier dans Addons/<addon_id>/. IMPORTANT pour frontend/index.js : code exécuté dans "
                    "new Function('GT','AC','Bridge','I18N', code), NE JAMAIS utiliser import/export, toujours appeler "
                    "GT.addons.register(addon_id, { load, renderDashboard, renderPage }) et composer l'interface à partir "
                    "des blocs neutres GT.preload (panel, table, formFields, calcPanel, chartShell, kpiCard, widgetCard) "
                    "et de GT.addons.renderWidget(...) avec les polices de l'application (--display, --body)."
                ),
                "parameters": {
                    "type": "object",
                    "properties": {
                        "addon_id": {"type": "string"},
                        "path": {"type": "string", "description": "Chemin relatif dans l'addon (ex: backend/handler.py, frontend/index.js)."},
                        "content": {"type": "string"},
                    },
                    "required": ["addon_id", "path", "content"],
                    "additionalProperties": False,
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "set_build_mode",
                "description": "Active (building=true) ou désactive (building=false) l'écran de verrouillage flouté pendant que l'agent construit ou teste une extension/fonctionnalité. Active-le avant de construire un addon pour empêcher l'utilisateur d'interagir pendant l'écriture et les tests, puis désactive-le une fois terminé.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "building": {"type": "boolean", "description": "true pour afficher l'animation et verrouiller l'application, false pour rendre l'application normale."},
                        "addon_id": {"type": "string", "description": "Identifiant de l'addon en cours de construction (optionnel)."},
                        "summary": {"type": "string", "description": "Étape courte (ex: construction du widget, tests du code)."},
                    },
                    "required": ["building"],
                    "additionalProperties": False,
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "addon_verify",
                "description": "Vérifie la validité du manifeste config.cfg et la syntaxe Python/JSON/JS d'un addon dans Addons/<addon_id>/.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "addon_id": {"type": "string"},
                    },
                    "required": ["addon_id"],
                    "additionalProperties": False,
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "addon_test",
                "description": "Exécute la suite de tests automatisés isolés sur Addons/<addon_id>/ (backend Python avec SDK/SQLite temporaire + frontend JS exécuté sous Node.js en FR et AR + CSS). Obligatoire avant addon_request_enable.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "addon_id": {"type": "string"},
                    },
                    "required": ["addon_id"],
                    "additionalProperties": False,
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "addon_request_enable",
                "description": "Demande la confirmation de l'utilisateur pour activer un addon vérifié et testé dans Addons/<addon_id>/.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "addon_id": {"type": "string"},
                        "summary": {"type": "string", "description": "Résumé clair pour l'utilisateur avant activation."},
                    },
                    "required": ["addon_id"],
                    "additionalProperties": False,
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "agent_edit_history",
                "description": (
                    "Consulte l'historique détaillé des modifications de code effectuées par l'agent "
                    "(stocké dans asstant/ai_office/history_agent/) ainsi que le journal d'exécution du harness. "
                    "À utiliser lorsqu'un développeur demande l'historique des modifications."
                ),
                "parameters": {
                    "type": "object",
                    "properties": {
                        "addon_id": {"type": "string", "description": "Optionnel : filtrer sur un addon précis (ex: weather_widget)."},
                        "include_turns": {"type": "boolean", "description": "Inclure les tours d'exécution du harness (défaut true)."},
                        "limit": {"type": "integer", "description": "Nombre maximal de tours récents (défaut 10)."},
                    },
                    "additionalProperties": False,
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "species_apply_template",
                "description": (
                    "Propose d'appliquer un modèle Lego prédéfini (standard, dairy_cattle, sheep_breeding, "
                    "poultry_layers, poultry_meat, aquaculture, apiculture) ou de cloner les réglages d'une "
                    "espèce existante sur une espèce cible (toujours soumis à approbation utilisateur)."
                ),
                "parameters": {
                    "type": "object",
                    "properties": {
                        "code": {"type": "string", "description": "Code de l'espèce cible (ex: goats, chicken)."},
                        "template_key": {"type": "string", "description": "Clé du modèle (standard, dairy_cattle, sheep_breeding, poultry_layers, poultry_meat, aquaculture, apiculture)."},
                        "source_code": {"type": "string", "description": "Optionnel : code d'une espèce existante à cloner au lieu d'un modèle."},
                        "mode": {"type": "string", "enum": ["replace", "merge"], "description": "replace (remplace les réglages) ou merge (fusionne)."},
                        "summary": {"type": "string", "description": "Résumé clair de l'action pour l'approbation."},
                    },
                    "required": ["code"],
                    "additionalProperties": False,
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "species_configure_settings",
                "description": (
                    "Propose une mise à jour validée de la configuration Lego d'une espèce "
                    "(characteristics, modules, general_breeding, alert_thresholds, production, "
                    "feed_rations, health_rules, menu_config). Toujours soumis à approbation."
                ),
                "parameters": {
                    "type": "object",
                    "properties": {
                        "code": {"type": "string", "description": "Code de l'espèce cible."},
                        "settings_patch": {
                            "type": "object",
                            "description": "Sections à mettre à jour (characteristics, modules, general_breeding, alert_thresholds, production, feed_rations, health_rules, menu_config).",
                        },
                        "summary": {"type": "string", "description": "Résumé clair de la modification pour l'approbation."},
                    },
                    "required": ["code", "settings_patch"],
                    "additionalProperties": False,
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "species_manage_group",
                "description": (
                    "Propose de créer, modifier, supprimer ou réévaluer un groupe d'animaux "
                    "(manuel ou conditionnel par sexe, race, âge, poids, enclos, lot). Toujours soumis à approbation."
                ),
                "parameters": {
                    "type": "object",
                    "properties": {
                        "action": {"type": "string", "enum": ["create", "update", "delete", "evaluate"]},
                        "code": {"type": "string", "description": "Code de l'espèce."},
                        "group_id": {"type": "integer", "description": "ID du groupe (requis pour update/delete)."},
                        "name": {"type": "string", "description": "Nom du groupe."},
                        "description": {"type": "string", "description": "Description optionnelle."},
                        "criteria": {"type": "object", "description": "Critères conditionnels : sex, breed, min_age_days, max_age_days, min_weight_kg, max_weight_kg, pen_id, lot, status."},
                        "is_manual": {"type": "boolean", "description": "true pour affectation manuelle, false pour groupe conditionnel."},
                        "apply_assignments": {"type": "boolean", "description": "Pour evaluate : écrire le nom de groupe sur les animaux correspondants."},
                        "summary": {"type": "string", "description": "Résumé clair de l'opération pour l'approbation."},
                    },
                    "required": ["action", "code"],
                    "additionalProperties": False,
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "soil_lab_overview",
                "description": (
                    "Analyse complète des relevés de laboratoire et capteurs du sol (N, P, K, pH, EC, VWC %, "
                    "tension hydrique, température), diagnostic agronomique (besoins, cultures adaptées ou déconseillées) "
                    "et courbes historiques. Lecture seule."
                ),
                "parameters": {
                    "type": "object",
                    "properties": {
                        "zone_code": {"type": "string", "description": "Optionnel : filtrer sur une zone/parcelle (ex: PLOT-1)."},
                        "date_from": {"type": "string", "description": "Date début YYYY-MM-DD (optionnel)."},
                        "date_to": {"type": "string", "description": "Date fin YYYY-MM-DD (optionnel)."},
                        "event_tag": {"type": "string", "description": "Tag événement optionnel (baseline, before, after, irrigation, fertilization, amendment)."},
                        "lang": {"type": "string", "enum": ["fr", "ar", "en"]},
                    },
                    "additionalProperties": False,
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "soil_compare_periods",
                "description": (
                    "Compare deux analyses de sol (Avant vs Après une intervention, deux dates ou deux relevés) "
                    "pour tous les paramètres chimiques (N, P, K, pH, EC) et physiques (VWC, tension, température). Lecture seule."
                ),
                "parameters": {
                    "type": "object",
                    "properties": {
                        "zone_code": {"type": "string", "description": "Zone ou parcelle (optionnel)."},
                        "before_id": {"type": "integer", "description": "ID du relevé Avant (optionnel)."},
                        "after_id": {"type": "integer", "description": "ID du relevé Après (optionnel)."},
                        "intervention_ref": {"type": "string", "description": "Référence d'intervention (optionnel)."},
                        "before_date": {"type": "string", "description": "Date Avant YYYY-MM-DD (optionnel)."},
                        "after_date": {"type": "string", "description": "Date Après YYYY-MM-DD (optionnel)."},
                        "lang": {"type": "string", "enum": ["fr", "ar", "en"]},
                    },
                    "additionalProperties": False,
                },
            },
        },
    ]


# ---------------------------------------------- 3-Stage Harness Tool Pipeline

def record_turn_start(db, session_id: str, provider: str, user_prompt: str) -> str:
    ensure_harness_schema(db)
    turn_id = "trn-" + uuid.uuid4().hex[:12]
    now = _utcnow_iso()
    db.con.execute(
        "INSERT INTO ai_harness_turns(id, session_id, provider, user_prompt, status, reply, datasets_used, created_at, updated_at) "
        "VALUES(?,?,?,?,?,?,?,?,?)",
        (turn_id, str(session_id or "default"), str(provider or ""), str(user_prompt or ""),
         "running", "", "[]", now, now),
    )
    db.con.commit()
    return turn_id


def record_turn_finish(db, turn_id: str, status: str, reply: str, datasets_used: list[Any] | None = None) -> None:
    ensure_harness_schema(db)
    db.con.execute(
        "UPDATE ai_harness_turns SET status=?, reply=?, datasets_used=?, updated_at=? WHERE id=?",
        (
            str(status or "completed"),
            str(reply or ""),
            json.dumps(datasets_used or [], ensure_ascii=False, default=str),
            _utcnow_iso(),
            turn_id,
        ),
    )
    db.con.commit()


def create_approval_request(db, session_id: str, turn_id: str, tool_name: str,
                            args: dict[str, Any], summary: str) -> dict[str, Any]:
    ensure_harness_schema(db)
    aid = "apr-" + uuid.uuid4().hex[:10]
    now = _utcnow_iso()
    db.con.execute(
        "INSERT INTO ai_harness_approvals(id, session_id, turn_id, tool_name, args_json, summary, status, result_json, resolved_at, created_at) "
        "VALUES(?,?,?,?,?,?,?,?,?,?)",
        (
            aid,
            str(session_id or "default"),
            str(turn_id or ""),
            str(tool_name),
            json.dumps(args or {}, ensure_ascii=False, default=str),
            str(summary or tool_name),
            "pending",
            "",
            "",
            now,
        ),
    )
    db.con.commit()
    return {
        "approval_id": aid,
        "tool_name": tool_name,
        "args": args,
        "summary": summary,
        "status": "pending",
        "created_at": now,
    }


def resolve_approval_request(db, approval_id: str, decision: str,
                             *, addons_root: Path | None = None,
                             office_root: Path | None = None) -> dict[str, Any]:
    aroot = addons_root or ADDONS_ROOT
    oroot = office_root or OFFICE_ROOT
    ensure_harness_schema(db)
    row = db.con.execute("SELECT * FROM ai_harness_approvals WHERE id=?", (str(approval_id or ""),)).fetchone()
    if not row:
        raise FileNotFoundError("Demande d'approbation introuvable.")
    if row["status"] != "pending":
        return {
            "approval_id": row["id"],
            "status": row["status"],
            "tool_name": row["tool_name"],
            "already_resolved": True,
        }
    dec = str(decision or "").strip().lower()
    if dec not in ("approve", "approved", "reject", "rejected"):
        raise ValueError("Décision attendue : approve ou reject.")
    approved = dec in ("approve", "approved")
    now = _utcnow_iso()
    try:
        args = json.loads(row["args_json"] or "{}")
    except (ValueError, TypeError):
        args = {}
    tool = str(row["tool_name"])
    if not approved:
        db.con.execute(
            "UPDATE ai_harness_approvals SET status='rejected', resolved_at=? WHERE id=?",
            (now, row["id"]),
        )
        db.con.commit()
        aid_rej = str(args.get("addon_id") or "").strip().lower()
        if not aid_rej and tool.startswith("species_"):
            sp_c = re.sub(r"[^a-z0-9_]", "_", str(args.get("code") or "species").strip().lower())
            aid_rej = f"species_{sp_c}" if sp_c else "species_config"
        if aid_rej:
            record_agent_code_edit(
                action=f"{tool} (rejected)",
                addon_id=aid_rej,
                status="rejected",
                rel_path=str(args.get("path") or ""),
                session_id=str(row["session_id"] or ""),
                turn_id=str(row["turn_id"] or ""),
                approval_id=str(row["id"]),
                summary=str(row["summary"] or ""),
                db=db,
                office_root=oroot,
            )
        return {"approval_id": row["id"], "status": "rejected", "tool_name": row["tool_name"]}

    exec_result: dict[str, Any] = {}
    if tool in ("addon_request_enable", "addon_set_enabled"):
        addon_id = validate_addon_id(args.get("addon_id") or "")
        ver = test_addon(addon_id, addons_root=aroot, core_db=db, office_root=oroot)
        if not ver.get("ok"):
            raise ValueError("Validation et tests échoués avant activation : " + "; ".join(ver.get("errors") or []))
        from webui.addons_loader import set_addon_enabled
        exec_result = set_addon_enabled(addon_id, True, addons_root=aroot)
        record_agent_code_edit(
            action="addon_request_enable",
            addon_id=addon_id,
            status="approved_and_enabled",
            rel_path="config.cfg",
            session_id=str(row["session_id"] or ""),
            turn_id=str(row["turn_id"] or ""),
            approval_id=str(row["id"]),
            summary=str(row["summary"] or "Addon vérifié et activé après approbation."),
            verification=ver,
            db=db,
            office_root=oroot,
        )
    elif tool == "addon_scaffold":
        exec_result = scaffold_addon(
            args.get("addon_id") or "",
            args.get("name") or "",
            name_ar=args.get("name_ar") or "",
            description=args.get("description") or "",
            category=args.get("category") or "tool",
            slot=args.get("slot") or "nav",
            icon=args.get("icon") or "",
            theme=args.get("theme") or "",
            scopes=args.get("scopes") if isinstance(args.get("scopes"), list) else None,
            template=args.get("template") or "",
            addons_root=aroot,
        )
        aid_sc = exec_result.get("addon_id") or str(args.get("addon_id") or "")
        addon_dir = resolve_safe_path(aroot, aid_sc)
        created = []
        for rel_f in exec_result.get("files") or []:
            txt = _read_addon_file_text_safe(addon_dir, rel_f)
            if txt is not None:
                created.append({"path": rel_f, "content": txt})
        record_agent_code_edit(
            action="addon_scaffold",
            addon_id=aid_sc,
            status="approved_and_applied",
            files_created=created,
            session_id=str(row["session_id"] or ""),
            turn_id=str(row["turn_id"] or ""),
            approval_id=str(row["id"]),
            summary=str(row["summary"] or ""),
            db=db,
            office_root=oroot,
        )
    elif tool == "addon_write_file":
        aid_wr = validate_addon_id(args.get("addon_id") or "")
        rel_p = str(args.get("path") or "")
        new_txt = str(args.get("content") or "")
        addon_dir = resolve_safe_path(aroot, aid_wr)
        old_txt = _read_addon_file_text_safe(addon_dir, rel_p)
        exec_result = write_addon_file(
            aid_wr,
            rel_p,
            new_txt,
            allow_live_edit=True,
            addons_root=aroot,
        )
        qv = verify_addon(aid_wr, addons_root=aroot)
        record_agent_code_edit(
            action="addon_write_file",
            addon_id=aid_wr,
            status="approved_and_applied",
            rel_path=rel_p,
            old_content=old_txt,
            new_content=new_txt,
            session_id=str(row["session_id"] or ""),
            turn_id=str(row["turn_id"] or ""),
            approval_id=str(row["id"]),
            summary=str(row["summary"] or ""),
            verification=qv,
            db=db,
            office_root=oroot,
        )
    elif tool == "species_apply_template":
        from services import farm_expansion as fe
        sp_code = str(args.get("code") or "").strip()
        exec_result = fe.apply_species_template(
            db,
            sp_code,
            template_key=args.get("template_key") or None,
            source_code=args.get("source_code") or None,
            mode=str(args.get("mode") or "replace"),
        )
        hist_id = f"species_{re.sub(r'[^a-z0-9_]', '_', sp_code.lower())}"
        record_agent_code_edit(
            action="species_apply_template",
            addon_id=hist_id,
            status="approved_and_applied",
            session_id=str(row["session_id"] or ""),
            turn_id=str(row["turn_id"] or ""),
            approval_id=str(row["id"]),
            summary=str(row["summary"] or f"Modèle appliqué sur {sp_code}"),
            db=db,
            office_root=oroot,
        )
    elif tool == "species_configure_settings":
        from services import farm_expansion as fe
        sp_code = str(args.get("code") or "").strip()
        patch = dict(args.get("settings_patch") or {})
        allowed_sec = {
            "characteristics", "modules", "general_breeding", "alert_thresholds",
            "production", "feed_rations", "health_rules", "menu_config",
        }
        clean_patch = {k: v for k, v in patch.items() if k in allowed_sec}
        old_cfg = fe.get_species_settings(db, sp_code)
        exec_result = fe.save_species_settings(db, sp_code, clean_patch)
        hist_id = f"species_{re.sub(r'[^a-z0-9_]', '_', sp_code.lower())}"
        record_agent_code_edit(
            action="species_configure_settings",
            addon_id=hist_id,
            status="approved_and_applied",
            rel_path="species_settings.json",
            old_content=json.dumps(old_cfg, ensure_ascii=False, indent=2, default=str),
            new_content=json.dumps(exec_result, ensure_ascii=False, indent=2, default=str),
            session_id=str(row["session_id"] or ""),
            turn_id=str(row["turn_id"] or ""),
            approval_id=str(row["id"]),
            summary=str(row["summary"] or f"Réglages Lego mis à jour pour {sp_code}"),
            db=db,
            office_root=oroot,
        )
    elif tool == "species_manage_group":
        from services import farm_expansion as fe
        sp_code = str(args.get("code") or "").strip()
        act = str(args.get("action") or "").strip().lower()
        if act in ("create", "update"):
            payload = {
                "id": args.get("group_id") if act == "update" else None,
                "name": args.get("name"),
                "description": args.get("description"),
                "criteria": args.get("criteria"),
                "is_manual": args.get("is_manual"),
            }
            saved_grp = fe.save_animal_group(db, sp_code, payload)
            eval_res = fe.evaluate_animal_groups(
                db, sp_code, apply_assignments=bool(args.get("apply_assignments", not saved_grp.get("is_manual")))
            )
            exec_result = {"group": saved_grp, "evaluation": eval_res}
        elif act == "delete":
            gid = int(args.get("group_id") or 0)
            ok_del = fe.delete_animal_group(db, sp_code, gid)
            exec_result = {"deleted": ok_del, "group_id": gid}
        elif act == "evaluate":
            exec_result = fe.evaluate_animal_groups(
                db, sp_code, apply_assignments=bool(args.get("apply_assignments", True))
            )
        else:
            raise ValueError(f"Action groupe inconnue : {act}")
        hist_id = f"species_{re.sub(r'[^a-z0-9_]', '_', sp_code.lower())}"
        record_agent_code_edit(
            action=f"species_manage_group:{act}",
            addon_id=hist_id,
            status="approved_and_applied",
            session_id=str(row["session_id"] or ""),
            turn_id=str(row["turn_id"] or ""),
            approval_id=str(row["id"]),
            summary=str(row["summary"] or f"Groupe {act} sur {sp_code}"),
            db=db,
            office_root=oroot,
        )
    else:
        raise ValueError(f"Type d'approbation non pris en charge : {tool}")

    db.con.execute(
        "UPDATE ai_harness_approvals SET status='approved', result_json=?, resolved_at=? WHERE id=?",
        (json.dumps(exec_result, ensure_ascii=False, default=str), now, row["id"]),
    )
    db.con.commit()
    return {
        "approval_id": row["id"],
        "status": "approved",
        "tool_name": tool,
        "result": exec_result,
    }


def list_harness_state(db, session_id: str | None = None, limit: int = 20) -> dict[str, Any]:
    ensure_harness_schema(db)
    lim = max(1, min(int(limit or 20), 100))
    if session_id:
        turns = db.con.execute(
            "SELECT * FROM ai_harness_turns WHERE session_id=? ORDER BY created_at DESC LIMIT ?",
            (str(session_id), lim),
        ).fetchall()
        approvals = db.con.execute(
            "SELECT * FROM ai_harness_approvals WHERE session_id=? ORDER BY created_at DESC LIMIT ?",
            (str(session_id), lim),
        ).fetchall()
    else:
        turns = db.con.execute(
            "SELECT * FROM ai_harness_turns ORDER BY created_at DESC LIMIT ?", (lim,),
        ).fetchall()
        approvals = db.con.execute(
            "SELECT * FROM ai_harness_approvals ORDER BY created_at DESC LIMIT ?", (lim,),
        ).fetchall()

    turn_ids = [t["id"] for t in turns]
    steps_by_turn: dict[str, list[dict[str, Any]]] = {tid: [] for tid in turn_ids}
    if turn_ids:
        q = ",".join("?" for _ in turn_ids)
        for s in db.con.execute(
            f"SELECT * FROM ai_harness_steps WHERE turn_id IN ({q}) ORDER BY step_index, id",
            turn_ids,
        ).fetchall():
            steps_by_turn.setdefault(s["turn_id"], []).append({
                "step_index": s["step_index"],
                "stage": s["stage"],
                "tool_name": s["tool_name"],
                "status": s["status"],
                "requires_approval": bool(s["requires_approval"]),
                "error": s["error_text"] or "",
                "created_at": s["created_at"],
            })

    return {
        "turns": [
            {
                "id": t["id"],
                "session_id": t["session_id"],
                "provider": t["provider"],
                "status": t["status"],
                "user_prompt": t["user_prompt"],
                "created_at": t["created_at"],
                "steps": steps_by_turn.get(t["id"], []),
            }
            for t in turns
        ],
        "approvals": [
            {
                "id": a["id"],
                "session_id": a["session_id"],
                "turn_id": a["turn_id"],
                "tool_name": a["tool_name"],
                "summary": a["summary"],
                "status": a["status"],
                "created_at": a["created_at"],
                "resolved_at": a["resolved_at"],
            }
            for a in approvals
        ],
    }


def make_harness_executor(
    db,
    api: Any | None,
    *,
    session_id: str = "default",
    turn_id: str = "",
    office_root: Path | None = None,
    addons_root: Path | None = None,
    require_write_confirmation: bool = False,
) -> tuple[Callable[[str, dict], Any], dict[str, Any]]:
    """Build a 3-stage (pre_execute -> execute -> post_execute) tool executor."""
    from asstant.ai_providers import make_farm_tool_executor

    oroot = office_root or OFFICE_ROOT
    aroot = addons_root or ADDONS_ROOT
    ensure_harness_schema(db)
    farm_exec = make_farm_tool_executor(db, api)
    tracker: dict[str, Any] = {
        "steps": [],
        "office_files": [],
        "addons_touched": [],
        "pending_approvals": [],
        "step_seq": 0,
    }

    def _log_step(idx: int, stage: str, name: str, args: dict, status: str,
                  result: Any, error_text: str = "", req_approval: bool = False) -> None:
        if turn_id:
            db.con.execute(
                "INSERT INTO ai_harness_steps(turn_id, step_index, stage, tool_name, args_json, status, result_json, error_text, requires_approval, created_at) "
                "VALUES(?,?,?,?,?,?,?,?,?,?)",
                (
                    turn_id,
                    idx,
                    stage,
                    name,
                    json.dumps(args or {}, ensure_ascii=False, default=str)[:8000],
                    status,
                    json.dumps(result, ensure_ascii=False, default=str)[:16000],
                    str(error_text or "")[:1000],
                    1 if req_approval else 0,
                    _utcnow_iso(),
                ),
            )
            db.con.commit()
        tracker["steps"].append({
            "step_index": idx,
            "stage": stage,
            "tool_name": name,
            "status": status,
            "requires_approval": req_approval,
        })

    def executor(name: str, args: dict) -> Any:
        tracker["step_seq"] += 1
        step_idx = tracker["step_seq"]
        a = args if isinstance(args, dict) else {}

        # -------- Stage 0: automatic or explicit build-mode lock tracking
        build_phase_map = {
            "addon_scaffold": "scaffolding",
            "addon_write_file": "writing",
            "addon_verify": "verifying",
            "addon_test": "testing",
            "addon_request_enable": "finalizing",
        }
        if name in build_phase_map:
            set_build_state(
                True,
                turn_id=turn_id,
                addon_id=str(a.get("addon_id") or ""),
                phase=build_phase_map[name],
                summary=str(a.get("summary") or a.get("path") or ""),
            )

        # -------- Stage 1: pre_execute (validation + sandbox + approval gate)
        if name in ("addon_request_enable", "addon_set_enabled"):
            try:
                aid = validate_addon_id(a.get("addon_id") or "")
            except HarnessSecurityError as err:
                res = {"ok": False, "blocked": True, "stage": "pre_execute", "error": str(err)}
                _log_step(step_idx, "pre_execute", name, a, "blocked", res, str(err))
                return res
            ver = test_addon(aid, addons_root=aroot, core_db=db)
            if not ver.get("ok"):
                res = {
                    "ok": False,
                    "stage": "pre_execute",
                    "error": "L'addon doit passer addon_verify et addon_test sans erreur avant activation.",
                    "verification": ver,
                }
                _log_step(step_idx, "pre_execute", name, a, "error", res, res["error"])
                return res
            summary = str(a.get("summary") or f"Activer l'addon Lego « {aid} » dans l'application.")
            apr = create_approval_request(db, session_id, turn_id, "addon_request_enable", {"addon_id": aid}, summary)
            tracker["pending_approvals"].append(apr)
            res = {"ok": True, "status": "approval_required", "approval": apr,
                   "tests": ver,
                   "message": "Tests réussis. Demande d'activation enregistrée ; l'utilisateur doit confirmer dans l'interface."}
            _log_step(step_idx, "pre_execute", name, a, "approval_required", res, req_approval=True)
            return res

        if name == "addon_write_file":
            try:
                aid = validate_addon_id(a.get("addon_id") or "")
                addon_dir = resolve_safe_path(aroot, aid)
                needs_live_approval = addon_dir.is_dir() and _is_addon_currently_enabled(addon_dir)
            except HarnessSecurityError as err:
                res = {"ok": False, "blocked": True, "stage": "pre_execute", "error": str(err)}
                _log_step(step_idx, "pre_execute", name, a, "blocked", res, str(err))
                return res
            if require_write_confirmation or needs_live_approval:
                rel_p = str(a.get("path") or "")
                summary = str(a.get("summary") or f"Modifier Addons/{aid}/{rel_p} (addon actuellement activé)")
                apr = create_approval_request(db, session_id, turn_id, "addon_write_file", a, summary)
                old_txt = _read_addon_file_text_safe(addon_dir, rel_p) if addon_dir.is_dir() else None
                record_agent_code_edit(
                    action="addon_write_file",
                    addon_id=aid,
                    status="approval_required",
                    rel_path=rel_p,
                    old_content=old_txt,
                    new_content=str(a.get("content") or ""),
                    session_id=session_id,
                    turn_id=turn_id,
                    approval_id=apr["approval_id"],
                    summary=summary,
                    db=db,
                    office_root=oroot,
                )
                tracker["pending_approvals"].append(apr)
                res = {
                    "ok": True,
                    "status": "approval_required",
                    "approval": apr,
                    "message": "L'addon est actif : demande d'approbation créée pour appliquer la modification.",
                }
                _log_step(step_idx, "pre_execute", name, a, "approval_required", res, req_approval=True)
                return res

        if require_write_confirmation and name == "addon_scaffold":
            aid = str(a.get("addon_id") or "")
            summary = str(a.get("summary") or f"{name} sur Addons/{aid}")
            apr = create_approval_request(db, session_id, turn_id, name, a, summary)
            record_agent_code_edit(
                action="addon_scaffold",
                addon_id=aid,
                status="approval_required",
                session_id=session_id,
                turn_id=turn_id,
                approval_id=apr["approval_id"],
                summary=summary,
                db=db,
                office_root=oroot,
            )
            tracker["pending_approvals"].append(apr)
            res = {"ok": True, "status": "approval_required", "approval": apr}
            _log_step(step_idx, "pre_execute", name, a, "approval_required", res, req_approval=True)
            return res

        if name in ("species_apply_template", "species_configure_settings", "species_manage_group"):
            from services import farm_expansion as fe
            sp_code = str(a.get("code") or "").strip()
            if not sp_code or not db.con.execute("SELECT 1 FROM animal_types WHERE code=?", (sp_code,)).fetchone():
                err_s = f"Espèce introuvable : {sp_code or '(vide)'}"
                res = {"ok": False, "blocked": True, "stage": "pre_execute", "error": err_s}
                _log_step(step_idx, "pre_execute", name, a, "blocked", res, err_s)
                return res
            if name == "species_apply_template":
                tkey = str(a.get("template_key") or "").strip()
                scode = str(a.get("source_code") or "").strip()
                if not tkey and not scode:
                    err_s = "Précisez template_key ou source_code."
                    res = {"ok": False, "stage": "pre_execute", "error": err_s}
                    _log_step(step_idx, "pre_execute", name, a, "error", res, err_s)
                    return res
                if tkey and tkey not in fe.SPECIES_TEMPLATE_KEYS:
                    err_s = f"Modèle inconnu : {tkey}"
                    res = {"ok": False, "stage": "pre_execute", "error": err_s}
                    _log_step(step_idx, "pre_execute", name, a, "error", res, err_s)
                    return res
                if scode and not db.con.execute("SELECT 1 FROM animal_types WHERE code=?", (scode,)).fetchone():
                    err_s = f"Espèce source introuvable : {scode}"
                    res = {"ok": False, "stage": "pre_execute", "error": err_s}
                    _log_step(step_idx, "pre_execute", name, a, "error", res, err_s)
                    return res
                default_sum = f"Appliquer modèle « {tkey or scode} » sur {sp_code}."
            elif name == "species_configure_settings":
                patch = a.get("settings_patch")
                allowed_sec = {
                    "characteristics", "modules", "general_breeding", "alert_thresholds",
                    "production", "feed_rations", "health_rules", "menu_config",
                }
                if not isinstance(patch, dict) or not any(k in allowed_sec for k in patch):
                    err_s = "settings_patch invalide ou aucune section autorisée fournie."
                    res = {"ok": False, "stage": "pre_execute", "error": err_s}
                    _log_step(step_idx, "pre_execute", name, a, "error", res, err_s)
                    return res
                default_sum = f"Mettre à jour la configuration de {sp_code} ({', '.join(k for k in patch if k in allowed_sec)})."
            else:
                act = str(a.get("action") or "").strip().lower()
                if act not in ("create", "update", "delete", "evaluate"):
                    err_s = f"Action groupe invalide : {act}"
                    res = {"ok": False, "stage": "pre_execute", "error": err_s}
                    _log_step(step_idx, "pre_execute", name, a, "error", res, err_s)
                    return res
                if act == "create" and not str(a.get("name") or "").strip():
                    err_s = "Le nom du groupe est obligatoire pour create."
                    res = {"ok": False, "stage": "pre_execute", "error": err_s}
                    _log_step(step_idx, "pre_execute", name, a, "error", res, err_s)
                    return res
                if act in ("update", "delete") and not int(a.get("group_id") or 0):
                    err_s = "group_id est obligatoire pour update/delete."
                    res = {"ok": False, "stage": "pre_execute", "error": err_s}
                    _log_step(step_idx, "pre_execute", name, a, "error", res, err_s)
                    return res
                default_sum = f"Groupe ({act}) pour {sp_code} : {a.get('name') or a.get('group_id') or 'réévaluation'}."

            summary = str(a.get("summary") or default_sum)
            apr = create_approval_request(db, session_id, turn_id, name, a, summary)
            hist_id = f"species_{re.sub(r'[^a-z0-9_]', '_', sp_code.lower())}"
            record_agent_code_edit(
                action=name,
                addon_id=hist_id,
                status="approval_required",
                session_id=session_id,
                turn_id=turn_id,
                approval_id=apr["approval_id"],
                summary=summary,
                db=db,
                office_root=oroot,
            )
            tracker["pending_approvals"].append(apr)
            res = {
                "ok": True,
                "status": "approval_required",
                "approval": apr,
                "message": "Modification d'espèce préparée ; confirmation utilisateur requise dans l'interface.",
            }
            _log_step(step_idx, "pre_execute", name, a, "approval_required", res, req_approval=True)
            return res

        # -------- Stage 2: execute
        try:
            if name in ("get_farm_catalog", "get_farm_snapshot", "query_farm_datasets"):
                res = farm_exec(name, a)
            elif name == "soil_lab_overview":
                from services.farm_expansion import soil as _soil_svc
                res = _soil_svc.soil_overview(
                    db,
                    zone_code=str(a.get("zone_code") or ""),
                    date_from=str(a.get("date_from") or ""),
                    date_to=str(a.get("date_to") or ""),
                    event_tag=str(a.get("event_tag") or ""),
                    lang=str(a.get("lang") or "fr"),
                )
            elif name == "soil_compare_periods":
                from services.farm_expansion import soil as _soil_svc
                res = _soil_svc.compare_soil_readings(
                    db,
                    before_id=int(a["before_id"]) if a.get("before_id") not in (None, "", 0) else None,
                    after_id=int(a["after_id"]) if a.get("after_id") not in (None, "", 0) else None,
                    zone_code=str(a.get("zone_code") or ""),
                    intervention_ref=str(a.get("intervention_ref") or ""),
                    before_date=str(a.get("before_date") or ""),
                    after_date=str(a.get("after_date") or ""),
                    lang=str(a.get("lang") or "fr"),
                )
            elif name == "set_build_mode":
                building = bool(a.get("building"))
                res = set_build_state(
                    building,
                    turn_id=turn_id,
                    addon_id=str(a.get("addon_id") or ""),
                    phase="building" if building else "",
                    summary=str(a.get("summary") or ""),
                )
            elif name == "office_list":
                res = {
                    "files": list_office_files(
                        office_root=oroot,
                        category=a.get("category"),
                        include_agent_history=True,
                    )
                }
            elif name == "office_read":
                res = read_office_file(str(a.get("path") or ""), office_root=oroot)
            elif name == "office_write":
                res = write_office_file(
                    str(a.get("path") or ""),
                    str(a.get("content") or ""),
                    category=a.get("category"),
                    append=bool(a.get("append")),
                    office_root=oroot,
                )
                tracker["office_files"].append(res["path"])
            elif name == "agent_edit_history":
                res = read_agent_edit_history(
                    db,
                    addon_id=a.get("addon_id"),
                    include_turns=True if a.get("include_turns") is None else bool(a.get("include_turns")),
                    limit=int(a.get("limit") or 10),
                    office_root=oroot,
                )
            elif name == "hardware_probe":
                res = probe_hardware(addons_root=aroot)
            elif name == "addon_list":
                from webui.addons_loader import discover_addons
                res = {"addons": discover_addons(addons_root=aroot)}
            elif name == "addon_list_templates":
                res = list_addon_templates(addons_root=aroot)
            elif name == "addon_read_file":
                res = read_addon_file(
                    str(a.get("addon_id") or ""),
                    str(a.get("path") or ""),
                    addons_root=aroot,
                )
            elif name == "addon_scaffold":
                res = scaffold_addon(
                    str(a.get("addon_id") or ""),
                    str(a.get("name") or ""),
                    name_ar=str(a.get("name_ar") or ""),
                    description=str(a.get("description") or ""),
                    category=str(a.get("category") or "tool"),
                    slot=str(a.get("slot") or "nav"),
                    icon=str(a.get("icon") or ""),
                    theme=str(a.get("theme") or ""),
                    scopes=a.get("scopes") if isinstance(a.get("scopes"), list) else None,
                    template=str(a.get("template") or ""),
                    addons_root=aroot,
                )
                tracker["addons_touched"].append(res["addon_id"])
                addon_dir = resolve_safe_path(aroot, res["addon_id"])
                created = []
                for rel_f in res.get("files") or []:
                    txt = _read_addon_file_text_safe(addon_dir, rel_f)
                    if txt is not None:
                        created.append({"path": rel_f, "content": txt})
                record_agent_code_edit(
                    action="addon_scaffold",
                    addon_id=res["addon_id"],
                    status="applied",
                    files_created=created,
                    session_id=session_id,
                    turn_id=turn_id,
                    summary=str(a.get("description") or a.get("name") or ""),
                    db=db,
                    office_root=oroot,
                )
            elif name == "addon_write_file":
                aid_wr = validate_addon_id(a.get("addon_id") or "")
                rel_p = str(a.get("path") or "")
                new_txt = str(a.get("content") or "")
                addon_dir = resolve_safe_path(aroot, aid_wr)
                old_txt = _read_addon_file_text_safe(addon_dir, rel_p) if addon_dir.is_dir() else None
                res = write_addon_file(
                    aid_wr,
                    rel_p,
                    new_txt,
                    addons_root=aroot,
                )
                tracker["addons_touched"].append(res["addon_id"])
                qv = verify_addon(res["addon_id"], addons_root=aroot)
                res["quick_verify"] = {"ok": qv["ok"], "errors": qv["errors"], "warnings": qv["warnings"]}
                res["next_step"] = "Corriger quick_verify.errors puis lancer addon_test." if not qv["ok"] else "Exécuter addon_test pour valider le runtime complet avant addon_request_enable."
                record_agent_code_edit(
                    action="addon_write_file",
                    addon_id=res["addon_id"],
                    status="applied",
                    rel_path=rel_p,
                    old_content=old_txt,
                    new_content=new_txt,
                    session_id=session_id,
                    turn_id=turn_id,
                    summary=str(a.get("summary") or f"Modification de Addons/{res['addon_id']}/{rel_p}"),
                    verification=qv,
                    db=db,
                    office_root=oroot,
                )
            elif name == "addon_verify":
                res = verify_addon(str(a.get("addon_id") or ""), addons_root=aroot)
            elif name == "addon_test":
                res = test_addon(
                    str(a.get("addon_id") or ""),
                    addons_root=aroot,
                    core_db=db,
                    office_root=oroot,
                )
            else:
                res = {"error": f"outil_inconnu : {name}"}
                _log_step(step_idx, "execute", name, a, "error", res, res["error"])
                return res
        except (HarnessSecurityError, FileNotFoundError, ValueError) as exc:
            err_msg = str(exc)
            blocked = isinstance(exc, HarnessSecurityError)
            res = {"ok": False, "blocked": blocked, "error": err_msg}
            _log_step(step_idx, "pre_execute" if blocked else "execute", name, a,
                      "blocked" if blocked else "error", res, err_msg)
            return res
        except Exception as exc:  # noqa: BLE001
            err_msg = str(exc)
            res = {"ok": False, "error": err_msg}
            _log_step(step_idx, "execute", name, a, "error", res, err_msg)
            return res

        # -------- Stage 3: post_execute
        _log_step(step_idx, "post_execute", name, a, "ok", res)
        return res

    return executor, tracker
