"""Block report assembly, health and daily profit reports."""
from __future__ import annotations

import re
from datetime import date, timedelta
from typing import Any, Callable

from ._common import (
    _SafeDict,
    _detect_lang,
    _fmt_num,
    _html_table,
    _lbl,
    _render,
    _resolve_today,
)
from ._labels import _cost_category_label
from .profits import (
    _profit_breakdown,
    _timeframe_label,
    _timeframe_range,
)

_BLOCK_RE = re.compile(r"<!--\s*block:([a-z_]+)\s*-->")


def parse_report_blocks(md_text: str) -> list[tuple[str, str]]:
    """Split a report template into ordered ``(block_name, text)`` chunks.

    Text before the first marker belongs to a ``header`` block; text after each
    ``<!-- block:name -->`` marker belongs to *name* until the next marker.
    """
    text = md_text or ""
    out: list[tuple[str, str]] = []
    current = "header"
    last = 0
    for m in _BLOCK_RE.finditer(text):
        if m.start() > last:
            out.append((current, text[last:m.start()].strip()))
        current = m.group(1)
        last = m.end()
    if text and last <= len(text):
        out.append((current, text[last:].strip()))
    return out


def _assemble_report(
    md_text: str,
    base_values: dict[str, Any],
    *,
    status_block: str,
    row_items: dict[str, list[dict[str, Any]]],
    alerts: list[str],
) -> str:
    """Render a report template: keep header + status block + row blocks (looped)
    + triggered alert lines; every other block is omitted."""
    parts: list[str] = []
    for name, block_text in parse_report_blocks(md_text):
        if name in row_items:
            for values in row_items.get(name) or []:
                merged = {**base_values, **values}
                line = block_text.format_map(_SafeDict(merged)).strip()
                if line:
                    parts.append(line)
            continue
        if name == "header" and block_text:
            parts.append(block_text.format_map(_SafeDict(base_values)).strip())
        elif name == status_block and block_text:
            parts.append(block_text.format_map(_SafeDict(base_values)).strip())
    parts.extend(alerts)
    return "\n\n".join(p for p in parts if p).strip()


_STATUS_LABELS = {
    "good": ("good", "satisfaisant", "مُرضية"),
    "warning": ("warning", "à surveiller", "تحتاج مراقبة"),
    "critical": ("critical", "critique", "حرجة"),
}


def _status_label(status: str, lang: str) -> str:
    en, fr, ar = _STATUS_LABELS.get(status, _STATUS_LABELS["warning"])
    return _lbl(en, fr, ar, lang)


