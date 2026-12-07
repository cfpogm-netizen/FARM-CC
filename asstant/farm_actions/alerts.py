"""Urgent alerts handler."""
from __future__ import annotations

from datetime import date, timedelta
from typing import Any, Callable

from ._common import (
    L,
    _detect_lang,
    _html_table,
    _lbl,
    _render,
    _resolve_today,
)

def get_urgent_alerts(
    entities: dict[str, Any],
    intent_meta: dict[str, Any],
    context: dict[str, Any],
) -> tuple[str, dict[str, Any]]:
    """Summarize urgent reproduction alerts, milk withdrawals, and due care tasks with shortcuts."""
    lang = _detect_lang(context)
    today = _resolve_today(context)
    db = context.get("db")

    if db is None:
        return _render(intent_meta, "clear", lang, {"today": today.isoformat()}), {"total": 0}

    cfg = db.settings()
    stats = L.herd_stats(db.rows("cows"), db.rows("calves"), db.rows("heifers"), today, cfg)
    withdrawals = db.active_withdrawals(today)
    due_tasks = db.due_tasks(today + timedelta(days=3))

    calving_count = len(stats.get("alert_calving") or [])
    dry_count = len(stats.get("alert_dry") or [])
    repro_count = len(stats.get("alert_ia") or []) + len(stats.get("alert_dg") or []) + len(stats.get("alert_heifer_dg") or [])
    withdrawals_count = len(withdrawals)
    tasks_count = len(due_tasks)
    total = calving_count + dry_count + repro_count + withdrawals_count + tasks_count

    if total == 0:
        return _render(intent_meta, "clear", lang, {"today": today.isoformat()}), {
            "total": 0,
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
    for w in withdrawals:
        rows.append([_lbl("Milk withdrawal", "Attente lait", "انتظار الحليب", lang), f"{w.get('animal_number') or w.get('animal_id')} ({w.get('withdrawal_until')})"])
    for tk in due_tasks:
        rows.append([_lbl("Task", "مهمة", "مهمة", lang) if lang == "ar" else _lbl("Task", "Tâche", "مهمة", lang), f"{tk.get('title')} ({tk.get('due_date')})"])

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
        "total": total,
        "withdrawals": withdrawals,
        "due_tasks": [dict(tk) for tk in due_tasks],
        "mentioned_counts": {
            "total_alerts": total,
            "calving": calving_count,
            "dry": dry_count,
            "repro": repro_count,
            "withdrawals": withdrawals_count,
            "tasks": tasks_count,
        },
        "print_doc": print_doc,
        "quick_actions": [
            {"label": _lbl("Open Alerts", "Ouvrir Alertes", "فتح التنبيهات", lang), "kind": "nav", "target": "#/alerts", "primary": True},
            {"label": _lbl("Print Alerts", "Imprimer les alertes", "طباعة التنبيهات", lang), "kind": "print"},
            {"label": _lbl("Open Reproduction", "Ouvrir Reproduction", "فتح التكاثر", lang), "kind": "nav", "target": "#/repro"},
        ],
    }
    return _render(intent_meta, "ok", lang, data), data
