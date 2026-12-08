"""Universal Read-Only Farm Data Query Engine for the Offline Farm Assistant.

Answers arbitrary combinations of (domain, operation, filters, period) across all
tables in ``troupeau.db`` using strictly read-only parameterized SQLite queries
and existing ``logic.py`` / ``dialogue_planner.py`` helpers.

Every response dynamically builds:
  - Localized summary text (``ar`` / ``fr`` / ``en``)
  - Structured ``.gt-asst-card`` KPIs
  - ``chart`` spec (line / bars) for trend / compare / ranking queries
  - ``tables`` + ``print_doc`` for list / top / bottom / detail / compare queries
  - Contextual follow-up ``quick_actions``

Layout: this file is a thin facade. The implementation lives in the
``farm_query_engine/`` folder next to it:

- ``_common.py``: Shared formatting, period and response-pack helpers.

- ``milk.py``: Milk production queries.

- ``health.py``: Health and withdrawal queries.

- ``repro.py``: Reproduction queries.

- ``fodder.py``: Fodder and ration queries.

- ``finance.py``: Finance and cost queries.

- ``herd.py``: Herd composition and alert queries.

- ``dispatch.py``: Domain dispatch table and public execute_query entry point."""
from __future__ import annotations

import sys
from importlib import import_module
from pathlib import Path

# Package-like facade: the real code lives in the sibling folder
# (which has no ``__init__.py``, so this file wins the import).
_IMPL_DIR = Path(__file__).resolve().with_suffix("")
__path__ = [str(_IMPL_DIR)]

_EXPORTS = {
    "_common": (
        "_loc",
        "_esc",
        "_html_table",
        "_fmt",
        "_parse_iso",
        "_prev_month_bounds",
        "_resolve_period_windows",
        "_period_label",
        "_find_cow",
        "_build_print_doc",
        "_pack",
        "L",
        "dp",
    ),
    "milk": (
        "_query_milk",
    ),
    "health": (
        "_query_health",
    ),
    "repro": (
        "_query_repro",
    ),
    "fodder": (
        "_query_fodder",
        "_query_ration",
    ),
    "finance": (
        "_query_finance",
    ),
    "herd": (
        "_query_herd",
        "_query_alerts",
    ),
    "soil": (
        "_query_soil",
    ),
    "dispatch": (
        "_DISPATCH",
        "execute_query",
    ),
}

for _name, _names in _EXPORTS.items():
    _mod = import_module(f"{__name__}.{_name}")
    for _attr in _names:
        globals()[_attr] = getattr(_mod, _attr)

del _name, _names, _mod, _attr

__all__ = [
    "execute_query",
]
