"""Working-memory resolution and compositional query execution."""
from __future__ import annotations

import re
from datetime import date, timedelta
from typing import Any, Callable

from .formatting import (
    _format_cows_table_response,
    _format_events_response,
    _format_sick_cows_response,
)
from .filters import _format_filtered_existence_or_count
from .queries import (
    query_cows_table,
    query_events_list,
    query_sick_cows,
)

def resolve_from_memory(
    text: str,
    frame: dict[str, Any],
    mem: dict[str, Any] | None,
    *,
    entities: dict[str, Any],
    lang: str,
    db: Any,
    today: date | None,
) -> dict[str, Any] | None:
    """Resolve co-referential or multi-turn questions against working memory."""
    if not mem or db is None:
        return None
    eff_today = today or date.today()
    last_data = dict(mem.get("last_data") or {})
    last_report_data = dict((mem.get("last_report") or {}).get("data") or {})
    merged_data = {**last_data, **last_report_data}
    active_cols = dict(mem.get("active_collections") or {})
    mentioned = dict(mem.get("mentioned_counts") or merged_data.get("mentioned_counts") or {})
    active_tf = mem.get("active_timeframe") or {}

    # 1. User asks "ماهي الاحداث ؟" / "what are the events?" / "et les événements ?"
    if frame["has_event_terms"] and not frame["has_finance_terms"] and not frame["has_feed_terms"]:
        ev_start = active_tf.get("start_date") or merged_data.get("start_date")
        ev_end = active_tf.get("end_date") or merged_data.get("end_date")
        cached_events = active_cols.get("events") or merged_data.get("events")
        has_report_ctx = bool(ev_start and ev_end) or ("events" in mentioned) or bool(cached_events)
        if has_report_ctx:
            if cached_events:
                events = list(cached_events)
                fallback_recent = False
            else:
                qres = query_events_list(db, eff_today, start_date=ev_start, end_date=ev_end, limit=25, lang=lang)
                events = qres["events"]
                fallback_recent = qres["fallback_recent"]
            return _format_events_response(
                events,
                lang=lang,
                today=eff_today,
                start_date=ev_start,
                end_date=ev_end,
                from_report_period=True,
                fallback_recent=fallback_recent,
                entities=entities,
            )

    # 2. User asks "جدول ل 15 بقرة" / "show them in a table" after a report or herd query
    if (frame["has_table_terms"] or (frame["explicit_followup"] and "show" in frame["token_set"])) and (
        frame["has_cow_terms"] or frame["has_herd_terms"] or (frame["limit"] is not None)
    ):
        # If prior context had specific filtered sick cows & user says "اعرضهم في جدول" (no explicit limit overriding)
        if frame["explicit_followup"] and not frame["limit"] and (active_cols.get("sick_cows") or merged_data.get("sick_rows")):
            return None  # Let farm_bot's _followup_reply handle sick-cow pronoun follow-ups accurately
        linked_cows = mentioned.get("cows")
        res = query_cows_table(
            db, eff_today, filters=frame["filters"], limit=frame["limit"], lang=lang
        )
        return _format_cows_table_response(
            res,
            lang=lang,
            today=eff_today,
            filters=frame["filters"],
            limit=frame["limit"],
            linked_from_report_cows=int(linked_cows) if linked_cows is not None else None,
            entities=entities,
        )

    # 3. Alerts follow-up ("ماهي التنبيهات؟" / "كم تنبيه لدينا؟")
    if frame["has_alert_terms"] and frame["speech_act"] in {"followup", "existence", "count", "table_list"}:
        try:
            from asstant import farm_actions
        except ImportError:  # standalone mode (``asstant/`` on sys.path)
            import farm_actions
        meta = {"action_id": "get_urgent_alerts", "templates": {
            "ok": {
                "ar": "الإجراءات العاجلة ({today}):\n• ولادات قريبة: {calving_count} | للتجفيف: {dry_count} | تلقيح/تشخيص: {repro_count}\n• حليب قيد الانتظار: {withdrawals_count}\n• مهام متابعة مستحقة: {tasks_count}",
                "fr": "Actions urgentes ({today}) :\n• Vêlages proches : {calving_count} | À tarir : {dry_count} | IA / Diagnostic : {repro_count}\n• Attentes lait : {withdrawals_count}\n• Tâches dues : {tasks_count}",
                "en": "Urgent actions ({today}):\n• Calving soon: {calving_count} | Dry-off due: {dry_count} | Repro checks: {repro_count}\n• Milk withdrawals: {withdrawals_count}\n• Due tasks: {tasks_count}",
            },
            "clear": {
                "ar": "كل شيء محدّث اليوم ({today}): لا توجد تنبيهات عاجلة ولا حليب قيد الانتظار ولا مهام مستحقة.",
                "fr": "Tout est à jour aujourd’hui ({today}) : aucune alerte urgente.",
                "en": "Everything is up to date today ({today}): no urgent alerts.",
            },
        }}
        reply, data = farm_actions.get_urgent_alerts(entities, meta, {"db": db, "today": eff_today, "lang": lang})
        return {
            "reply": reply,
            "action": "get_urgent_alerts",
            "data": {**data, "intent": "urgent_alerts", "group": "herd", "entities": entities, "lang": lang},
            "confidence": 0.95,
        }

    return None


