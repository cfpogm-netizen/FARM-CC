"""3-stage harness tool pipeline: turn lifecycle, approval workflow, and executor."""
from __future__ import annotations

import json
import re
import uuid
from pathlib import Path
from typing import Any, Callable

from .addon_studio import (
    _is_addon_currently_enabled,
    list_addon_templates,
    read_addon_file,
    scaffold_addon,
    test_addon,
    verify_addon,
    write_addon_file,
)
from .config_sandbox import (
    HarnessSecurityError,
    _default_addons_root,
    _default_office_root,
    _utcnow_iso,
    ensure_harness_schema,
    resolve_safe_path,
    set_build_state,
    validate_addon_id,
)
from .drivers_hardware import (
    install_driver_package,
    probe_hardware,
    resumable_download_driver,
)
from .edit_history import (
    _read_addon_file_text_safe,
    read_agent_edit_history,
    record_agent_code_edit,
)
from .office_docs import (
    list_office_files,
    read_office_file,
    write_office_file,
)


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
    aroot = _default_addons_root(addons_root)
    oroot = _default_office_root(office_root)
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
        from backend.agents.addons_loader import set_addon_enabled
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
            "list_config", "groups_config",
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

    oroot = _default_office_root(office_root)
    aroot = _default_addons_root(addons_root)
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
                    "list_config", "groups_config",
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
            elif name == "soil_generate_lab_report":
                from services.farm_expansion import soil as _soil_svc
                res = _soil_svc.generate_soil_lab_report(
                    db,
                    zone_code=str(a.get("zone_code") or ""),
                    before_id=int(a["before_id"]) if a.get("before_id") not in (None, "", 0) else None,
                    after_id=int(a["after_id"]) if a.get("after_id") not in (None, "", 0) else None,
                    lang=str(a.get("lang") or "fr"),
                    save_to_office=bool(a.get("save_to_office", True)),
                    office_root=oroot,
                )
            elif name == "soil_detect_material":
                from services.farm_expansion import soil_devices as _sd
                res = _sd.detect_soil_materials(
                    db,
                    protocols=a.get("protocols"),
                    probes=a.get("probes") if isinstance(a.get("probes"), dict) else None,
                    addons_root=aroot,
                )
            elif name == "download_driver_package":
                res = resumable_download_driver(
                    str(a.get("url") or ""),
                    filename=str(a.get("filename") or ""),
                    expected_sha256=str(a.get("expected_sha256") or ""),
                    allow_private=bool(a.get("allow_private", False)),
                )
            elif name == "install_driver_package":
                res = install_driver_package(
                    str(a.get("package_filename") or ""),
                    addon_id=str(a.get("addon_id") or ""),
                    sensor_id=str(a.get("sensor_id") or ""),
                    protocol=str(a.get("protocol") or ""),
                    zone_code=str(a.get("zone_code") or "PLOT-1"),
                    enable=False,
                    db=db,
                    addons_root=aroot,
                    office_root=oroot,
                )
                if res.get("addon_id"):
                    tracker["addons_touched"].append(res["addon_id"])
            elif name == "soil_control_sensor":
                from services.farm_expansion import soil_devices as _sd
                res = _sd.control_soil_sensor(
                    db,
                    a.get("sensor_id"),
                    str(a.get("action") or ""),
                    params=a.get("params") if isinstance(a.get("params"), dict) else {},
                    api=api,
                    addons_root=aroot,
                    user="ai_agent",
                )
            elif name == "soil_manage_page_element":
                from services.farm_expansion import soil_devices as _sd
                res = _sd.manage_soil_page_element(
                    db,
                    str(a.get("action") or "add"),
                    a,
                    user="ai_agent",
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
                from backend.agents.addons_loader import discover_addons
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
