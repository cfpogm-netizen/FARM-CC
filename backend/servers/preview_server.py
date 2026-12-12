"""Unified preview backend: runs Desktop FarmApi (8765) and MobileBridgeManager (8766)
in the same Python process against the shared SQLite database.
"""
from __future__ import annotations

import argparse
import json
import mimetypes
import os
import signal
import sys
import threading
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT))

from backend.core.db import DB  # noqa: E402
from ..api import FarmApi, warm_lp_engine  # noqa: E402
from .mobile_server import MobileBridgeManager  # noqa: E402

STATIC_DIR = ROOT / "frontend"
MAX_BODY_BYTES = 67_108_864


class _ThreadedDesktopServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True
    request_queue_size = 32


def _make_threaded_handler(api: FarmApi, api_lock: threading.RLock):
    static_root = STATIC_DIR.resolve()

    class ThreadedHandler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *args):
            pass

        def _send(self, code: int, body: bytes, ctype: str = "application/json") -> None:
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Connection", "close")
            self.end_headers()
            self.wfile.write(body)
            self.close_connection = True

        def do_GET(self) -> None:
            clean_path = self.path.split("?", 1)[0]
            if clean_path == "/api/soil/overview":
                try:
                    from urllib.parse import parse_qs, urlparse
                    qs = parse_qs(urlparse(self.path).query or "")
                    q_args = json.dumps([
                        (qs.get("zone_code") or [""])[0],
                        (qs.get("date_from") or [""])[0],
                        (qs.get("date_to") or [""])[0],
                        (qs.get("event_tag") or [""])[0],
                        (qs.get("lang") or [""])[0] or None,
                    ])
                    with api_lock:
                        payload = api.call_json("soil_overview", q_args)
                except Exception as exc:  # noqa: BLE001
                    payload = json.dumps({"ok": False, "error": str(exc), "code": "internal_error"})
                self._send(200, payload.encode("utf-8"))
                return
            if clean_path in ("/api/soil/sensors", "/api/soil/elements"):
                try:
                    rpc_name = "soil_sensors" if clean_path.endswith("sensors") else "soil_page_elements"
                    with api_lock:
                        payload = api.call_json(rpc_name, "[]")
                except Exception as exc:  # noqa: BLE001
                    payload = json.dumps({"ok": False, "error": str(exc), "code": "internal_error"})
                self._send(200, payload.encode("utf-8"))
                return
            rel = clean_path.lstrip("/") or "index.html"
            if rel.startswith(("frontend/ui_preload/", "backend/code_preload/")):
                preload_front = (ROOT / "frontend" / "ui_preload").resolve()
                preload_js = (ROOT / "backend" / "code_preload" / "helpers.js").resolve()
                target = (ROOT / rel).resolve()
                is_front_asset = (
                    target.is_relative_to(preload_front)
                    and target.suffix.lower() in {".js", ".css", ".json"}
                )
                if not ((is_front_asset or target == preload_js) and target.is_file()):
                    self._send(404, b"not found", "text/plain")
                    return
            else:
                target = (STATIC_DIR / rel).resolve()
                if not str(target).startswith(str(static_root)) or not target.is_file():
                    self._send(404, b"not found", "text/plain")
                    return
            ctype = mimetypes.guess_type(str(target))[0] or "application/octet-stream"
            self._send(200, target.read_bytes(), ctype)

        def do_POST(self) -> None:
            clean_path = self.path.split("?", 1)[0]
            if not clean_path.startswith("/api/"):
                self._send(404, b'{"ok":false,"error":"Not found"}')
                return
            name = clean_path[5:]
            try:
                length = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                self._send(400, b'{"ok":false,"error":"Invalid Content-Length"}')
                return
            if length < 0 or length > MAX_BODY_BYTES:
                self._send(413, b'{"ok":false,"error":"Payload too large"}')
                return
            raw_bytes = self.rfile.read(length) if length > 0 else b"[]"
            args = raw_bytes.decode("utf-8", errors="replace") or "[]"
            if name == "soil/ingest":
                try:
                    with api_lock:
                        try:
                            parsed_body = json.loads(args)
                        except json.JSONDecodeError:
                            parsed_body = args
                        res = api.ingest_soil_readings(parsed_body)
                        payload = json.dumps({"ok": True, "data": res}, ensure_ascii=False)
                except ValueError as verr:
                    payload = json.dumps({"ok": False, "error": str(verr), "code": "invalid"}, ensure_ascii=False)
                except Exception as exc:  # noqa: BLE001
                    payload = json.dumps({"ok": False, "error": str(exc), "code": "internal_error"})
                self._send(200, payload.encode("utf-8"))
                return
            if name in ("soil/detect", "soil/sensor/control", "soil/elements"):
                try:
                    parsed_body = json.loads(args) if args.strip() else {}
                    if not isinstance(parsed_body, dict):
                        raise ValueError("Corps JSON objet attendu.")
                    with api_lock:
                        if name == "soil/detect":
                            res = api.soil_detect_material(
                                protocols=parsed_body.get("protocols"),
                                probes=parsed_body.get("probes"),
                            )
                        elif name == "soil/sensor/control":
                            res = api.soil_control_sensor(
                                parsed_body.get("sensor_id"),
                                str(parsed_body.get("action") or ""),
                                params=parsed_body.get("params") if isinstance(parsed_body.get("params"), dict) else {},
                            )
                        else:
                            res = api.soil_manage_page_element(
                                str(parsed_body.get("action") or "add"),
                                parsed_body,
                            )
                        payload = json.dumps({"ok": True, "data": res}, ensure_ascii=False)
                except ValueError as verr:
                    payload = json.dumps({"ok": False, "error": str(verr), "code": "invalid"}, ensure_ascii=False)
                except Exception as exc:  # noqa: BLE001
                    payload = json.dumps({"ok": False, "error": str(exc), "code": "internal_error"})
                self._send(200, payload.encode("utf-8"))
                return
            if name == "ai_harness_build_status":
                try:
                    from asstant import ai_harness
                    payload = json.dumps({"ok": True, "data": ai_harness.get_build_state()}, ensure_ascii=False)
                except Exception as exc:  # noqa: BLE001
                    payload = json.dumps({"ok": False, "error": str(exc), "code": "internal_error"})
                self._send(200, payload.encode("utf-8"))
                return
            try:
                with api_lock:
                    payload = api.call_json(name, args)
            except Exception as exc:  # noqa: BLE001
                payload = json.dumps({"ok": False, "error": str(exc), "code": "internal_error"})
            self._send(200, payload.encode("utf-8"))

    return ThreadedHandler


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--db", default=None)
    parser.add_argument("--port", type=int, default=int(os.environ.get("PY_BACKEND_PORT") or 8765))
    parser.add_argument("--bridge-port", type=int, default=int(os.environ.get("PY_BRIDGE_PORT") or 8766))
    ns = parser.parse_args()

    if ns.db:
        req_path = Path(ns.db).expanduser().resolve()
        req_path.parent.mkdir(parents=True, exist_ok=True)
        db = DB(str(req_path))
    else:
        db = DB()
    db_path = Path(db.path).expanduser().resolve()

    # Ensure mobile/worker bridge defaults are enabled for unified preview
    db.set_setting("mobile_bridge_enabled", 1)
    db.set_setting("mobile_bridge_port", ns.bridge_port)
    cfg_now = db.settings()
    if not str(cfg_now.get("mobile_bridge_bind") or "").strip():
        db.set_setting("mobile_bridge_bind", "lan")

    app_url = str(os.environ.get("APP_URL") or "").strip().rstrip("/")
    if app_url.startswith(("http://", "https://")) and "MY_APP_URL" not in app_url:
        from urllib.parse import urlparse
        def _is_private_or_empty(url_val: str) -> bool:
            s = str(url_val or "").strip()
            if not s:
                return True
            host = (urlparse(s).hostname or "").strip().lower()
            return (
                host in {"localhost", "127.0.0.1", "0.0.0.0", ""}
                or host.startswith(("192.168.", "10.", "172.16.", "172.17.", "172.18.", "172.19.", "172.20.", "172.21.", "172.22.", "172.23.", "172.24.", "172.25.", "172.26.", "172.27.", "172.28.", "172.29.", "172.30.", "172.31."))
            )
        if _is_private_or_empty(str(cfg_now.get("mobile_public_url") or "")):
            db.set_setting("mobile_public_url", app_url)
        if _is_private_or_empty(str(cfg_now.get("mobile_gateway_url") or "")):
            db.set_setting("mobile_gateway_url", app_url)

    def _backup_hook() -> str:
        backup_dir = db_path.parent / "backups"
        backup_dir.mkdir(parents=True, exist_ok=True)
        dest = backup_dir / f"animals_farm_{datetime.now().strftime('%Y%m%d_%H%M%S')}.db"
        db.backup(dest)
        return str(dest)

    hooks: dict = {"backup": _backup_hook}
    api = FarmApi(db, hooks=hooks, frontend="dev")
    api_lock = threading.RLock()
    bridge = MobileBridgeManager(db, api)
    hooks["mobile_bridge_status"] = bridge.status
    hooks["mobile_bridge_sync"] = bridge.sync_from_settings

    bridge.start("127.0.0.1", ns.bridge_port)
    warm_lp_engine()

    server = _ThreadedDesktopServer(("127.0.0.1", ns.port), _make_threaded_handler(api, api_lock))

    def _shutdown(*_args) -> None:
        bridge.stop()
        sys.exit(0)

    signal.signal(signal.SIGTERM, _shutdown)
    signal.signal(signal.SIGINT, _shutdown)

    print(
        f"Preview backend ready: desktop=http://127.0.0.1:{ns.port}/ bridge=http://127.0.0.1:{ns.bridge_port}/",
        flush=True,
    )
    server.serve_forever()


if __name__ == "__main__":
    main()

