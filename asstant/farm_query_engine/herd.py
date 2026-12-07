"""Herd composition and alert queries."""
from __future__ import annotations

from datetime import date, timedelta
from statistics import mean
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

def _query_herd(db: Any, today: date, lang: str, slots: dict[str, Any], win: dict[str, Any]) -> dict[str, Any]:
    op = slots["operation"]
    filters = slots["filters"]
    cow_id = filters.get("cow_id")
    kind = filters.get("animal_kind")
    badge = _loc(lang, "القطيع", "Troupeau", "Herd")
    p_lbl = _period_label(win, lang)

    if cow_id:
        cow = _find_cow(db, cow_id)
        if cow:
            num = cow["number"]
            cfg = db.settings()
            st = L.cow_status(cow, today, cfg)
            avg_row = db.con.execute(
                "SELECT ROUND(AVG(liters), 1) AS avg_l FROM cow_milk WHERE LOWER(cow_number)=LOWER(?) AND day >= ?",
                (num, (today - timedelta(days=7)).isoformat()),
            ).fetchone()
            avg_l = avg_row["avg_l"] if avg_row else None
            w = db.latest_weight("cow", cow["id"])
            title = _loc(lang, f"ملف البقرة {num}", f"Fiche vache {num}", f"Cow {num} Profile")
            reply = _loc(
                lang,
                f"البقرة {num} ({cow.get('race') or '—'}): الرضاعة {cow.get('lactation_no') or '—'}، متوسط الحليب {_fmt(avg_l)} ل/يوم، آخر وزن {_fmt(w)} كغ.",
                f"Vache {num} ({cow.get('race') or '—'}) : lactation {cow.get('lactation_no') or '—'}, lait moy. {_fmt(avg_l)} L/j, poids {_fmt(w)} kg.",
                f"Cow {num} ({cow.get('race') or '—'}): lactation {cow.get('lactation_no') or '—'}, avg milk {_fmt(avg_l)} L/d, weight {_fmt(w)} kg.",
            )
            fields = [
                {"label": _loc(lang, "السلالة", "Race", "Breed"), "value": str(cow.get("race") or "—")},
                {"label": _loc(lang, "الحليب 7 أيام", "Lait 7 j", "7d Milk"), "value": f"{_fmt(avg_l)} L" if avg_l is not None else "—"},
                {"label": _loc(lang, "الوزن", "Poids", "Weight"), "value": f"{_fmt(w)} kg" if w is not None else "—"},
                {"label": _loc(lang, "التنبيهات", "Alertes", "Alerts"), "value": str(len(st.get("alerts") or []))},
            ]
            return _pack(
                reply=reply, domain="herd", operation="detail", lang=lang, win=win,
                card={"badge": badge, "title": title, "subtitle": num, "summary": reply, "fields": fields},
                quick_actions=[
                    {"label": _loc(lang, "مخطط حليب البقرة", "Graphique lait", "Cow milk chart"), "kind": "ask", "target": _loc(lang, f"مخطط حليب البقرة {num}", f"Graphique lait vache {num}", f"Milk chart for cow {num}"), "primary": True},
                    {"label": _loc(lang, "السجل الصحي", "Santé", "Health"), "kind": "ask", "target": _loc(lang, f"الحالة الصحية للبقرة {num}", f"Santé de la vache {num}", f"Health of cow {num}")},
                ],
                extra_data={"cow_number": num, "cow_id": cow["id"]},
                slots=slots,
            )

    if slots.get("subtopic") == "growth":
        try:
            from asstant import farm_actions
        except ImportError:  # standalone mode (``asstant/`` on sys.path)
            import farm_actions
        series, targets = farm_actions._growth_series(db)
        title = _loc(lang, "أداء النمو (GMQ)", "Performances de croissance (GMQ)", "Growth Performance (GMQ)")
        if not series:
            reply = _loc(
                lang,
                "لا توجد قياسات وزن كافية لحساب متوسط النمو اليومي (GMQ) حاليًا.",
                "Pas encore assez de pesées pour calculer le GMQ moyen actuellement.",
                "Not enough weighing records yet to calculate average daily gain (GMQ).",
            )
            return _pack(
                reply=reply, domain="herd", operation=op, lang=lang, win=win,
                card={"badge": badge, "title": title, "subtitle": p_lbl, "summary": reply, "fields": []},
                quick_actions=[{"label": _loc(lang, "فتح النمو", "Ouvrir Croissance", "Open Growth"), "kind": "nav", "target": "#/growth", "primary": True}],
                slots=slots,
            )
        averages: dict[str, list[float]] = {}
        for item in series:
            averages.setdefault(str(item.get("category") or "Other"), []).append(float(item["gmq"]))
        below_total = sum(1 for item in series if item.get("below"))
        cat_parts = [f"{cat}: {_fmt(mean(vals), 0)} g/j" for cat, vals in sorted(averages.items())]
        reply = _loc(
            lang,
            f"أداء النمو ({len(series)} حيوانًا): {' | '.join(cat_parts)} — {below_total} دون الهدف.",
            f"Performances de croissance ({len(series)} animaux) : {' | '.join(cat_parts)} — {below_total} sous l'objectif.",
            f"Growth performance ({len(series)} animals): {' | '.join(cat_parts)} — {below_total} below target.",
        )
        chart = {
            "kind": "bars", "title": title, "subtitle": p_lbl, "unit": "g/day", "colors": ["#4c9a3a"],
            "items": [{"label": cat, "values": [round(mean(vals), 0)]} for cat, vals in sorted(averages.items())],
        }
        tbl = {
            "title": title,
            "columns": [_loc(lang, "الحيوان", "Animal", "Animal"), _loc(lang, "الفئة", "Catégorie", "Category"), "GMQ (g/j)", _loc(lang, "الهدف", "Objectif", "Target")],
            "rows": [[str(it.get("number") or it.get("id")), str(it.get("category") or "—"), _fmt(it.get("gmq"), 0), _fmt(it.get("target"), 0)] for it in series[:25]],
        }
        fields = [
            {"label": _loc(lang, "الحيوانات المقاسة", "Animaux suivis", "Tracked animals"), "value": str(len(series))},
            {"label": _loc(lang, "دون الهدف", "Sous objectif", "Below target"), "value": str(below_total)},
        ]
        return _pack(
            reply=reply, domain="herd", operation=op, lang=lang, win=win,
            card={"badge": badge, "title": title, "subtitle": p_lbl, "summary": reply, "fields": fields},
            chart=chart, tables=[tbl],
            quick_actions=[{"label": _loc(lang, "فتح النمو", "Ouvrir Croissance", "Open Growth"), "kind": "nav", "target": "#/growth", "primary": True}],
            slots=slots,
        )

    cows = db.rows("cows", "number")
    heifers = db.rows("heifers", "number")
    calves = db.rows("calves", "number")
    pens = db.rows("pens", "code")
    weights = db.rows("weights", "day")

    if kind == "heifer" and op in {"list", "count"}:
        rows = [[str(h.get("number")), str(h.get("birth") or "—"), str(h.get("iaf") or "—")] for h in heifers[:filters.get("limit") or 50]]
        title = _loc(lang, "قائمة العجلات", "Liste des génisses", "Heifers List")
        reply = _loc(lang, f"يوجد {len(heifers)} عجلة في المزرعة.", f"Il y a {len(heifers)} génisse(s) dans la ferme.", f"There are {len(heifers)} heifer(s) in the farm.")
        tbl = {"title": title, "columns": [_loc(lang, "الرقم", "Numéro", "Number"), _loc(lang, "الميلاد", "Naissance", "Birth"), "IAF"], "rows": rows}
        return _pack(
            reply=reply, domain="herd", operation=op, lang=lang, win=win,
            card={"badge": badge, "title": title, "subtitle": p_lbl, "summary": reply, "fields": [{"label": _loc(lang, "العجلات", "Génisses", "Heifers"), "value": str(len(heifers))}]},
            tables=[tbl] if op == "list" else [],
            quick_actions=[{"label": _loc(lang, "فتح القطيع", "Ouvrir Troupeau", "Open Herd"), "kind": "nav", "target": "#/herd", "primary": True}],
            slots=slots,
        )

    if kind == "calf" and op in {"list", "count"}:
        rows = [[str(c.get("number")), str(c.get("sex") or "—"), str(c.get("mother") or "—"), str(c.get("birth") or "—")] for c in calves[:filters.get("limit") or 50]]
        title = _loc(lang, "قائمة العجول", "Liste des veaux", "Calves List")
        reply = _loc(lang, f"يوجد {len(calves)} عجل في المزرعة.", f"Il y a {len(calves)} veau(x) dans la ferme.", f"There are {len(calves)} calf/calves in the farm.")
        tbl = {"title": title, "columns": [_loc(lang, "الرقم", "Numéro", "Number"), _loc(lang, "الجنس", "Sexe", "Sex"), _loc(lang, "الأم", "Mère", "Mother"), _loc(lang, "الميلاد", "Naissance", "Birth")], "rows": rows}
        return _pack(
            reply=reply, domain="herd", operation=op, lang=lang, win=win,
            card={"badge": badge, "title": title, "subtitle": p_lbl, "summary": reply, "fields": [{"label": _loc(lang, "العجول", "Veaux", "Calves"), "value": str(len(calves))}]},
            tables=[tbl] if op == "list" else [],
            quick_actions=[{"label": _loc(lang, "فتح القطيع", "Ouvrir Troupeau", "Open Herd"), "kind": "nav", "target": "#/herd", "primary": True}],
            slots=slots,
        )

    if op in {"list", "detail"} or filters.get("statuses"):
        tbl_res = dp.query_cows_table(db, today, filters=filters.get("statuses") or [], limit=filters.get("limit"), lang=lang)
        title = _loc(lang, "جدول القطيع", "Tableau du troupeau", "Herd Table")
        rows = [[r["number"], r["race"], r["group"], r["phase_label"], r["avg_milk"], r["health"]] for r in tbl_res["rows"]]
        reply = _loc(
            lang,
            f"يعرض الجدول {len(rows)} من أصل {tbl_res['matched_total']} بقرة (إجمالي الأبقار: {tbl_res['total_cows']}).",
            f"Le tableau affiche {len(rows)} sur {tbl_res['matched_total']} vache(s) (total : {tbl_res['total_cows']}).",
            f"Showing {len(rows)} of {tbl_res['matched_total']} matching cow(s) (total: {tbl_res['total_cows']}).",
        )
        tbl = {
            "title": title,
            "columns": [_loc(lang, "الرقم", "N°", "Tag"), _loc(lang, "السلالة", "Race", "Breed"), _loc(lang, "المجموعة", "Groupe", "Group"), _loc(lang, "الحالة", "Phase", "Phase"), _loc(lang, "الحليب", "Lait 7j", "Milk 7d"), _loc(lang, "الصحة", "Santé", "Health")],
            "rows": rows,
        }
        return _pack(
            reply=reply, domain="herd", operation=op, lang=lang, win=win,
            card={"badge": badge, "title": title, "subtitle": p_lbl, "summary": reply, "fields": [{"label": _loc(lang, "الأبقار", "Vaches", "Cows"), "value": str(len(cows))}, {"label": _loc(lang, "العجلات", "Génisses", "Heifers"), "value": str(len(heifers))}, {"label": _loc(lang, "العجول", "Veaux", "Calves"), "value": str(len(calves))}]},
            tables=[tbl],
            quick_actions=[{"label": _loc(lang, "فتح القطيع", "Ouvrir Troupeau", "Open Herd"), "kind": "nav", "target": "#/herd", "primary": True}],
            extra_data={"cows_list": tbl_res["rows"], "cows": len(cows)},
            slots=slots,
        )

    total = len(cows) + len(heifers) + len(calves)
    title = _loc(lang, "تركيبة القطيع", "Composition du troupeau", "Herd Composition")
    reply = _loc(
        lang,
        f"إجمالي القطيع: {total} رأس ({len(cows)} بقرة، {len(heifers)} عجلة، {len(calves)} عجل)، موزعة على {len(pens)} حظيرة ({len(weights)} قياس وزن).",
        f"Effectif total : {total} têtes ({len(cows)} vaches, {len(heifers)} génisses, {len(calves)} veaux) sur {len(pens)} parc(s) ({len(weights)} pesées).",
        f"Total herd: {total} head ({len(cows)} cows, {len(heifers)} heifers, {len(calves)} calves) across {len(pens)} pen(s) ({len(weights)} weighings).",
    )
    chart = {
        "kind": "bars", "title": title, "subtitle": p_lbl, "unit": "",
        "colors": ["#4c9a3a"],
        "items": [
            {"label": _loc(lang, "أبقار", "Vaches", "Cows"), "values": [len(cows)]},
            {"label": _loc(lang, "عجلات", "Génisses", "Heifers"), "values": [len(heifers)]},
            {"label": _loc(lang, "عجول", "Veaux", "Calves"), "values": [len(calves)]},
        ],
    }
    fields = [
        {"label": _loc(lang, "الأبقار", "Vaches", "Cows"), "value": str(len(cows))},
        {"label": _loc(lang, "العجلات", "Génisses", "Heifers"), "value": str(len(heifers))},
        {"label": _loc(lang, "العجول", "Veaux", "Calves"), "value": str(len(calves))},
        {"label": _loc(lang, "الإجمالي", "Total", "Total"), "value": str(total)},
    ]
    return _pack(
        reply=reply, domain="herd", operation=op, lang=lang, win=win,
        card={"badge": badge, "title": title, "subtitle": p_lbl, "summary": reply, "fields": fields},
        chart=chart,
        quick_actions=[
            {"label": _loc(lang, "عرض جدول الأبقار", "Tableau des vaches", "Show cows table"), "kind": "ask", "target": _loc(lang, "جدول الأبقار", "Tableau des vaches", "Show cows table"), "primary": True},
            {"label": _loc(lang, "فتح القطيع", "Ouvrir Troupeau", "Open Herd"), "kind": "nav", "target": "#/herd"},
        ],
        extra_data={"cows": len(cows), "heifers": len(heifers), "calves": len(calves)},
        slots=slots,
    )


