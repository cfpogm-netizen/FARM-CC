"""Serveur HTTP compagnon mobile (Thread-safe) intégré au processus bureau.

Permet à l'application téléphone WebView de se connecter via Hotspot Windows,
Wi-Fi local (LAN) ou URL publique/tunnel avec appairage PIN/QR ou mot de passe,
et authentification par jeton Bearer stocké uniquement sous forme de hash côté serveur.
"""
from __future__ import annotations

import json
import logging
import os
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Callable
from urllib.parse import parse_qs, urlparse

from . import hotspot

log = logging.getLogger("backend.servers.mobile_server")

MAX_BODY_BYTES = 1_048_576  # 1 Mo max par requête JSON
PAIR_MAX_FAILURES = 5
PAIR_WINDOW_SECONDS = 300
AGENT_MAX_REQUESTS = 60
AGENT_WINDOW_SECONDS = 60

# Mutating / POST-only routes (a plain GET on them returns 405). P7.
_MUTATING_ROUTES = frozenset({
    "/api/mobile/pair", "/api/mobile/unpair",
    "/api/mobile/soil/ingest", "/api/mobile/soil/detect",
    "/api/mobile/soil/sensor/control", "/api/mobile/soil/elements",
    "/api/mobile/assistant/ask", "/api/mobile/assistant/report",
    "/api/mobile/agent/query", "/api/mobile/agent/snapshot",
    "/api/mobile/agent/dataset/read", "/api/mobile/agent/dataset/update",
    "/api/worker/register", "/api/worker/sync", "/api/worker/job_log",
    "/api/worker/milk_log", "/api/worker/special_done", "/api/worker/unpair",
})


class _RateLimiter:
    """Limiteur d'échecs par IP pour protéger /api/mobile/pair contre la force brute."""

    def __init__(self, max_failures: int = PAIR_MAX_FAILURES, window_seconds: int = PAIR_WINDOW_SECONDS):
        self.max_failures = max_failures
        self.window_seconds = window_seconds
        self._lock = threading.Lock()
        self._failures: dict[str, list[float]] = {}

    def check(self, key: str) -> tuple[bool, int]:
        now = time.monotonic()
        cutoff = now - self.window_seconds
        with self._lock:
            stamps = [t for t in self._failures.get(key, []) if t > cutoff]
            self._failures[key] = stamps
            if len(stamps) >= self.max_failures:
                retry_after = max(1, int(self.window_seconds - (now - stamps[0])))
                return False, retry_after
            return True, 0

    def record_failure(self, key: str) -> None:
        now = time.monotonic()
        cutoff = now - self.window_seconds
        with self._lock:
            stamps = [t for t in self._failures.get(key, []) if t > cutoff]
            stamps.append(now)
            self._failures[key] = stamps

    def reset(self, key: str) -> None:
        with self._lock:
            self._failures.pop(key, None)


class _AgentRateLimiter:
    """Sliding-window per-client request rate limiter for /api/mobile/agent/*."""

    def __init__(self, max_requests: int = AGENT_MAX_REQUESTS, window_seconds: int = AGENT_WINDOW_SECONDS):
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._lock = threading.Lock()
        self._hits: dict[str, list[float]] = {}

    def allow(self, key: str) -> tuple[bool, int]:
        now = time.monotonic()
        cutoff = now - self.window_seconds
        with self._lock:
            stamps = [t for t in self._hits.get(key, []) if t > cutoff]
            if len(stamps) >= self.max_requests:
                self._hits[key] = stamps
                retry_after = max(1, int(self.window_seconds - (now - stamps[0])))
                return False, retry_after
            stamps.append(now)
            self._hits[key] = stamps
            return True, 0


def _normalize_mode_token(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, bool):
        return "agent_mode" if value else "normal_mode"
    if isinstance(value, (int, float)):
        return "agent_mode" if int(value) == 1 else "normal_mode"
    text = str(value).strip().lower()
    if not text:
        return None
    if text in {"agent_mode", "agent_model", "1", "true", "yes"}:
        return "agent_mode"
    if text in {"normal_mode", "0", "false", "no"}:
        return "normal_mode"
    return "normal_mode"


def _resolve_app_mode(
    headers: Any,
    query: dict[str, list[str]],
    body: dict[str, Any] | None = None,
) -> str:
    """Resolve app mode in strict priority:
    1) HTTP header X-App-Mode
    2) Query parameter app_mode / agent_mode
    3) JSON body field app_mode / agent_mode
    Defaults to 'normal_mode'.
    """
    hdr_val = headers.get("X-App-Mode") if headers is not None else None
    norm = _normalize_mode_token(hdr_val)
    if norm is not None:
        return norm

    q_app = (query.get("app_mode") or [None])[0]
    norm = _normalize_mode_token(q_app)
    if norm is not None:
        return norm

    q_agent = (query.get("agent_mode") or [None])[0]
    norm = _normalize_mode_token(q_agent)
    if norm is not None:
        return norm

    if isinstance(body, dict):
        if "app_mode" in body:
            norm = _normalize_mode_token(body.get("app_mode"))
            if norm is not None:
                return norm
        if "agent_mode" in body:
            norm = _normalize_mode_token(body.get("agent_mode"))
            if norm is not None:
                return norm

    return "normal_mode"


def _allowed_origin(origin: str | None, public_url: str = "", extra_urls: tuple[str, ...] = ()) -> str | None:
    if not origin:
        return None
    raw = str(origin).strip()
    if not raw:
        return None
    # The Android WebView loads the companion app from file:///android_asset/…
    # and calls the local bridge over http://.  Allow that origin explicitly.
    if raw == "file://" or raw.startswith("file://") or raw == "null":
        return raw
    ori = raw.rstrip("/")
    if not ori:
        return None
    parsed = urlparse(ori)
    if ori in {"capacitor://localhost", "ionic://localhost", "http://localhost", "https://localhost"}:
        return ori
    if parsed.scheme in {"http", "https"} and parsed.hostname in {"localhost", "127.0.0.1"}:
        return ori
    for cand in (public_url, *extra_urls):
        c = str(cand or "").strip()
        if not c:
            continue
        pub_parsed = urlparse(c)
        if pub_parsed.scheme and pub_parsed.netloc:
            pub_origin = f"{pub_parsed.scheme}://{pub_parsed.netloc}".rstrip("/")
            if ori == pub_origin:
                return ori
    return None


