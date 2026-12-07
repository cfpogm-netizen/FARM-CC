"""Reproduction queries."""
from __future__ import annotations

from datetime import date, timedelta
from typing import Any, Callable

from ._common import (
    L,
    _find_cow,
    _fmt,
    _loc,
    _pack,
    _period_label,
    dp,
)

def _query_repro(db: Any, today: date, lang: str, slots: dict[str, Any], win: dict[str, Any]) -> dict[str, Any]:
    op = slots["operation"]
    filters = slots["filters"]
    cow_id = filters.get("cow_id")
    cfg = db.settings()
    badge = _loc(lang, "التكاثر", "Reproduction", "Reproduction")
    p_lbl = _period_label(win, lang)

    if cow_id:
        cow = _find_cow(db, cow_id)
        if cow:
            st = L.cow_status(cow, today, cfg)
            num = cow["number"]
            exp_c = st["exp_calving"].isoformat() if st.get("exp_calving") else "—"
            exp_d = st["exp_dry"].isoformat() if st.get("exp_dry") else "—"
            title = _loc(lang, f"تكاثر البقرة {num}", f"Reproduction — Vache {num}", f"Reproduction — Cow {num}")
            reply = _loc(
                lang,
                f"البقرة {num}: عدد التلقيحات {st['n_ia']}، الولادة المتوقعة {exp_c}، التجفيف المتوقع {exp_d}.",
                f"Vache {num} : {st['n_ia']} IA, vêlage prévu {exp_c}, tarissement prévu {exp_d}.",
                f"Cow {num}: {st['n_ia']} AI(s), expected calving {exp_c}, expected dry-off {exp_d}.",
            )
            fields = [
                {"label": _loc(lang, "التلقيحات", "IA", "AIs"), "value": str(st["n_ia"])},
                {"label": _loc(lang, "الولادة المتوقعة", "Vêlage prévu", "Exp. calving"), "value": exp_c},
                {"label": _loc(lang, "التجفيف المتوقع", "Tarissement", "Exp. dry-off"), "value": exp_d},
            ]
            return _pack(
                reply=reply, domain="repro", operation="detail", lang=lang, win=win,
                card={"badge": badge, "title": title, "subtitle": num, "summary": reply, "fields": fields},
                quick_actions=[{"label": _loc(lang, "فتح التكاثر", "Ouvrir Reproduction", "Open Reproduction"), "kind": "nav", "target": "#/repro", "primary": True}],
                extra_data={"cow_number": num, "cow_id": cow["id"]},
                slots=slots,
            )

    raw_cows = db.rows("cows")
    raw_heifers = db.rows("heifers")
    raw_calves = db.rows("calves")
    stats = L.herd_stats(raw_cows, raw_calves, raw_heifers, today, cfg)
    upcoming = L.upcoming_calvings(raw_cows, raw_heifers, today, cfg, 6)

    phase_counts = {"open": 0, "heat": 0, "inseminated": 0, "pregnant": 0, "dry": 0}
    for c in raw_cows:
        ias = [c.get(f"ia{i}") for i in range(1, 8) if c.get(f"ia{i}")]
        if c.get("iaf"):
            phase_counts["pregnant"] += 1
        elif c.get("dry_date") and (L._d(c, "dry_date") or today) <= today:
            phase_counts["dry"] += 1
        elif ias:
            phase_counts["inseminated"] += 1
        elif c.get("heat1"):
            phase_counts["heat"] += 1
        else:
            phase_counts["open"] += 1

    if op == "list" or filters.get("statuses"):
        tbl_res = dp.query_cows_table(db, today, filters=filters.get("statuses") or [], limit=filters.get("limit"), lang=lang)
        rows = [[r["number"], r["phase_label"], r["group"], r["avg_milk"]] for r in tbl_res["rows"]]
        title = _loc(lang, "قائمة التكاثر للأبقار", "Liste reproduction des vaches", "Cows Reproduction List")
        reply = _loc(
            lang,
            f"تم العثور على {tbl_res['matched_total']} بقرة مطابقة (حامل: {phase_counts['pregnant']}، جافة: {phase_counts['dry']}، ملقحة: {phase_counts['inseminated']}).",
            f"{tbl_res['matched_total']} vache(s) correspondante(s) (gestantes : {phase_counts['pregnant']}, taries : {phase_counts['dry']}, inséminées : {phase_counts['inseminated']}).",
            f"Found {tbl_res['matched_total']} matching cow(s) (pregnant: {phase_counts['pregnant']}, dry: {phase_counts['dry']}, inseminated: {phase_counts['inseminated']}).",
        )
        tbl = {"title": title, "columns": [_loc(lang, "البقرة", "Vache", "Cow"), _loc(lang, "الحالة", "Statut", "Status"), _loc(lang, "المجموعة", "Groupe", "Group"), _loc(lang, "الحليب", "Lait", "Milk")], "rows": rows}
        return _pack(
            reply=reply, domain="repro", operation=op, lang=lang, win=win,
            card={"badge": badge, "title": title, "subtitle": p_lbl, "summary": reply, "fields": [{"label": _loc(lang, "الحوامل", "Gestantes", "Pregnant"), "value": str(phase_counts["pregnant"])}, {"label": _loc(lang, "الجافات", "Taries", "Dry"), "value": str(phase_counts["dry"])}]},
            tables=[tbl],
            quick_actions=[{"label": _loc(lang, "فتح التكاثر", "Ouvrir Reproduction", "Open Reproduction"), "kind": "nav", "target": "#/repro", "primary": True}],
            extra_data={"cows_list": tbl_res["rows"]},
            slots=slots,
        )

    title = _loc(lang, "مؤشرات التكاثر", "Indicateurs de reproduction", "Reproduction Overview")
    chart = {
        "kind": "bars", "title": title, "subtitle": p_lbl, "unit": "",
        "colors": ["#4c9a3a"],
        "items": [{"label": dp.localize_phase(k, lang), "values": [v]} for k, v in phase_counts.items()],
    }
    reply = _loc(
        lang,
        f"حالة التكاثر: {phase_counts['pregnant']} حامل، {phase_counts['inseminated']} ملقحة، {phase_counts['dry']} جافة، {phase_counts['open']} مفتوحة. متوسط IVV: {_fmt(stats.get('avg_ivv'), 0)} يوم، IVC1: {_fmt(stats.get('avg_ivc1'), 0)} يوم.",
        f"Reproduction : {phase_counts['pregnant']} gestante(s), {phase_counts['inseminated']} inséminée(s), {phase_counts['dry']} tarie(s), {phase_counts['open']} ouverte(s). IVV moy. : {_fmt(stats.get('avg_ivv'), 0)} j, IVC1 : {_fmt(stats.get('avg_ivc1'), 0)} j.",
        f"Reproduction: {phase_counts['pregnant']} pregnant, {phase_counts['inseminated']} inseminated, {phase_counts['dry']} dry, {phase_counts['open']} open. Avg IVV: {_fmt(stats.get('avg_ivv'), 0)} d, IVC1: {_fmt(stats.get('avg_ivc1'), 0)} d.",
    )
    fields = [
        {"label": _loc(lang, "حامل", "Gestantes", "Pregnant"), "value": str(phase_counts["pregnant"])},
        {"label": _loc(lang, "ملقحة", "Inséminées", "Inseminated"), "value": str(phase_counts["inseminated"])},
        {"label": "IVV", "value": f"{_fmt(stats.get('avg_ivv'), 0)} j"},
        {"label": "IVC1", "value": f"{_fmt(stats.get('avg_ivc1'), 0)} j"},
    ]
    tbls = []
    if upcoming:
        tbls.append({
            "title": _loc(lang, "الولادات القادمة", "Vêlages à venir", "Upcoming calvings"),
            "columns": [_loc(lang, "الشهر", "Mois", "Month"), _loc(lang, "العدد", "Nombre", "Count")],
            "rows": [[str(u.get("label") or u.get("month")), str(u.get("count") or 0)] for u in upcoming],
        })
    return _pack(
        reply=reply, domain="repro", operation=op, lang=lang, win=win,
        card={"badge": badge, "title": title, "subtitle": p_lbl, "summary": reply, "fields": fields},
        chart=chart if op in {"trend", "compare", "summary"} else None,
        tables=tbls,
        quick_actions=[
            {"label": _loc(lang, "الأبقار الحوامل", "Vaches gestantes", "Pregnant cows"), "kind": "ask", "target": _loc(lang, "قائمة الأبقار الحوامل", "Liste des vaches gestantes", "List pregnant cows"), "primary": True},
            {"label": _loc(lang, "فتح التكاثر", "Ouvrir Reproduction", "Open Reproduction"), "kind": "nav", "target": "#/repro"},
        ],
        slots=slots,
    )