def execute_compositional_query(
    text: str,
    frame: dict[str, Any],
    *,
    entities: dict[str, Any],
    lang: str,
    db: Any,
    today: date | None,
) -> dict[str, Any] | None:
    """Handle compositional existence/count/table/events queries directly against live DB."""
    if db is None:
        return None
    eff_today = today or date.today()

    # Never hijack specific setting edits, single cow tag lookups with milk/ration intents, or pure finance/feed/repro/growth
    if frame["has_setting_terms"] or frame["has_repro_kpi_terms"] or frame["has_growth_terms"]:
        return None

    # 0. Missing livestock category / absent species queries (bulls, sheep, goats, etc.)
    # Only handle pure count/existence/table queries here; never hijack health/symptom/vet queries.
    if (
        (frame.get("non_cattle_species") is not None or frame.get("has_bull_terms"))
        and not frame["has_finance_terms"]
        and not frame["has_feed_terms"]
        and not frame["has_specific_cow"]
        and not frame.get("has_health_terms")
        and not frame.get("has_clinical_symptoms")
        and not frame.get("has_vet_terms")
        and frame.get("speech_act") in {"count", "existence", "table_list"}
    ):
        res = _format_filtered_existence_or_count(
            frame, db=db, today=eff_today, lang=lang, entities=entities
        )
        if res is not None:
            return res

    # 1. Sick cow queries: existence ("هل يوجد بقر مريض اليوم؟"), count ("كم بقرة مريضة اليوم"), or explicit sick-cows list
    if (
        "sick" in frame["filters"]
        and (frame["has_cow_terms"] or frame["has_herd_terms"] or frame["speech_act"] in {"existence", "count", "table_list", "followup"})
        and not frame["has_finance_terms"]
        and not frame["has_feed_terms"]
        and not frame["has_specific_cow"]
        and not frame.get("has_clinical_symptoms")
        and not frame.get("has_vet_terms")
        and not frame.get("has_habitat")
        and frame.get("non_cattle_species") is None
    ):
        sick_rows = query_sick_cows(db, eff_today)
        return _format_sick_cows_response(
            sick_rows,
            db=db,
            today=eff_today,
            lang=lang,
            speech_act=frame["speech_act"],
            entities=entities,
        )

    # 2. Cow table / listing queries ("جدول ل 15 بقرة", "table of cows", "قائمة الأبقار الحوامل")
    if (
        frame["has_table_terms"]
        and (frame["has_cow_terms"] or frame["has_herd_terms"] or frame["limit"] is not None)
        and not frame["has_finance_terms"]
        and not frame["has_feed_terms"]
        and not frame["has_milk_terms"]
    ):
        res = query_cows_table(db, eff_today, filters=frame["filters"], limit=frame["limit"], lang=lang)
        return _format_cows_table_response(
            res,
            lang=lang,
            today=eff_today,
            filters=frame["filters"],
            limit=frame["limit"],
            linked_from_report_cows=None,
            entities=entities,
        )

    # 3. Events listing / existence / count ("ماهي الاحداث ؟", "هل يوجد احداث اليوم؟", "أحداث الأسبوع")
    if (
        frame["has_event_terms"]
        and not frame["has_finance_terms"]
        and not frame["has_feed_terms"]
        and not frame["has_repro_kpi_terms"]
        and frame["content_token_count"] <= 8
    ):
        start_s: str | None = None
        end_s: str | None = None
        if frame["timeframe_days"]:
            end_s = eff_today.isoformat()
            start_s = (eff_today - timedelta(days=max(0, frame["timeframe_days"] - 1))).isoformat()
        qres = query_events_list(db, eff_today, start_date=start_s, end_date=end_s, limit=25, lang=lang)
        if not qres["events"] and start_s and not frame["is_today"]:
            qres = query_events_list(db, eff_today, start_date=None, end_date=None, limit=25, lang=lang)
        return _format_events_response(
            qres["events"],
            lang=lang,
            today=eff_today,
            start_date=qres["start_date"],
            end_date=qres["end_date"],
            from_report_period=False,
            fallback_recent=qres["fallback_recent"],
            entities=entities,
        )

    # 4. Other filtered existence / count questions (vaccines, tasks, pregnant/dry/open/low-milk cows)
    if (
        frame["speech_act"] in {"existence", "count", "table_list"}
        and not frame["has_finance_terms"]
        and not frame["has_feed_terms"]
        and not frame["has_specific_cow"]
    ):
        res = _format_filtered_existence_or_count(
            frame, db=db, today=eff_today, lang=lang, entities=entities
        )
        if res is not None:
            return res

    return None


