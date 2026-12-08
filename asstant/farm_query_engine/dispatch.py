"""Domain dispatch table and public execute_query entry point."""
from __future__ import annotations

from datetime import date, timedelta
from typing import Any, Callable

from ._common import _resolve_period_windows
from .milk import _query_milk
from .health import _query_health
from .repro import _query_repro
from .fodder import (
    _query_fodder,
    _query_ration,
)
from .finance import _query_finance
from .herd import (
    _query_alerts,
    _query_herd,
)
from .soil import _query_soil

_DISPATCH = {
    "soil": _query_soil,
    "milk": _query_milk,
    "health": _query_health,
    "repro": _query_repro,
    "ration": _query_ration,
    "fodder": _query_fodder,
    "finance": _query_finance,
    "herd": _query_herd,
    "alerts": _query_alerts,
}


def execute_query(
    slots: dict[str, Any],
    *,
    db: Any,
    today: date | None = None,
    lang: str | None = None,
) -> dict[str, Any] | None:
    """Execute a structured read-only farm query across any domain/operation/period."""
    if db is None:
        return None
    eff_today = today if isinstance(today, date) else date.today()
    eff_lang = str(lang or slots.get("lang") or "fr")
    domain = slots.get("domain")
    if not domain:
        if slots.get("filters", {}).get("cow_id"):
            domain = "herd"
        else:
            return None
    handler = _DISPATCH.get(str(domain))
    if handler is None:
        return None
    win = _resolve_period_windows(slots, eff_today)
    return handler(db, eff_today, eff_lang, slots, win)
