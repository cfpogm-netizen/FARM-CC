"""Health and withdrawal queries."""
from __future__ import annotations

from datetime import date, timedelta
from typing import Any, Callable

from ._common import (
    _find_cow,
    _find_species_animal,
    _loc,
    _pack,
    _period_label,
    _safe_rows,
    _species_active_withdrawals,
    dp,
)


def _query_species_sick(db: Any, today: date, lang: str, lookback_days: int = 14) -> list[dict[str, Any]]:
    today_iso = today.isoformat()
    since_iso = (today - timedelta(days=max(1, lookback_days))).isoformat()
    by_key: dict[tuple[str, str], dict[str, Any]] = {}

    sick_animals = _safe_rows(
        db,
        """SELECT sa.*, at.name AS species_name_en, at.name_fr AS species_name_fr, at.name_ar AS species_name_ar
           FROM species_animals sa
           LEFT JOIN animal_types at ON at.code = sa.animal_type_code
           WHERE LOWER(COALESCE(sa.status, '')) = 'sick'
           ORDER BY sa.id DESC""",
    )
    for r in sick_animals:
        sp = str(r.get("animal_type_code") or "")
        tag = str(r.get("tag_or_batch") or r.get("name") or r["id"])
        latest_log = _safe_rows(
            db,
            "SELECT * FROM species_health_logs WHERE animal_type_code=? AND animal_ref_id=? ORDER BY event_date DESC, id DESC LIMIT 1",
            (sp, int(r["id"])),
        )
        lg = latest_log[0] if latest_log else {}
        by_key[(sp, tag)] = {
            "cow_id": tag,
            "animal_type": sp,
            "species_code": sp,
            "animal_id": int(r["id"]),
            "symptom": str(lg.get("title") or _loc(lang, "حالة مريضة", "Cas malade", "Sick")),
            "treatment": str(lg.get("treatment") or "—"),
            "date": str(lg.get("event_date") or today_iso),
            "withdrawal_until": str(lg.get("withdrawal_until") or ""),
        }

    for w in _species_active_withdrawals(db, today):
        sp = str(w.get("animal_type_code") or "")
        tag = str(w.get("animal_number") or w.get("title") or sp)
        key = (sp, tag)
        if key not in by_key:
            by_key[key] = {
                "cow_id": tag,
                "animal_type": sp,
                "species_code": sp,
                "animal_id": w.get("animal_ref_id"),
                "symptom": str(w.get("title") or w.get("event_type") or "—"),
                "treatment": str(w.get("treatment") or w.get("details") or "—"),
                "date": str(w.get("event_date") or today_iso),
                "withdrawal_until": str(w.get("withdrawal_until") or ""),
            }
        elif not by_key[key]["withdrawal_until"]:
            by_key[key]["withdrawal_until"] = str(w.get("withdrawal_until") or "")

    recent_logs = _safe_rows(
        db,
        """SELECT h.*, sa.tag_or_batch, sa.name AS animal_name
           FROM species_health_logs h
           LEFT JOIN species_animals sa ON sa.id = h.animal_ref_id
           WHERE h.event_date >= ? AND LOWER(COALESCE(h.event_type, '')) IN ('disease', 'treatment', 'mastitis')
           ORDER BY h.event_date DESC, h.id DESC""",
        (since_iso,),
    )
    for lg in recent_logs:
        sp = str(lg.get("animal_type_code") or "")
        tag = str(lg.get("tag_or_batch") or lg.get("animal_name") or lg.get("title") or sp)
        key = (sp, tag)
        if key not in by_key:
            by_key[key] = {
                "cow_id": tag,
                "animal_type": sp,
                "species_code": sp,
                "animal_id": lg.get("animal_ref_id"),
                "symptom": str(lg.get("title") or lg.get("event_type") or "—"),
                "treatment": str(lg.get("treatment") or lg.get("notes") or "—"),
                "date": str(lg.get("event_date") or today_iso),
                "withdrawal_until": str(lg.get("withdrawal_until") or ""),
            }

    return list(by_key.values())