def _query_alerts(db: Any, today: date, lang: str, slots: dict[str, Any], win: dict[str, Any]) -> dict[str, Any]:
    op = slots["operation"]
    badge = _loc(lang, "التنبيهات والمهام", "Alertes & Tâches", "Alerts & Tasks")
    p_lbl = _period_label(win, lang)

    cfg = db.settings()
    stats = L.herd_stats(db.rows("cows"), db.rows("calves"), db.rows("heifers"), today, cfg)
    withdrawals = db.active_withdrawals(today)
    open_tasks = [t for t in db.rows("care_tasks", "due_date") if not t.get("completed")]
    due_tasks = [t for t in open_tasks if str(t.get("due_date") or "") <= (today + timedelta(days=3)).isoformat()]

    calving_n = len(stats.get("alert_calving") or [])
    dry_n = len(stats.get("alert_dry") or [])
    repro_n = len(stats.get("alert_ia") or []) + len(stats.get("alert_dg") or []) + len(stats.get("alert_heifer_dg") or [])
    total_alerts = calving_n + dry_n + repro_n + len(withdrawals) + len(due_tasks)

    title = _loc(lang, "التنبيهات والمهام المستحقة", "Alertes et tâches dues", "Alerts & Due Tasks")
    reply = _loc(
        lang,
        f"التنبيهات ({today.isoformat()}): {total_alerts} تنبيه ({calving_n} ولادة قريبة، {dry_n} تجفيف، {repro_n} تكاثر، {len(withdrawals)} انتظار حليب، {len(due_tasks)} مهام مستحقة).",
        f"Alertes ({today.isoformat()}) : {total_alerts} au total ({calving_n} vêlage(s), {dry_n} tarissement(s), {repro_n} repro, {len(withdrawals)} attente(s) lait, {len(due_tasks)} tâche(s)).",
        f"Alerts ({today.isoformat()}): {total_alerts} total ({calving_n} calving, {dry_n} dry-off, {repro_n} repro, {len(withdrawals)} milk withdrawal(s), {len(due_tasks)} due task(s)).",
    )
    chart = {
        "kind": "bars", "title": title, "subtitle": p_lbl, "unit": "",
        "colors": ["#d97706"],
        "items": [
            {"label": _loc(lang, "ولادة", "Vêlage", "Calving"), "values": [calving_n]},
            {"label": _loc(lang, "تجفيف", "Tarissement", "Dry-off"), "values": [dry_n]},
            {"label": _loc(lang, "تكاثر", "Repro", "Repro"), "values": [repro_n]},
            {"label": _loc(lang, "انتظار", "Attente", "Withdrawals"), "values": [len(withdrawals)]},
            {"label": _loc(lang, "مهام", "Tâches", "Tasks"), "values": [len(due_tasks)]},
        ],
    } if op == "trend" else None
    tbls = []
    if due_tasks and op in {"list", "detail"}:
        tbls.append({
            "title": _loc(lang, "المهام المستحقة", "Tâches dues", "Due Tasks"),
            "columns": [_loc(lang, "المهمة", "Tâche", "Task"), _loc(lang, "التاريخ", "Échéance", "Due"), _loc(lang, "التفاصيل", "Détails", "Details")],
            "rows": [[str(t.get("title") or "—"), str(t.get("due_date") or "—"), str(t.get("details") or "—")] for t in due_tasks[:20]],
        })
    fields = [
        {"label": _loc(lang, "الإجمالي", "Total", "Total"), "value": str(total_alerts)},
        {"label": _loc(lang, "مهام مفتوحة", "Tâches ouvertes", "Open tasks"), "value": str(len(open_tasks))},
        {"label": _loc(lang, "انتظار الحليب", "Attentes lait", "Withdrawals"), "value": str(len(withdrawals))},
    ]
    return _pack(
        reply=reply, domain="alerts", operation=op, lang=lang, win=win,
        card={"badge": badge, "title": title, "subtitle": p_lbl, "summary": reply, "fields": fields},
        chart=chart, tables=tbls,
        quick_actions=[{"label": _loc(lang, "فتح التنبيهات", "Ouvrir Alertes", "Open Alerts"), "kind": "nav", "target": "#/alerts", "primary": True}],
        extra_data={"open_tasks_rows": open_tasks, "withdrawals": list(withdrawals)},
        slots=slots,
    )