_ACTION_TO_DOMAIN: dict[str, str] = {
    "calc_milk_production": "milk",
    "calc_milk_average": "milk",
    "generate_milk_chart": "milk",
    "cow_health_report": "health",
    "calc_repro_kpis": "repro",
    "calc_best_feed_mix": "ration",
    "calc_group_needs": "ration",
    "calc_feed_stock": "fodder",
    "calc_cost_margin": "finance",
    "calc_feed_cost": "finance",
    "calculate_profit": "finance",
    "daily_profit_report": "finance",
    "calc_herd_summary": "herd",
    "calc_growth_performance": "herd",
    "list_herd_table": "herd",
    "lookup_cow": "herd",
    "get_urgent_alerts": "alerts",
}


def infer_domain_from_result(action: str, data: dict[str, Any] | None) -> str | None:
    """Infer canonical conversational domain from a completed action/data payload."""
    d = data or {}
    explicit = str(d.get("domain") or "").strip().lower()
    if explicit in {"milk", "health", "repro", "ration", "fodder", "finance", "herd", "alerts"}:
        return explicit
    act = str(action or "").strip()
    if act in _ACTION_TO_DOMAIN:
        return _ACTION_TO_DOMAIN[act]
    if act.startswith("query_"):
        parts = act.split("_")
        if len(parts) >= 2 and parts[1] in {"milk", "health", "repro", "ration", "fodder", "finance", "herd", "alerts"}:
            return parts[1]
    grp = str(d.get("group") or "").strip().lower()
    if grp in {"milk", "health", "repro", "ration", "fodder", "finance", "herd", "alerts"}:
        return grp
    if grp in {"costs", "profit", "margin"}:
        return "finance"
    if grp in {"nutrition", "feed"}:
        return "ration"
    return None


