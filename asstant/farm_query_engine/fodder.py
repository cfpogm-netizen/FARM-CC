"""Fodder and ration queries."""
from __future__ import annotations

from datetime import date, timedelta
from typing import Any, Callable

from ._common import (
    _fmt,
    _loc,
    _pack,
    _period_label,
)

def _query_fodder(db: Any, today: date, lang: str, slots: dict[str, Any], win: dict[str, Any]) -> dict[str, Any]:
    op = slots["operation"]
    limit = int(slots["filters"].get("limit") or 10)
    badge = _loc(lang, "مخزون الأعلاف", "Stocks fourragers", "Fodder Stock")
    p_lbl = _period_label(win, lang)

    def _q_rows(sql: str) -> list[dict[str, Any]]:
        try:
            return [dict(r) for r in db.con.execute(sql).fetchall()]
        except Exception:
            return []

    f_feeds = _q_rows("SELECT * FROM fodder_feeds ORDER BY idx")
    f_rations = _q_rows("SELECT * FROM fodder_rations")
    f_groups = _q_rows("SELECT * FROM fodder_cow_groups")
    f_plots = _q_rows("SELECT * FROM fodder_plots")
    f_suppliers = _q_rows("SELECT * FROM fodder_suppliers")
    feeds = db.rows("feeds", "id")

    # Compute daily herd consumption per feed_idx from fodder_rations + fodder_cow_groups (or cows count)
    total_heads = sum(float(g.get("count") or 0) for g in f_groups) or float(db.count("cows") or 1)
    daily_by_idx: dict[int, float] = {}
    for r in f_rations:
        idx = int(r["feed_idx"])
        kg_hd = float(r.get("kg_per_head_day") or 0.0)
        if kg_hd > 0:
            daily_by_idx[idx] = max(daily_by_idx.get(idx, 0.0), kg_hd * total_heads)

    # Map feeds table qty as fallback daily consumption by matching name if fodder_rations has 0
    feed_qty_by_name = {
        str(f.get("name") or "").strip().lower(): float(f.get("qty") or 0.0)
        for f in feeds
        if float(f.get("qty") or 0.0) > 0
    }

    stock_items: list[dict[str, Any]] = []
    if f_feeds:
        for ff in f_feeds:
            idx = int(ff["idx"])
            unit_kg = float(ff.get("kg_per_unit") or 1.0)
            units = float(ff.get("stock_units") or 0.0)
            stock_kg = units * unit_kg
            daily_kg = daily_by_idx.get(idx, 0.0)
            if daily_kg <= 0:
                for cand_name in (ff.get("name"), ff.get("name_fr"), ff.get("name_ar")):
                    key = str(cand_name or "").strip().lower()
                    if key and key in feed_qty_by_name:
                        daily_kg = feed_qty_by_name[key] * total_heads
                        break
            days_left = (stock_kg / daily_kg) if daily_kg > 0 else None
            name = ff.get("name_ar") if lang == "ar" and ff.get("name_ar") else (ff.get("name_fr") or ff.get("name"))
            stock_items.append({
                "name": str(name or f"Feed {idx}"),
                "stock_kg": stock_kg,
                "daily_kg": daily_kg,
                "days_left": days_left,
                "unit": str(ff.get("unit") or "kg"),
                "stock_units": units,
            })
    elif feeds:
        for f in feeds:
            stock_kg = float(f.get("qty") or 0.0) * total_heads
            daily_kg = float(f.get("qty") or 0.0) * total_heads
            days_left = (stock_kg / daily_kg) if daily_kg > 0 else None
            stock_items.append({
                "name": str(f.get("name") or "Feed"),
                "stock_kg": stock_kg,
                "daily_kg": daily_kg,
                "days_left": days_left,
                "unit": "kg",
                "stock_units": stock_kg,
            })

    with_days = [s for s in stock_items if s["days_left"] is not None]
    if op == "bottom":
        stock_items.sort(key=lambda s: (s["days_left"] is None, s["days_left"] or 999999.0))
    elif op == "top":
        stock_items.sort(key=lambda s: -(s["days_left"] or s["stock_kg"]))

    shown = stock_items[:limit]
    min_days_item = min(with_days, key=lambda s: s["days_left"]) if with_days else None
    total_kg = sum(s["stock_kg"] for s in stock_items)
    title = _loc(lang, "مخزون الأعلاف والأيام المتبقية", "Stock d’aliments et jours restants", "Feed Stock & Remaining Days")

    if min_days_item:
        reply = _loc(
            lang,
            f"مخزون الأعلاف: إجمالي {_fmt(total_kg, 0)} كغ عبر {len(stock_items)} مادة. أقل مدة كفاية هي «{min_days_item['name']}» ({_fmt(min_days_item['days_left'], 0)} يوم متبقي).",
            f"Stocks d’aliments : {_fmt(total_kg, 0)} kg sur {len(stock_items)} aliment(s). Le stock le plus court est « {min_days_item['name']} » ({_fmt(min_days_item['days_left'], 0)} jours restants).",
            f"Feed stock: {_fmt(total_kg, 0)} kg across {len(stock_items)} feed(s). Shortest remaining stock is '{min_days_item['name']}' ({_fmt(min_days_item['days_left'], 0)} days remaining).",
        )
    elif stock_items:
        reply = _loc(
            lang,
            f"مخزون الأعلاف: إجمالي {_fmt(total_kg, 0)} كغ عبر {len(stock_items)} مادة (أضف حصة يومية لحساب الأيام المتبقية).",
            f"Stocks d’aliments : {_fmt(total_kg, 0)} kg sur {len(stock_items)} aliment(s).",
            f"Feed stock: {_fmt(total_kg, 0)} kg across {len(stock_items)} feed(s).",
        )
    else:
        reply = _loc(lang, "لا توجد بيانات مخزون أعلاف مسجلة.", "Aucun stock d’aliments enregistré.", "No feed stock recorded.")

    rows = [
        [
            s["name"],
            f"{_fmt(s['stock_kg'], 0)} kg",
            f"{_fmt(s['daily_kg'], 1)} kg/j" if s["daily_kg"] > 0 else "—",
            f"{_fmt(s['days_left'], 0)} j" if s["days_left"] is not None else "—",
        ]
        for s in shown
    ]
    tbl = {
        "title": title,
        "columns": [_loc(lang, "المادة", "Aliment", "Feed"), _loc(lang, "المخزون", "Stock", "Stock"), _loc(lang, "الاستهلاك/يوم", "Conso./j", "Daily use"), _loc(lang, "الأيام المتبقية", "Jours restants", "Days left")],
        "rows": rows,
    }
    chart_items = [
        {"label": s["name"][:14], "values": [round(s["days_left"] if s["days_left"] is not None else s["stock_kg"], 1)]}
        for s in shown[:8]
    ]
    chart = {
        "kind": "bars", "title": title,
        "subtitle": _loc(lang, "أيام متبقية", "Jours restants", "Days remaining") if with_days else "kg",
        "unit": "j" if with_days else "kg",
        "colors": ["#4c9a3a"],
        "items": chart_items,
    } if chart_items else None
    fields = [
        {"label": _loc(lang, "إجمالي المخزون", "Stock total", "Total stock"), "value": f"{_fmt(total_kg, 0)} kg"},
        {"label": _loc(lang, "أقل مدة كفاية", "Autonomie min.", "Min days left"), "value": f"{_fmt(min_days_item['days_left'], 0)} j" if min_days_item else "—"},
        {"label": _loc(lang, "القطع المزروعة", "Parcelles", "Plots"), "value": str(len(f_plots))},
        {"label": _loc(lang, "الموردون", "Fournisseurs", "Suppliers"), "value": str(len(f_suppliers))},
    ]
    return _pack(
        reply=reply, domain="fodder", operation=op, lang=lang, win=win,
        card={"badge": badge, "title": title, "subtitle": p_lbl, "summary": reply, "fields": fields},
        chart=chart, tables=[tbl] if rows else [],
        quick_actions=[
            {"label": _loc(lang, "فتح مخزون الأعلاف", "Ouvrir Stocks", "Open Fodder"), "kind": "nav", "target": "#/fodder", "primary": True},
            {"label": _loc(lang, "أقل مخزون متبقي", "Stock le plus bas", "Lowest stock"), "kind": "ask", "target": _loc(lang, "أقل مخزون أعلاف متبقي", "Quel aliment a le stock le plus bas ?", "Which feed has the lowest remaining days?")},
        ],
        slots=slots,
    )


