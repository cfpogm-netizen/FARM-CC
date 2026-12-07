"""Response formatting for events, cow tables and sick cows."""
from __future__ import annotations

from datetime import date, timedelta
from typing import Any, Callable

from ._common import (
    _esc,
    _html_table,
    _loc,
)
from .queries import _vaccines_due

def _build_print_doc(
    title: str,
    subtitle: str,
    summary_text: str,
    tables: list[dict[str, Any]],
) -> dict[str, Any]:
    parts = [f"<p>{_esc(summary_text)}</p>"] if summary_text else []
    for tbl in tables:
        if tbl.get("title"):
            parts.append(f"<h3>{_esc(tbl['title'])}</h3>")
        parts.append(_html_table(tbl.get("columns") or [], tbl.get("rows") or [], "—"))
    return {
        "title": title,
        "subtitle": subtitle,
        "body_html": "".join(parts) or "<p>—</p>",
        "chart": None,
        "landscape": False,
    }


def _format_events_response(
    events: list[dict[str, Any]],
    *,
    lang: str,
    today: date,
    start_date: str | None,
    end_date: str | None,
    from_report_period: bool,
    fallback_recent: bool,
    entities: dict[str, Any],
) -> dict[str, Any]:
    count = len(events)
    period_str = (
        f"{start_date} {_loc(lang, 'إلى', 'au', 'to')} {end_date}"
        if start_date and end_date
        else today.isoformat()
    )
    if count == 0:
        if from_report_period and start_date and end_date:
            reply = _loc(
                lang,
                f"في التقرير السابق ({period_str})، لم يتم العثور على أي أحداث مسجّلة.",
                f"Aucun événement n'a été enregistré sur la période du rapport ({period_str}).",
                f"No events were logged during the report period ({period_str}).",
            )
        else:
            reply = _loc(
                lang,
                "لا توجد أحداث مسجّلة في سجل القطيع حاليًا.",
                "Aucun événement n'est enregistré dans le journal du troupeau pour le moment.",
                "There are no events currently logged in the herd journal.",
            )
        tables: list[dict[str, Any]] = []
    else:
        if from_report_period and start_date and end_date:
            header = _loc(
                lang,
                f"فيما يلي تفاصيل الأحداث المسجّلة في التقرير ({period_str}) وعددها {count}:",
                f"Voici le détail des {count} événement(s) enregistré(s) dans le rapport ({period_str}) :",
                f"Here are the {count} event(s) logged in the report ({period_str}):",
            )
        elif fallback_recent:
            header = _loc(
                lang,
                f"إليك أحدث {count} حدثًا مسجّلًا في سجل القطيع:",
                f"Voici les {count} dernier(s) événement(s) enregistré(s) :",
                f"Here are the {count} most recent logged event(s):",
            )
        else:
            header = _loc(
                lang,
                f"تم العثور على {count} حدثًا خلال الفترة ({period_str}):",
                f"{count} événement(s) trouvé(s) sur la période ({period_str}) :",
                f"Found {count} event(s) for ({period_str}):",
            )

        bullets = []
        for ev in events[:6]:
            bullets.append(
                f"• {ev['event_date']} — {ev['event_type_label']} ({ev['animal_label']} {ev['animal_number']})"
                + (f": {ev['details']}" if ev.get("details") and ev["details"] != "—" else "")
            )
        reply = header + "\n" + "\n".join(bullets)
        cols = [
            _loc(lang, "التاريخ", "Date", "Date"),
            _loc(lang, "النوع", "Type", "Type"),
            _loc(lang, "الحيوان", "Animal", "Animal"),
            _loc(lang, "التفاصيل", "Détails", "Details"),
        ]
        trows = [
            [
                ev["event_date"],
                ev["event_type_label"],
                f"{ev['animal_label']} {ev['animal_number']}",
                ev["details"] or "—",
            ]
            for ev in events
        ]
        tables = [{
            "title": _loc(lang, "سجل الأحداث", "Journal des événements", "Events Log"),
            "columns": cols,
            "rows": trows,
        }]

    title = _loc(lang, "الأحداث المسجّلة", "Événements enregistrés", "Logged Events")
    print_doc = _build_print_doc(title, period_str, reply, tables) if tables else None
    qacts = [
        {
            "label": _loc(lang, "التنبيهات العاجلة", "Alertes urgentes", "Urgent Alerts",),
            "kind": "ask",
            "target": _loc(lang, "التنبيهات العاجلة اليوم", "Alertes urgentes aujourd'hui", "Urgent alerts today"),
            "primary": False,
        },
        {
            "label": _loc(lang, "جدول الأبقار", "Tableau des vaches", "Cows Table"),
            "kind": "ask",
            "target": _loc(lang, "جدول الأبقار", "Tableau des vaches", "Show cows table"),
            "primary": False,
        },
    ]
    if print_doc:
        qacts.insert(0, {"label": _loc(lang, "طباعة الجدول", "Imprimer", "Print"), "kind": "print", "primary": True})

    return {
        "reply": reply,
        "action": "list_events",
        "data": {
            "status": "ok",
            "intent": "list_events",
            "group": "herd",
            "events": events,
            "events_count": count,
            "start_date": start_date,
            "end_date": end_date,
            "mentioned_counts": {"events": count},
            "tables": tables,
            "print_doc": print_doc,
            "quick_actions": qacts,
            "entities": entities,
            "lang": lang,
        },
        "confidence": 0.96,
    }


