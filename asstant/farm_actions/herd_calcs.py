"""Reproduction, growth, cost, herd and milk calculators."""
from __future__ import annotations

from datetime import date, timedelta
from statistics import mean
from typing import Any, Callable

from ._common import (
    L,
    _detect_lang,
    _fmt_num,
    _html_table,
    _lbl,
    _render,
    _resolve_today,
)
from ._labels import (
    _cost_category_label,
    _kind_label,
)
from ._herd_metrics import (
    _count_repro_events,
    _filter_animals_by_days,
    _growth_series,
    _repro_period,
)

def calc_repro_kpis(
    entities: dict[str, Any],
    intent_meta: dict[str, Any],
    context: dict[str, Any],
) -> tuple[str, dict[str, Any]]:
    """Calculate reproduction KPIs with the app's reproduction service."""
    lang = _detect_lang(context)
    db = context.get("db")
    if db is None:
        return _render(intent_meta, "no_data", lang, {}), {"status": "no_data"}
    animals = db.repro_animals()
    if not animals:
        return _render(intent_meta, "no_data", lang, {}), {"status": "no_data"}
    today = _resolve_today(context)
    period_type, period_label, days_filter = _repro_period(entities, context, lang, today)
    scoped = _filter_animals_by_days(animals, today - timedelta(days=days_filter)) if days_filter else animals
    from services import repro as repro_service
    first_rate = float(repro_service.first_service_conception_rate(scoped, period_type, today) or 0)
    overall_rate = float(repro_service.overall_conception_rate(scoped, period_type, today) or 0)
    ai_per = float(repro_service.ai_per_conception(scoped, period_type, today) or 0)
    pregnancy_rate = float(repro_service.herd_pregnancy_rate(scoped, period_type, today) or 0)
    calvings = _count_repro_events(scoped, {"calving"}, period_type, today, days_filter)
    if not any((first_rate, overall_rate, ai_per, pregnancy_rate, calvings)):
        return _render(intent_meta, "no_data", lang, {}), {"status": "no_data"}
    herd = L.herd_stats(
        db.rows("cows"), db.rows("calves"), db.rows("heifers"), today, db.settings()
    )
    calving_interval = herd.get("avg_ivv")
    first_ai_delay = herd.get("avg_vi1")
    data = {
        "status": "ok",
        "period": period_label,
        "first_service_conception_rate": round(first_rate, 1),
        "overall_conception_rate": round(overall_rate, 1),
        "ai_per_conception": round(ai_per, 2),
        "herd_pregnancy_rate": round(pregnancy_rate, 1),
        "calvings": calvings,
        "avg_calving_interval": (round(float(calving_interval), 1)
                                 if calving_interval is not None else None),
        "avg_calving_to_first_ai": (round(float(first_ai_delay), 1)
                                    if first_ai_delay is not None else None),
        "quick_actions": [
            {"label": _lbl("Open Reproduction", "Ouvrir Reproduction", "فتح التكاثر", lang), "kind": "nav", "target": "#/repro"},
        ],
    }
    return _render(
        intent_meta, "ok", lang,
        {
            "period": period_label,
            "first_rate": _fmt_num(first_rate, 1),
            "overall_rate": _fmt_num(overall_rate, 1),
            "ai_per_conception": _fmt_num(ai_per, 2),
            "pregnancy_rate": _fmt_num(pregnancy_rate, 1),
            "calvings": calvings,
            "calving_interval": _fmt_num(calving_interval, 0),
            "first_ai_delay": _fmt_num(first_ai_delay, 0),
        },
    ), data