def cow_health_report(
    entities: dict[str, Any],
    intent_meta: dict[str, Any],
    context: dict[str, Any],
) -> tuple[str, dict[str, Any]]:
    """Assemble the multi-block cow-health report from the encrypted report template."""
    lang = _detect_lang(context)
    today = _resolve_today(context)
    db = context.get("db")
    thresholds = intent_meta.get("thresholds") or {}
    sick_ratio_t = thresholds.get("sick_ratio") or {"good_max": 0.0, "warning_max": 0.1}
    due_days = int(thresholds.get("vaccine_due_days") or 7)
    report_md = str(context.get("report_md") or "")
    if db is None:
        return _render(intent_meta, "no_data", lang, {}), {"status": "no_data"}

    total_cows = len(db.rows("cows"))
    withdrawals = db.active_withdrawals(today)
    all_events = db.health_events()
    # Active sick animals: one row per distinct animal with a withdrawal in effect.
    by_animal: dict[tuple, list[dict]] = {}
    for ev in withdrawals:
        key = (str(ev.get("animal_type") or ""), str(ev.get("animal_number") or ev.get("animal_id") or "—"))
        by_animal.setdefault(key, []).append(ev)
    sick_rows: list[dict[str, Any]] = []
    for (kind, number), evs in sorted(by_animal.items(), key=lambda kv: str(kv[0][1])):
        main = evs[0]
        treatment_events = [
            e for e in all_events
            if e.get("event_type") == "treatment" and str(e.get("animal_number") or "—") == number
        ]
        symptom = str(main.get("details") or main.get("event_type") or "—")
        treatment = str(treatment_events[0].get("details") or "—") if treatment_events else "—"
        sick_rows.append({
            "cow_id": number,
            "symptom": symptom,
            "treatment": treatment,
            "animal_type": kind,
            "date": today.isoformat(),
        })
    sick_count = len(sick_rows)
    ratio = (sick_count / total_cows) if total_cows else 0.0
    good_max = float(sick_ratio_t.get("good_max", 0.0))
    warn_max = float(sick_ratio_t.get("warning_max", 0.1))
    status = "good" if ratio <= good_max else ("warning" if ratio <= warn_max else "critical")
    sick_pct = round(ratio * 100.0, 1)

    # Vaccines due within the next `due_days` days (overdue ones included).
    horizon = (today + timedelta(days=due_days)).isoformat()
    campaigns = [
        c for c in db.rows("health_campaigns", "campaign_date")
        if str(c.get("campaign_date") or "") <= horizon
    ]
    vaccine_dates = ", ".join(sorted(str(c.get("campaign_date")) for c in campaigns))

    base_values = {
        "date": today.isoformat(),
        "total_cows": total_cows,
        "healthy_count": max(0, total_cows - sick_count),
        "sick_count": sick_count,
        "sick_pct": _fmt_num(sick_pct, 1),
        "vaccine_count": len(campaigns),
        "vaccine_date": vaccine_dates or "—",
    }
    alerts: list[str] = []
    if campaigns and report_md:
        for block_name, block_text in parse_report_blocks(report_md):
            if block_name == "vaccine_alert" and block_text:
                alerts.append(block_text.format_map(_SafeDict(base_values)).strip())
                break
    report = _assemble_report(
        report_md,
        base_values,
        status_block=f"status_{status}",
        row_items={"sick_item_row": sick_rows},
        alerts=alerts,
    )
    sick_lines = "\n".join(
        f"• {_lbl('Cow', 'Vache', 'بقرة', lang)} {r['cow_id']} : {r['symptom']}" for r in sick_rows[:4]
    ) or "—"
    vaccine_note = ""
    if campaigns:
        vaccine_note = " " + _lbl(
            f"Vaccination planned for {len(campaigns)} animal(s) — due: {vaccine_dates}.",
            f"Vaccination à planifier pour {len(campaigns)} animal(aux) — échéance(s) : {vaccine_dates}.",
            f"تطعيم مبرمج لـ {len(campaigns)} حيوانًا — في الموعد: {vaccine_dates}.",
            lang,
        )
    table_headers = [
        _lbl("Cow ID", "N°", "رقم البقرة", lang),
        _lbl("Health condition", "État", "الحالة الصحية", lang),
        _lbl("Treatment / Note", "Traitement / Note", "العلاج / الملاحظة", lang),
    ]
    table_rows = [
        [row["cow_id"], row["symptom"], row["treatment"]]
        for row in sick_rows
    ]
    tables: list[dict[str, Any]] = []
    print_doc: dict[str, Any] | None = None
    if sick_rows:
        table_title = _lbl("Sick cows", "Vaches malades", "الأبقار المريضة", lang)
        tables = [{
            "title": table_title,
            "columns": table_headers,
            "rows": table_rows,
        }]
        print_doc = {
            "title": table_title,
            "subtitle": today.isoformat(),
            "body_html": _html_table(table_headers, table_rows, "—"),
            "landscape": False,
        }
    data = {
        "status": "ok",
        "report_status": status,
        "report": report,
        "total_cows": total_cows,
        "sick_count": sick_count,
        "sick_pct": sick_pct,
        "sick_rows": sick_rows,
        "active_cows": [row["cow_id"] for row in sick_rows],
        "tables": tables,
        "print_doc": print_doc,
        "vaccine_due": len(campaigns),
        "quick_actions": [
            {"label": _lbl("Open Health", "Ouvrir Santé", "فتح الصحة", lang), "kind": "nav", "target": "#/health", "primary": True},
        ],
    }
    return _render(
        intent_meta, "ok", lang,
        {
            "today": today.isoformat(),
            "status": _status_label(status, lang),
            "sick_count": sick_count,
            "total_cows": total_cows,
            "sick_pct": _fmt_num(sick_pct, 1),
            "sick_lines": sick_lines,
            "vaccine_note": vaccine_note,
        },
    ), data


