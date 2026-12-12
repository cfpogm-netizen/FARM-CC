"""Agent code-edit diff audit history persisted in AI Office (history_agent/)."""
from __future__ import annotations

import difflib
from pathlib import Path
from typing import Any

from .config_sandbox import (
    HISTORY_AGENT_DIR,
    MAX_WORKSPACE_FILE_BYTES,
    _default_office_root,
    _utcnow_iso,
    ensure_harness_schema,
    resolve_safe_path,
    validate_addon_id,
)
from .office_docs import ensure_office_workspace, list_office_files, read_office_file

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
        oroot = ensure_office_workspace(_default_office_root(office_root))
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
    oroot = ensure_office_workspace(_default_office_root(office_root))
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
        from .lifecycle_exec import list_harness_state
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