def _format_cows_table_response(
    result: dict[str, Any],
    *,
    lang: str,
    today: date,
    filters: list[str],
    limit: int | None,
    linked_from_report_cows: int | None,
    entities: dict[str, Any],
) -> dict[str, Any]:
    rows = result["rows"]
    total_cows = result["total_cows"]
    matched = result["matched_total"]

    filter_labels = {
        "sick": _loc(lang, "المريضة", "malades", "sick"),
        "pregnant": _loc(lang, "الحوامل", "gestantes", "pregnant"),
        "dry": _loc(lang, "الجافة", "taries", "dry"),
        "open": _loc(lang, "المفتوحة", "ouvertes", "open"),
        "lactating": _loc(lang, "الحلوب", "lactantes", "lactating"),
        "low_milk": _loc(lang, "منخفضة الإنتاج", "à faible production", "low-yield"),
    }
    fdesc = " / ".join(filter_labels[f] for f in filters if f in filter_labels)

    if not rows:
        if fdesc:
            reply = _loc(
                lang,
                f"لا توجد أبقار مطابقة للتصنيف ({fdesc}) حاليًا من أصل {total_cows} بقرة مسجّلة.",
                f"Aucune vache ne correspond au filtre ({fdesc}) sur les {total_cows} vaches enregistrées.",
                f"No cows match the ({fdesc}) filter out of {total_cows} registered cows.",
            )
        else:
            reply = _loc(
                lang,
                "لا توجد أبقار مسجّلة في قاعدة البيانات بعد.",
                "Aucune vache n'est encore enregistrée dans la base de données.",
                "No cows are registered in the database yet.",
            )
        return {
            "reply": reply,
            "action": "list_herd_table",
            "data": {
                "status": "ok",
                "intent": "list_herd_table",
                "group": "herd",
                "cows_list": [],
                "cows_count": len(rows),
                "total_cows": total_cows,
                "tables": [],
                "quick_actions": [{"label": _loc(lang, "فتح القطيع", "Ouvrir Troupeau", "Open Herd"), "kind": "nav", "target": "#/herd"}],
                "entities": entities,
                "lang": lang,
            },
            "confidence": 0.95,
        }

    shown_n = len(rows)
    pregnant_n = sum(1 for r in rows if r["phase"] == "pregnant")
    dry_n = sum(1 for r in rows if r["phase"] == "dry")
    sick_n = sum(1 for r in rows if r["is_sick"])

    if linked_from_report_cows and limit == linked_from_report_cows and shown_n == linked_from_report_cows:
        intro = _loc(
            lang,
            f"بناءً على التقرير السابق، إليك جدول الأبقار الـ {shown_n} كاملة:",
            f"Suite au rapport précédent, voici le tableau complet des {shown_n} vaches :",
            f"Following up on the previous report, here is the complete table of {shown_n} cows:",
        )
    elif limit and matched > shown_n:
        intro = _loc(
            lang,
            f"إليك جدول يعرض {shown_n} بقرة{' (' + fdesc + ')' if fdesc else ''} من أصل {matched} بقرة مطابقة (إجمالي القطيع: {total_cows}):",
            f"Voici un tableau de {shown_n} vache(s){' (' + fdesc + ')' if fdesc else ''} sur {matched} correspondante(s) (total : {total_cows}) :",
            f"Here is a table of {shown_n} cow(s){' (' + fdesc + ')' if fdesc else ''} out of {matched} matching (herd total: {total_cows}):",
        )
    elif fdesc:
        intro = _loc(
            lang,
            f"إليك جدول الأبقار {fdesc} ({shown_n} من أصل {total_cows} بقرة):",
            f"Voici le tableau des vaches {fdesc} ({shown_n} sur {total_cows}) :",
            f"Here is the table of {fdesc} cows ({shown_n} out of {total_cows}):",
        )
    else:
        intro = _loc(
            lang,
            f"إليك جدول القطيع الذي يضم {shown_n} بقرة (من أصل {total_cows} بقرة مسجّلة):",
            f"Voici le tableau du troupeau affichant {shown_n} vache(s) (sur {total_cows} enregistrées) :",
            f"Here is the herd table showing {shown_n} cow(s) (out of {total_cows} registered):",
        )

    summary_line = _loc(
        lang,
        f"• الحوامل: {pregnant_n} | الجافة: {dry_n} | الحالات الصحية: {sick_n}",
        f"• Gestantes : {pregnant_n} | Taries : {dry_n} | Cas santé : {sick_n}",
        f"• Pregnant: {pregnant_n} | Dry: {dry_n} | Health flags: {sick_n}",
    )
    reply = f"{intro}\n{summary_line}"

    cols = [
        _loc(lang, "رقم البقرة", "N°", "Tag"),
        _loc(lang, "المجموعة", "Groupe", "Group"),
        _loc(lang, "السلالة", "Race", "Breed"),
        _loc(lang, "المرحلة", "Phase", "Phase"),
        _loc(lang, "متوسط الحليب (7ي)", "Lait moy. (7j)", "Milk avg (7d)"),
        _loc(lang, "الحالة الصحية", "Santé / Alertes", "Health / Alerts"),
    ]
    trows = [
        [r["number"], r["group"], r["race"], r["phase_label"], r["avg_milk"], r["health"]]
        for r in rows
    ]
    tbl_title = _loc(
        lang,
        f"جدول الأبقار ({shown_n})",
        f"Tableau des vaches ({shown_n})",
        f"Cows Table ({shown_n})",
    )
    tables = [{"title": tbl_title, "columns": cols, "rows": trows}]
    print_doc = _build_print_doc(tbl_title, today.isoformat(), intro, tables)

    qacts = [
        {"label": _loc(lang, "طباعة الجدول", "Imprimer le tableau", "Print Table"), "kind": "print", "primary": True},
        {"label": _loc(lang, "الأحداث المسجّلة", "Événements", "Logged Events"), "kind": "ask", "target": _loc(lang, "ما هي الأحداث المسجلة؟", "Quels sont les événements ?", "What are the events?")},
        {"label": _loc(lang, "فتح القطيع", "Ouvrir Troupeau", "Open Herd"), "kind": "nav", "target": "#/herd"},
    ]

    return {
        "reply": reply,
        "action": "list_herd_table",
        "data": {
            "status": "ok",
            "intent": "list_herd_table",
            "group": "herd",
            "cows_list": rows,
            "active_cows": [r["number"] for r in rows],
            "cows_count": shown_n,
            "total_cows": total_cows,
            "mentioned_counts": {"cows": shown_n},
            "tables": tables,
            "print_doc": print_doc,
            "quick_actions": qacts,
            "entities": entities,
            "lang": lang,
        },
        "confidence": 0.96,
    }