def make_mobile_handler(
    db: Any,
    api: Any,
    *,
    dispatch: Callable[[Callable[[], Any]], Any] | None = None,
    rate_limiter: _RateLimiter | None = None,
    agent_rate_limiter: _AgentRateLimiter | None = None,
):
    call_lock = threading.RLock()
    limiter = rate_limiter or _RateLimiter()
    agent_limiter = agent_rate_limiter or _AgentRateLimiter()

    def run_sync(fn: Callable[[], Any]) -> Any:
        if dispatch is not None:
            return dispatch(fn)
        with call_lock:
            return fn()

    class MobileHandler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            if log.isEnabledFor(logging.DEBUG):
                log.debug("mobile %s - %s", self.client_address[0], format % args)

        def _client_ip(self) -> str:
            direct = str(self.client_address[0] or "unknown")
            if direct in {"127.0.0.1", "::1"}:
                fwd = str(self.headers.get("X-Forwarded-For") or "").split(",")[0].strip()
                if fwd:
                    return fwd[:64]
            return direct

        def _origin_header(self) -> str | None:
            try:
                cfg = run_sync(db.settings)
                pub = str(cfg.get("mobile_public_url") or "").strip()
                gw = str(cfg.get("mobile_gateway_url") or "").strip()
            except Exception:
                pub = ""
                gw = ""
            app_url = str(os.environ.get("APP_URL") or "").strip()
            fwd_host = str(self.headers.get("X-Forwarded-Host") or "").split(",")[0].strip()
            fwd_proto = str(self.headers.get("X-Forwarded-Proto") or "https").split(",")[0].strip()
            fwd_origin = f"{fwd_proto}://{fwd_host}" if fwd_host else ""
            return _allowed_origin(self.headers.get("Origin"), pub, (gw, app_url, fwd_origin))

        def _drain_unread_body(self) -> bool:
            """Consume small unread request bodies so closing a connection does not emit TCP RST."""
            if getattr(self, "_body_consumed", False):
                return True
            self._body_consumed = True
            try:
                length = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                return False
            if length <= 0:
                return True
            if length > MAX_BODY_BYTES:
                return False
            try:
                remaining = length
                while remaining > 0:
                    chunk = self.rfile.read(remaining)
                    if not chunk:
                        break
                    remaining -= len(chunk)
                return remaining == 0
            except Exception:
                return False

        def _send_json(self, code: int, payload: dict[str, Any], extra_headers: dict[str, str] | None = None) -> None:
            drained = True
            if code >= 400:
                drained = self._drain_unread_body()
            body = json.dumps(payload, ensure_ascii=False, default=str).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            allowed = self._origin_header()
            if allowed:
                self.send_header("Access-Control-Allow-Origin", allowed)
                self.send_header("Vary", "Origin")
                self.send_header("Access-Control-Allow-Headers", "Authorization, Content-Type, X-API-Key, X-App-Mode")
                self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            if not drained or code == 413:
                self.send_header("Connection", "close")
                self.close_connection = True
            if extra_headers:
                for k, v in extra_headers.items():
                    self.send_header(k, v)
            self.end_headers()
            self.wfile.write(body)

        def _read_json(self) -> dict[str, Any] | None:
            try:
                length = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                self._body_consumed = True
                self._send_json(400, {"ok": False, "error": "invalid_content_length"})
                return None
            if length < 0 or length > MAX_BODY_BYTES:
                self._body_consumed = True
                self._send_json(413, {"ok": False, "error": "payload_too_large"})
                return None
            raw = self.rfile.read(length) if length > 0 else b"{}"
            self._body_consumed = True
            try:
                parsed = json.loads(raw.decode("utf-8") or "{}")
            except (UnicodeDecodeError, ValueError):
                self._send_json(400, {"ok": False, "error": "invalid_json"})
                return None
            if not isinstance(parsed, dict):
                self._send_json(400, {"ok": False, "error": "expected_json_object"})
                return None
            return parsed

        def _bearer_token(self) -> str:
            auth = str(self.headers.get("Authorization") or "").strip()
            if auth.lower().startswith("bearer "):
                return auth[7:].strip()
            return ""

        def _api_key(self) -> str:
            return str(self.headers.get("X-API-Key") or "").strip()

        def _farm_identity(self, cfg: dict) -> tuple[str, str]:
            """(nom, identifiant) de la ferme, en générant l'identifiant si besoin."""
            farm_name = str(cfg.get("farm_name") or "Animals farm")
            farm_id = str(cfg.get("farm_id") or "").strip()
            if not farm_id:
                ensure = getattr(api, "_ensure_farm_id", None)
                if callable(ensure):
                    try:
                        farm_id = ensure(cfg)
                    except Exception:            # identité facultative : ne pas casser la requête
                        farm_id = ""
            return farm_name, farm_id

        def _require_worker_auth(self) -> tuple[str, dict[str, Any]] | None:
            """Auth for tablet worker devices — checks the dedicated `workers`
            table (completely separate from mobile_clients)."""
            remote_ip = self._client_ip()
            key = self._api_key()
            if key:
                status, worker = run_sync(lambda: db.verify_worker_api_key(key, remote_ip=remote_ip))
                if status == "revoked":
                    self._send_json(403, {"ok": False, "error": "forbidden", "error_code": "worker_revoked"})
                    return None
                if status != "valid" or worker is None:
                    self._send_json(401, {"ok": False, "error": "unauthorized", "error_code": "invalid_worker_key"})
                    return None
                return "api_key", key, worker
            tok = self._bearer_token()
            if not tok:
                self._send_json(401, {"ok": False, "error": "unauthorized", "error_code": "missing_token"})
                return None
            status, worker = run_sync(lambda: db.verify_worker_token(tok, remote_ip=remote_ip))
            if status == "revoked":
                self._send_json(401, {"ok": False, "error": "unauthorized", "error_code": "worker_revoked"})
                return None
            if status != "valid" or worker is None:
                self._send_json(401, {"ok": False, "error": "unauthorized", "error_code": "invalid_token"})
                return None
            return "token", tok, worker

        def _require_auth(self) -> tuple[str, dict[str, Any]] | None:
            remote_ip = self._client_ip()
            key = self._api_key()
            if key:
                status, client = run_sync(lambda: db.verify_mobile_api_key(key, remote_ip=remote_ip))
                if status == "revoked":
                    self._send_json(403, {"ok": False, "error": "forbidden", "error_code": "api_key_revoked"})
                    return None
                if status != "valid" or client is None:
                    self._send_json(401, {"ok": False, "error": "unauthorized", "error_code": "invalid_api_key"})
                    return None
                return "api_key", key, client
            tok = self._bearer_token()
            if not tok:
                self._send_json(401, {"ok": False, "error": "unauthorized", "error_code": "missing_token"})
                return None
            status, client = run_sync(lambda: db.verify_mobile_token(tok, remote_ip=remote_ip))
            if status == "revoked":
                self._send_json(401, {"ok": False, "error": "unauthorized", "error_code": "token_revoked"})
                return None
            if status != "valid" or client is None:
                self._send_json(401, {"ok": False, "error": "unauthorized", "error_code": "invalid_token"})
                return None
            return "token", tok, client

        def do_OPTIONS(self) -> None:  # noqa: N802
            allowed = self._origin_header()
            self.send_response(204)
            self.send_header("Content-Length", "0")
            if allowed:
                self.send_header("Access-Control-Allow-Origin", allowed)
                self.send_header("Vary", "Origin")
                self.send_header("Access-Control-Allow-Headers", "Authorization, Content-Type, X-API-Key, X-App-Mode")
                self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.end_headers()

        def do_GET(self) -> None:  # noqa: N802
            self._body_consumed = False
            parsed = urlparse(self.path)
            path = parsed.path.rstrip("/") or "/"
            query = parse_qs(parsed.query)

            # POST-only routes: reject plain GETs (do_POST re-enters this
            # dispatcher with self.command == "POST").
            if self.command == "GET" and path in _MUTATING_ROUTES:
                return self._send_json(405, {"ok": False, "error": "method_not_allowed"},
                                       extra_headers={"Allow": "POST"})

            if path == "/":
                body = (
                    "<!doctype html><html><head><meta charset='utf-8'>"
                    "<title>Caw Farm — Mobile Bridge</title></head>"
                    "<body style='font-family:system-ui;padding:40px;background:#0f3327;color:#eafff2'>"
                    "<h1>Caw Farm — Mobile Bridge</h1>"
                    "<p>API bridge is running. This port serves the tablet/phone "
                    "companion app — there is no desktop UI here.</p>"
                    "<p>Health: <a style='color:#5cc068' href='/api/mobile/health'>"
                    "/api/mobile/health</a></p>"
                    "</body></html>"
                ).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return

            if path == "/api/mobile/health":
                def _health():
                    cfg = db.settings()
                    active_pin = db.active_mobile_pairing_session()
                    return {
                        "ok": True,
                        "app": "Animals farm",
                        "version": "2.0",
                        "farm_name": str(cfg.get("farm_name") or "Animals farm"),
                        "farm_id": self._farm_identity(cfg)[1],
                        "requires_auth": True,
                        "pairing_active": active_pin is not None,
                        "has_password": db.has_mobile_access_password(),
                        "language": str(cfg.get("language") or "fr"),
                    }
                return self._send_json(200, run_sync(_health))

            if path == "/api/mobile/status":
                auth = self._require_auth()
                if auth is None:
                    return
                _kind, _secret, client = auth
                req_mode = _resolve_app_mode(self.headers, query)

                def _status():
                    from ..agents import agent_catalog
                    cfg = db.settings()
                    catalog, _ = agent_catalog.build_catalog(db, api, client)
                    perms = catalog["client_permissions"]
                    return {
                        "ok": True,
                        "data": {
                            "app": "Animals farm",
                            "version": "2.0",
                            "farm_name": str(cfg.get("farm_name") or "Animals farm"),
                            "farm_id": catalog["farm_id"] or self._farm_identity(cfg)[1],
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
                return self._send_json(200, run_sync(_status))

            if path == "/api/mobile/agent/catalog":
                if self.command != "GET":
                    return self._send_json(405, {"ok": False, "error": "method_not_allowed"}, extra_headers={"Allow": "GET"})
                auth = self._require_auth()
                if auth is None:
                    return
                _kind, _secret, client = auth
                rate_key = f"{client['id']}:{client['device_id']}"
                allowed_req, retry_after = agent_limiter.allow(rate_key)
                if not allowed_req:
                    return self._send_json(
                        429,
                        {"ok": False, "error": "agent_rate_limited", "error_code": "agent_rate_limited", "retry_after": retry_after},
                        extra_headers={"Retry-After": str(retry_after)},
                    )
                req_mode = _resolve_app_mode(self.headers, query)
                if req_mode != "agent_mode":
                    return self._send_json(
                        409,
                        {"ok": False, "error": "mode_mismatch_normal_mode", "error_code": "mode_mismatch_normal_mode"},
                    )
                from ..agents import agent_catalog
                catalog, _ = agent_catalog.build_catalog(db, api, client)
                req_farm_id = str((query.get("farm_id") or [""])[0] or "").strip()
                if req_farm_id and req_farm_id != catalog["farm_id"]:
                    return self._send_json(
                        409,
                        {"ok": False, "error": "farm_id_mismatch", "error_code": "farm_id_mismatch"},
                    )
                log.info(
                    "agent_access endpoint=/api/mobile/agent/catalog device=%s datasets=%d",
                    client.get("device_id"),
                    len(catalog.get("datasets") or []),
                )
                return self._send_json(200, {"ok": True, "data": catalog})

            if path == "/api/mobile/agent/dataset/index":
                if self.command != "GET":
                    return self._send_json(405, {"ok": False, "error": "method_not_allowed"}, extra_headers={"Allow": "GET"})
                auth = self._require_auth()
                if auth is None:
                    return
                _kind, _secret, client = auth
                rate_key = f"{client['id']}:{client['device_id']}"
                allowed_req, retry_after = agent_limiter.allow(rate_key)
                if not allowed_req:
                    return self._send_json(
                        429,
                        {"ok": False, "error": "agent_rate_limited", "error_code": "agent_rate_limited", "retry_after": retry_after},
                        extra_headers={"Retry-After": str(retry_after)},
                    )
                req_mode = _resolve_app_mode(self.headers, query)
                if req_mode != "agent_mode":
                    return self._send_json(
                        409,
                        {"ok": False, "error": "mode_mismatch_normal_mode", "error_code": "mode_mismatch_normal_mode"},
                    )
                cfg = run_sync(db.settings)
                _fname, server_farm_id = self._farm_identity(cfg)
                req_farm_id = str((query.get("farm_id") or [""])[0] or "").strip()
                if req_farm_id and server_farm_id and req_farm_id != server_farm_id:
                    return self._send_json(
                        409,
                        {"ok": False, "error": "farm_id_mismatch", "error_code": "farm_id_mismatch"},
                    )
                cat_param = str((query.get("category") or [""])[0] or "").strip() or None
                inc_val_raw = str((query.get("include_validation") or ["1"])[0] or "1").lower()
                include_validation = inc_val_raw not in {"0", "false", "no"}
                from ..agents import agent_dataset
                try:
                    data = run_sync(
                        lambda: agent_dataset.build_dataset_index(
                            db, api, client, category=cat_param, include_validation=include_validation
                        )
                    )
                except agent_dataset.DatasetAccessError as derr:
                    return self._send_json(
                        derr.status_code,
                        {"ok": False, "error": derr.message, "error_code": derr.error_code, **derr.details},
                    )
                log.info(
                    "agent_access endpoint=/api/mobile/agent/dataset/index device=%s files=%d",
                    client.get("device_id"),
                    int(data.get("returned_files") or 0),
                )
                return self._send_json(200, {"ok": True, "data": data})

            if path == "/api/mobile/assistant/suggestions":
                auth = self._require_auth()
                if auth is None:
                    return
                lang = (query.get("lang") or [None])[0]
                res = run_sync(lambda: api.assistant_suggestions(lang=lang))
                return self._send_json(200, {"ok": True, "data": res})

            if path == "/api/mobile/soil/overview":
                auth = self._require_auth()
                if auth is None:
                    return
                zone_code = str((query.get("zone_code") or [""])[0] or "")
                date_from = str((query.get("date_from") or [""])[0] or "")
                date_to = str((query.get("date_to") or [""])[0] or "")
                event_tag = str((query.get("event_tag") or [""])[0] or "")
                lang_param = str((query.get("lang") or [""])[0] or "") or None
                res = run_sync(lambda: api.soil_overview(
                    zone_code=zone_code, date_from=date_from,
                    date_to=date_to, event_tag=event_tag, lang=lang_param,
                ))
                return self._send_json(200, {"ok": True, "data": res})

            if path in ("/api/mobile/soil/sensors", "/api/mobile/soil/elements"):
                auth = self._require_auth()
                if auth is None:
                    return
                res = run_sync(lambda: api.soil_sensors() if path.endswith("sensors") else api.soil_page_elements())
                return self._send_json(200, {"ok": True, "data": res})

            if path == "/api/mobile/alerts":
                auth = self._require_auth()
                if auth is None:
                    return
                _kind, _secret, client = auth
                user_name = str((client or {}).get("user_name") or "").strip()
                since = (query.get("since") or [None])[0]
                force_raw = (query.get("force") or ["0"])[0]
                force = str(force_raw).lower() in {"1", "true", "yes"}
                res = run_sync(lambda: api.mobile_alerts(since=since, force=force, user_name=user_name))
                return self._send_json(200, {"ok": True, "data": res})

            if path == "/api/worker/status":
                auth = self._require_worker_auth()
                if auth is None:
                    return
                _kind, _secret, worker = auth

                def _wstatus():
                    cfg = db.settings()
                    return {
                        "ok": True,
                        "data": {
                            "app": "Animals farm — Worker",
                            "version": "1.0",
                            "farm_name": str(cfg.get("farm_name") or "Animals farm"),
                            "farm_id": self._farm_identity(cfg)[1],
                            "language": str(cfg.get("language") or "fr"),
                            "today": api.today.isoformat(),
                            "worker": worker,
                        },
                    }
                return self._send_json(200, run_sync(_wstatus))

            if path == "/api/worker/data":
                auth = self._require_worker_auth()
                if auth is None:
                    return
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
                            # only the tasks aimed at this worker (+ the ones
                            # set for the whole team)
                            "special_tasks": db.worker_special_tasks(
                                str(worker.get("device_id") or "")),
                            "worker": worker,
                        },
                    }
                return self._send_json(200, run_sync(_wdata))

            if path == "/api/worker/jobs":
                auth = self._require_worker_auth()
                if auth is None:
                    return
                return self._send_json(200, run_sync(lambda: {"ok": True, "data": {"jobs": db.worker_jobs()}}))

            if path == "/api/worker/special":
                auth = self._require_worker_auth()
                if auth is None:
                    return
                _kind, _secret, worker = auth
                did = str(worker.get("device_id") or "")
                return self._send_json(200, run_sync(
                    lambda: {"ok": True, "data": {"tasks": db.worker_special_tasks(did)}}))

            if path == "/api/worker/sync/pending":
                auth = self._require_worker_auth()
                if auth is None:
                    return
                _kind, _secret, worker = auth
                did = str(worker.get("device_id") or "")
                res = run_sync(lambda: db.pending_worker_sync(did))
                return self._send_json(200, {"ok": True, "data": {"pending": res}})

            parsed = urlparse(self.path)
            path = parsed.path.rstrip("/") or "/"

            if path == "/api/mobile/pair":
                remote_ip = self._client_ip()
                allowed, retry_after = limiter.check(remote_ip)
                if not allowed:
                    return self._send_json(
                        429,
                        {"ok": False, "error": "too_many_attempts", "retry_after": retry_after},
                        extra_headers={"Retry-After": str(retry_after)},
                    )
                body = self._read_json()
                if body is None:
                    return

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
                        return self._send_json(401, {"ok": False, "error": "invalid_or_expired_code"})
                elif mode == "password":
                    password = str(body.get("password") or "")
                    has_pwd = run_sync(db.has_mobile_access_password)
                    if not has_pwd:
                        return self._send_json(403, {"ok": False, "error": "manual_password_not_configured"})
                    valid = run_sync(lambda: db.verify_mobile_access_password(password))
                    if not valid:
                        limiter.record_failure(remote_ip)
                        return self._send_json(401, {"ok": False, "error": "invalid_password"})
                else:
                    return self._send_json(400, {"ok": False, "error": "invalid_pairing_mode"})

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
                        "farm_id": self._farm_identity(cfg)[1],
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

                return self._send_json(200, {"ok": True, "data": run_sync(_complete_pairing)})

            if path == "/api/mobile/unpair":
                auth = self._require_auth()
                if auth is None:
                    return
                kind, secret, _client = auth
                if kind == "api_key":
                    run_sync(lambda: db.revoke_mobile_client_by_api_key(secret))
                else:
                    run_sync(lambda: db.revoke_mobile_client_by_token(secret))
                return self._send_json(200, {"ok": True, "data": {"unpaired": True}})

            if path == "/api/mobile/agent/query":
                auth = self._require_auth()
                if auth is None:
                    return
                _kind, _secret, client = auth
                rate_key = f"{client['id']}:{client['device_id']}"
                allowed_req, retry_after = agent_limiter.allow(rate_key)
                if not allowed_req:
                    return self._send_json(
                        429,
                        {"ok": False, "error": "agent_rate_limited", "error_code": "agent_rate_limited", "retry_after": retry_after},
                        extra_headers={"Retry-After": str(retry_after)},
                    )
                body = self._read_json()
                if body is None:
                    return
                req_mode = _resolve_app_mode(self.headers, query, body)
                if req_mode != "agent_mode":
                    return self._send_json(
                        409,
                        {"ok": False, "error": "mode_mismatch_normal_mode", "error_code": "mode_mismatch_normal_mode"},
                    )
                cfg = run_sync(db.settings)
                _fname, server_farm_id = self._farm_identity(cfg)
                req_farm_id = str(body.get("farm_id") or "").strip()
                if req_farm_id and server_farm_id and req_farm_id != server_farm_id:
                    return self._send_json(
                        409,
                        {"ok": False, "error": "farm_id_mismatch", "error_code": "farm_id_mismatch"},
                    )
                global_agent_enabled = bool(int(cfg.get("mobile_agent_enabled", 1) or 0))
                if not global_agent_enabled or not bool(client.get("agent_enabled", True)):
                    return self._send_json(
                        409,
                        {"ok": False, "error": "agent_disabled_for_client", "error_code": "agent_disabled_for_client"},
                    )
                from ..agents import agent_provider
                try:
                    data = agent_provider.query_datasets(db, api, client, body)
                except ValueError as verr:
                    return self._send_json(400, {"ok": False, "error": str(verr), "error_code": "invalid_request"})
                ds_summary = {
                    k: (v.get("pagination", {}) or {}).get("returned_count", 0)
                    for k, v in (data.get("results") or {}).items()
                }
                log.info(
                    "agent_access endpoint=/api/mobile/agent/query device=%s datasets=%s",
                    client.get("device_id"),
                    ds_summary,
                )
                return self._send_json(200, {"ok": True, "data": data})

            if path == "/api/mobile/agent/snapshot":
                auth = self._require_auth()
                if auth is None:
                    return
                _kind, _secret, client = auth
                rate_key = f"{client['id']}:{client['device_id']}"
                allowed_req, retry_after = agent_limiter.allow(rate_key)
                if not allowed_req:
                    return self._send_json(
                        429,
                        {"ok": False, "error": "agent_rate_limited", "error_code": "agent_rate_limited", "retry_after": retry_after},
                        extra_headers={"Retry-After": str(retry_after)},
                    )
                body = self._read_json()
                if body is None:
                    return
                req_mode = _resolve_app_mode(self.headers, query, body)
                if req_mode != "agent_mode":
                    return self._send_json(
                        409,
                        {"ok": False, "error": "mode_mismatch_normal_mode", "error_code": "mode_mismatch_normal_mode"},
                    )
                cfg = run_sync(db.settings)
                _fname, server_farm_id = self._farm_identity(cfg)
                req_farm_id = str(body.get("farm_id") or "").strip()
                if req_farm_id and server_farm_id and req_farm_id != server_farm_id:
                    return self._send_json(
                        409,
                        {"ok": False, "error": "farm_id_mismatch", "error_code": "farm_id_mismatch"},
                    )
                global_agent_enabled = bool(int(cfg.get("mobile_agent_enabled", 1) or 0))
                if not global_agent_enabled or not bool(client.get("agent_enabled", True)):
                    return self._send_json(
                        409,
                        {"ok": False, "error": "agent_disabled_for_client", "error_code": "agent_disabled_for_client"},
                    )
                from ..agents import agent_provider
                try:
                    data = agent_provider.build_snapshot(db, api, client, body)
                except ValueError as verr:
                    return self._send_json(400, {"ok": False, "error": str(verr), "error_code": "invalid_request"})
                log.info(
                    "agent_access endpoint=/api/mobile/agent/snapshot device=%s included=%d skipped=%d",
                    client.get("device_id"),
                    len(data.get("included_datasets") or []),
                    len(data.get("skipped_datasets") or []),
                )
                return self._send_json(200, {"ok": True, "data": data})

            if path == "/api/mobile/agent/dataset/read":
                auth = self._require_auth()
                if auth is None:
                    return
                _kind, _secret, client = auth
                rate_key = f"{client['id']}:{client['device_id']}"
                allowed_req, retry_after = agent_limiter.allow(rate_key)
                if not allowed_req:
                    return self._send_json(
                        429,
                        {"ok": False, "error": "agent_rate_limited", "error_code": "agent_rate_limited", "retry_after": retry_after},
                        extra_headers={"Retry-After": str(retry_after)},
                    )
                body = self._read_json()
                if body is None:
                    return
                req_mode = _resolve_app_mode(self.headers, query, body)
                if req_mode != "agent_mode":
                    return self._send_json(
                        409,
                        {"ok": False, "error": "mode_mismatch_normal_mode", "error_code": "mode_mismatch_normal_mode"},
                    )
                cfg = run_sync(db.settings)
                _fname, server_farm_id = self._farm_identity(cfg)
                req_farm_id = str(body.get("farm_id") or "").strip()
                if req_farm_id and server_farm_id and req_farm_id != server_farm_id:
                    return self._send_json(
                        409,
                        {"ok": False, "error": "farm_id_mismatch", "error_code": "farm_id_mismatch"},
                    )
                from ..agents import agent_dataset
                try:
                    data = run_sync(lambda: agent_dataset.read_dataset_part(db, api, client, body))
                except agent_dataset.DatasetAccessError as derr:
                    return self._send_json(
                        derr.status_code,
                        {"ok": False, "error": derr.message, "error_code": derr.error_code, **derr.details},
                    )
                log.info(
                    "agent_access endpoint=/api/mobile/agent/dataset/read device=%s path=%s mode=%s",
                    client.get("device_id"),
                    body.get("path") or "<search>",
                    data.get("mode"),
                )
                return self._send_json(200, {"ok": True, "data": data})

            if path == "/api/mobile/agent/dataset/update":
                auth = self._require_auth()
                if auth is None:
                    return
                _kind, _secret, client = auth
                rate_key = f"{client['id']}:{client['device_id']}"
                allowed_req, retry_after = agent_limiter.allow(rate_key)
                if not allowed_req:
                    return self._send_json(
                        429,
                        {"ok": False, "error": "agent_rate_limited", "error_code": "agent_rate_limited", "retry_after": retry_after},
                        extra_headers={"Retry-After": str(retry_after)},
                    )
                body = self._read_json()
                if body is None:
                    return
                req_mode = _resolve_app_mode(self.headers, query, body)
                if req_mode != "agent_mode":
                    return self._send_json(
                        409,
                        {"ok": False, "error": "mode_mismatch_normal_mode", "error_code": "mode_mismatch_normal_mode"},
                    )
                cfg = run_sync(db.settings)
                _fname, server_farm_id = self._farm_identity(cfg)
                req_farm_id = str(body.get("farm_id") or "").strip()
                if req_farm_id and server_farm_id and req_farm_id != server_farm_id:
                    return self._send_json(
                        409,
                        {"ok": False, "error": "farm_id_mismatch", "error_code": "farm_id_mismatch"},
                    )
                from ..agents import agent_dataset
                try:
                    data = run_sync(lambda: agent_dataset.update_dataset_part(db, api, client, body))
                except agent_dataset.DatasetAccessError as derr:
                    return self._send_json(
                        derr.status_code,
                        {"ok": False, "error": derr.message, "error_code": derr.error_code, **derr.details},
                    )
                log.info(
                    "agent_access endpoint=/api/mobile/agent/dataset/update device=%s path=%s dry_run=%s committed=%s",
                    client.get("device_id"),
                    data.get("path"),
                    bool(data.get("dry_run")),
                    bool(data.get("committed")),
                )
                return self._send_json(200, {"ok": True, "data": data})

            if path == "/api/mobile/assistant/ask":
                auth = self._require_auth()
                if auth is None:
                    return
                _kind, _secret, client = auth
                body = self._read_json()
                if body is None:
                    return
                if _resolve_app_mode(self.headers, query, body) == "agent_mode":
                    return self._send_json(
                        409,
                        {
                            "ok": False,
                            "error": "agent_mode_active_use_raw_provider",
                            "error_code": "agent_mode_active_use_raw_provider",
                        },
                    )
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
                return self._send_json(200, {"ok": True, "data": run_sync(_ask)})

            if path == "/api/mobile/assistant/report":
                auth = self._require_auth()
                if auth is None:
                    return
                body = self._read_json()
                if body is None:
                    return
                if _resolve_app_mode(self.headers, query, body) == "agent_mode":
                    return self._send_json(
                        409,
                        {
                            "ok": False,
                            "error": "agent_mode_active_use_raw_provider",
                            "error_code": "agent_mode_active_use_raw_provider",
                        },
                    )
                rtype = str(body.get("report_type") or "overview")
                params = body.get("params") if isinstance(body.get("params"), dict) else {}
                lang_override = str(body.get("language") or "").strip().lower()
                if lang_override not in {"fr", "ar"}:
                    lang_override = None

                def _report():
                    return api.assistant_report(report_type=rtype, params=params, lang=lang_override)
                return self._send_json(200, {"ok": True, "data": run_sync(_report)})

            if path == "/api/mobile/soil/ingest":
                auth = self._require_auth()
                if auth is None:
                    return
                body = self._read_json()
                if body is None:
                    return
                try:
                    res = run_sync(lambda: api.ingest_soil_readings(body))
                except ValueError as verr:
                    return self._send_json(400, {"ok": False, "error": str(verr)})
                return self._send_json(200, {"ok": True, "data": res})

            if path in ("/api/mobile/soil/detect", "/api/mobile/soil/sensor/control", "/api/mobile/soil/elements"):
                auth = self._require_auth()
                if auth is None:
                    return
                body = self._read_json()
                if body is None:
                    return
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
                    return self._send_json(400, {"ok": False, "error": str(verr)})
                return self._send_json(200, {"ok": True, "data": res})

            if path == "/api/worker/register":
                remote_ip = str(self.client_address[0] or "unknown")
                allowed, retry_after = limiter.check(remote_ip)
                if not allowed:
                    return self._send_json(
                        429,
                        {"ok": False, "error": "too_many_attempts", "retry_after": retry_after},
                        extra_headers={"Retry-After": str(retry_after)},
                    )
                body = self._read_json()
                if body is None:
                    return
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
                    return self._send_json(400, {"ok": False, "error": "user_name_required"})
                if mode == "code":
                    code = str(body.get("code") or "").strip()
                    valid = run_sync(lambda: db.consume_mobile_pairing_code(code))
                    if not valid:
                        limiter.record_failure(remote_ip)
                        return self._send_json(401, {"ok": False, "error": "invalid_or_expired_code"})
                elif mode == "password":
                    password = str(body.get("password") or "")
                    has_pwd = run_sync(db.has_mobile_access_password)
                    if not has_pwd:
                        return self._send_json(403, {"ok": False, "error": "manual_password_not_configured"})
                    valid = run_sync(lambda: db.verify_mobile_access_password(password))
                    if not valid:
                        limiter.record_failure(remote_ip)
                        return self._send_json(401, {"ok": False, "error": "invalid_password"})
                else:
                    return self._send_json(400, {"ok": False, "error": "invalid_pairing_mode"})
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
                        "farm_id": self._farm_identity(cfg)[1],
                        "gateway_url": gateway or None,
                        "connect_url": connect_url or None,
                        "language": str(cfg.get("language") or "fr"),
                        "today": api.today.isoformat(),
                        "endpoints": endpoints,
                    }
                return self._send_json(200, {"ok": True, "data": run_sync(_complete_worker_register)})

            if path == "/api/worker/sync":
                auth = self._require_worker_auth()
                if auth is None:
                    return
                _kind, _secret, worker = auth
                body = self._read_json()
                if body is None:
                    return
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
                    # Apply to the real tables right away (idempotent via cid);
                    # the queue row is kept as an audit trail.
                    res = run_sync(
                        lambda k=kind, p=payload, c=cid, t=ts: db.apply_worker_sync(
                            did, k, p, c, client_timestamp=t
                        )
                    )
                    if res.get("applied"):
                        applied += 1
                    else:
                        skipped.append({"client_item_id": cid, "reason": res.get("skipped") or "skipped"})
                return self._send_json(200, {"ok": True, "data": {
                    "queued": applied, "applied": applied,
                    "skipped": skipped, "device_id": did}})

            if path == "/api/worker/job_log":
                auth = self._require_worker_auth()
                if auth is None:
                    return
                _kind, _secret, worker = auth
                body = self._read_json()
                if body is None:
                    return
                did = str(worker.get("device_id") or "")
                code = str(body.get("job_code") or "")
                values = body.get("values") if isinstance(body.get("values"), dict) else {}
                cid = str(body.get("client_item_id") or "").strip()[:64]
                ts = str(body.get("client_timestamp") or values.get("client_timestamp") or "").strip()
                if cid and run_sync(lambda: db._client_item_applied(did, cid)):
                    return self._send_json(200, {"ok": True, "data": {
                        "logged": 0, "job_code": code, "skipped": "duplicate"}})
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
                    return self._send_json(200, {"ok": True, "data": {
                        "logged": jid, "job_code": code or "species_production", "rejected": rejected}})
                jid = run_sync(lambda: db.worker_job_log(did, code, values, client_timestamp=ts))
                if cid:
                    run_sync(lambda: db._record_applied(
                        did, "job_log", {"job_code": code, "values": values}, cid, client_timestamp=ts))
                return self._send_json(200, {"ok": True, "data": {"logged": jid, "job_code": code}})

            if path == "/api/worker/milk_log":
                auth = self._require_worker_auth()
                if auth is None:
                    return
                _kind, _secret, worker = auth
                body = self._read_json()
                if body is None:
                    return
                did = str(worker.get("device_id") or "")
                entries = body.get("entries") if isinstance(body.get("entries"), list) else []
                groups = body.get("groups") if isinstance(body.get("groups"), list) else None
                cid = str(body.get("client_item_id") or "").strip()[:64]
                ts = str(body.get("client_timestamp") or "").strip()
                # The tablet sends milk twice on purpose (direct + outbox
                # replay): the shared client_item_id keeps it counted once.
                if cid and run_sync(lambda: db._client_item_applied(did, cid)):
                    return self._send_json(200, {"ok": True, "data": {
                        "logged": 0, "rejected": [], "skipped": "duplicate"}})
                logged, rejected = run_sync(lambda: db.worker_collect_milk(did, entries, groups, client_timestamp=ts))
                if logged and cid:
                    run_sync(lambda: db._record_applied(
                        did, "milk_log", {"entries": entries, "groups": groups or []}, cid, client_timestamp=ts))
                return self._send_json(200, {"ok": True, "data": {"logged": logged, "rejected": rejected}})

            if path == "/api/worker/species_log":
                auth = self._require_worker_auth()
                if auth is None:
                    return
                _kind, _secret, worker = auth
                body = self._read_json()
                if body is None:
                    return
                did = str(worker.get("device_id") or "")
                entries = body.get("entries") if isinstance(body.get("entries"), list) else []
                cid = str(body.get("client_item_id") or "").strip()[:64]
                ts = str(body.get("client_timestamp") or "").strip()
                if cid and run_sync(lambda: db._client_item_applied(did, cid)):
                    return self._send_json(200, {"ok": True, "data": {
                        "logged": 0, "rejected": [], "skipped": "duplicate"}})
                logged, rejected = run_sync(
                    lambda: db.worker_collect_species_production(did, entries, client_timestamp=ts)
                )
                if logged and cid:
                    run_sync(lambda: db._record_applied(
                        did, "species_log", {"entries": entries}, cid, client_timestamp=ts))
                return self._send_json(200, {"ok": True, "data": {"logged": logged, "rejected": rejected}})

            if path == "/api/worker/special_done":
                auth = self._require_worker_auth()
                if auth is None:
                    return
                _kind, _secret, worker = auth
                body = self._read_json()
                if body is None:
                    return
                did = str(worker.get("device_id") or "")
                try:
                    task_id = int(body.get("task_id"))
                    item_id = int(body.get("item_id"))
                except (TypeError, ValueError):
                    return self._send_json(400, {"ok": False, "error": "invalid_task_or_item_id"})
                done = bool(body.get("done", True))
                ts = str(body.get("client_timestamp") or "").strip()
                ok = run_sync(lambda: db.worker_special_item_done(task_id, item_id, done, did, client_timestamp=ts))
                return self._send_json(200, {"ok": True, "data": {"updated": ok}})

            if path == "/api/worker/unpair":
                auth = self._require_worker_auth()
                if auth is None:
                    return
                kind, secret, _worker = auth
                if kind == "api_key":
                    run_sync(lambda: db.revoke_worker_by_api_key(secret))
                else:
                    run_sync(lambda: db.revoke_worker_by_token(secret))
                return self._send_json(200, {"ok": True, "data": {"unpaired": True}})

            return self._send_json(404, {"ok": False, "error": "not_found"})

        def do_POST(self) -> None:  # noqa: N802
            # POST routes (register / sync / milk_log …) share do_GET's body-
            # aware dispatch; BaseHTTPRequestHandler needs an explicit entry.
            self.do_GET()

    return MobileHandler