def _query_health(db: Any, today: date, lang: str, slots: dict[str, Any], win: dict[str, Any]) -> dict[str, Any]:
    op = slots["operation"]
    filters = slots["filters"]
    cow_id = filters.get("cow_id")
    badge = _loc(lang, "الصحة", "Santé", "Health")
    p_lbl = _period_label(win, lang)

    if cow_id:
        cow = _find_cow(db, cow_id)
        if cow is None:
            sp_animal = _find_species_animal(db, cow_id)
            if sp_animal is not None:
                sp_code = str(sp_animal.get("animal_type_code") or "")
                tag = str(sp_animal.get("tag_or_batch") or sp_animal.get("name") or sp_animal["id"])
                sp_evs = _safe_rows(
                    db,
                    "SELECT event_type, event_date, title, treatment, withdrawal_until, notes "
                    "FROM species_health_logs WHERE animal_type_code=? AND animal_ref_id=? "
                    "ORDER BY event_date DESC, id DESC LIMIT 20",
                    (sp_code, int(sp_animal["id"])),
                )
                title = _loc(lang, f"السجل الصحي — {tag}", f"Dossier sanitaire — {tag}", f"Health record — {tag}")
                rows = [
                    [str(r.get("event_date") or "—"), str(r.get("event_type") or "—"), str(r.get("treatment") or r.get("title") or r.get("notes") or "—"), str(r.get("withdrawal_until") or "—")]
                    for r in sp_evs
                ]
                reply = _loc(
                    lang,
                    f"{tag}: {len(rows)} سجل(ات) صحية." if rows else f"{tag}: لا توجد سجلات صحية.",
                    f"{tag} : {len(rows)} événement(s) sanitaire(s)." if rows else f"{tag} : aucun événement sanitaire.",
                    f"{tag}: {len(rows)} health record(s)." if rows else f"{tag}: no health records.",
                )
                tbl = {"title": title, "columns": [_loc(lang, "التاريخ", "Date", "Date"), _loc(lang, "النوع", "Type", "Type"), _loc(lang, "التفاصيل", "Détails", "Details"), _loc(lang, "فترة الانتظار", "Attente", "Withdrawal")], "rows": rows}
                return _pack(
                    reply=reply, domain="health", operation="detail", lang=lang, win=win,
                    card={"badge": badge, "title": title, "subtitle": tag, "summary": reply, "fields": [{"label": _loc(lang, "الأحداث", "Événements", "Events"), "value": str(len(rows))}]},
                    tables=[tbl] if rows else [],
                    quick_actions=[{"label": _loc(lang, "فتح الصحة", "Ouvrir Santé", "Open Health"), "kind": "nav", "target": f"#/species/{sp_code}/health", "primary": True}],
                    extra_data={"species_code": sp_code, "tag_or_batch": tag, "animal_id": int(sp_animal["id"])},
                    slots=slots,
                )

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

    lookback = max(14, win["days"])
    cow_sick = dp.query_sick_cows(db, today, lookback_days=lookback)
    sp_sick = _query_species_sick(db, today, lang, lookback_days=lookback)
    sick = cow_sick + sp_sick

    cow_withdrawals = list(db.active_withdrawals(today))
    species_withdrawals = _species_active_withdrawals(db, today)
    withdrawals = cow_withdrawals + species_withdrawals

    campaigns = [c for c in db.rows("health_campaigns", "campaign_date") if str(c.get("campaign_date") or "") >= today.isoformat()]
    all_cow_health = db.health_events()
    all_sp_health = _safe_rows(db, "SELECT * FROM species_health_logs ORDER BY event_date ASC, id ASC")
    combined_health = all_cow_health + all_sp_health
    all_health = (
        [e for e in combined_health if win["start_iso"] <= str(e.get("event_date") or "") <= win["end_iso"]]
        if win["days"] > 1 else combined_health[-20:]
    )

    if op == "compare":
        ev_cur = [e for e in combined_health if win["start_iso"] <= str(e.get("event_date") or "") <= win["end_iso"]]
        ev_prv = [e for e in combined_health if win["prev_start_iso"] <= str(e.get("event_date") or "") <= win["prev_end_iso"]]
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
            f"يوجد {len(sick)} حالة مريضة / تحت العلاج حاليًا، و{len(withdrawals)} فترة انتظار نشطة." if sick else f"لا توجد حيوانات مريضة حاليًا ({len(withdrawals)} فترة انتظار نشطة).",
            f"{len(sick)} animal(aux) malade(s) / sous traitement actuellement, et {len(withdrawals)} délai(s) d’attente actif(s)." if sick else f"Aucun animal malade actuellement ({len(withdrawals)} attente(s) active(s)).",
            f"There are {len(sick)} sick/treated animal(s) currently, and {len(withdrawals)} active withdrawal(s)." if sick else f"No sick animals currently ({len(withdrawals)} active withdrawal(s)).",
        )
        tbl = {
            "title": _loc(lang, "الحيوانات المريضة والعلاجات", "Animaux malades et traitements", "Sick animals & treatments"),
            "columns": [_loc(lang, "الحيوان", "Animal", "Animal"), _loc(lang, "الأعراض", "Symptôme", "Symptom"), _loc(lang, "العلاج", "Traitement", "Treatment"), _loc(lang, "التاريخ", "Date", "Date"), _loc(lang, "الانتظار", "Attente", "Withdrawal")],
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
            {"label": _loc(lang, "مدد الانتظار", "Attentes actives", "Withdrawals"), "value": str(len(withdrawals))},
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
            extra_data={
                "sick_rows": sick,
                "sick_count": len(sick),
                "species_sick_count": len(sp_sick),
                "withdrawals": withdrawals,
                "species_withdrawals": species_withdrawals,
            },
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
        f"Bilan sanitaire ({p_lbl}) : {len(sick)} cas malade(s), {len(withdrawals)} attente(s), {len(all_health)} événement(s) et {len(campaigns)} campagne(s) à venir.",
        f"Health summary ({p_lbl}): {len(sick)} sick case(s), {len(withdrawals)} withdrawal(s), {len(all_health)} health event(s), and {len(campaigns)} upcoming campaign(s).",
    )
    fields = [
        {"label": _loc(lang, "حالات مريضة", "Malades", "Sick"), "value": str(len(sick))},
        {"label": _loc(lang, "مدد الانتظار", "Attentes actives", "Withdrawals"), "value": str(len(withdrawals))},
        {"label": _loc(lang, "أحداث صحية", "Événements", "Health events"), "value": str(len(all_health))},
    ]
    return _pack(
        reply=reply, domain="health", operation=op, lang=lang, win=win,
        card={"badge": badge, "title": title, "subtitle": p_lbl, "summary": reply, "fields": fields},
        chart=chart,
        quick_actions=[
            {"label": _loc(lang, "قائمة الحيوانات المريضة", "Liste des animaux malades", "Sick animals list"), "kind": "ask", "target": _loc(lang, "قائمة الأبقار المريضة", "Liste des vaches malades", "List sick cows"), "primary": True},
            {"label": _loc(lang, "فتح الصحة", "Ouvrir Santé", "Open Health"), "kind": "nav", "target": "#/health"},
        ],
        extra_data={
            "sick_rows": sick,
            "sick_count": len(sick),
            "species_sick_count": len(sp_sick),
            "withdrawals": withdrawals,
            "species_withdrawals": species_withdrawals,
        },
        slots=slots,
    )
