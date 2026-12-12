"""Printable report handler."""
from __future__ import annotations

from datetime import date, timedelta
from typing import Any, Callable

from ._common import (
    L,
    _detect_lang,
    _esc,
    _html_table,
    _lbl,
    _multi_species_report_metrics,
    _render,
    _resolve_today,
)

def generate_printable_report(
    entities: dict[str, Any],
    intent_meta: dict[str, Any],
    context: dict[str, Any],
) -> tuple[str, dict[str, Any]]:
    """Generate a rich daily, weekly, or monthly printable farm report and attach print_doc."""
    lang = _detect_lang(context)
    today = _resolve_today(context)
    db = context.get("db")
    period = entities.get("period")
    days = entities.get("days")
    target_date = entities.get("target_date")

    if target_date and not days:
        end_d = date.fromisoformat(target_date)
        start_d = end_d
        period = "daily"
    else:
        if not days:
            days = 1 if period == "daily" else 30 if period == "monthly" else 7
        days = max(1, min(int(days), 365))
        if not period:
            period = "daily" if days == 1 else "monthly" if days >= 28 else "weekly"
        end_d = today
        start_d = today - timedelta(days=max(0, days - 1))

    period_label = {
        "daily": _lbl("daily", "journalier", "اليومي", lang),
        "weekly": _lbl("weekly", "hebdomadaire", "الأسبوعي", lang),
        "monthly": _lbl("monthly", "mensuel", "الشهري", lang),
    }.get(period, f"{days}d")

    start_iso = start_d.isoformat()
    end_iso = end_d.isoformat()

    if db is None:
        title = _lbl(f"Farm Report ({period_label})", f"Rapport {period_label}", f"التقرير {period_label}", lang)
        data = {
            "period": period, "period_label": period_label,
            "start_date": start_iso, "end_date": end_iso,
            "total_milk": 0, "cows": 0, "events_count": 0,
            "species_animals_count": 0, "crops_active_count": 0, "warehouse_total_value": 0.0,
            "print_doc": {"title": title, "subtitle": f"{start_iso} → {end_iso}", "body_html": "<p>—</p>", "landscape": False},
            "auto_print": True,
        }
        return _render(intent_meta, "ok", lang, data), data

    cfg = db.settings()
    raw_cows = db.rows("cows")
    raw_heifers = db.rows("heifers")
    raw_calves = db.rows("calves")
    stats = L.herd_stats(raw_cows, raw_calves, raw_heifers, today, cfg)
    ms = _multi_species_report_metrics(db, today, start_iso=start_iso, end_iso=end_iso)

    milk_rows = db.con.execute(
        "SELECT day, lactating, delivered, calves_milk, self_milk FROM milk WHERE day BETWEEN ? AND ? ORDER BY day ASC",
        (start_iso, end_iso),
    ).fetchall()
    total_deliv = round(sum(float(r["delivered"] or 0) for r in milk_rows), 1)
    total_calves_m = round(sum(float(r["calves_milk"] or 0) for r in milk_rows), 1)
    total_self_m = round(sum(float(r["self_milk"] or 0) for r in milk_rows), 1)
    total_milk = round(total_deliv + total_calves_m + total_self_m, 1)

    try:
        from asstant import dialogue_planner as _dp
    except ImportError:  # standalone mode (``asstant/`` on sys.path)
        import dialogue_planner as _dp
    ev_res = _dp.query_events_list(db, today, start_date=start_iso, end_date=end_iso, limit=25, lang=lang)
    resolved_events = ev_res["events"]

    tx_rows = db.con.execute(
        "SELECT day, category, amount, description, COALESCE(tx_type, 'expense') AS tx_type FROM transactions WHERE day BETWEEN ? AND ? ORDER BY day DESC",
        (start_iso, end_iso),
    ).fetchall()
    cost_rows = db.con.execute(
        "SELECT date, category, amount, COALESCE(tx_type, 'expense') AS tx_type FROM costs WHERE date BETWEEN ? AND ?",
        (start_iso, end_iso),
    ).fetchall()
    payments = db.con.execute(
        "SELECT day, liters, amount_paid FROM milk_center_payments WHERE day BETWEEN ? AND ? ORDER BY day DESC",
        (start_iso, end_iso),
    ).fetchall()
    tx_income = sum(float(r["amount"] or 0) for r in tx_rows if str(r["tx_type"] or "expense").strip().lower() == "income")
    tx_expense = sum(float(r["amount"] or 0) for r in tx_rows if str(r["tx_type"] or "expense").strip().lower() != "income")
    cost_income = sum(float(r["amount"] or 0) for r in cost_rows if str(r["tx_type"] or "expense").strip().lower() == "income")
    cost_expense = sum(float(r["amount"] or 0) for r in cost_rows if str(r["tx_type"] or "expense").strip().lower() != "income")
    total_expenses = round(tx_expense + cost_expense, 2)
    total_revenue = round(sum(float(p["amount_paid"] or 0) for p in payments) + tx_income + cost_income, 2)
    open_tasks = [dict(t) for t in db.rows("care_tasks") if not t.get("completed")]
    withdrawals = list(db.active_withdrawals(today)) + ms["species_withdrawals"]

    pregnant_cows = sum(1 for c in raw_cows if c.get("iaf"))
    dry_cows = sum(1 for c in raw_cows if c.get("dry_date") and (L._d(c, "dry_date") or today) <= today and not c.get("iaf"))

    title = _lbl(
        f"Printable Farm Report — {period_label.capitalize()}",
        f"Rapport de ferme {period_label}",
        f"تقرير المزرعة {period_label}",
        lang,
    )
    subtitle = f"{start_iso} — {end_iso}"

    summary_rows = [
        [_lbl("Herd", "Effectif", "القطيع", lang), f"{len(raw_cows)} {_lbl('cows', 'vaches', 'بقرة', lang)} · {len(raw_heifers)} {_lbl('heifers', 'génisses', 'عجلة', lang)} · {len(raw_calves)} {_lbl('calves', 'veaux', 'عجل', lang)}"],
        [_lbl("Reproduction", "Reproduction", "التكاثر", lang), f"{pregnant_cows} {_lbl('pregnant', 'gestantes', 'حامل', lang)} · {dry_cows} {_lbl('dry', 'taries', 'جافة', lang)}"],
        [_lbl("Milk Total (L)", "Lait total (L)", "إجمالي الحليب (ل)", lang), f"{total_milk} L ({_lbl('Delivered', 'Livré', 'مسلّم', lang)}: {total_deliv} L | {_lbl('Calves', 'Veaux', 'عجول', lang)}: {total_calves_m} L)"],
        [_lbl("Finances (period)", "Finances (période)", "المالية (الفترة)", lang), f"{_lbl('Revenue', 'Recettes', 'المداخيل', lang)}: {total_revenue} DA | {_lbl('Expenses', 'Dépenses', 'المصاريف', lang)}: {total_expenses} DA"],
        [_lbl("Alerts & Tasks", "Alertes & Tâches", "التنبيهات والمهام", lang), f"{len(withdrawals)} {_lbl('withdrawals', 'attentes actives', 'فترات انتظار', lang)} · {len(open_tasks)} {_lbl('open tasks', 'tâches ouvertes', 'مهام مفتوحة', lang)}"],
    ]
    if ms["species_animals_count"] > 0:
        sp_parts = [
            f"{(s['name_ar'] if lang == 'ar' else s['name_fr'] if lang == 'fr' else s['name_en'])}: {s['heads']}"
            for s in ms["species_breakdown"]
        ]
        summary_rows.append([
            _lbl("Other Species", "Autres espèces", "الأنواع الأخرى", lang),
            f"{ms['species_animals_count']} ({', '.join(sp_parts)})" if sp_parts else str(ms["species_animals_count"]),
        ])
    if ms["crops_active_count"] > 0 or ms["crops_harvested_kg"] > 0:
        summary_rows.append([
            _lbl("Crops", "Cultures", "المحاصيل", lang),
            f"{ms['crops_active_count']} {_lbl('active', 'actives', 'نشطة', lang)} · {ms['crops_area_ha']} ha · {ms['crops_harvested_kg']} kg",
        ])
    if ms["warehouse_items_count"] > 0:
        summary_rows.append([
            _lbl("Warehouse", "Entrepôt", "المستودع", lang),
            f"{ms['warehouse_items_count']} {_lbl('items', 'articles', 'صنف', lang)} · {ms['warehouse_low_stock_count']} {_lbl('low', 'bas', 'منخفض', lang)} · {ms['warehouse_total_value']} DA",
        ])
    sec1 = "<h3>" + _esc(_lbl("Executive Summary", "Synthèse générale", "الملخص العام", lang)) + "</h3>" + _html_table(
        [_lbl("Indicator", "Indicateur", "المؤشر", lang), _lbl("Value", "Valeur", "القيمة", lang)],
        summary_rows,
        "—",
    )

    milk_table = "<h3>" + _esc(_lbl("Milk Records", "Relevés laitiers", "سجلات الحليب", lang)) + "</h3>" + _html_table(
        [
            _lbl("Date", "Date", "التاريخ", lang),
            _lbl("Lactating", "Vaches", "الحلوب", lang),
            _lbl("Delivered (L)", "Livré (L)", "المسلّم (ل)", lang),
            _lbl("Calves (L)", "Veaux (L)", "العجول (ل)", lang),
            _lbl("Total (L)", "Total (L)", "الإجمالي (ل)", lang),
        ],
        [
            [
                r["day"], int(r["lactating"] or 0), float(r["delivered"] or 0), float(r["calves_milk"] or 0),
                round(float(r["delivered"] or 0) + float(r["calves_milk"] or 0) + float(r["self_milk"] or 0), 1),
            ]
            for r in milk_rows
        ],
        _lbl("No milk records in this period.", "Aucun relevé de lait sur cette période.", "لا توجد سجلات حليب خلال هذه الفترة.", lang),
    )

    events_table = "<h3>" + _esc(_lbl("Events Logged", "Événements enregistrés", "الأحداث المسجّلة", lang)) + "</h3>" + _html_table(
        [
            _lbl("Date", "Date", "التاريخ", lang),
            _lbl("Type", "Type", "النوع", lang),
            _lbl("Animal", "Animal", "الحيوان", lang),
            _lbl("Details", "Détails", "التفاصيل", lang),
        ],
        [[e["event_date"], e["event_type_label"], f"{e['animal_label']} {e['animal_number']}", e["details"] or "—"] for e in resolved_events],
        _lbl("No events in this period.", "Aucun événement sur cette période.", "لا توجد أحداث خلال هذه الفترة.", lang),
    )

    chart_spec = None
    if len(milk_rows) >= 2:
        chart_spec = {
            "kind": "line",
            "title": title,
            "subtitle": subtitle,
            "unit": "L",
            "color": "#4c9a3a",
            "points": [
                {
                    "label": str(r["day"])[5:],
                    "day": str(r["day"]),
                    "value": round(float(r["delivered"] or 0) + float(r["calves_milk"] or 0) + float(r["self_milk"] or 0), 1),
                }
                for r in milk_rows
            ],
        }

    print_doc = {
        "title": title,
        "subtitle": subtitle,
        "body_html": sec1 + ("{CHART_SVG}" if chart_spec else "") + milk_table + events_table,
        "chart": chart_spec,
        "landscape": False,
    }
    qacts = [
        {"label": _lbl("Print Report", "Imprimer le rapport", "طباعة التقرير", lang), "kind": "print", "primary": True},
        {"label": _lbl("Open Reports", "Ouvrir Rapports", "فتح التقارير", lang), "kind": "nav", "target": "#/reports"},
    ]
    if resolved_events:
        qacts.append({
            "label": _lbl(f"Events ({len(resolved_events)})", f"Événements ({len(resolved_events)})", f"عرض الأحداث ({len(resolved_events)})", lang),
            "kind": "ask",
            "target": _lbl("What are the events?", "Quels sont les événements ?", "ما هي الأحداث؟", lang),
        })
    data = {
        "period": period,
        "period_label": period_label,
        "start_date": start_iso,
        "end_date": end_iso,
        "total_milk": total_milk,
        "cows": len(raw_cows),
        "heifers": len(raw_heifers),
        "calves": len(raw_calves),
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
        "events_count": len(resolved_events),
        "events": resolved_events,
        "withdrawals": withdrawals,
        "open_tasks_rows": open_tasks,
        "mentioned_counts": {
            "cows": len(raw_cows),
            "heifers": len(raw_heifers),
            "calves": len(raw_calves),
            "species_animals": ms["species_animals_count"],
            "crops_active": ms["crops_active_count"],
            "warehouse_items": ms["warehouse_items_count"],
            "pregnant": pregnant_cows,
            "dry": dry_cows,
            "events": len(resolved_events),
            "withdrawals": len(withdrawals),
            "open_tasks": len(open_tasks),
        },
        "print_doc": print_doc,
        "auto_print": True,
        "quick_actions": qacts,
    }
    return _render(intent_meta, "ok", lang, data), data
