"""Rate limiting, mode resolution, and CORS origin helpers for the mobile bridge."""
from __future__ import annotations

import threading
import time
from typing import Any
from urllib.parse import urlparse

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
