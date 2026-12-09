"""Serveur de développement : sert le frontend web dans un navigateur ordinaire.

    python -m webui.dev_server [--db chemin.db] [--port 8765]

Utilise exactement la même ``FarmApi`` que l'application de bureau, via HTTP local
(127.0.0.1 uniquement). Pratique pour itérer sur l'interface sans Qt ni WebEngine,
et pour les tests automatisés.
"""
from __future__ import annotations

import argparse
import json
import mimetypes
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
STATIC = Path(__file__).resolve().parent / "static"
MAX_BODY_BYTES = 67_108_864


class _ThreadedDevServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True
    request_queue_size = 32


def make_handler(api, api_lock: threading.RLock | None = None):
    lock = api_lock or threading.RLock()
    static_root = STATIC.resolve()

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *args):
            pass

        def _send(self, code, body: bytes, ctype="application/json"):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Connection", "close")
            self.end_headers()
            self.wfile.write(body)
            self.close_connection = True

        def do_GET(self):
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
                    with lock:
                        payload = api.call_json("soil_overview", q_args)
                except Exception as exc:  # noqa: BLE001
                    payload = json.dumps({"ok": False, "error": str(exc), "code": "internal_error"})
                return self._send(200, payload.encode("utf-8"))
            if clean_path in ("/api/soil/sensors", "/api/soil/elements"):
                try:
                    rpc_name = "soil_sensors" if clean_path.endswith("sensors") else "soil_page_elements"
                    with lock:
                        payload = api.call_json(rpc_name, "[]")
                except Exception as exc:  # noqa: BLE001
                    payload = json.dumps({"ok": False, "error": str(exc), "code": "internal_error"})
                return self._send(200, payload.encode("utf-8"))
            rel = clean_path.lstrip("/") or "index.html"
            if rel.startswith("preload/"):
                preload_front = (ROOT / "preload" / "frontend").resolve()
                preload_js = (ROOT / "preload" / "backend" / "helpers.js").resolve()
                target = (ROOT / rel).resolve()
                is_front_asset = (
                    target.is_relative_to(preload_front)
                    and target.suffix.lower() in {".js", ".css", ".json"}
                )
                if not ((is_front_asset or target == preload_js) and target.is_file()):
                    return self._send(404, b"not found", "text/plain")
            elif rel.startswith("sections/"):
                sections_root = (ROOT / "sections").resolve()
                target = (ROOT / rel).resolve()
                is_section_asset = (
                    target.is_relative_to(sections_root)
                    and target.suffix.lower() in {".js", ".css", ".json"}
                )
                if not (is_section_asset and target.is_file()):
                    return self._send(404, b"not found", "text/plain")
            else:
                target = (STATIC / rel).resolve()
                if not str(target).startswith(str(static_root)) or not target.is_file():
                    return self._send(404, b"not found", "text/plain")
            ctype = mimetypes.guess_type(str(target))[0] or "application/octet-stream"
            self._send(200, target.read_bytes(), ctype)

        def do_POST(self):
            clean_path = self.path.split("?", 1)[0]
            if not clean_path.startswith("/api/"):
                return self._send(404, b"{}")
            name = clean_path[5:]
            try:
                length = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                return self._send(400, b'{"ok":false,"error":"Invalid Content-Length"}')
            if length < 0 or length > MAX_BODY_BYTES:
                return self._send(413, b'{"ok":false,"error":"Payload too large"}')
            raw_bytes = self.rfile.read(length) if length > 0 else b"[]"
            args = raw_bytes.decode("utf-8", errors="replace") or "[]"
            if name == "soil/ingest":
                try:
                    with lock:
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
                return self._send(200, payload.encode("utf-8"))
            if name in ("soil/detect", "soil/sensor/control", "soil/elements"):
                try:
                    parsed_body = json.loads(args) if args.strip() else {}
                    if not isinstance(parsed_body, dict):
                        raise ValueError("Corps JSON objet attendu.")
                    with lock:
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
                return self._send(200, payload.encode("utf-8"))
            if name == "ai_harness_build_status":
                try:
                    from asstant import ai_harness
                    payload = json.dumps({"ok": True, "data": ai_harness.get_build_state()}, ensure_ascii=False)
                except Exception as exc:  # noqa: BLE001
                    payload = json.dumps({"ok": False, "error": str(exc), "code": "internal_error"})
                return self._send(200, payload.encode("utf-8"))
            try:
                with lock:
                    payload = api.call_json(name, args)
            except Exception as exc:  # noqa: BLE001
                payload = json.dumps({"ok": False, "error": str(exc), "code": "internal_error"})
            self._send(200, payload.encode("utf-8"))

    return Handler


def main():
    from datetime import datetime
    parser = argparse.ArgumentParser()
    parser.add_argument("--db", default=None)
    parser.add_argument("--port", type=int, default=8765)
    ns = parser.parse_args()
    if ns.db:
        Path(ns.db).expanduser().resolve().parent.mkdir(parents=True, exist_ok=True)
    from db import DB
    from webui.api import FarmApi
    db = DB(ns.db) if ns.db else DB()

    def _backup_hook() -> str:
        backup_dir = Path(db.path).parent / "backups"
        backup_dir.mkdir(parents=True, exist_ok=True)
        dest = backup_dir / f"animals_farm_{datetime.now().strftime('%Y%m%d_%H%M%S')}.db"
        db.backup(dest)
        return str(dest)

    api = FarmApi(db, hooks={"backup": _backup_hook}, frontend="dev")
    api_lock = threading.RLock()
    server = _ThreadedDevServer(("127.0.0.1", ns.port), make_handler(api, api_lock))
    print(f"http://127.0.0.1:{ns.port}/", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
