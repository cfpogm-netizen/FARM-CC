"""Neutral generic utility functions (no domain/species/plant coupling)."""
from __future__ import annotations

import hashlib
import math
import re
from datetime import date
from typing import Any, Iterable


def slugify(value: Any, fallback: str = "item") -> str:
    raw = re.sub(r"[^a-z0-9_]+", "_", str(value or "").strip().lower()).strip("_")
    return raw[:36] or fallback


def slug_hash(label: Any) -> str:
    """Deterministic short hex suffix (6 chars) for non-ASCII / colliding labels."""
    return hashlib.sha1(str(label or "").encode("utf-8")).hexdigest()[:6]


def unique_key(base: str, label: Any, seen: set[str]) -> str:
    """Return a unique key using deterministic hash suffix or _2, _3 counters."""
    if base not in seen:
        return base
    hashed = f"{base}_{slug_hash(label)}"
    if hashed not in seen:
        return hashed
    n = 2
    while f"{hashed}_{n}" in seen:
        n += 1
    return f"{hashed}_{n}"


def to_float(val: Any, default: float = 0.0) -> float:
    if val in (None, ""):
        return default
    n = float(str(val).replace(",", "."))
    if not math.isfinite(n):
        raise ValueError("Nombre invalide.")
    return n


def to_pos_float(val: Any, label: str = "Valeur", default: float = 0.0) -> float:
    n = to_float(val, default)
    if n < 0:
        raise ValueError(f"{label} doit être positif ou nul.")
    return n


def opt_num(value: Any, name: str = "Valeur") -> float | None:
    """Optional non-negative float or None when blank."""
    if value in (None, ""):
        return None
    return round(to_pos_float(value, name, 0.0), 3)


def opt_float(value: Any) -> float | None:
    if value in (None, ""):
        return None
    return to_float(value)


def opt_str(value: Any) -> str | None:
    s = str(value or "").strip()
    return s or None


def opt_finite_float(value: Any) -> float | None:
    if value in (None, ""):
        return None
    try:
        f = float(value)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(f) or not math.isfinite(f) else f


def deep_merge(base: dict, override: dict | None) -> dict:
    out = dict(base or {})
    for k, v in (override or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = deep_merge(out[k], v)
        else:
            out[k] = v
    return out


def parse_iso_date(val: Any) -> date | None:
    s = str(val or "").strip()[:10]
    if not s:
        return None
    try:
        return date.fromisoformat(s)
    except ValueError:
        return None


def parse_age_range_days(text: Any) -> tuple[int, int | None] | None:
    s = str(text or "").strip()
    if not s:
        return None
    m = re.search(r"(\d+)\s*[–\-]\s*(\d+)", s)
    if m:
        return (int(m.group(1)), int(m.group(2)))
    m_plus = re.search(r"(\d+)\s*\+", s)
    if m_plus:
        return (int(m_plus.group(1)), None)
    m_single = re.search(r"(\d+)", s)
    if m_single:
        v = int(m_single.group(1))
        return (v, v)
    return None


def is_forbidden_token(text: Any, forbidden_tokens: Iterable[str] = ()) -> bool:
    tokens_set = {str(tok).lower() for tok in (forbidden_tokens or ())}
    if not tokens_set:
        return False
    s = re.sub(r"[^a-zA-Z\u0600-\u06FF]+", " ", str(text or "").lower()).strip()
    return any(tok in tokens_set for tok in s.split())