class _DaemonHTTPServer(ThreadingHTTPServer):
    allow_reuse_address = True
    daemon_threads = True


class MobileBridgeManager:
    """Pilote le démarrage / redémarrage / arrêt du serveur compagnon mobile."""

    def __init__(
        self,
        db: Any,
        api: Any,
        *,
        dispatch: Callable[[Callable[[], Any]], Any] | None = None,
    ):
        self.db = db
        self.api = api
        self.dispatch = dispatch
        self._lock = threading.Lock()
        self._server: _DaemonHTTPServer | None = None
        self._thread: threading.Thread | None = None
        self._rate_limiter = _RateLimiter()
        self._agent_rate_limiter = _AgentRateLimiter()
        self.bind_host: str = ""
        self.port: int = 0
        self.last_error: str = ""

    @property
    def running(self) -> bool:
        with self._lock:
            return self._server is not None

    def status(self) -> dict[str, Any]:
        cfg = self.db.settings()
        port = int(cfg.get("mobile_bridge_port") or 8766)
        bind_mode = str(cfg.get("mobile_bridge_bind") or "lan")
        pub = str(cfg.get("mobile_public_url") or "")
        with self._lock:
            is_running = self._server is not None
            actual_port = self.port or port
            actual_host = self.bind_host
            err = self.last_error
        return {
            "running": is_running,
            "enabled": bool(int(cfg.get("mobile_bridge_enabled", 0) or 0)),
            "agent_enabled": bool(int(cfg.get("mobile_agent_enabled", 1) or 0)),
            "bind_host": actual_host,
            "bind_mode": bind_mode,
            "port": actual_port,
            "public_url": pub,
            "last_error": err,
            "endpoints": hotspot.discover_network_endpoints(actual_port, bind_mode=bind_mode, public_url=pub),
        }

    def start(self, bind_host: str = "0.0.0.0", port: int | None = 8766) -> bool:
        target_host = "127.0.0.1" if bind_host == "127.0.0.1" else "0.0.0.0"
        target_port = max(0, min(65535, int(8766 if port is None else port)))
        with self._lock:
            if self._server is not None and self.bind_host == target_host and self.port == target_port:
                return True
            self._stop_locked()
            try:
                handler = make_mobile_handler(
                    self.db,
                    self.api,
                    dispatch=self.dispatch,
                    rate_limiter=self._rate_limiter,
                    agent_rate_limiter=self._agent_rate_limiter,
                )
                srv = _DaemonHTTPServer((target_host, target_port), handler)
                bound_port = int(srv.server_address[1])
                t = threading.Thread(target=srv.serve_forever, name="gt-mobile-bridge", daemon=True)
                t.start()
                self._server = srv
                self._thread = t
                self.bind_host = target_host
                self.port = bound_port
                self.last_error = ""
                log.info("Pont mobile démarré sur %s:%s", target_host, bound_port)
                return True
            except OSError as exc:
                self.last_error = f"Impossible de démarrer sur le port {target_port} ({exc})."
                log.warning("Pont mobile non démarré : %s", exc)
                self._server = None
                self._thread = None
                return False

    def _stop_locked(self) -> None:
        if self._server is not None:
            try:
                self._server.shutdown()
                self._server.server_close()
            except OSError:
                pass
            self._server = None
        if self._thread is not None:
            self._thread.join(timeout=1.5)
            self._thread = None

    def stop(self) -> None:
        with self._lock:
            self._stop_locked()
            self.bind_host = ""
            self.port = 0

    def sync_from_settings(self) -> dict[str, Any]:
        cfg = self.db.settings()
        enabled = bool(int(cfg.get("mobile_bridge_enabled", 0) or 0))
        if not enabled:
            self.stop()
            with self._lock:
                self.last_error = ""
            return self.status()
        bind_mode = str(cfg.get("mobile_bridge_bind") or "lan")
        host = "127.0.0.1" if bind_mode == "localhost" else "0.0.0.0"
        port = int(cfg.get("mobile_bridge_port") or 8766)
        with self._lock:
            already_same = self._server is not None and self.bind_host == host and self.port == port
        if not already_same:
            self.start(host, port)
        return self.status()
