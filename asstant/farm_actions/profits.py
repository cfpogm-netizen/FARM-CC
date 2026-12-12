"""Timeframe helpers, profit breakdown and profit calculator."""
from __future__ import annotations

from datetime import date, timedelta
from typing import Any, Callable

from ._common import (
    _detect_lang,
    _fmt_num,
    _lbl,
    _render,
    _resolve_today,
)

_TIMEFRAME_LABELS = {
    "today": ("Today", "aujourd’hui", "اليوم"),
    "yesterday": ("Yesterday", "hier", "أمس"),
    "this_week": ("This week", "cette semaine", "هذا الأسبوع"),
    "this_month": ("This month", "ce mois", "هذا الشهر"),
}


def _timeframe_range(timeframe: str, today: date) -> tuple[date, date]:
    """Resolve the inclusive [start, end] window for a timeframe entity (default today)."""
    t = str(timeframe or "today")
    if t == "yesterday":
        d = today - timedelta(days=1)
        return d, d
    if t == "this_week":
        return today - timedelta(days=today.weekday()), today  # Monday -> today
    if t == "this_month":
        return today.replace(day=1), today
    return today, today  # "today" (and any unknown value)


def _timeframe_label(timeframe: str, lang: str) -> str:
    en, fr, ar = _TIMEFRAME_LABELS.get(str(timeframe or "today"), _TIMEFRAME_LABELS["today"])
    return _lbl(en, fr, ar, lang)


def _profit_breakdown(db: Any, start: date, end: date) -> dict[str, Any]:
    """Revenue + cost aggregation for [start, end] respecting tx_type income/expense."""
    from services import costs as costs_service

    start_s, end_s = start.isoformat(), end.isoformat()
    cost_rows = [r for r in db.rows("costs", "date") if start_s <= str(r.get("date") or "") <= end_s]
    transactions = [r for r in db.rows("transactions", "day") if start_s <= str(r.get("day") or "") <= end_s]
    payments = [r for r in db.rows("milk_center_payments", "day") if start_s <= str(r.get("day") or "") <= end_s]
    totals = costs_service.cost_totals(cost_rows)
    tx_income = sum(
        float(r.get("amount") or 0) for r in transactions
        if str(r.get("tx_type") or "expense").strip().lower() == "income"
    )
    tx_expense = sum(
        float(r.get("amount") or 0) for r in transactions
        if str(r.get("tx_type") or "expense").strip().lower() != "income"
    )
    cost_income = sum(
        float(r.get("amount") or 0) for r in cost_rows
        if str(r.get("tx_type") or "expense").strip().lower() == "income"
    )
    feed_categories = {"feed", "aliment", "alimentation", "علف", "أعلاف", "الأعلاف"}
    feed_transactions = sum(
        float(r.get("amount") or 0) for r in transactions
        if str(r.get("tx_type") or "expense").strip().lower() != "income"
        and str(r.get("category") or "").strip().lower() in feed_categories
    )
    milk_revenue = sum(float(r.get("amount_paid") or 0) for r in payments)
    revenue = milk_revenue + tx_income + cost_income
    feed_cost = float(totals["by_category"].get("feed", 0.0)) + feed_transactions
    total_cost = float(totals["total"]) + tx_expense
    profit = revenue - total_cost
    margin_pct = (profit / revenue * 100.0) if revenue > 0 else 0.0
    feed_share_pct = (feed_cost / total_cost * 100.0) if total_cost > 0 else 0.0
    return {
        "revenue": round(revenue, 2),
        "total_cost": round(total_cost, 2),
        "feed_cost": round(feed_cost, 2),
        "transaction_total": round(tx_expense, 2),
        "tx_income": round(tx_income, 2),
        "cost_income": round(cost_income, 2),
        "by_category": {k: round(v, 2) for k, v in totals["by_category"].items()},
        "profit": round(profit, 2),
        "margin_pct": round(margin_pct, 1),
        "feed_share_pct": round(feed_share_pct, 1),
    }


def calculate_profit(
    entities: dict[str, Any],
    intent_meta: dict[str, Any],
    context: dict[str, Any],
) -> tuple[str, dict[str, Any]]:
    """Net profit + margin % for the requested timeframe (today / yesterday / this week / this month)."""
    lang = _detect_lang(context)
    db = context.get("db")
    timeframe = str(entities.get("timeframe") or "today")
    label = _timeframe_label(timeframe, lang)
    if db is None:
        return _render(intent_meta, "no_data", lang, {"timeframe_label": label}), {"status": "no_data"}
    today = _resolve_today(context)
    start, end = _timeframe_range(timeframe, today)
    bd = _profit_breakdown(db, start, end)
    if bd["revenue"] <= 0 and bd["total_cost"] <= 0:
        return _render(intent_meta, "no_data", lang, {"timeframe_label": label}), {
            "status": "no_data", "timeframe": timeframe,
            "start_date": start.isoformat(), "end_date": end.isoformat(),
        }
    data = {
        "status": "ok",
        "timeframe": timeframe,
        "start_date": start.isoformat(),
        "end_date": end.isoformat(),
        "revenue": bd["revenue"],
        "total_cost": bd["total_cost"],
        "profit": bd["profit"],
        "margin_pct": bd["margin_pct"],
        "feed_share_pct": bd["feed_share_pct"],
        "quick_actions": [
            {"label": _lbl("Open Reports", "Ouvrir Rapports", "فتح التقارير", lang), "kind": "nav", "target": "#/reports", "primary": True},
        ],
    }
    return _render(
        intent_meta, "ok", lang,
        {
            "timeframe_label": label,
            "revenue": _fmt_num(bd["revenue"], 2),
            "total_cost": _fmt_num(bd["total_cost"], 2),
            "profit": _fmt_num(bd["profit"], 2),
            "margin_pct": _fmt_num(bd["margin_pct"], 1),
        },
    ), data