def resolve_conversational_context(
    slots: dict[str, Any],
    session_state: dict[str, Any] | None,
    mem_snapshot: dict[str, Any] | None = None,
    *,
    text: str = "",
    today: date | None = None,
    lang: str = "fr",
) -> dict[str, Any] | None:
    """Resolve missing domain/cow/period from active session state on follow-ups.

    Returns an enriched copy of ``slots`` ready for ``farm_query_engine.execute_query``
    when the turn is a contextual follow-up; returns ``None`` if no active context
    applies or the message already stands on its own.
    """
    state = dict(session_state or {})
    mem = dict(mem_snapshot or {})
    last_domain = state.get("last_domain") or infer_domain_from_result(
        str(mem.get("last_action") or ""),
        mem.get("last_data"),
    )
    if not last_domain:
        return None

    domain = slots.get("domain")
    op = str(slots.get("operation") or "summary")
    subtopic = slots.get("subtopic")
    period = dict(slots.get("period") or {})
    filters = dict(slots.get("filters") or {})
    cow_id = filters.get("cow_id")
    group_id = filters.get("group_id")
    has_followup_prefix = bool(slots.get("has_followup_prefix"))

    is_operation_followup = (
        domain is None
        and op in {"trend", "compare", "detail", "list", "count", "top", "bottom"}
        and not slots.get("is_manual_howto")
    )
    is_metric_followup = domain is None and subtopic == "average" and not slots.get("is_manual_howto")
    is_period_followup = domain is None and bool(period.get("explicit")) and not slots.get("is_manual_howto")
    is_entity_followup = (
        domain is None
        and (bool(cow_id) or bool(group_id))
        and bool(
            slots.get("is_followup_cue")
            or has_followup_prefix
            or re.match(r"^(?:pour\b|عن\b)", slots.get("norm") or "")
        )
    )
    is_bare_followup = domain is None and bool(slots.get("is_followup_cue"))
    # Explicit domain switch in an active conversation: "و النمو؟", "and the cost?", "et les coûts ?"
    is_domain_switch_followup = (
        domain is not None
        and has_followup_prefix
        and not slots.get("is_manual_howto")
        and len((slots.get("norm") or "").split()) <= 5
    )

    if not (
        is_operation_followup
        or is_metric_followup
        or is_period_followup
        or is_entity_followup
        or is_bare_followup
        or is_domain_switch_followup
    ):
        return None

    eff_today = today if isinstance(today, date) else date.today()
    resolved = {**slots}
    if is_metric_followup:
        # "et la moyenne ?" after cow lookup or milk queries -> cow/herd milk detail/average
        resolved["domain"] = "milk" if last_domain in {"milk", "herd"} else last_domain
        if op == "summary" and (cow_id or state.get("last_cow_number")):
            op = "detail"
            resolved["operation"] = op
    elif domain is None:
        resolved["domain"] = last_domain

    # Carry over entity filters unless the user explicitly specified a new one or switched away from cow scope
    if not cow_id and state.get("last_cow_number") and not group_id and not is_domain_switch_followup:
        # Preserve cow scope on follow-ups ("اعطيني المخطط", "و هذا الشهر؟", "اعطيني التفاصيل", "et la moyenne ?")
        if not re.search(r"(?:كل القطيع|القطيع|troupeau|all cows|whole herd)", slots.get("norm") or ""):
            filters["cow_id"] = state["last_cow_number"]
    if not group_id and state.get("last_group_id") and not is_domain_switch_followup:
        filters["group_id"] = state["last_group_id"]
    resolved["filters"] = filters

    # Resolve operation: if user only shifted period/entity, keep prior operation (except compare -> summary)
    if is_period_followup or is_entity_followup:
        last_op = str(state.get("last_operation") or "summary")
        if op == "summary" or (is_entity_followup and op == "detail"):
            op = "summary" if last_op == "compare" else last_op
        resolved["operation"] = op

    # Resolve period: if user did not specify an explicit period, inherit last_period
    if not period.get("explicit"):
        last_period = state.get("last_period")
        if isinstance(last_period, dict) and last_period.get("start_date") and last_period.get("end_date"):
            if op in {"trend", "detail"} and last_period.get("code") == "today":
                # Expand single-day context to 14d so trend charts / detail tables have rich rows
                resolved["period"] = {
                    "code": "14d",
                    "days": 14,
                    "start_date": (eff_today - timedelta(days=13)).isoformat(),
                    "end_date": eff_today.isoformat(),
                    "explicit": False,
                    "compare_target": period.get("compare_target"),
                }
            else:
                resolved["period"] = {
                    **last_period,
                    "explicit": False,
                    "compare_target": period.get("compare_target"),
                }

    resolved["resolved_from_memory"] = True
    return resolved
