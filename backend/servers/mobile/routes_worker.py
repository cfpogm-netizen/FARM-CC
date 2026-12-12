"""HTTP route handlers for ``/api/worker/*`` tablet worker endpoints."""
from __future__ import annotations

from typing import Any, Callable

from .. import hotspot
from .security import _RateLimiter


def handle_worker_get(
    handler: Any,
    path: str,
    *,
    db: Any,
    api: Any,
    run_sync: Callable[[Callable[[], Any]], Any],
) -> bool:
    """Handle GET requests for ``/api/worker/*``. Returns True if route matched."""
    if path == "/api/worker/status":
        auth = handler._require_worker_auth()
        if auth is None:
            return True
        _kind, _secret, worker = auth

        def _wstatus():
            cfg = db.settings()
            return {
                "ok": True,
                "data": {
                    "app": "Animals farm — Worker",
                    "version": "1.0",
                    "farm_name": str(cfg.get("farm_name") or "Animals farm"),
                    "farm_id": handler._farm_identity(cfg)[1],
                    "language": str(cfg.get("language") or "fr"),
                    "today": api.today.isoformat(),
                    "worker": worker,
                },
            }
        handler._send_json(200, run_sync(_wstatus))
        return True

    if path == "/api/worker/data":
        auth = handler._require_worker_auth()
        if auth is None:
            return True
        _kind, _secret, worker = auth

        def _wdata():
            cfg = db.settings()
            lang = str(cfg.get("language") or "fr")
            try:
                sp_types = [
                    dict(r) for r in db.con.execute(
                        "SELECT code, name, name_fr, name_ar, unit_label, tracking_mode "
                        "FROM animal_types WHERE enabled=1 AND LOWER(code)!='cows' "
                        "ORDER BY sort_order, id"
                    ).fetchall()
                ]
            except Exception:
                sp_types = []
            return {
                "ok": True,
                "data": {
                    "farm_name": str(cfg.get("farm_name") or "Animals farm"),
                    "language": lang,
                    "today": api.today.isoformat(),
                    "tasks": api.tasks(),
                    "pens": api.pens(),
                    "dashboard": api.dashboard(),
                    "jobs": db.worker_jobs(),
                    "species_animals": db._species_worker_entries(),
                    "species_types": sp_types,
                    "special_tasks": db.worker_special_tasks(
                        str(worker.get("device_id") or "")),
                    "worker": worker,
                },
            }
        handler._send_json(200, run_sync(_wdata))
        return True

    if path == "/api/worker/jobs":
        auth = handler._require_worker_auth()
        if auth is None:
            return True
        handler._send_json(200, run_sync(lambda: {"ok": True, "data": {"jobs": db.worker_jobs()}}))
        return True

    if path == "/api/worker/special":
        auth = handler._require_worker_auth()
        if auth is None:
            return True
        _kind, _secret, worker = auth
        did = str(worker.get("device_id") or "")
        handler._send_json(200, run_sync(
            lambda: {"ok": True, "data": {"tasks": db.worker_special_tasks(did)}}))
        return True

    if path == "/api/worker/sync/pending":
        auth = handler._require_worker_auth()
        if auth is None:
            return True
        _kind, _secret, worker = auth
        did = str(worker.get("device_id") or "")
        res = run_sync(lambda: db.pending_worker_sync(did))
        handler._send_json(200, {"ok": True, "data": {"pending": res}})
        return True

    return False


