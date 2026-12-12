"""HTTP route handlers for ``/api/mobile/*`` endpoints."""
from __future__ import annotations

import logging
from typing import Any, Callable

from .. import hotspot
from .security import _AgentRateLimiter, _RateLimiter, _resolve_app_mode

log = logging.getLogger("backend.servers.mobile_server")


def handle_mobile_get(
    handler: Any,
    path: str,
    query: dict[str, list[str]],
    *,
    db: Any,
    api: Any,
    run_sync: Callable[[Callable[[], Any]], Any],
    agent_limiter: _AgentRateLimiter,
) -> bool:
    """Handle GET requests for ``/api/mobile/*``. Returns True if route matched."""
    if path == "/api/mobile/health":
        def _health():
            cfg = db.settings()
            active_pin = db.active_mobile_pairing_session()
            return {
                "ok": True,
                "app": "Animals farm",
                "version": "2.0",
                "farm_name": str(cfg.get("farm_name") or "Animals farm"),
                "farm_id": handler._farm_identity(cfg)[1],
                "requires_auth": True,
                "pairing_active": active_pin is not None,
                "has_password": db.has_mobile_access_password(),
                "language": str(cfg.get("language") or "fr"),
            }
        handler._send_json(200, run_sync(_health))
        return True

    if path == "/api/mobile/status":
        auth = handler._require_auth()
        if auth is None:
            return True
        _kind, _secret, client = auth
        req_mode = _resolve_app_mode(handler.headers, query)

        def _status():
            from ...agents import agent_catalog
            cfg = db.settings()
            catalog, _ = agent_catalog.build_catalog(db, api, client)
            perms = catalog["client_permissions"]
            return {
                "ok": True,
                "data": {
                    "app": "Animals farm",
                    "version": "2.0",
                    "farm_name": str(cfg.get("farm_name") or "Animals farm"),
                    "farm_id": catalog["farm_id"] or handler._farm_identity(cfg)[1],
                    "language": str(cfg.get("language") or "fr"),
                    "today": api.today.isoformat(),
                    "unread_alerts": db.unread_count() + db.unread_alert_history_count(),
                    "assistant_enabled": bool(int(cfg.get("assistant_enabled", 1) or 0)),
                    "agent_mode_supported": True,
                    "agent_enabled": bool(perms["agent_enabled"]),
                    "global_agent_enabled": bool(perms["global_agent_enabled"]),
                    "received_app_mode": req_mode,
                    "catalog_version": catalog["catalog_version"],
                    "agent_permissions": {
                        "agent_enabled": bool(perms["agent_enabled"]),
                        "granted_scopes": list(perms["granted_scopes"]),
                    },
                    "client": client,
                },
            }
        handler._send_json(200, run_sync(_status))
        return True

    if path == "/api/mobile/agent/catalog":
        if handler.command != "GET":
            handler._send_json(405, {"ok": False, "error": "method_not_allowed"}, extra_headers={"Allow": "GET"})
            return True
        auth = handler._require_auth()
        if auth is None:
            return True
        _kind, _secret, client = auth
        rate_key = f"{client['id']}:{client['device_id']}"
        allowed_req, retry_after = agent_limiter.allow(rate_key)
        if not allowed_req:
            handler._send_json(
                429,
                {"ok": False, "error": "agent_rate_limited", "error_code": "agent_rate_limited", "retry_after": retry_after},
                extra_headers={"Retry-After": str(retry_after)},
            )
            return True
        req_mode = _resolve_app_mode(handler.headers, query)
        if req_mode != "agent_mode":
            handler._send_json(
                409,
                {"ok": False, "error": "mode_mismatch_normal_mode", "error_code": "mode_mismatch_normal_mode"},
            )
            return True
        from ...agents import agent_catalog
        catalog, _ = agent_catalog.build_catalog(db, api, client)
        req_farm_id = str((query.get("farm_id") or [""])[0] or "").strip()
        if req_farm_id and req_farm_id != catalog["farm_id"]:
            handler._send_json(
                409,
                {"ok": False, "error": "farm_id_mismatch", "error_code": "farm_id_mismatch"},
            )
            return True
        log.info(
            "agent_access endpoint=/api/mobile/agent/catalog device=%s datasets=%d",
            client.get("device_id"),
            len(catalog.get("datasets") or []),
        )
        handler._send_json(200, {"ok": True, "data": catalog})
        return True

    if path == "/api/mobile/agent/dataset/index":
        if handler.command != "GET":
            handler._send_json(405, {"ok": False, "error": "method_not_allowed"}, extra_headers={"Allow": "GET"})
            return True
        auth = handler._require_auth()
        if auth is None:
            return True
        _kind, _secret, client = auth
        rate_key = f"{client['id']}:{client['device_id']}"
        allowed_req, retry_after = agent_limiter.allow(rate_key)
        if not allowed_req:
            handler._send_json(
                429,
                {"ok": False, "error": "agent_rate_limited", "error_code": "agent_rate_limited", "retry_after": retry_after},
                extra_headers={"Retry-After": str(retry_after)},
            )
            return True
        req_mode = _resolve_app_mode(handler.headers, query)
        if req_mode != "agent_mode":
            handler._send_json(
                409,
                {"ok": False, "error": "mode_mismatch_normal_mode", "error_code": "mode_mismatch_normal_mode"},
            )
            return True
        cfg = run_sync(db.settings)
        _fname, server_farm_id = handler._farm_identity(cfg)
        req_farm_id = str((query.get("farm_id") or [""])[0] or "").strip()
        if req_farm_id and server_farm_id and req_farm_id != server_farm_id:
            handler._send_json(
                409,
                {"ok": False, "error": "farm_id_mismatch", "error_code": "farm_id_mismatch"},
            )
            return True
        cat_param = str((query.get("category") or [""])[0] or "").strip() or None
        inc_val_raw = str((query.get("include_validation") or ["1"])[0] or "1").lower()
        include_validation = inc_val_raw not in {"0", "false", "no"}
        from ...agents import agent_dataset
        try:
            data = run_sync(
                lambda: agent_dataset.build_dataset_index(
                    db, api, client, category=cat_param, include_validation=include_validation
                )
            )
        except agent_dataset.DatasetAccessError as derr:
            handler._send_json(
                derr.status_code,
                {"ok": False, "error": derr.message, "error_code": derr.error_code, **derr.details},
            )
            return True
        log.info(
            "agent_access endpoint=/api/mobile/agent/dataset/index device=%s files=%d",
            client.get("device_id"),
            int(data.get("returned_files") or 0),
        )
        handler._send_json(200, {"ok": True, "data": data})
        return True

    if path == "/api/mobile/assistant/suggestions":
        auth = handler._require_auth()
        if auth is None:
            return True
        lang = (query.get("lang") or [None])[0]
        res = run_sync(lambda: api.assistant_suggestions(lang=lang))
        handler._send_json(200, {"ok": True, "data": res})
        return True

    if path == "/api/mobile/soil/overview":
        auth = handler._require_auth()
        if auth is None:
            return True
        zone_code = str((query.get("zone_code") or [""])[0] or "")
        date_from = str((query.get("date_from") or [""])[0] or "")
        date_to = str((query.get("date_to") or [""])[0] or "")
        event_tag = str((query.get("event_tag") or [""])[0] or "")
        lang_param = str((query.get("lang") or [""])[0] or "") or None
        res = run_sync(lambda: api.soil_overview(
            zone_code=zone_code, date_from=date_from,
            date_to=date_to, event_tag=event_tag, lang=lang_param,
        ))
        handler._send_json(200, {"ok": True, "data": res})
        return True

    if path in ("/api/mobile/soil/sensors", "/api/mobile/soil/elements"):
        auth = handler._require_auth()
        if auth is None:
            return True
        res = run_sync(lambda: api.soil_sensors() if path.endswith("sensors") else api.soil_page_elements())
        handler._send_json(200, {"ok": True, "data": res})
        return True

    if path == "/api/mobile/alerts":
        auth = handler._require_auth()
        if auth is None:
            return True
        _kind, _secret, client = auth
        user_name = str((client or {}).get("user_name") or "").strip()
        since = (query.get("since") or [None])[0]
        force_raw = (query.get("force") or ["0"])[0]
        force = str(force_raw).lower() in {"1", "true", "yes"}
        res = run_sync(lambda: api.mobile_alerts(since=since, force=force, user_name=user_name))
        handler._send_json(200, {"ok": True, "data": res})
        return True

    return False