def calc_growth_performance(
    entities: dict[str, Any],
    intent_meta: dict[str, Any],
    context: dict[str, Any],
) -> tuple[str, dict[str, Any]]:
    """Calculate average daily gain (GMQ) by category and flag animals below target."""
    lang = _detect_lang(context)
    db = context.get("db")
    if db is None:
        return _render(intent_meta, "no_data", lang, {}), {"status": "no_data"}
    series, targets = _growth_series(db)
    if not series:
        return _render(intent_meta, "no_data", lang, {}), {"status": "no_data"}
    averages: dict[str, list[float]] = {}
    for item in series:
        averages.setdefault(item["category"], []).append(float(item["gmq"]))
    growth_lines = []
    below_total = 0
    for category, values in sorted(averages.items()):
        average = mean(values)
        target = (targets.get(category) or {}).get("min_gmq_g_day")
        below = sum(1 for value in values if target is not None and value < target)
        below_total += below
        count = len(values)
        animal_word = _lbl(
            "animal" if count == 1 else "animals",
            "animal" if count == 1 else "animaux",
            "حيوان" if count == 1 else "حيوانات",
            lang,
        )
        growth_lines.append(
            f"• {category}: {_fmt_num(average, 0)} g/day "
            f"({_lbl('target', 'objectif', 'الهدف', lang)} {_fmt_num(target, 0)}) — "
            f"{count} {animal_word}, "
            f"{below} {_lbl('below target', 'sous objectif', 'تحت الهدف', lang)}"
        )
    title = _lbl("Growth performance (GMQ)", "Performances de croissance (GMQ)", "أداء النمو (GMQ)", lang)
    rows = [
        [
            item.get("number") or f"#{item.get('id')}",
            _kind_label(item.get("kind"), lang),
            item.get("category"),
            _fmt_num(item.get("gmq"), 0),
            _fmt_num(item.get("target"), 0),
            _lbl("Below", "Sous objectif", "تحت الهدف", lang) if item.get("below") else _lbl("OK", "OK", "مطابق", lang),
        ]
        for item in sorted(series, key=lambda row: (row.get("category") or "", row.get("number") or ""))[:40]
    ]
    data = {
        "status": "ok",
        "series": series,
        "averages": [
            {"category": category, "gmq": round(mean(values), 1),
             "target": (targets.get(category) or {}).get("min_gmq_g_day"),
             "count": len(values),
             "below": sum(1 for value in values if (targets.get(category) or {}).get("min_gmq_g_day") is not None and value < (targets.get(category) or {}).get("min_gmq_g_day"))}
            for category, values in sorted(averages.items())
        ],
        "below_count": below_total,
        "print_doc": {
            "title": title,
            "subtitle": _lbl("Latest GMQ per animal", "Dernier GMQ par animal", "آخر GMQ لكل حيوان", lang),
            "body_html": _html_table(
                [
                    _lbl("Animal", "Animal", "الحيوان", lang),
                    _lbl("Kind", "Type", "النوع", lang),
                    _lbl("Category", "Catégorie", "الفئة", lang),
                    _lbl("GMQ (g/day)", "GMQ (g/j)", "GMQ (غ/يوم)", lang),
                    _lbl("Target", "Objectif", "الهدف", lang),
                    _lbl("Status", "Statut", "الحالة", lang),
                ],
                rows,
                _lbl("No growth data.", "Aucune donnée de croissance.", "لا توجد بيانات نمو.", lang),
            ),
            "landscape": False,
        },
        "chart": {
            "kind": "bars",
            "title": title,
            "subtitle": _lbl("Average GMQ by category", "GMQ moyen par catégorie", "متوسط GMQ حسب الفئة", lang),
            "unit": "g/day",
            "items": [
                {"label": category, "values": [round(mean(values), 0)]}
                for category, values in sorted(averages.items())
            ],
        },
        "quick_actions": [
            {"label": _lbl("Print growth", "Imprimer la croissance", "طباعة النمو", lang), "kind": "print", "primary": True},
            {"label": _lbl("Open Growth", "Ouvrir Croissance", "فتح النمو", lang), "kind": "nav", "target": "#/growth"},
        ],
    }
    return _render(
        intent_meta, "ok", lang,
        {"growth_lines": "\n".join(growth_lines), "below_count": below_total},
    ), data