def _format_sick_cows_response(
    sick_rows: list[dict[str, Any]],
    *,
    db: Any,
    today: date,
    lang: str,
    speech_act: str | None,
    entities: dict[str, Any],
) -> dict[str, Any]:
    total_cows = len(db.rows("cows")) if db is not None else 0
    sick_count = len(sick_rows)
    sick_pct = round((sick_count / total_cows * 100.0), 1) if total_cows else 0.0
    vaccines = _vaccines_due(db, today, horizon_days=7)
    status = "good" if sick_count == 0 else ("warning" if sick_pct <= 10.0 else "critical")

    vaccine_note = ""
    if vaccines:
        dates = ", ".join(sorted(str(v.get("campaign_date") or "") for v in vaccines if v.get("campaign_date")))
        vaccine_note = "\n" + _loc(
            lang,
            f"ملاحظة: توجد {len(vaccines)} حملة تطعيم قادمة بتاريخ {dates or 'قريب'}.",
            f"Note : {len(vaccines)} vaccination(s) prévue(s) ({dates or 'prochainement'}).",
            f"Note: {len(vaccines)} upcoming vaccination(s) due ({dates or 'soon'}).",
        )

    if sick_count == 0:
        if speech_act == "count":
            reply = _loc(
                lang,
                f"عدد الأبقار المريضة اليوم ({today.isoformat()}) هو 0 من أصل {total_cows} بقرة — جميع الأبقار في حالة سليمة ولا توجد فترات انتظار حليب نشطة.",
                f"Le nombre de vaches malades aujourd'hui ({today.isoformat()}) est de 0 sur {total_cows} — tout le troupeau est sain sans délai d'attente actif.",
                f"There are 0 sick cows today ({today.isoformat()}) out of {total_cows} — the herd is healthy with no active milk withdrawals.",
            )
        else:
            reply = _loc(
                lang,
                f"لا، لا توجد أي بقرة مريضة أو قيد العلاج/انتظار الحليب اليوم ({today.isoformat()}) من أصل {total_cows} بقرة مسجّلة.",
                f"Non, aucune vache malade ou en délai d'attente lait n'est signalée aujourd'hui ({today.isoformat()}) sur {total_cows} vaches enregistrées.",
                f"No, there are no sick cows or active milk withdrawals reported today ({today.isoformat()}) out of {total_cows} registered cows.",
            )
        reply = reply + vaccine_note
        tables: list[dict[str, Any]] = []
        print_doc = None
        qacts = [
            {"label": _loc(lang, "تقرير المزرعة الأسبوعي", "Rapport hebdomadaire", "Weekly Report"), "kind": "ask", "target": _loc(lang, "تقرير البقر", "Rapport hebdomadaire", "Printable weekly report"), "primary": True},
            {"label": _loc(lang, "التنبيهات العاجلة", "Alertes urgentes", "Urgent Alerts"), "kind": "ask", "target": _loc(lang, "التنبيهات العاجلة اليوم", "Alertes urgentes aujourd'hui", "Urgent alerts today")},
            {"label": _loc(lang, "فتح الصحة", "Ouvrir Santé", "Open Health"), "kind": "nav", "target": "#/health"},
        ]
    else:
        if speech_act == "count":
            lead = _loc(
                lang,
                f"يوجد حاليًا {sick_count} بقرة مريضة أو قيد المتابعة البيطرية اليوم ({today.isoformat()}) من أصل {total_cows} بقرة ({sick_pct}%):",
                f"Il y a actuellement {sick_count} vache(s) malade(s) ou sous traitement aujourd'hui ({today.isoformat()}) sur {total_cows} ({sick_pct} %) :",
                f"There are currently {sick_count} sick or treated cow(s) today ({today.isoformat()}) out of {total_cows} ({sick_pct}%):",
            )
        elif speech_act == "existence":
            lead = _loc(
                lang,
                f"نعم، توجد {sick_count} بقرة مريضة أو قيد العلاج/انتظار الحليب اليوم ({today.isoformat()}) من أصل {total_cows} بقرة ({sick_pct}%):",
                f"Oui, {sick_count} vache(s) malade(s) ou sous délai d'attente sont signalées aujourd'hui ({today.isoformat()}) sur {total_cows} ({sick_pct} %) :",
                f"Yes, there are {sick_count} sick or treated cow(s) today ({today.isoformat()}) out of {total_cows} ({sick_pct}%):",
            )
        else:
            lead = _loc(
                lang,
                f"تقرير الصحة اليوم ({today.isoformat()}) — توجد {sick_count} بقرة مريضة من أصل {total_cows} ({sick_pct}%):",
                f"État sanitaire aujourd'hui ({today.isoformat()}) — {sick_count} vache(s) malade(s) sur {total_cows} ({sick_pct} %) :",
                f"Health status today ({today.isoformat()}) — {sick_count} sick cow(s) out of {total_cows} ({sick_pct}%):",
            )
        lines = "\n".join(
            f"• {_loc(lang, 'بقرة', 'Vache', 'Cow')} {r['cow_id']}: {r['symptom']}"
            + (f" ({_loc(lang, 'العلاج', 'Traitement', 'Tx')}: {r['treatment']})" if r.get("treatment") and r["treatment"] != "—" else "")
            for r in sick_rows[:6]
        )
        reply = f"{lead}\n{lines}{vaccine_note}"
        headers = [
            _loc(lang, "رقم البقرة", "N°", "Cow ID"),
            _loc(lang, "الحالة الصحية", "État", "Health condition"),
            _loc(lang, "العلاج / الملاحظة", "Traitement / Note", "Treatment / Note"),
        ]
        trows = [[r["cow_id"], r["symptom"], r["treatment"]] for r in sick_rows]
        tbl_title = _loc(lang, "الأبقار المريضة", "Vaches malades", "Sick cows")
        tables = [{"title": tbl_title, "columns": headers, "rows": trows}]
        print_doc = _build_print_doc(tbl_title, today.isoformat(), lead, tables)
        qacts = [
            {"label": _loc(lang, "عرض تفاصيل العلاج", "Voir les traitements", "View treatments"), "kind": "ask", "target": _loc(lang, "ما هو علاجها؟", "Quel est leur traitement ?", "What is their treatment?"), "primary": True},
            {"label": _loc(lang, "فتح الصحة", "Ouvrir Santé", "Open Health"), "kind": "nav", "target": "#/health"},
            {"label": _loc(lang, "طباعة القائمة", "Imprimer", "Print"), "kind": "print"},
        ]

    return {
        "reply": reply,
        "action": "cow_health_report",
        "data": {
            "status": "ok",
            "intent": "cow_health_report",
            "group": "cow_health_report",
            "report_status": status,
            "total_cows": total_cows,
            "sick_count": sick_count,
            "sick_pct": sick_pct,
            "sick_rows": sick_rows,
            "active_cows": [r["cow_id"] for r in sick_rows],
            "mentioned_counts": {"sick_cows": sick_count, "cows": total_cows},
            "tables": tables,
            "print_doc": print_doc,
            "vaccine_due": len(vaccines),
            "quick_actions": qacts,
            "entities": entities,
            "lang": lang,
        },
        "confidence": 0.96,
    }