def handle_mobile_post(
    handler: Any,
    path: str,
    query: dict[str, list[str]],
    *,
    db: Any,
    api: Any,
    run_sync: Callable[[Callable[[], Any]], Any],
    limiter: _RateLimiter,
    agent_limiter: _AgentRateLimiter,
) -> bool:
    """Handle POST requests for ``/api/mobile/*``. Returns True if route matched."""
    if path == "/api/mobile/pair":
        remote_ip = handler._client_ip()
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
        device_name = str(body.get("device_name") or "Téléphone").strip()
        user_name = str(body.get("user_name") or "").strip()
        platform = str(body.get("platform") or "android").strip().lower()
        hint_mode = str(body.get("connection_type") or "").strip().lower()
        pairing_mode = hint_mode if hint_mode in {"hotspot", "lan", "manual", "internet"} else (
            "manual" if mode == "password" else "lan"
        )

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

        def _complete_pairing():
            client = db.upsert_mobile_client(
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
            if pairing_mode == "internet":
                connect_url = gateway
            elif pairing_mode == "local":
                connect_url = endpoints.get("hotspot") or ((endpoints.get("lan") or [""])[0])
            else:
                connect_url = endpoints.get("hotspot") or ((endpoints.get("lan") or [""])[0]) or gateway
            return {
                **client,
                "farm_name": str(cfg.get("farm_name") or "Animals farm"),
                "farm_id": handler._farm_identity(cfg)[1],
                "gateway_url": gateway or None,
                "connect_url": connect_url or None,
                "web_address": connect_url or None,
                "language": str(cfg.get("language") or "fr"),
                "today": api.today.isoformat(),
                "agent_mode_supported": True,
                "agent_enabled": bool(int(cfg.get("mobile_agent_enabled", 1) or 0)) and bool(client.get("agent_enabled", True)),
                "agent_permissions": {
                    "agent_enabled": bool(int(cfg.get("mobile_agent_enabled", 1) or 0)) and bool(client.get("agent_enabled", True)),
                    "granted_scopes": list(client.get("agent_scopes") or ["full"]),
                },
                "endpoints": endpoints,
            }

        handler._send_json(200, {"ok": True, "data": run_sync(_complete_pairing)})
        return True

    if path == "/api/mobile/unpair":
        auth = handler._require_auth()
        if auth is None:
            return True
        kind, secret, _client = auth
        if kind == "api_key":
            run_sync(lambda: db.revoke_mobile_client_by_api_key(secret))
        else:
            run_sync(lambda: db.revoke_mobile_client_by_token(secret))
        handler._send_json(200, {"ok": True, "data": {"unpaired": True}})
        return True

    if path == "/api/mobile/agent/query":
        auth = handler._require_auth()
        if auth is None:
            return True
        _kind, _secret, client = auth
        rate_key = f"{client['id']}:{client['device_id']}"
        allowed_req, retry_after = agent_limiter.allow(rate_key)
        if not allowed_req:
            handler._send_json(
                429,
                {"ok": False, "error": "agent_rate_limited", "error_code": "agent_rate_limited", "retry_after": retry_after},
                extra_headers={"Retry-After": str(retry_after)},
            )
            return True
        body = handler._read_json()
        if body is None:
            return True
        req_mode = _resolve_app_mode(handler.headers, query, body)
        if req_mode != "agent_mode":
            handler._send_json(
                409,
                {"ok": False, "error": "mode_mismatch_normal_mode", "error_code": "mode_mismatch_normal_mode"},
            )
            return True
        cfg = run_sync(db.settings)
        _fname, server_farm_id = handler._farm_identity(cfg)
        req_farm_id = str(body.get("farm_id") or "").strip()
        if req_farm_id and server_farm_id and req_farm_id != server_farm_id:
            handler._send_json(
                409,
                {"ok": False, "error": "farm_id_mismatch", "error_code": "farm_id_mismatch"},
            )
            return True
        global_agent_enabled = bool(int(cfg.get("mobile_agent_enabled", 1) or 0))
        if not global_agent_enabled or not bool(client.get("agent_enabled", True)):
            handler._send_json(
                409,
                {"ok": False, "error": "agent_disabled_for_client", "error_code": "agent_disabled_for_client"},
            )
            return True
        from ...agents import agent_provider
        try:
            data = agent_provider.query_datasets(db, api, client, body)
        except ValueError as verr:
            handler._send_json(400, {"ok": False, "error": str(verr), "error_code": "invalid_request"})
            return True
        ds_summary = {
            k: (v.get("pagination", {}) or {}).get("returned_count", 0)
            for k, v in (data.get("results") or {}).items()
        }
        log.info(
            "agent_access endpoint=/api/mobile/agent/query device=%s datasets=%s",
            client.get("device_id"),
            ds_summary,
        )
        handler._send_json(200, {"ok": True, "data": data})
        return True

    if path == "/api/mobile/agent/snapshot":
        auth = handler._require_auth()
        if auth is None:
            return True
        _kind, _secret, client = auth
        rate_key = f"{client['id']}:{client['device_id']}"
        allowed_req, retry_after = agent_limiter.allow(rate_key)
        if not allowed_req:
            handler._send_json(
                429,
                {"ok": False, "error": "agent_rate_limited", "error_code": "agent_rate_limited", "retry_after": retry_after},
                extra_headers={"Retry-After": str(retry_after)},
            )
            return True
        body = handler._read_json()
        if body is None:
            return True
        req_mode = _resolve_app_mode(handler.headers, query, body)
        if req_mode != "agent_mode":
            handler._send_json(
                409,
                {"ok": False, "error": "mode_mismatch_normal_mode", "error_code": "mode_mismatch_normal_mode"},
            )
            return True
        cfg = run_sync(db.settings)
        _fname, server_farm_id = handler._farm_identity(cfg)
        req_farm_id = str(body.get("farm_id") or "").strip()
        if req_farm_id and server_farm_id and req_farm_id != server_farm_id:
            handler._send_json(
                409,
                {"ok": False, "error": "farm_id_mismatch", "error_code": "farm_id_mismatch"},
            )
            return True
        global_agent_enabled = bool(int(cfg.get("mobile_agent_enabled", 1) or 0))
        if not global_agent_enabled or not bool(client.get("agent_enabled", True)):
            handler._send_json(
                409,
                {"ok": False, "error": "agent_disabled_for_client", "error_code": "agent_disabled_for_client"},
            )
            return True
        from ...agents import agent_provider
        try:
            data = agent_provider.build_snapshot(db, api, client, body)
        except ValueError as verr:
            handler._send_json(400, {"ok": False, "error": str(verr), "error_code": "invalid_request"})
            return True
        log.info(
            "agent_access endpoint=/api/mobile/agent/snapshot device=%s included=%d skipped=%d",
            client.get("device_id"),
            len(data.get("included_datasets") or []),
            len(data.get("skipped_datasets") or []),
        )
        handler._send_json(200, {"ok": True, "data": data})
        return True

    if path == "/api/mobile/agent/dataset/read":
        auth = handler._require_auth()
        if auth is None:
            return True
        _kind, _secret, client = auth
        rate_key = f"{client['id']}:{client['device_id']}"
        allowed_req, retry_after = agent_limiter.allow(rate_key)
        if not allowed_req:
            handler._send_json(
                429,
                {"ok": False, "error": "agent_rate_limited", "error_code": "agent_rate_limited", "retry_after": retry_after},
                extra_headers={"Retry-After": str(retry_after)},
            )
            return True
        body = handler._read_json()
        if body is None:
            return True
        req_mode = _resolve_app_mode(handler.headers, query, body)
        if req_mode != "agent_mode":
            handler._send_json(
                409,
                {"ok": False, "error": "mode_mismatch_normal_mode", "error_code": "mode_mismatch_normal_mode"},
            )
            return True
        cfg = run_sync(db.settings)
        _fname, server_farm_id = handler._farm_identity(cfg)
        req_farm_id = str(body.get("farm_id") or "").strip()
        if req_farm_id and server_farm_id and req_farm_id != server_farm_id:
            handler._send_json(
                409,
                {"ok": False, "error": "farm_id_mismatch", "error_code": "farm_id_mismatch"},
            )
            return True
        from ...agents import agent_dataset
        try:
            data = run_sync(lambda: agent_dataset.read_dataset_part(db, api, client, body))
        except agent_dataset.DatasetAccessError as derr:
            handler._send_json(
                derr.status_code,
                {"ok": False, "error": derr.message, "error_code": derr.error_code, **derr.details},
            )
            return True
        log.info(
            "agent_access endpoint=/api/mobile/agent/dataset/read device=%s path=%s mode=%s",
            client.get("device_id"),
            body.get("path") or "<search>",
            data.get("mode"),
        )
        handler._send_json(200, {"ok": True, "data": data})
        return True

    if path == "/api/mobile/agent/dataset/update":
        auth = handler._require_auth()
        if auth is None:
            return True
        _kind, _secret, client = auth
        rate_key = f"{client['id']}:{client['device_id']}"
        allowed_req, retry_after = agent_limiter.allow(rate_key)
        if not allowed_req:
            handler._send_json(
                429,
                {"ok": False, "error": "agent_rate_limited", "error_code": "agent_rate_limited", "retry_after": retry_after},
                extra_headers={"Retry-After": str(retry_after)},
            )
            return True
        body = handler._read_json()
        if body is None:
            return True
        req_mode = _resolve_app_mode(handler.headers, query, body)
        if req_mode != "agent_mode":
            handler._send_json(
                409,
                {"ok": False, "error": "mode_mismatch_normal_mode", "error_code": "mode_mismatch_normal_mode"},
            )
            return True
        cfg = run_sync(db.settings)
        _fname, server_farm_id = handler._farm_identity(cfg)
        req_farm_id = str(body.get("farm_id") or "").strip()
        if req_farm_id and server_farm_id and req_farm_id != server_farm_id:
            handler._send_json(
                409,
                {"ok": False, "error": "farm_id_mismatch", "error_code": "farm_id_mismatch"},
            )
            return True
        from ...agents import agent_dataset
        try:
            data = run_sync(lambda: agent_dataset.update_dataset_part(db, api, client, body))
        except agent_dataset.DatasetAccessError as derr:
            handler._send_json(
                derr.status_code,
                {"ok": False, "error": derr.message, "error_code": derr.error_code, **derr.details},
            )
            return True
        log.info(
            "agent_access endpoint=/api/mobile/agent/dataset/update device=%s path=%s dry_run=%s committed=%s",
            client.get("device_id"),
            data.get("path"),
            bool(data.get("dry_run")),
            bool(data.get("committed")),
        )
        handler._send_json(200, {"ok": True, "data": data})
        return True

    if path == "/api/mobile/assistant/ask":
        auth = handler._require_auth()
        if auth is None:
            return True
        _kind, _secret, client = auth
        body = handler._read_json()
        if body is None:
            return True
        if _resolve_app_mode(handler.headers, query, body) == "agent_mode":
            handler._send_json(
                409,
                {
                    "ok": False,
                    "error": "agent_mode_active_use_raw_provider",
                    "error_code": "agent_mode_active_use_raw_provider",
                },
            )
            return True
        message = str(body.get("message") or "")
        confirmed = bool(body.get("confirmed", False))
        cancelled = bool(body.get("cancelled", False))
        pending = body.get("pending") if isinstance(body.get("pending"), dict) else None
        session_id = str(body.get("session_id") or f"mobile-{client['device_id']}")
        lang_override = str(body.get("language") or "").strip().lower()
        if lang_override not in {"fr", "ar"}:
            lang_override = ""

        def _ask():
            return api.assistant_ask(
                message=message,
                confirmed=confirmed,
                cancelled=cancelled,
                pending=pending,
                client_type="mobile",
                session_id=session_id,
                lang_override=lang_override or None,
            )
        handler._send_json(200, {"ok": True, "data": run_sync(_ask)})
        return True

    if path == "/api/mobile/assistant/report":
        auth = handler._require_auth()
        if auth is None:
            return True
        body = handler._read_json()
        if body is None:
            return True
        if _resolve_app_mode(handler.headers, query, body) == "agent_mode":
            handler._send_json(
                409,
                {
                    "ok": False,
                    "error": "agent_mode_active_use_raw_provider",
                    "error_code": "agent_mode_active_use_raw_provider",
                },
            )
            return True
        rtype = str(body.get("report_type") or "overview")
        params = body.get("params") if isinstance(body.get("params"), dict) else {}
        lang_override = str(body.get("language") or "").strip().lower()
        if lang_override not in {"fr", "ar"}:
            lang_override = None

        def _report():
            return api.assistant_report(report_type=rtype, params=params, lang=lang_override)
        handler._send_json(200, {"ok": True, "data": run_sync(_report)})
        return True

    if path == "/api/mobile/soil/ingest":
        auth = handler._require_auth()
        if auth is None:
            return True
        body = handler._read_json()
        if body is None:
            return True
        try:
            res = run_sync(lambda: api.ingest_soil_readings(body))
        except ValueError as verr:
            handler._send_json(400, {"ok": False, "error": str(verr)})
            return True
        handler._send_json(200, {"ok": True, "data": res})
        return True

    if path in ("/api/mobile/soil/detect", "/api/mobile/soil/sensor/control", "/api/mobile/soil/elements"):
        auth = handler._require_auth()
        if auth is None:
            return True
        body = handler._read_json()
        if body is None:
            return True
        try:
            if path.endswith("/detect"):
                res = run_sync(lambda: api.soil_detect_material(
                    protocols=body.get("protocols"),
                    probes=body.get("probes"),
                ))
            elif path.endswith("/control"):
                res = run_sync(lambda: api.soil_control_sensor(
                    body.get("sensor_id"),
                    str(body.get("action") or ""),
                    params=body.get("params") if isinstance(body.get("params"), dict) else {},
                ))
            else:
                res = run_sync(lambda: api.soil_manage_page_element(
                    str(body.get("action") or "add"),
                    body,
                ))
        except ValueError as verr:
            handler._send_json(400, {"ok": False, "error": str(verr)})
            return True
        handler._send_json(200, {"ok": True, "data": res})
        return True

    return False
