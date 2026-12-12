"""HTTP handler factory for the mobile/worker companion bridge."""
from __future__ import annotations

import json
import logging
import os
import threading
from http.server import BaseHTTPRequestHandler
from typing import Any, Callable
from urllib.parse import parse_qs, urlparse

from .routes_mobile import handle_mobile_get, handle_mobile_post
from .routes_worker import handle_worker_get, handle_worker_post
from .security import (
    MAX_BODY_BYTES,
    _MUTATING_ROUTES,
    _AgentRateLimiter,
    _RateLimiter,
    _allowed_origin,
)

log = logging.getLogger("backend.servers.mobile_server")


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
                    except Exception:
                        farm_id = ""
            return farm_name, farm_id

        def _require_worker_auth(self) -> tuple[str, dict[str, Any]] | None:
            """Auth for tablet worker devices — checks the dedicated ``workers`` table."""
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

            if self.command == "GET" and path in _MUTATING_ROUTES:
                self._send_json(405, {"ok": False, "error": "method_not_allowed"},
                                extra_headers={"Allow": "POST"})
                return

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

            if handle_mobile_get(
                self, path, query,
                db=db, api=api, run_sync=run_sync, agent_limiter=agent_limiter,
            ):
                return

            if handle_worker_get(
                self, path,
                db=db, api=api, run_sync=run_sync,
            ):
                return

            if handle_mobile_post(
                self, path, query,
                db=db, api=api, run_sync=run_sync, limiter=limiter, agent_limiter=agent_limiter,
            ):
                return

            if handle_worker_post(
                self, path,
                db=db, api=api, run_sync=run_sync, limiter=limiter,
            ):
                return

            self._send_json(404, {"ok": False, "error": "not_found"})

        def do_POST(self) -> None:  # noqa: N802
            self.do_GET()

    return MobileHandler