def daily_profit_report(
    entities: dict[str, Any],
    intent_meta: dict[str, Any],
    context: dict[str, Any],
) -> tuple[str, dict[str, Any]]:
    """Assemble the multi-block financial report from the encrypted report template."""
    lang = _detect_lang(context)
    db = context.get("db")
    timeframe = str(entities.get("timeframe") or "today")
    label = _timeframe_label(timeframe, lang)
    thresholds = intent_meta.get("thresholds") or {}
    margin_t = thresholds.get("margin_pct") or {"good_min": 20.0, "warning_min": 0.0}
    feed_t = thresholds.get("low_feed_alert") or {"feed_share_pct_min": 60.0}
    report_md = str(context.get("report_md") or "")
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

    margin_pct = bd["margin_pct"]
    good_min = float(margin_t.get("good_min", 20.0))
    warn_min = float(margin_t.get("warning_min", 0.0))
    status = "good" if margin_pct >= good_min else ("warning" if margin_pct >= warn_min else "critical")

    # Repeatable expense lines: one row per non-zero cost category + transactions + revenue.
    row_items: dict[str, list[dict[str, Any]]] = {
        "profit_line_row": [
            {"category": _cost_category_label(cat, lang), "amount": _fmt_num(amt, 2)}
            for cat, amt in sorted(bd["by_category"].items())
            if float(amt or 0) > 0
        ]
    }
    if bd["transaction_total"] > 0:
        row_items["profit_line_row"].append({
            "category": _lbl("Transactions", "Transactions", "المعاملات", lang),
            "amount": _fmt_num(bd["transaction_total"], 2),
        })
    row_items["profit_line_row"].append({
        "category": _lbl("Revenue", "Recettes", "المداخيل", lang),
        "amount": _fmt_num(bd["revenue"], 2),
    })

    alerts: list[str] = []
    feed_alert_triggered = bd["feed_share_pct"] >= float(feed_t.get("feed_share_pct_min", 60.0))
    if feed_alert_triggered and report_md:
        for block_name, block_text in parse_report_blocks(report_md):
            if block_name == "low_feed_alert" and block_text:
                base = {
                    "feed_share_pct": _fmt_num(bd["feed_share_pct"], 1),
                }
                alerts.append(block_text.format_map(_SafeDict(base)).strip())
                break

    base_values = {
        "timeframe_label": label,
        "start_date": start.isoformat(),
        "end_date": end.isoformat(),
        "revenue": _fmt_num(bd["revenue"], 2),
        "total_cost": _fmt_num(bd["total_cost"], 2),
        "profit": _fmt_num(bd["profit"], 2),
        "margin_pct": _fmt_num(margin_pct, 1),
        "feed_share_pct": _fmt_num(bd["feed_share_pct"], 1),
    }
    report = _assemble_report(
        report_md,
        base_values,
        status_block=f"status_{status}",
        row_items=row_items,
        alerts=alerts,
    )
    alerts_note = ""
    if feed_alert_triggered:
        alerts_note = _lbl(
            f"Feed is {bd['feed_share_pct']}% of total cost — check stock and purchase prices.",
            f"Les aliments représentent {bd['feed_share_pct']} % des coûts totaux — vérifier stock et prix d’achat.",
            f"الأعلاف تمثل {bd['feed_share_pct']}٪ من إجمالي التكاليف — تحقق من المخزون وأسعار الشراء.",
            lang,
        )
    data = {
        "status": "ok",
        "report_status": status,
        "report": report,
        "timeframe": timeframe,
        "start_date": start.isoformat(),
        "end_date": end.isoformat(),
        "revenue": bd["revenue"],
        "total_cost": bd["total_cost"],
        "profit": bd["profit"],
        "margin_pct": bd["margin_pct"],
        "feed_share_pct": bd["feed_share_pct"],
        "feed_alert": feed_alert_triggered,
        "quick_actions": [
            {"label": _lbl("Open Reports", "Ouvrir Rapports", "فتح التقارير", lang), "kind": "nav", "target": "#/reports", "primary": True},
        ],
    }
    return _render(
        intent_meta, "ok", lang,
        {
            "timeframe_label": label,
            "status": _status_label(status, lang),
            "revenue": _fmt_num(bd["revenue"], 2),
            "total_cost": _fmt_num(bd["total_cost"], 2),
            "profit": _fmt_num(bd["profit"], 2),
            "margin_pct": _fmt_num(margin_pct, 1),
            "alerts_note": alerts_note,
        },
    ), data
