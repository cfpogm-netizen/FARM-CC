"""Urgent alerts handler."""
from __future__ import annotations

from datetime import date, timedelta
from typing import Any, Callable

from ._common import (
    L,
    _detect_lang,
    _html_table,
    _lbl,
    _low_stock_items,
    _render,
    _resolve_today,
    _species_active_withdrawals,
)

def get_urgent_alerts(
    entities: dict[str, Any],
    intent_meta: dict[str, Any],
    context: dict[str, Any],
) -> tuple[str, dict[str, Any]]:
    """Summarize urgent reproduction alerts, milk withdrawals, low stock, and due care tasks with shortcuts."""
    lang = _detect_lang(context)
    today = _resolve_today(context)
    db = context.get("db")

    if db is None:
        return _render(intent_meta, "clear", lang, {"today": today.isoformat()}), {
            "total": 0,
            "withdrawals": [],
            "species_withdrawals": [],
            "low_stock_items": [],
            "species_ia_alerts": [],
        }

    cfg = db.settings()
    stats = L.herd_stats(db.rows("cows"), db.rows("calves"), db.rows("heifers"), today, cfg)
    cow_withdrawals = list(db.active_withdrawals(today))
    species_withdrawals = _species_active_withdrawals(db, today)
    withdrawals = cow_withdrawals + species_withdrawals
    low_stock_items = _low_stock_items(db)
    species_ia_alerts: list[dict[str, Any]] = []
    try:
        from services import farm_expansion as fe
        species_ia_alerts = fe.species_insemination_alerts(db)
    except Exception:
        species_ia_alerts = []
    due_tasks = db.due_tasks(today + timedelta(days=3))

    calving_count = len(stats.get("alert_calving") or [])
    dry_count = len(stats.get("alert_dry") or [])
    repro_count = (
        len(stats.get("alert_ia") or [])
        + len(stats.get("alert_dg") or [])
        + len(stats.get("alert_heifer_dg") or [])
        + len(species_ia_alerts)
    )
    withdrawals_count = len(withdrawals)
    tasks_count = len(due_tasks)
    low_stock_count = len(low_stock_items)
    total = calving_count + dry_count + repro_count + withdrawals_count + tasks_count + low_stock_count

    if total == 0:
        return _render(intent_meta, "clear", lang, {"today": today.isoformat()}), {
            "total": 0,
            "withdrawals": [],
            "species_withdrawals": [],
            "low_stock_items": [],
            "species_ia_alerts": [],
            "quick_actions": [
                {"label": _lbl("Open Alerts", "Ouvrir Alertes", "فتح التنبيهات", lang), "kind": "nav", "target": "#/alerts"},
            ],
        }

    rows = []
    for label, nums in (
        (_lbl("Calving soon", "Vêlage proche", "ولادة قريبة", lang), stats.get("alert_calving") or []),
        (_lbl("Dry-off due", "À tarir", "للتجفيف", lang), stats.get("alert_dry") or []),
        (_lbl("Inseminate", "À inséminer", "للتلقيح", lang), stats.get("alert_ia") or []),
        (_lbl("Pregnancy check", "À diagnostiquer", "لتشخيص الحمل", lang), stats.get("alert_dg") or []),
    ):
        if nums:
            rows.append([label, ", ".join(str(x) for x in nums)])
    if species_ia_alerts:
        rows.append([
            _lbl("Species repeat IA", "IA répétées (espèces)", "تكرار التلقيح (الأنواع)", lang),
            ", ".join(f"{a.get('number')} ({a.get('species_code')})" for a in species_ia_alerts),
        ])
    for w in withdrawals:
        rows.append([
            _lbl("Withdrawal", "Délai d'attente", "فترة انتظار", lang),
            f"{w.get('animal_number') or w.get('animal_id')} ({w.get('withdrawal_until')})",
        ])
    for tk in due_tasks:
        rows.append([
            _lbl("Task", "Tâche", "مهمة", lang),
            f"{tk.get('title')} ({tk.get('due_date')})",
        ])
    for item in low_stock_items:
        rows.append([
            _lbl("Low stock", "Stock bas", "مخزون منخفض", lang),
            f"{item.get('name')} ({item.get('quantity')} / {item.get('min_stock_threshold')} {item.get('unit') or ''})".strip(),
        ])

    title = _lbl("Urgent Farm Alerts", "Alertes urgentes du troupeau", "التنبيهات العاجلة للقطيع", lang)
    print_doc = {
        "title": title,
        "subtitle": today.isoformat(),
        "body_html": _html_table([_lbl("Alert", "Alerte", "التنبيه", lang), _lbl("Details", "Détails", "التفاصيل", lang)], rows, "—"),
        "landscape": False,
    }
    data = {
        "today": today.isoformat(),
        "calving_count": calving_count,
        "dry_count": dry_count,
        "repro_count": repro_count,
        "withdrawals_count": withdrawals_count,
        "tasks_count": tasks_count,
        "low_stock_count": low_stock_count,
        "total": total,
        "withdrawals": withdrawals,
        "species_withdrawals": species_withdrawals,
        "species_ia_alerts": species_ia_alerts,
        "low_stock_items": low_stock_items,
        "due_tasks": [dict(tk) for tk in due_tasks],
        "mentioned_counts": {
            "total_alerts": total,
            "calving": calving_count,
            "dry": dry_count,
            "repro": repro_count,
            "withdrawals": withdrawals_count,
            "tasks": tasks_count,
            "low_stock": low_stock_count,
        },
        "print_doc": print_doc,
        "quick_actions": [
            {"label": _lbl("Open Alerts", "Ouvrir Alertes", "فتح التنبيهات", lang), "kind": "nav", "target": "#/alerts", "primary": True},
            {"label": _lbl("Print Alerts", "Imprimer les alertes", "طباعة التنبيهات", lang), "kind": "print"},
            {"label": _lbl("Open Reproduction", "Ouvrir Reproduction", "فتح التكاثر", lang), "kind": "nav", "target": "#/repro"},
        ],
    }
    return _render(intent_meta, "ok", lang, data), data
