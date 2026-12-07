"""Health and withdrawal queries."""
from __future__ import annotations

from datetime import date, timedelta
from typing import Any, Callable

from ._common import (
    _find_cow,
    _loc,
    _pack,
    _period_label,
    dp,
)

def _query_health(db: Any, today: date, lang: str, slots: dict[str, Any], win: dict[str, Any]) -> dict[str, Any]:
    op = slots["operation"]
    filters = slots["filters"]
    cow_id = filters.get("cow_id")
    badge = _loc(lang, "الصحة", "Santé", "Health")
    p_lbl = _period_label(win, lang)

    if cow_id:
        cow = _find_cow(db, cow_id)
        cow_num = cow["number"] if cow else str(cow_id)
        cid = cow["id"] if cow else None
        evs = []
        if cid is not None:
            evs = db.con.execute(
                "SELECT event_type, event_date, details, withdrawal_until, somatic_cell_count "
                "FROM events WHERE animal_type='cow' AND animal_id=? ORDER BY event_date DESC LIMIT 20",
                (cid,),
            ).fetchall()
        title = _loc(lang, f"السجل الصحي للبقرة {cow_num}", f"Dossier sanitaire — Vache {cow_num}", f"Health record — Cow {cow_num}")
        rows = [
            [str(r["event_date"]), dp.localize_event_type(r["event_type"], lang), str(r["details"] or "—"), str(r["withdrawal_until"] or "—")]
            for r in evs
        ]
        reply = _loc(
            lang,
            f"البقرة {cow_num}: {len(rows)} حدث(أحداث) مسجلة." if rows else f"البقرة {cow_num}: لا توجد أحداث صحية مسجلة.",
            f"Vache {cow_num} : {len(rows)} événement(s) enregistré(s)." if rows else f"Vache {cow_num} : aucun événement sanitaire enregistré.",
            f"Cow {cow_num}: {len(rows)} event(s) recorded." if rows else f"Cow {cow_num}: no health events recorded.",
        )
        tbl = {"title": title, "columns": [_loc(lang, "التاريخ", "Date", "Date"), _loc(lang, "النوع", "Type", "Type"), _loc(lang, "التفاصيل", "Détails", "Details"), _loc(lang, "انتظار الحليب", "Attente lait", "Withdrawal")], "rows": rows}
        return _pack(
            reply=reply, domain="health", operation="detail", lang=lang, win=win,
            card={"badge": badge, "title": title, "subtitle": cow_num, "summary": reply, "fields": [{"label": _loc(lang, "الأحداث", "Événements", "Events"), "value": str(len(rows))}]},
            tables=[tbl] if rows else [],
            quick_actions=[{"label": _loc(lang, "فتح الصحة", "Ouvrir Santé", "Open Health"), "kind": "nav", "target": "#/health", "primary": True}],
            extra_data={"cow_number": cow_num, "cow_id": cid},
            slots=slots,
        )

    sick = dp.query_sick_cows(db, today, lookback_days=max(14, win["days"]))
    withdrawals = db.active_withdrawals(today)
    campaigns = [c for c in db.rows("health_campaigns", "campaign_date") if str(c.get("campaign_date") or "") >= today.isoformat()]
    all_health = [e for e in db.health_events() if win["start_iso"] <= str(e.get("event_date") or "") <= win["end_iso"]] if win["days"] > 1 else db.health_events()[-20:]

    if op == "compare":
        ev_cur = [e for e in db.health_events() if win["start_iso"] <= str(e.get("event_date") or "") <= win["end_iso"]]
        ev_prv = [e for e in db.health_events() if win["prev_start_iso"] <= str(e.get("event_date") or "") <= win["prev_end_iso"]]
        title = _loc(lang, "مقارنة الأحداث الصحية", "Comparaison sanitaire", "Health comparison")
        reply = _loc(
            lang,
            f"الأحداث الصحية: {len(ev_cur)} حدث في الفترة الحالية مقابل {len(ev_prv)} في الفترة السابقة.",
            f"Événements sanitaires : {len(ev_cur)} sur la période actuelle contre {len(ev_prv)} précédemment.",
            f"Health events: {len(ev_cur)} in current period vs {len(ev_prv)} in previous period.",
        )
        chart = {
            "kind": "bars", "title": title, "subtitle": p_lbl, "unit": "",
            "colors": ["#94a3b8", "#b3261e"],
            "items": [
                {"label": _loc(lang, "السابق", "Précédent", "Previous"), "values": [len(ev_prv)]},
                {"label": _loc(lang, "الحالي", "Actuel", "Current"), "values": [len(ev_cur)]},
            ],
        }
        return _pack(
            reply=reply, domain="health", operation="compare", lang=lang, win=win,
            card={"badge": badge, "title": title, "subtitle": p_lbl, "summary": reply, "fields": [{"label": _loc(lang, "الحالي", "Actuel", "Current"), "value": str(len(ev_cur))}, {"label": _loc(lang, "السابق", "Précédent", "Previous"), "value": str(len(ev_prv))}]},
            chart=chart, slots=slots,
        )

    title = _loc(lang, "الحالة الصحية للقطيع", "État sanitaire du troupeau", "Herd Health Overview")
    if "sick" in filters.get("statuses", []) or op in {"list", "count"}:
        rows = [
            [r["cow_id"], r["symptom"], r["treatment"], r["date"], r["withdrawal_until"] or "—"]
            for r in sick
        ]
        reply = _loc(
            lang,
            f"يوجد {len(sick)} حالة مريضة / تحت العلاج حاليًا، و{len(withdrawals)} فترة انتظار حليب نشطة." if sick else f"لا توجد أبقار مريضة حاليًا ({len(withdrawals)} فترة انتظار نشطة).",
            f"{len(sick)} vache(s) malade(s) / sous traitement actuellement, et {len(withdrawals)} délai(s) d’attente actif(s)." if sick else f"Aucune vache malade actuellement ({len(withdrawals)} attente(s) active(s)).",
            f"There are {len(sick)} sick/treated animal(s) currently, and {len(withdrawals)} active milk withdrawal(s)." if sick else f"No sick animals currently ({len(withdrawals)} active milk withdrawal(s)).",
        )
        tbl = {
            "title": _loc(lang, "الأبقار المريضة والعلاجات", "Vaches malades et traitements", "Sick cows & treatments"),
            "columns": [_loc(lang, "البقرة", "Vache", "Cow"), _loc(lang, "الأعراض", "Symptôme", "Symptom"), _loc(lang, "العلاج", "Traitement", "Treatment"), _loc(lang, "التاريخ", "Date", "Date"), _loc(lang, "الانتظار", "Attente", "Withdrawal")],
            "rows": rows,
        }
        chart = None
        if op == "trend":
            by_type: dict[str, int] = {}
            for ev in all_health:
                lbl = dp.localize_event_type(ev.get("event_type"), lang)
                by_type[lbl] = by_type.get(lbl, 0) + 1
            if by_type:
                chart = {"kind": "bars", "title": title, "subtitle": p_lbl, "unit": "", "colors": ["#b3261e"], "items": [{"label": k, "values": [v]} for k, v in by_type.items()]}
        fields = [
            {"label": _loc(lang, "الحالات المريضة", "Cas malades", "Sick cases"), "value": str(len(sick))},
            {"label": _loc(lang, "انتظار الحليب", "Attentes lait", "Withdrawals"), "value": str(len(withdrawals))},
            {"label": _loc(lang, "حملات قادمة", "Campagnes à venir", "Upcoming campaigns"), "value": str(len(campaigns))},
        ]
        return _pack(
            reply=reply, domain="health", operation=op, lang=lang, win=win,
            card={"badge": badge, "title": title, "subtitle": p_lbl, "summary": reply, "fields": fields},
            chart=chart, tables=[tbl] if rows else [],
            quick_actions=[
                {"label": _loc(lang, "فتح الصحة", "Ouvrir Santé", "Open Health"), "kind": "nav", "target": "#/health", "primary": True},
                {"label": _loc(lang, "قارن مع الشهر الماضي", "Comparer au mois dernier", "Compare with last month"), "kind": "ask", "target": _loc(lang, "قارن الصحة مع الشهر الماضي", "Comparer la santé avec le mois dernier", "Compare health with last month")},
            ],
            extra_data={"sick_rows": sick, "sick_count": len(sick), "withdrawals": list(withdrawals)},
            slots=slots,
        )

    # Trend / Summary
    by_type_cnt: dict[str, int] = {}
    for ev in all_health:
        lbl = dp.localize_event_type(ev.get("event_type"), lang)
        by_type_cnt[lbl] = by_type_cnt.get(lbl, 0) + 1
    chart = {"kind": "bars", "title": title, "subtitle": p_lbl, "unit": "", "colors": ["#b3261e"], "items": [{"label": k, "values": [v]} for k, v in by_type_cnt.items()]} if by_type_cnt else None
    reply = _loc(
        lang,
        f"الملخص الصحي ({p_lbl}): {len(sick)} حالة مريضة، {len(withdrawals)} فترة انتظار، {len(all_health)} حدث صحي، و{len(campaigns)} حملة تطعيم قادمة.",
        f"Bilan sanitaire ({p_lbl}) : {len(sick)} cas malade(s), {len(withdrawals)} attente(s) lait, {len(all_health)} événement(s) et {len(campaigns)} campagne(s) à venir.",
        f"Health summary ({p_lbl}): {len(sick)} sick case(s), {len(withdrawals)} milk withdrawal(s), {len(all_health)} health event(s), and {len(campaigns)} upcoming campaign(s).",
    )
    fields = [
        {"label": _loc(lang, "حالات مريضة", "Malades", "Sick"), "value": str(len(sick))},
        {"label": _loc(lang, "انتظار الحليب", "Attentes lait", "Withdrawals"), "value": str(len(withdrawals))},
        {"label": _loc(lang, "أحداث صحية", "Événements", "Health events"), "value": str(len(all_health))},
    ]
    return _pack(
        reply=reply, domain="health", operation=op, lang=lang, win=win,
        card={"badge": badge, "title": title, "subtitle": p_lbl, "summary": reply, "fields": fields},
        chart=chart,
        quick_actions=[
            {"label": _loc(lang, "قائمة الأبقار المريضة", "Liste des vaches malades", "Sick cows list"), "kind": "ask", "target": _loc(lang, "قائمة الأبقار المريضة", "Liste des vaches malades", "List sick cows"), "primary": True},
            {"label": _loc(lang, "فتح الصحة", "Ouvrir Santé", "Open Health"), "kind": "nav", "target": "#/health"},
        ],
        extra_data={"sick_rows": sick, "sick_count": len(sick), "withdrawals": list(withdrawals)},
        slots=slots,
    )
