"""Offline Compositional Dialogue Planner, Working Memory Resolver & NLG Synthesizer.

Upgrades the offline Farm Assistant from single-turn static intent classification
into a multi-turn, compositional, LLM-like conversational engine while keeping 100%
offline determinism in pure Python (no external LLM calls or NumPy required).

Responsibilities:
1. Multilingual linguistic normalization & stem mapping (AR MSA/Darija, FR, EN).
2. Speech-act & semantic frame parsing (existence, count, table/list, follow-up).
3. Unified clinical & herd SQLite queries (sick cows, filtered cow tables, events,
   alerts, tasks, vaccines).
4. Episodic working memory co-reference resolution across turns (e.g.
   ``"تقرير البقر"`` -> ``"ماهي الاحداث ؟"`` -> ``"جدول ل 15 بقرة"``).
5. Natural-language discourse synthesis + inline ``tables`` + ``print_doc`` +
   contextual follow-up ``quick_actions``.
6. Semantic guardrails preventing cross-domain neural misroutes (e.g. sick-cow
   counts routed to ``calc_cost_margin`` or cow-table requests routed to ``calc_feed_cost``).

Layout: this file is a thin facade. The implementation lives in the
``dialogue_planner/`` folder next to it:

- ``_common.py``: Shared normalization, templating and localization helpers.

- ``parsing.py``: Speech-act and semantic frame parsing.

- ``clarification.py``: Format-clarification prompts for ambiguous requests.

- ``localize.py``: Localized event, animal and phase labels.

- ``queries.py``: Clinical and herd SQLite queries.

- ``formatting.py``: Response formatting for events, cow tables and sick cows.

- ``filters.py``: Filtered existence / count response formatting.

- ``context.py``: Working-memory resolution and compositional query execution."""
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
        "_AR_DIACRITICS_RE",
        "_AR_DIGITS_TRANS",
        "_LATIN_TRANS",
        "_loc",
        "_esc",
        "_html_table",
        "normalize_text",
        "_TOKEN_SYNONYMS",
        "_strip_ar_affix",
        "semantic_tokens",
        "_has_phrase",
        "L",
    ),
    "parsing": (
        "_EXISTENCE_PATTERNS",
        "_COUNT_PATTERNS",
        "_FOLLOWUP_PATTERNS",
        "parse_semantic_frame",
        "is_intent_vetoed",
    ),
    "clarification": (
        "_CHART_RE",
        "_REPORT_RE",
        "_HEALTH_RE",
        "_ALERT_RE",
        "_CHART_SUBJECT_RE",
        "_REPORT_SUBJECT_RE",
        "_HEALTH_SUBJECT_RE",
        "_ALERT_SUBJECT_RE",
        "build_format_clarification",
    ),
    "localize": (
        "_EVENT_TYPE_LABELS",
        "localize_event_type",
        "localize_animal_kind",
        "localize_phase",
        "_animal_tag_map",
    ),
    "queries": (
        "query_sick_cows",
        "query_events_list",
        "query_cows_table",
        "_vaccines_due",
    ),
    "formatting": (
        "_build_print_doc",
        "_format_events_response",
        "_format_cows_table_response",
        "_format_sick_cows_response",
    ),
    "filters": (
        "_format_filtered_existence_or_count",
    ),
    "context": (
        "resolve_from_memory",
        "execute_compositional_query",
        "_ACTION_TO_DOMAIN",
        "infer_domain_from_result",
        "resolve_conversational_context",
    ),
}

for _name, _names in _EXPORTS.items():
    _mod = import_module(f"{__name__}.{_name}")
    for _attr in _names:
        globals()[_attr] = getattr(_mod, _attr)

del _name, _names, _mod, _attr

__all__ = [
    "normalize_text",
    "semantic_tokens",
    "parse_semantic_frame",
    "is_intent_vetoed",
    "build_format_clarification",
    "localize_event_type",
    "localize_animal_kind",
    "localize_phase",
    "query_sick_cows",
    "query_events_list",
    "query_cows_table",
    "resolve_from_memory",
    "execute_compositional_query",
    "infer_domain_from_result",
    "resolve_conversational_context",
]
