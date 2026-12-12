"""Daemon HTTP server and lifecycle manager for the mobile companion bridge."""
from __future__ import annotations

import logging
import threading
from http.server import ThreadingHTTPServer
from typing import Any, Callable

from .. import hotspot
from .handler import make_mobile_handler
from .security import _AgentRateLimiter, _RateLimiter

log = logging.getLogger("backend.servers.mobile_server")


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
