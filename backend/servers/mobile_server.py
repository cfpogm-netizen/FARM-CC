"""Serveur HTTP compagnon mobile (Thread-safe) intégré au processus bureau.

Implementation is split into focused modules under ``backend/servers/mobile/``:
  * ``security``: rate limiters, mode resolution, CORS origin allowlisting
  * ``routes_mobile``: ``/api/mobile/*`` companion & agent endpoints
  * ``routes_worker``: ``/api/worker/*`` tablet sync & collection endpoints
  * ``handler``: ``make_mobile_handler`` HTTP dispatcher & bearer/API-key auth
  * ``manager``: ``_DaemonHTTPServer`` & ``MobileBridgeManager``
"""
from __future__ import annotations

import logging

from . import hotspot
from .mobile import (
    AGENT_MAX_REQUESTS,
    AGENT_WINDOW_SECONDS,
    MAX_BODY_BYTES,
    PAIR_MAX_FAILURES,
    PAIR_WINDOW_SECONDS,
    _MUTATING_ROUTES,
    MobileBridgeManager,
    _AgentRateLimiter,
    _allowed_origin,
    _DaemonHTTPServer,
    _normalize_mode_token,
    _RateLimiter,
    _resolve_app_mode,
    make_mobile_handler,
)

log = logging.getLogger("backend.servers.mobile_server")

__all__ = [
    "AGENT_MAX_REQUESTS",
    "AGENT_WINDOW_SECONDS",
    "MAX_BODY_BYTES",
    "MobileBridgeManager",
    "PAIR_MAX_FAILURES",
    "PAIR_WINDOW_SECONDS",
    "_AgentRateLimiter",
    "_DaemonHTTPServer",
    "_MUTATING_ROUTES",
    "_RateLimiter",
    "_allowed_origin",
    "_normalize_mode_token",
    "_resolve_app_mode",
    "hotspot",
    "log",
    "make_mobile_handler",
]
