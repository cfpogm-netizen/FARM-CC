"""Farm overview report, herd table and event list handlers."""
from __future__ import annotations

from datetime import date, timedelta
from typing import Any, Callable

from ._common import (
    L,
    _detect_lang,
    _lbl,
    _multi_species_report_metrics,
    _render,
    _resolve_today,
)

def get_farm_report(
    entities: dict[str, Any],
    intent_meta: dict[str, Any],
    context: dict[str, Any],
) -> tuple[str, dict[str, Any]]:
    """Generate a summary report: herd counts, other species, crops, warehouse, withdrawals, low-yield alerts."""
    lang = _detect_lang(context)
    today = _resolve_today(context)
    db = context.get("db")
    low_threshold = float(entities.get("threshold") or 12.0)

    # ------------------------------------------------------------------
    # TODO (Custom DB Hook): Wire your ORM/model queries when running outside
    # the built-in SQLite ``DB`` class.
    # ------------------------------------------------------------------
    if db is None:
        data = {
            "today": today.isoformat(),
            "cows": 0, "heifers": 0, "calves": 0,
            "pregnant_cows": 0, "dry_cows": 0, "calving_alerts": 0,
            "sick_or_withdrawal": 0, "low_threshold": low_threshold,
            "low_yield_count": 0, "low_yield_list": "—",
            "open_tasks": 0, "total_alerts": 0,
            "species_animals_count": 0, "species_sick_count": 0,
            "species_withdrawals": [], "species_production_qty": 0.0,
            "species_production_revenue": 0.0,
            "crops_active_count": 0, "crops_area_ha": 0.0, "crops_harvested_kg": 0.0,
            "warehouse_items_count": 0, "warehouse_low_stock_count": 0,
            "warehouse_total_value": 0.0,
        }
        return _render(intent_meta, "ok", lang, data), data

    cfg = db.settings()
    raw_cows = db.rows("cows")
    raw_heifers = db.rows("heifers")
    raw_calves = db.rows("calves")
    stats = L.herd_stats(raw_cows, raw_calves, raw_heifers, today, cfg)

    pregnant_cows = sum(1 for c in raw_cows if c.get("iaf"))
    dry_cows = sum(1 for c in raw_cows if c.get("dry_date") and (L._d(c, "dry_date") or today) <= today and not c.get("iaf"))
    cow_withdrawals = list(db.active_withdrawals(today))
    ms = _multi_species_report_metrics(db, today)
    withdrawals = cow_withdrawals + ms["species_withdrawals"]
    open_tasks = [t for t in db.rows("care_tasks") if not t.get("completed")]

    since = (today - timedelta(days=14)).isoformat()
    low_rows = db.con.execute(
        """
        SELECT cow_number, AVG(liters) AS avg_l
        FROM cow_milk
        WHERE day >= ?
        GROUP BY cow_number
        HAVING AVG(liters) < ?
        ORDER BY avg_l ASC
        """,
        (since, low_threshold),
    ).fetchall()
    low_yield_cows = [{"cow_number": r["cow_number"], "avg_liters": round(float(r["avg_l"]), 1)} for r in low_rows]
    low_yield_list = ", ".join(f"{x['cow_number']} ({x['avg_liters']}L)" for x in low_yield_cows[:5]) or "—"

    calving_alerts = len(stats.get("alert_calving") or [])
    total_alerts = (
        len(stats.get("alert_calving") or [])
        + len(stats.get("alert_dry") or [])
        + len(stats.get("alert_ia") or [])
        + len(stats.get("alert_dg") or [])
        + len(stats.get("alert_heifer_dg") or [])
        + len(stats.get("alert_weaning") or [])
        + len(ms["species_withdrawals"])
        + ms["warehouse_low_stock_count"]
    )

    data = {
        "today": today.isoformat(),
        "cows": len(raw_cows),
        "heifers": len(raw_heifers),
        "calves": len(raw_calves),
        "pregnant_cows": pregnant_cows,
        "dry_cows": dry_cows,
        "calving_alerts": calving_alerts,
        "sick_or_withdrawal": len(withdrawals),
        "withdrawals": withdrawals,
        "species_animals_count": ms["species_animals_count"],
        "species_sick_count": ms["species_sick_count"],
        "species_breakdown": ms["species_breakdown"],
        "species_withdrawals": ms["species_withdrawals"],
        "species_production_qty": ms["species_production_qty"],
        "species_production_revenue": ms["species_production_revenue"],
        "crops_active_count": ms["crops_active_count"],
        "crops_area_ha": ms["crops_area_ha"],
        "crops_harvested_kg": ms["crops_harvested_kg"],
        "warehouse_items_count": ms["warehouse_items_count"],
        "warehouse_low_stock_count": ms["warehouse_low_stock_count"],
        "warehouse_total_value": ms["warehouse_total_value"],
        "low_threshold": round(low_threshold, 1),
        "low_yield_count": len(low_yield_cows),
        "low_yield_list": low_yield_list,
        "low_yield_cows": low_yield_cows,
        "open_tasks": len(open_tasks),
        "open_tasks_rows": [dict(t) for t in open_tasks],
        "total_alerts": total_alerts,
        "mentioned_counts": {
            "cows": len(raw_cows),
            "heifers": len(raw_heifers),
            "calves": len(raw_calves),
            "species_animals": ms["species_animals_count"],
            "crops_active": ms["crops_active_count"],
            "warehouse_items": ms["warehouse_items_count"],
            "warehouse_low_stock": ms["warehouse_low_stock_count"],
            "pregnant": pregnant_cows,
            "dry": dry_cows,
            "withdrawals": len(withdrawals),
            "open_tasks": len(open_tasks),
            "alerts": total_alerts,
        },
        "quick_actions": [
            {"label": _lbl("Printable Weekly Report", "Rapport semaine à imprimer", "تقرير أسبوعي للطباعة", lang), "kind": "ask", "target": _lbl("Printable weekly report", "Rapport hebdomadaire à imprimer", "تقرير أسبوعي للطباعة", lang), "primary": True},
            {"label": _lbl("Cows Table", "Tableau des vaches", "جدول الأبقار", lang), "kind": "ask", "target": _lbl("Show cows table", "Tableau des vaches", "جدول الأبقار", lang)},
            {"label": _lbl("Milk Chart", "Graphique lait", "مخطط الحليب", lang), "kind": "ask", "target": _lbl("Milk graph last 14 days", "Graphique du lait sur 14 jours", "مخطط الحليب آخر 14 يومًا", lang)},
        ],
    }
    return _render(intent_meta, "ok", lang, data), data