def calc_cost_margin(
    entities: dict[str, Any],
    intent_meta: dict[str, Any],
    context: dict[str, Any],
) -> tuple[str, dict[str, Any]]:
    """Calculate costs, cost per litre/cow/day, revenue and gross margin."""
    lang = _detect_lang(context)
    db = context.get("db")
    if db is None:
        return _render(intent_meta, "no_data", lang, {}), {"status": "no_data"}
    today = _resolve_today(context)
    days = int(entities.get("days") or (7 if entities.get("period") == "weekly" else 30))
    days = max(1, min(days, 3650))
    since = (today - timedelta(days=days - 1)).isoformat()
    cost_rows = [row for row in db.rows("costs", "date") if str(row.get("date") or "") >= since]
    transactions = [row for row in db.rows("transactions", "day") if str(row.get("day") or "") >= since]
    payments = [row for row in db.rows("milk_center_payments", "day") if str(row.get("day") or "") >= since]
    milk_rows = db.con.execute(
        "SELECT day, delivered, calves_milk, self_milk FROM milk WHERE day >= ? ORDER BY day",
        (since,),
    ).fetchall()
    litres = sum(
        float(row["delivered"] or 0) + float(row["calves_milk"] or 0) + float(row["self_milk"] or 0)
        for row in milk_rows
    )
    milk_revenue = sum(float(row.get("amount_paid") or 0) for row in payments)
    from services import costs as costs_service
    totals = costs_service.cost_totals(cost_rows)
    tx_income = sum(
        float(row.get("amount") or 0) for row in transactions
        if str(row.get("tx_type") or "expense").strip().lower() == "income"
    )
    transaction_total = sum(
        float(row.get("amount") or 0) for row in transactions
        if str(row.get("tx_type") or "expense").strip().lower() != "income"
    )
    cost_income = sum(
        float(row.get("amount") or 0) for row in cost_rows
        if str(row.get("tx_type") or "expense").strip().lower() == "income"
    )
    revenue = milk_revenue + tx_income + cost_income
    feed_categories = {"feed", "aliment", "alimentation", "علف", "أعلاف", "الأعلاف"}
    feed_transactions = sum(
        float(row.get("amount") or 0) for row in transactions
        if str(row.get("tx_type") or "expense").strip().lower() != "income"
        and str(row.get("category") or "").strip().lower() in feed_categories
    )
    feed_cost = float(totals["by_category"].get("feed", 0.0)) + feed_transactions
    total_cost = float(totals["total"]) + transaction_total
    if total_cost <= 0 and revenue <= 0 and not milk_rows and not payments:
        return _render(intent_meta, "no_data", lang, {}), {"status": "no_data"}
    cfg = db.settings()
    head_count = len(db.rows("cows"))
    milk_price = float(cfg.get("milk_price") or 0)
    if milk_price <= 0 and litres > 0:
        milk_price = revenue / litres
    kpis = costs_service.cost_kpis(
        cost_rows,
        litres=litres,
        head_count=head_count,
        days=days,
        milk_price=milk_price,
        feed_cost=feed_cost,
        total_cost=total_cost,
    )
    kpis["revenue"] = round(revenue, 2)
    kpis["margin"] = round(revenue - total_cost, 2)
    kpis["litres"] = round(litres, 1)
    kpis["days"] = days
    title = _lbl("Cost & margin analysis", "Analyse des coûts et marges", "تحليل التكاليف والهامش", lang)
    category_rows = [
        [_cost_category_label(category, lang), _fmt_num(value, 2)]
        for category, value in sorted(totals["by_category"].items())
    ]
    category_rows.extend([
        [_lbl("Transactions", "Transactions", "المعاملات", lang), _fmt_num(transaction_total, 2)],
        [_lbl("Total cost", "Coût total", "التكلفة الإجمالية", lang), _fmt_num(total_cost, 2)],
        [_lbl("Revenue", "Recettes", "المداخيل", lang), _fmt_num(revenue, 2)],
        [_lbl("Gross margin", "Marge brute", "الهامش الإجمالي", lang), _fmt_num(revenue - total_cost, 2)],
    ])
    data = {
        "status": "ok",
        "days": days,
        "start_date": since,
        "end_date": today.isoformat(),
        "kpis": kpis,
        "print_doc": {
            "title": title,
            "subtitle": f"{since} → {today.isoformat()}",
            "body_html": _html_table(
                [_lbl("Category", "Catégorie", "الفئة", lang), _lbl("Amount (DA)", "Montant (DA)", "المبلغ (دج)", lang)],
                category_rows,
                "—",
            ),
            "landscape": False,
        },
        "quick_actions": [
            {"label": _lbl("Print analysis", "Imprimer l’analyse", "طباعة التحليل", lang), "kind": "print", "primary": True},
            {"label": _lbl("Open Costs", "Ouvrir Coûts", "فتح التكاليف", lang), "kind": "nav", "target": "#/costs"},
        ],
    }
    return _render(
        intent_meta, "ok", lang,
        {
            "days": days,
            "total_cost": _fmt_num(total_cost, 2),
            "feed_cost": _fmt_num(feed_cost, 2),
            "feed_share": _fmt_num(kpis.get("feed_share"), 1),
            "per_litre": _fmt_num(kpis.get("per_litre"), 3),
            "per_cow_day": _fmt_num(kpis.get("total_per_cow_day"), 2),
            "revenue": _fmt_num(revenue, 2),
            "margin": _fmt_num(revenue - total_cost, 2),
        },
    ), data


