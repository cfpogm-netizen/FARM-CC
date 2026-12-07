"""Modular farm business-logic & quick-action handlers for the offline Farm Assistant.

================================================================================
AGENT / DEVELOPER GUIDE — HOW TO ADD OR MODIFY ASSISTANT ACTIONS
================================================================================
1. Knowledge-driven architecture:
   - All training phrases, question groups, action_id mappings, setting
     aliases, navigation shortcuts, and response templates live in
     ``asstant/dataset/bot_knowledge.json`` (NEVER hardcode phrases or templates in Python).
   - ``asstant/farm_bot.py`` classifies the user's message, extracts entities,
     and dispatches to ``ACTION_REGISTRY[action_id]`` (see
     ``farm_actions/_registry.py``).

2. Handler signature:
   def my_handler(
       entities: dict[str, Any],      # extracted cow_id, days, target_date, etc.
       intent_meta: dict[str, Any],   # question-group JSON entry from bot_knowledge.json
       context: dict[str, Any],       # db, today, lang, confirmed, pending, ...
   ) -> tuple[str, dict[str, Any]]:   # returns (rendered_reply, structured_data)

3. Optional UI Quick-Action keys supported in returned ``data`` (webui/static/app/assistant.js):
   - ``data["chart"]``: renders an interactive SVG chart inside the chat bubble:
       {
         "kind": "line" | "bars",
         "title": str,
         "subtitle": str,
         "unit": "L",
         "color": "#2c74a7",
         "points": [{"label": "20/11", "value": 24.5, "tip": "..."}],   # for line
         "items":  [{"label": "104",   "values": [24.5]}],             # for bars
       }
   - ``data["print_doc"]``: adds a "Print / طباعة" button (and auto-opens the
     Print Preview modal when ``data["auto_print"] = True``):
        {"title": str, "subtitle": str, "body_html": str, "landscape": bool}
   - ``data["quick_actions"]``: list of 1-click buttons below the bot message:
        [{"label": str, "kind": "nav"|"print"|"ask"|"qr"|"backup",
          "target": str, "primary": bool}]
   - ``data["navigate"]``: {"kind": "hash"|"qr", "target": "#/fodder"} to
     trigger immediate UI navigation when requested.
   - ``data["requires_confirmation"] = True``: renders Yes/No buttons before
     committing destructive or settings mutations.

4. Registration:
   Add ``"my_action_id": my_handler`` to ``ACTION_REGISTRY`` in
   ``farm_actions/_registry.py`` and point a question group in
   ``asstant/dataset/bot_knowledge.json`` to ``"my_action_id"``.

5. Layout: this file is a thin facade. The handlers live in the
   ``farm_actions/`` folder next to it (charts, printable_report, alerts, cows,
   settings, farm_report, greetings, feed_calcs, herd_calcs, profits,
   health_reports, static_answers, science, compare) with shared helpers in
   ``_common.py``, ``_labels.py``, ``_groups.py``, ``_nutrition.py`` and
   ``_herd_metrics.py``.
================================================================================
"""
from __future__ import annotations

import sys
from importlib import import_module
from pathlib import Path

# Turn this module into a package-like object whose code lives in the
# sibling ``farm_actions/`` folder (no ``__init__.py`` there, so this file wins).
_IMPL_DIR = Path(__file__).resolve().with_suffix("")
__path__ = [str(_IMPL_DIR)]

# name -> public attributes re-exported from that submodule
_EXPORTS = {
    "_common": (
        "_ROOT_DIR",
        "_STANDALONE_SETTINGS",
        "L",
        "_esc",
        "_pick_template",
        "_SafeDict",
        "_render",
        "_resolve_today",
        "_detect_lang",
        "_lbl",
        "_phase_label",
        "_html_table",
        "_find_cow_row",
        "_fmt_num",
    ),
    "_labels": (
        "_EN_FEED_NAMES",
        "_EN_UNITS",
        "_feed_label",
        "_nutrient_label",
        "_kind_label",
        "_cost_category_label",
    ),
    "_groups": (
        "_group_rows",
        "_group_names",
        "_contains_phrase",
        "_group_tokens",
        "_find_group_in_text",
        "_group_request_label",
        "_resolve_group",
    ),
    "_nutrition": (
        "_ration_feeds",
        "_nutrition_report",
        "_mix_lines",
        "_mix_reason",
        "_mix_print_doc",
    ),
    "_herd_metrics": (
        "_repro_period",
        "_filter_animals_by_days",
        "_count_repro_events",
        "_growth_series",
    ),
    "charts": (
        "generate_milk_chart",
    ),
    "printable_report": (
        "generate_printable_report",
    ),
    "alerts": (
        "get_urgent_alerts",
    ),
    "cows": (
        "calc_milk_average",
        "lookup_cow",
    ),
    "settings": (
        "calc_feed_cost",
        "update_setting",
    ),
    "farm_report": (
        "get_farm_report",
        "list_herd_table",
        "list_events",
    ),
    "greetings": (
        "greeting",
        "list_commands",
        "navigate_app",
    ),
    "feed_calcs": (
        "calc_best_feed_mix",
        "calc_group_needs",
        "calc_feed_stock",
    ),
    "herd_calcs": (
        "calc_repro_kpis",
        "calc_growth_performance",
        "calc_cost_margin",
        "calc_herd_summary",
        "calc_milk_production",
    ),
    "profits": (
        "_TIMEFRAME_LABELS",
        "_timeframe_range",
        "_timeframe_label",
        "_profit_breakdown",
        "calculate_profit",
    ),
    "health_reports": (
        "_BLOCK_RE",
        "parse_report_blocks",
        "_assemble_report",
        "_STATUS_LABELS",
        "_status_label",
        "cow_health_report",
        "daily_profit_report",
    ),
    "static_answers": (
        "static_answer",
        "get_app_developer",
    ),
    "science": (
        "_default_science_benchmarks",
        "evaluate_farm_operations",
        "science_advisory",
    ),
    "compare": (
        "_loc",
        "_norm_digits",
        "_AR_MONTHS",
        "_FR_MONTHS",
        "_EN_MONTHS",
        "_extract_periods",
        "compare_periods",
    ),
    "_registry": (
        "ACTION_REGISTRY",
    ),
}

for _name, _names in _EXPORTS.items():
    _mod = import_module(f"{__name__}.{_name}")
    for _attr in _names:
        globals()[_attr] = getattr(_mod, _attr)

del _name, _names, _mod, _attr

__all__ = [
    "generate_milk_chart",
    "generate_printable_report",
    "get_urgent_alerts",
    "calc_milk_average",
    "lookup_cow",
    "calc_feed_cost",
    "update_setting",
    "get_farm_report",
    "list_herd_table",
    "list_events",
    "greeting",
    "list_commands",
    "navigate_app",
    "calc_best_feed_mix",
    "calc_group_needs",
    "calc_feed_stock",
    "calc_repro_kpis",
    "calc_growth_performance",
    "calc_cost_margin",
    "calc_herd_summary",
    "calc_milk_production",
    "calculate_profit",
    "parse_report_blocks",
    "cow_health_report",
    "daily_profit_report",
    "static_answer",
    "get_app_developer",
    "evaluate_farm_operations",
    "science_advisory",
    "compare_periods",
    "ACTION_REGISTRY",
]