def handle_worker_post(
    handler: Any,
    path: str,
    *,
    db: Any,
    api: Any,
    run_sync: Callable[[Callable[[], Any]], Any],
    limiter: _RateLimiter,
) -> bool:
    """Handle POST requests for ``/api/worker/*``. Returns True if route matched."""
    if path == "/api/worker/register":
        remote_ip = str(handler.client_address[0] or "unknown")
        allowed, retry_after = limiter.check(remote_ip)
        if not allowed:
            handler._send_json(
                429,
                {"ok": False, "error": "too_many_attempts", "retry_after": retry_after},
                extra_headers={"Retry-After": str(retry_after)},
            )
            return True
        body = handler._read_json()
        if body is None:
            return True
        mode = str(body.get("mode") or "code").strip().lower()
        device_id = str(body.get("device_id") or "").strip()
        device_name = str(body.get("device_name") or "Tablette").strip()
        user_name = str(body.get("user_name") or "").strip()
        platform = str(body.get("platform") or "tablet").strip().lower()
        hint_mode = str(body.get("connection_type") or "").strip().lower()
        pairing_mode = hint_mode if hint_mode in {"hotspot", "lan", "manual", "internet"} else (
            "manual" if mode == "password" else "lan"
        )
        if not user_name:
            handler._send_json(400, {"ok": False, "error": "user_name_required"})
            return True
        if mode == "code":
            code = str(body.get("code") or "").strip()
            valid = run_sync(lambda: db.consume_mobile_pairing_code(code))
            if not valid:
                limiter.record_failure(remote_ip)
                handler._send_json(401, {"ok": False, "error": "invalid_or_expired_code"})
                return True
        elif mode == "password":
            password = str(body.get("password") or "")
            has_pwd = run_sync(db.has_mobile_access_password)
            if not has_pwd:
                handler._send_json(403, {"ok": False, "error": "manual_password_not_configured"})
                return True
            valid = run_sync(lambda: db.verify_mobile_access_password(password))
            if not valid:
                limiter.record_failure(remote_ip)
                handler._send_json(401, {"ok": False, "error": "invalid_password"})
                return True
        else:
            handler._send_json(400, {"ok": False, "error": "invalid_pairing_mode"})
            return True
        limiter.reset(remote_ip)

        def _complete_worker_register():
            worker = db.upsert_worker(
                device_id=device_id,
                device_name=device_name,
                user_name=user_name,
                platform=platform,
                pairing_mode=pairing_mode,
                last_ip=remote_ip,
            )
            cfg = db.settings()
            port = int(cfg.get("mobile_bridge_port") or 8766)
            bind_mode = str(cfg.get("mobile_bridge_bind") or "lan")
            pub = str(cfg.get("mobile_public_url") or "")
            gateway = str(cfg.get("mobile_gateway_url") or pub or "").strip()
            if not gateway:
                gateway = hotspot.suggest_internet_url(port, bind_mode=bind_mode, public_url=pub)
            endpoints = hotspot.discover_network_endpoints(port, bind_mode=bind_mode, public_url=pub)
            connect_url = endpoints.get("hotspot") or ((endpoints.get("lan") or [""])[0]) or gateway
            return {
                **worker,
                "farm_name": str(cfg.get("farm_name") or "Animals farm"),
                "farm_id": handler._farm_identity(cfg)[1],
                "gateway_url": gateway or None,
                "connect_url": connect_url or None,
                "language": str(cfg.get("language") or "fr"),
                "today": api.today.isoformat(),
                "endpoints": endpoints,
            }
        handler._send_json(200, {"ok": True, "data": run_sync(_complete_worker_register)})
        return True

    if path == "/api/worker/sync":
        auth = handler._require_worker_auth()
        if auth is None:
            return True
        _kind, _secret, worker = auth
        body = handler._read_json()
        if body is None:
            return True
        did = str(worker.get("device_id") or "")
        items = body.get("items") if isinstance(body.get("items"), list) else []
        applied = 0
        skipped: list[dict] = []
        for item in items:
            if not isinstance(item, dict):
                continue
            kind = str(item.get("kind") or "note").strip()[:40] or "note"
            payload = item.get("payload") if isinstance(item.get("payload"), dict) else {}
            cid = str(item.get("client_item_id") or "").strip()[:64]
            ts = str(
                item.get("client_timestamp")
                or payload.get("client_timestamp")
                or payload.get("created_at")
                or body.get("client_timestamp")
                or ""
            ).strip()
            res = run_sync(
                lambda k=kind, p=payload, c=cid, t=ts: db.apply_worker_sync(
                    did, k, p, c, client_timestamp=t
                )
            )
            if res.get("applied"):
                applied += 1
            else:
                skipped.append({"client_item_id": cid, "reason": res.get("skipped") or "skipped"})
        handler._send_json(200, {"ok": True, "data": {
            "queued": applied, "applied": applied,
            "skipped": skipped, "device_id": did}})
        return True

    if path == "/api/worker/job_log":
        auth = handler._require_worker_auth()
        if auth is None:
            return True
        _kind, _secret, worker = auth
        body = handler._read_json()
        if body is None:
            return True
        did = str(worker.get("device_id") or "")
        code = str(body.get("job_code") or "")
        values = body.get("values") if isinstance(body.get("values"), dict) else {}
        cid = str(body.get("client_item_id") or "").strip()[:64]
        ts = str(body.get("client_timestamp") or values.get("client_timestamp") or "").strip()
        if cid and run_sync(lambda: db._client_item_applied(did, cid)):
            handler._send_json(200, {"ok": True, "data": {
                "logged": 0, "job_code": code, "skipped": "duplicate"}})
            return True
        sp_entries = (
            body.get("species_entries") if isinstance(body.get("species_entries"), list)
            else values.get("species_entries") if isinstance(values.get("species_entries"), list)
            else (values.get("entries") if code == "species_production" and isinstance(values.get("entries"), list) else None)
        )
        if code == "species_production" or sp_entries is not None:
            entries = sp_entries if sp_entries is not None else [values]
            jid, rejected = run_sync(
                lambda: db.worker_collect_species_production(did, entries, client_timestamp=ts)
            )
            if jid and cid:
                run_sync(lambda: db._record_applied(
                    did, "job_log", {"job_code": code, "entries": entries}, cid, client_timestamp=ts))
            handler._send_json(200, {"ok": True, "data": {
                "logged": jid, "job_code": code or "species_production", "rejected": rejected}})
            return True
        jid = run_sync(lambda: db.worker_job_log(did, code, values, client_timestamp=ts))
        if cid:
            run_sync(lambda: db._record_applied(
                did, "job_log", {"job_code": code, "values": values}, cid, client_timestamp=ts))
        handler._send_json(200, {"ok": True, "data": {"logged": jid, "job_code": code}})
        return True

    if path == "/api/worker/milk_log":
        auth = handler._require_worker_auth()
        if auth is None:
            return True
        _kind, _secret, worker = auth
        body = handler._read_json()
        if body is None:
            return True
        did = str(worker.get("device_id") or "")
        entries = body.get("entries") if isinstance(body.get("entries"), list) else []
        groups = body.get("groups") if isinstance(body.get("groups"), list) else None
        cid = str(body.get("client_item_id") or "").strip()[:64]
        ts = str(body.get("client_timestamp") or "").strip()
        if cid and run_sync(lambda: db._client_item_applied(did, cid)):
            handler._send_json(200, {"ok": True, "data": {
                "logged": 0, "rejected": [], "skipped": "duplicate"}})
            return True
        logged, rejected = run_sync(lambda: db.worker_collect_milk(did, entries, groups, client_timestamp=ts))
        if logged and cid:
            run_sync(lambda: db._record_applied(
                did, "milk_log", {"entries": entries, "groups": groups or []}, cid, client_timestamp=ts))
        handler._send_json(200, {"ok": True, "data": {"logged": logged, "rejected": rejected}})
        return True

    if path == "/api/worker/species_log":
        auth = handler._require_worker_auth()
        if auth is None:
            return True
        _kind, _secret, worker = auth
        body = handler._read_json()
        if body is None:
            return True
        did = str(worker.get("device_id") or "")
        entries = body.get("entries") if isinstance(body.get("entries"), list) else []
        cid = str(body.get("client_item_id") or "").strip()[:64]
        ts = str(body.get("client_timestamp") or "").strip()
        if cid and run_sync(lambda: db._client_item_applied(did, cid)):
            handler._send_json(200, {"ok": True, "data": {
                "logged": 0, "rejected": [], "skipped": "duplicate"}})
            return True
        logged, rejected = run_sync(
            lambda: db.worker_collect_species_production(did, entries, client_timestamp=ts)
        )
        if logged and cid:
            run_sync(lambda: db._record_applied(
                did, "species_log", {"entries": entries}, cid, client_timestamp=ts))
        handler._send_json(200, {"ok": True, "data": {"logged": logged, "rejected": rejected}})
        return True

    if path == "/api/worker/special_done":
        auth = handler._require_worker_auth()
        if auth is None:
            return True
        _kind, _secret, worker = auth
        body = handler._read_json()
        if body is None:
            return True
        did = str(worker.get("device_id") or "")
        try:
            task_id = int(body.get("task_id"))
            item_id = int(body.get("item_id"))
        except (TypeError, ValueError):
            handler._send_json(400, {"ok": False, "error": "invalid_task_or_item_id"})
            return True
        done = bool(body.get("done", True))
        ts = str(body.get("client_timestamp") or "").strip()
        ok = run_sync(lambda: db.worker_special_item_done(task_id, item_id, done, did, client_timestamp=ts))
        handler._send_json(200, {"ok": True, "data": {"updated": ok}})
        return True

    if path == "/api/worker/unpair":
        auth = handler._require_worker_auth()
        if auth is None:
            return True
        kind, secret, _worker = auth
        if kind == "api_key":
            run_sync(lambda: db.revoke_worker_by_api_key(secret))
        else:
            run_sync(lambda: db.revoke_worker_by_token(secret))
        handler._send_json(200, {"ok": True, "data": {"unpaired": True}})
        return True

    return False