def list_herd_table(
    entities: dict[str, Any],
    intent_meta: dict[str, Any],
    context: dict[str, Any],
) -> tuple[str, dict[str, Any]]:
    """Build a dynamic filtered/limited cows table with natural summary prose."""
    lang = _detect_lang(context)
    today = _resolve_today(context)
    db = context.get("db")
    if db is None:
        return _render(intent_meta, "no_data", lang, {}), {"status": "no_data"}
    try:
        from asstant import dialogue_planner as _dp
    except ImportError:  # standalone mode (``asstant/`` on sys.path)
        import dialogue_planner as _dp
    msg = str(context.get("message") or "")
    frame = _dp.parse_semantic_frame(msg, entities, lang)
    res = _dp.query_cows_table(db, today, filters=frame["filters"], limit=frame["limit"], lang=lang)
    out = _dp._format_cows_table_response(
        res,
        lang=lang,
        today=today,
        filters=frame["filters"],
        limit=frame["limit"],
        linked_from_report_cows=None,
        entities=entities,
    )
    return out["reply"], out["data"]


def list_events(
    entities: dict[str, Any],
    intent_meta: dict[str, Any],
    context: dict[str, Any],
) -> tuple[str, dict[str, Any]]:
    """List logged farm events with resolved animal tag numbers and localized labels."""
    lang = _detect_lang(context)
    today = _resolve_today(context)
    db = context.get("db")
    if db is None:
        return _render(intent_meta, "no_data", lang, {}), {"status": "no_data"}
    try:
        from asstant import dialogue_planner as _dp
    except ImportError:  # standalone mode (``asstant/`` on sys.path)
        import dialogue_planner as _dp
    msg = str(context.get("message") or "")
    frame = _dp.parse_semantic_frame(msg, entities, lang)
    start_s: str | None = None
    end_s: str | None = None
    if frame["timeframe_days"]:
        end_s = today.isoformat()
        start_s = (today - timedelta(days=max(0, frame["timeframe_days"] - 1))).isoformat()
    qres = _dp.query_events_list(db, today, start_date=start_s, end_date=end_s, limit=25, lang=lang)
    if not qres["events"] and start_s and not frame["is_today"]:
        qres = _dp.query_events_list(db, today, start_date=None, end_date=None, limit=25, lang=lang)
    out = _dp._format_events_response(
        qres["events"],
        lang=lang,
        today=today,
        start_date=qres["start_date"],
        end_date=qres["end_date"],
        from_report_period=False,
        fallback_recent=qres["fallback_recent"],
        entities=entities,
    )
    return out["reply"], out["data"]