def calc_herd_summary(
    entities: dict[str, Any],
    intent_meta: dict[str, Any],
    context: dict[str, Any],
) -> tuple[str, dict[str, Any]]:
    """Calculate herd composition and the main reproduction/activity counters."""
    lang = _detect_lang(context)
    db = context.get("db")
    if db is None:
        return _render(intent_meta, "no_data", lang, {}), {"status": "no_data"}
    today = _resolve_today(context)
    cfg = db.settings()
    raw_cows = db.rows("cows")
    raw_heifers = db.rows("heifers")
    raw_calves = db.rows("calves")
    stats = L.herd_stats(raw_cows, raw_calves, raw_heifers, today, cfg)
    pregnant = sum(1 for cow in raw_cows if cow.get("iaf"))
    dry = sum(
        1 for cow in raw_cows
        if cow.get("dry_date") and (L._d(cow, "dry_date") or today) <= today and not cow.get("iaf")
    )
    data = {
        "status": "ok",
        "date": today.isoformat(),
        "cows": stats.get("n_cows", 0),
        "heifers": stats.get("n_heifers", 0),
        "calves": stats.get("n_calves", 0),
        "female_calves": stats.get("n_calves_f", 0),
        "male_calves": stats.get("n_calves_m", 0),
        "pregnant": pregnant,
        "dry": dry,
        "calving_alerts": len(stats.get("alert_calving") or []),
        "avg_days_since_calving": stats.get("avg_days_since_calving"),
        "mentioned_counts": {
            "cows": stats.get("n_cows", 0),
            "heifers": stats.get("n_heifers", 0),
            "calves": stats.get("n_calves", 0),
            "pregnant": pregnant,
            "dry": dry,
        },
        "quick_actions": [
            {"label": _lbl("Cows Table", "Tableau des vaches", "جدول الأبقار", lang), "kind": "ask", "target": _lbl("Show cows table", "Tableau des vaches", "جدول الأبقار", lang), "primary": True},
            {"label": _lbl("Open Herd", "Ouvrir Troupeau", "فتح القطيع", lang), "kind": "nav", "target": "#/herd"},
        ],
    }
    return _render(
        intent_meta, "ok", lang,
        {
            "date": today.isoformat(),
            "cows": data["cows"],
            "heifers": data["heifers"],
            "calves": data["calves"],
            "female": data["female_calves"],
            "male": data["male_calves"],
            "pregnant": pregnant,
            "dry": dry,
            "calving_alerts": data["calving_alerts"],
            "avg_days": _fmt_num(data["avg_days_since_calving"], 0),
        },
    ), data


