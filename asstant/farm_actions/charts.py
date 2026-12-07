"""Milk chart handler."""
from __future__ import annotations

from datetime import date, timedelta
from statistics import mean
from typing import Any, Callable

from ._common import (
    _detect_lang,
    _find_cow_row,
    _html_table,
    _lbl,
    _render,
    _resolve_today,
)

def generate_milk_chart(
    entities: dict[str, Any],
    intent_meta: dict[str, Any],
    context: dict[str, Any],
) -> tuple[str, dict[str, Any]]:
    """Build an inline interactive SVG milk chart + printable chart document for a cow, target day, or period."""
    lang = _detect_lang(context)
    today = _resolve_today(context)
    db = context.get("db")
    cow_id = entities.get("cow_id")
    target_date = entities.get("target_date")
    days = int(entities.get("days") or (30 if entities.get("period") == "monthly" else 14))
    days = max(1, min(days, 365))

    # ------------------------------------------------------------------
    # TODO (Custom DB Hook): Wire your ORM milk series query if db is None.
    # ------------------------------------------------------------------
    if db is None:
        target = cow_id or target_date or _lbl("herd", "troupeau", "القطيع", lang)
        return _render(intent_meta, "no_data", lang, {"target": target}), {"chart": None}

    # Case 1: Target cow chart
    if cow_id:
        cow_row = _find_cow_row(db, cow_id)
        cow_num = cow_row["number"] if cow_row else str(cow_id)
        since = (today - timedelta(days=days)).isoformat()
        rows = db.con.execute(
            "SELECT day, liters FROM cow_milk WHERE LOWER(cow_number)=LOWER(?) AND day>=? ORDER BY day ASC",
            (cow_num, since),
        ).fetchall()
        if not rows:
            rows = list(reversed(db.con.execute(
                "SELECT day, liters FROM cow_milk WHERE LOWER(cow_number)=LOWER(?) ORDER BY day DESC LIMIT ?",
                (cow_num, min(days, 30)),
            ).fetchall()))
        if not rows:
            return _render(intent_meta, "no_data", lang, {"target": cow_num}), {
                "cow_id": cow_num,
                "quick_actions": [{"label": _lbl("Open Milk Page", "Ouvrir Lait", "فتح صفحة الحليب", lang), "kind": "nav", "target": "#/milk"}],
            }

        pts = [{"label": str(r["day"])[5:], "day": str(r["day"]), "value": round(float(r["liters"]), 2)}
               for r in rows if r["liters"] is not None]
        avg_l = round(mean(p["value"] for p in pts), 2)
        title = _lbl(f"Milk Chart — Cow {cow_num}", f"Graphique lait — Vache {cow_num}", f"مخطط الحليب — البقرة {cow_num}", lang)
        subtitle = _lbl(f"{len(pts)} milkings · Avg {avg_l} L/d", f"{len(pts)} relevés · Moy. {avg_l} L/j", f"{len(pts)} قياسات · المتوسط {avg_l} ل/يوم", lang)
        chart_spec = {
            "kind": "line",
            "title": title,
            "subtitle": subtitle,
            "unit": "L",
            "color": "#2c74a7",
            "points": pts,
        }
        table_html = _html_table(
            [_lbl("Date", "Date", "التاريخ", lang), _lbl("Milk (L)", "Lait (L)", "الحليب (ل)", lang)],
            [[p["day"], p["value"]] for p in pts],
            _lbl("No data", "Aucune donnée", "لا بيانات", lang),
        )
        print_doc = {
            "title": title,
            "subtitle": subtitle,
            "body_html": f'{{CHART_SVG}}{table_html}',
            "chart": chart_spec,
            "landscape": False,
        }
        quick_actions = [
            {"label": _lbl("Print Chart", "Imprimer le graphique", "طباعة المخطط", lang), "kind": "print", "primary": True},
        ]
        if cow_row:
            quick_actions.append({
                "label": _lbl(f"Open Cow {cow_num}", f"Fiche vache {cow_num}", f"بطاقة البقرة {cow_num}", lang),
                "kind": "nav",
                "target": f"#/animal/cow/{cow_row['id']}",
            })
        data = {
            "scope": "cow",
            "cow_id": cow_num,
            "records_count": len(pts),
            "avg_liters": avg_l,
            "chart": chart_spec,
            "print_doc": print_doc,
            "auto_print": bool(entities.get("wants_print")),
            "quick_actions": quick_actions,
        }
        return _render(intent_meta, "cow_ok", lang, data), data

    # Case 2: Specific target date chart (bars across cows recorded that day + herd breakdown)
    if target_date:
        cow_day_rows = db.con.execute(
            "SELECT cow_number, liters FROM cow_milk WHERE day=? ORDER BY liters DESC LIMIT 12",
            (target_date,),
        ).fetchall()
        herd_day = db.con.execute(
            "SELECT day, lactating, delivered, calves_milk, self_milk FROM milk WHERE day=?",
            (target_date,),
        ).fetchone()
        if not cow_day_rows and not herd_day:
            return _render(intent_meta, "no_data", lang, {"target": target_date}), {
                "target_date": target_date,
                "quick_actions": [{"label": _lbl("Open Milk Page", "Ouvrir Lait", "فتح صفحة الحليب", lang), "kind": "nav", "target": "#/milk"}],
            }

        title = _lbl(f"Milk Production — {target_date}", f"Production laitière — {target_date}", f"إنتاج الحليب — {target_date}", lang)
        if cow_day_rows:
            items = [{"label": str(r["cow_number"]), "values": [round(float(r["liters"]), 1)]} for r in cow_day_rows]
            day_total = round(sum(float(r["liters"]) for r in cow_day_rows), 1)
            table_rows = [[r["cow_number"], round(float(r["liters"]), 1)] for r in cow_day_rows]
            headers = [_lbl("Cow", "Vache", "البقرة", lang), _lbl("Liters (L)", "Litres (L)", "اللترات (ل)", lang)]
        else:
            deliv = float(herd_day["delivered"] or 0)
            calves_m = float(herd_day["calves_milk"] or 0)
            self_m = float(herd_day["self_milk"] or 0)
            items = [
                {"label": _lbl("Delivered", "Livré", "المسلّم", lang), "values": [round(deliv, 1)]},
                {"label": _lbl("Calves", "Veaux", "العجول", lang), "values": [round(calves_m, 1)]},
                {"label": _lbl("Self", "Autocons.", "الاستهلاك", lang), "values": [round(self_m, 1)]},
            ]
            day_total = round(deliv + calves_m + self_m, 1)
            table_rows = [[it["label"], it["values"][0]] for it in items]
            headers = [_lbl("Category", "Catégorie", "الفئة", lang), _lbl("Liters (L)", "Litres (L)", "اللترات (ل)", lang)]

        herd_total = round(
            float(herd_day["delivered"] or 0) + float(herd_day["calves_milk"] or 0) + float(herd_day["self_milk"] or 0), 1
        ) if herd_day else day_total
        subtitle = _lbl(f"Total: {herd_total} L", f"Total : {herd_total} L", f"الإجمالي: {herd_total} ل", lang)
        chart_spec = {
            "kind": "bars",
            "title": title,
            "subtitle": subtitle,
            "unit": "L",
            "colors": ["#4c9a3a"],
            "items": items,
        }
        print_doc = {
            "title": title,
            "subtitle": subtitle,
            "body_html": "{CHART_SVG}" + _html_table(headers, table_rows, _lbl("No data", "Aucune donnée", "لا بيانات", lang)),
            "chart": chart_spec,
            "landscape": False,
        }
        data = {
            "scope": "day",
            "target_date": target_date,
            "records_count": len(cow_day_rows) or (1 if herd_day else 0),
            "day_total": day_total,
            "herd_total": herd_total,
            "chart": chart_spec,
            "print_doc": print_doc,
            "auto_print": bool(entities.get("wants_print")),
            "quick_actions": [
                {"label": _lbl("Print Chart", "Imprimer le graphique", "طباعة المخطط", lang), "kind": "print", "primary": True},
                {"label": _lbl("Open Milk Page", "Ouvrir Lait", "فتح صفحة الحليب", lang), "kind": "nav", "target": "#/milk"},
            ],
        }
        return _render(intent_meta, "day_ok", lang, data), data

    # Case 3: Herd daily line chart over last X days
    since = (today - timedelta(days=days)).isoformat()
    milk_rows = db.con.execute(
        "SELECT day, lactating, delivered, calves_milk, self_milk FROM milk WHERE day>=? ORDER BY day ASC",
        (since,),
    ).fetchall()
    if not milk_rows:
        milk_rows = list(reversed(db.con.execute(
            "SELECT day, lactating, delivered, calves_milk, self_milk FROM milk ORDER BY day DESC LIMIT ?",
            (days,),
        ).fetchall()))
    if not milk_rows:
        return _render(intent_meta, "no_data", lang, {"target": _lbl("herd", "troupeau", "القطيع", lang)}), {
            "days": days,
            "quick_actions": [{"label": _lbl("Open Milk Page", "Ouvrir Lait", "فتح صفحة الحليب", lang), "kind": "nav", "target": "#/milk"}],
        }

    pts = []
    table_rows = []
    for r in milk_rows:
        deliv = float(r["delivered"] or 0)
        calves_m = float(r["calves_milk"] or 0)
        self_m = float(r["self_milk"] or 0)
        tot = round(deliv + calves_m + self_m, 1)
        pts.append({"label": str(r["day"])[5:], "day": str(r["day"]), "value": tot})
        table_rows.append([r["day"], int(r["lactating"] or 0), deliv, calves_m, self_m, tot])

    avg_total = round(mean(p["value"] for p in pts), 1)
    title = _lbl(f"Herd Milk Production ({days}d)", f"Production laitière ({days} j)", f"إنتاج حليب القطيع ({days} يومًا)", lang)
    subtitle = _lbl(f"{len(pts)} days · Avg {avg_total} L/day", f"{len(pts)} jours · Moy. {avg_total} L/j", f"{len(pts)} أيام · المتوسط {avg_total} ل/يوم", lang)
    chart_spec = {
        "kind": "line",
        "title": title,
        "subtitle": subtitle,
        "unit": "L",
        "color": "#4c9a3a",
        "points": pts,
    }
    table_html = _html_table(
        [
            _lbl("Date", "Date", "التاريخ", lang),
            _lbl("Lactating", "Solution/Lact.", "الحلوب", lang) if lang == "fr" else _lbl("Lactating", "En lactation", "الحلوب", lang),
            _lbl("Delivered (L)", "Livré (L)", "المسلّم (ل)", lang),
            _lbl("Calves (L)", "Veaux (L)", "العجول (ل)", lang),
            _lbl("Self (L)", "Autocons. (L)", "الذاتي (ل)", lang),
            _lbl("Total (L)", "Total (L)", "الإجمالي (ل)", lang),
        ],
        table_rows,
        _lbl("No data", "Aucune donnée", "لا بيانات", lang),
    )
    print_doc = {
        "title": title,
        "subtitle": subtitle,
        "body_html": "{CHART_SVG}" + table_html,
        "chart": chart_spec,
        "landscape": False,
    }
    data = {
        "scope": "herd",
        "days": days,
        "records_count": len(pts),
        "avg_total": avg_total,
        "chart": chart_spec,
        "print_doc": print_doc,
        "auto_print": bool(entities.get("wants_print")),
        "quick_actions": [
            {"label": _lbl("Print Chart", "Imprimer le graphique", "طباعة المخطط", lang), "kind": "print", "primary": True},
            {"label": _lbl("Open Milk Page", "Ouvrir Lait", "فتح صفحة الحليب", lang), "kind": "nav", "target": "#/milk"},
        ],
    }
    return _render(intent_meta, "herd_ok", lang, data), data