def _query_ration(db: Any, today: date, lang: str, slots: dict[str, Any], win: dict[str, Any]) -> dict[str, Any]:
    op = slots["operation"]
    badge = _loc(lang, "التغذية والعليقة", "Rationnement", "Ration & Feeds")
    p_lbl = _period_label(win, lang)

    groups = db.rows("cow_groups", "id")
    feeds = db.rows("feeds", "id")
    rations = db.rows("rations", "date DESC, id DESC")
    latest_items: list[dict[str, Any]] = []
    if rations:
        rid = rations[0]["id"]
        rows = db.con.execute(
            "SELECT ri.kg_as_fed, f.name, f.price "
            "FROM ration_items ri JOIN feeds f ON f.id = ri.feed_id WHERE ri.ration_id = ?",
            (rid,),
        ).fetchall()
        for r in rows:
            name = r["name"]
            price = float(r["price"] or 0.0)
            kg = float(r["kg_as_fed"] or 0.0)
            latest_items.append({"name": str(name), "kg": kg, "cost": kg * price})

    title = _loc(lang, "حالة العليقة والأعلاف", "État du rationnement", "Ration & Feed Summary")
    tot_kg = sum(x["kg"] for x in latest_items)
    tot_cost = sum(x["cost"] for x in latest_items)
    if latest_items:
        reply = _loc(
            lang,
            f"آخر عليقة محفوظة ({rations[0].get('group_name') or '—'}): {_fmt(tot_kg)} كغ/بقرة/يوم بتكلفة {_fmt(tot_cost, 0)} دج، عبر {len(latest_items)} مكونات.",
            f"Dernière ration enregistrée ({rations[0].get('group_name') or '—'}) : {_fmt(tot_kg)} kg/vache/j pour {_fmt(tot_cost, 0)} DA ({len(latest_items)} aliments).",
            f"Latest saved ration ({rations[0].get('group_name') or '—'}): {_fmt(tot_kg)} kg/cow/day at {_fmt(tot_cost, 0)} DA across {len(latest_items)} feeds.",
        )
    else:
        reply = _loc(
            lang,
            f"يوجد {len(feeds)} مادة علفية مهيأة و{len(groups)} مجموعة أبقار في قاعدة البيانات.",
            f"{len(feeds)} aliment(s) configuré(s) et {len(groups)} groupe(s) de vaches dans la base.",
            f"{len(feeds)} feed(s) and {len(groups)} cow group(s) configured in the database.",
        )

    rows_tbl = [[x["name"], f"{_fmt(x['kg'])} kg", f"{_fmt(x['cost'], 0)} DA"] for x in latest_items] or [
        [str(f.get("name") or ""), f"{_fmt(f.get('qty') or 0)} kg", f"{_fmt(f.get('price') or 0, 0)} DA/kg"]
        for f in feeds[:12]
    ]
    tbl = {
        "title": title,
        "columns": [_loc(lang, "المادة", "Aliment", "Feed"), _loc(lang, "الكمية", "Quantité", "Qty"), _loc(lang, "التكلفة", "Coût", "Cost")],
        "rows": rows_tbl,
    }
    chart = {
        "kind": "bars", "title": title, "subtitle": p_lbl, "unit": "kg", "colors": ["#4c9a3a"],
        "items": [{"label": r[0][:14], "values": [float(str(r[1]).split()[0].replace(" ", ""))]} for r in rows_tbl[:8]] if rows_tbl else [],
    } if rows_tbl and op in {"trend", "compare", "top"} else None
    fields = [
        {"label": _loc(lang, "المجموعات", "Groupes", "Groups"), "value": str(len(groups))},
        {"label": _loc(lang, "الأعلاف", "Aliments", "Feeds"), "value": str(len(feeds))},
        {"label": _loc(lang, "تكلفة العليقة", "Coût ration", "Ration cost"), "value": f"{_fmt(tot_cost, 0)} DA" if latest_items else "—"},
    ]
    return _pack(
        reply=reply, domain="ration", operation=op, lang=lang, win=win,
        card={"badge": badge, "title": title, "subtitle": p_lbl, "summary": reply, "fields": fields},
        chart=chart, tables=[tbl] if rows_tbl else [],
        quick_actions=[
            {"label": _loc(lang, "فتح التغذية", "Ouvrir Rationnement", "Open Ration"), "kind": "nav", "target": "#/ration", "primary": True},
            {"label": _loc(lang, "مخزون الأعلاف", "Stocks d’aliments", "Feed stock"), "kind": "ask", "target": _loc(lang, "كم يوم يكفي مخزون الأعلاف؟", "Combien de jours reste-t-il de stock ?", "How many days of feed stock remain?")},
        ],
        slots=slots,
    )