def calc_milk_production(
    entities: dict[str, Any],
    intent_meta: dict[str, Any],
    context: dict[str, Any],
) -> tuple[str, dict[str, Any]]:
    """Calculate total milk production and average yield for a period."""
    lang = _detect_lang(context)
    db = context.get("db")
    if db is None:
        return _render(intent_meta, "no_data", lang, {}), {"status": "no_data"}
    today = _resolve_today(context)
    days = int(entities.get("days") or (7 if entities.get("period") == "weekly" else 30))
    days = max(1, min(days, 3650))
    since = (today - timedelta(days=days - 1)).isoformat()
    rows = list(db.con.execute(
        "SELECT day, lactating, delivered, calves_milk, self_milk FROM milk "
        "WHERE day BETWEEN ? AND ? ORDER BY day",
        (since, today.isoformat()),
    ).fetchall())
    if not rows:
        rows = list(reversed(db.con.execute(
            "SELECT day, lactating, delivered, calves_milk, self_milk FROM milk ORDER BY day DESC LIMIT ?",
            (days,),
        ).fetchall()))
    if not rows:
        return _render(intent_meta, "no_data", lang, {}), {"status": "no_data"}
    delivered = sum(float(row["delivered"] or 0) for row in rows)
    calves = sum(float(row["calves_milk"] or 0) for row in rows)
    self_milk = sum(float(row["self_milk"] or 0) for row in rows)
    total = delivered + calves + self_milk
    per_cow_values = [
        total_row / float(row["lactating"])
        for row in rows
        for total_row in [float(row["delivered"] or 0) + float(row["calves_milk"] or 0) + float(row["self_milk"] or 0)]
        if float(row["lactating"] or 0) > 0
    ]
    per_cow = mean(per_cow_values) if per_cow_values else 0.0
    last = rows[-1]
    start = str(rows[0]["day"])
    end = str(rows[-1]["day"])
    data = {
        "status": "ok",
        "days": days,
        "start_date": start,
        "end_date": end,
        "records_count": len(rows),
        "total": round(total, 1),
        "delivered": round(delivered, 1),
        "calves": round(calves, 1),
        "self_milk": round(self_milk, 1),
        "per_cow": round(per_cow, 2),
        "lactating": int(float(last["lactating"] or 0)),
        "chart": {
            "kind": "line",
            "title": _lbl("Milk production", "Production de lait", "إنتاج الحليب", lang),
            "subtitle": f"{start} → {end}",
            "unit": "L",
            "color": "#2c74a7",
            "points": [
                {
                    "label": str(row["day"])[5:],
                    "day": str(row["day"]),
                    "value": round(float(row["delivered"] or 0) + float(row["calves_milk"] or 0) + float(row["self_milk"] or 0), 1),
                }
                for row in rows
            ],
        },
        "quick_actions": [
            {"label": _lbl("Open Milk", "Ouvrir Lait", "فتح الحليب", lang), "kind": "nav", "target": "#/milk"},
        ],
    }
    return _render(
        intent_meta, "ok", lang,
        {
            "days": days,
            "start": start,
            "end": end,
            "total": _fmt_num(total, 1),
            "delivered": _fmt_num(delivered, 1),
            "calves": _fmt_num(calves, 1),
            "self": _fmt_num(self_milk, 1),
            "per_cow": _fmt_num(per_cow, 2),
            "lactating": data["lactating"],
        },
    ), data
