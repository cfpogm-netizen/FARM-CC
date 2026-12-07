"""Milk production queries."""
from __future__ import annotations

from datetime import date, timedelta
from statistics import mean
from typing import Any, Callable

from ._common import (
    _find_cow,
    _fmt,
    _loc,
    _pack,
    _period_label,
)

def _query_milk(db: Any, today: date, lang: str, slots: dict[str, Any], win: dict[str, Any]) -> dict[str, Any]:
    op = slots["operation"]
    filters = slots["filters"]
    cow_id = filters.get("cow_id")
    limit = int(filters.get("limit") or 5)
    cfg = db.settings()
    milk_price = float(cfg.get("milk_price") or 0.0)
    badge = _loc(lang, "الحليب", "Lait", "Milk")
    p_lbl = _period_label(win, lang)

    # 1. Specific cow milk
    if cow_id:
        cow = _find_cow(db, cow_id)
        cow_num = cow["number"] if cow else str(cow_id)
        if op == "summary" or op == "detail" or op == "trend" or op == "list":
            q_start = win["start_iso"] if win["days"] > 1 else (today - timedelta(days=13)).isoformat()
            rows = db.con.execute(
                "SELECT day, liters, fat, protein, somatic_cell_count FROM cow_milk "
                "WHERE LOWER(cow_number)=LOWER(?) AND day BETWEEN ? AND ? ORDER BY day ASC",
                (cow_num, q_start, win["end_iso"]),
            ).fetchall()
            if not rows:
                rows = list(reversed(db.con.execute(
                    "SELECT day, liters, fat, protein, somatic_cell_count FROM cow_milk "
                    "WHERE LOWER(cow_number)=LOWER(?) ORDER BY day DESC LIMIT 14",
                    (cow_num,),
                ).fetchall()))
            pts = [{"label": str(r["day"])[5:], "day": str(r["day"]), "value": round(float(r["liters"]), 2)} for r in rows]
            if not pts:
                reply = _loc(
                    lang,
                    f"لا توجد قياسات حليب مسجلة للبقرة {cow_num} في هذه الفترة.",
                    f"Aucun relevé de lait enregistré pour la vache {cow_num} sur cette période.",
                    f"No milk records found for cow {cow_num} in this period.",
                )
                return _pack(
                    reply=reply, domain="milk", operation=op, lang=lang, win=win,
                    card={"badge": badge, "title": _loc(lang, f"حليب البقرة {cow_num}", f"Lait — Vache {cow_num}", f"Milk — Cow {cow_num}"), "subtitle": p_lbl, "summary": reply, "fields": []},
                    quick_actions=[{"label": _loc(lang, "فتح الحليب", "Ouvrir Lait", "Open Milk"), "kind": "nav", "target": "#/milk", "primary": True}],
                    extra_data={"cow_number": cow_num}, slots=slots,
                )
            avg_v = mean(p["value"] for p in pts)
            tot_v = sum(p["value"] for p in pts)
            last_p = pts[-1]
            title = _loc(lang, f"إنتاج حليب البقرة {cow_num}", f"Production lait — Vache {cow_num}", f"Milk production — Cow {cow_num}")
            reply = _loc(
                lang,
                f"البقرة {cow_num}: آخر حلبة {_fmt(last_p['value'])} ل ({last_p['day']})، المتوسط {_fmt(avg_v)} ل/يوم بإجمالي {_fmt(tot_v)} ل خلال {len(pts)} يومًا.",
                f"Vache {cow_num} : dernier relevé {_fmt(last_p['value'])} L ({last_p['day']}), moyenne {_fmt(avg_v)} L/j, total {_fmt(tot_v)} L sur {len(pts)} jour(s).",
                f"Cow {cow_num}: latest {_fmt(last_p['value'])} L ({last_p['day']}), avg {_fmt(avg_v)} L/d, total {_fmt(tot_v)} L over {len(pts)} day(s).",
            )
            chart = {"kind": "line", "title": title, "subtitle": f"{_fmt(avg_v)} L/d", "unit": "L", "color": "#2c74a7", "points": pts}
            tbl = {
                "title": title,
                "columns": [_loc(lang, "التاريخ", "Date", "Date"), _loc(lang, "الحليب (ل)", "Lait (L)", "Milk (L)")],
                "rows": [[p["day"], _fmt(p["value"])] for p in reversed(pts[-15:])],
            }
            fields = [
                {"label": _loc(lang, "آخر حلبة", "Dernier relevé", "Latest"), "value": f"{_fmt(last_p['value'])} L"},
                {"label": _loc(lang, "المتوسط اليومي", "Moyenne / j", "Daily avg"), "value": f"{_fmt(avg_v)} L"},
                {"label": _loc(lang, "الإجمالي", "Total", "Total"), "value": f"{_fmt(tot_v)} L"},
            ]
            return _pack(
                reply=reply, domain="milk", operation=op, lang=lang, win=win,
                card={"badge": badge, "title": title, "subtitle": p_lbl, "summary": reply, "fields": fields},
                chart=chart, tables=[tbl],
                quick_actions=[
                    {"label": _loc(lang, "قارن مع الشهر الماضي", "Comparer au mois dernier", "Compare with last month"), "kind": "ask", "target": _loc(lang, f"قارن حليب البقرة {cow_num} مع الشهر الماضي", f"Comparer le lait de la vache {cow_num} au mois dernier", f"Compare cow {cow_num} milk with last month"), "primary": True},
                    {"label": _loc(lang, "فتح الحليب", "Ouvrir Lait", "Open Milk"), "kind": "nav", "target": "#/milk"},
                ],
                extra_data={"cow_number": cow_num, "cow_id": cow["id"] if cow else None},
                slots=slots,
            )

    # 2. Top / Bottom milk producing cows
    if op in {"top", "bottom"}:
        q_start = win["start_iso"] if win["days"] > 1 else (today - timedelta(days=29)).isoformat()
        order = "DESC" if op == "top" else "ASC"
        rows = db.con.execute(
            f"""
            SELECT cm.cow_number,
                   ROUND(AVG(cm.liters), 2) AS avg_l,
                   ROUND(SUM(cm.liters), 1) AS total_l,
                   COUNT(*) AS n_days,
                   MAX(cm.day) AS last_day
            FROM cow_milk cm
            WHERE cm.day BETWEEN ? AND ?
            GROUP BY cm.cow_number
            ORDER BY avg_l {order}, total_l {order}
            LIMIT ?
            """,
            (q_start, win["end_iso"], limit),
        ).fetchall()
        if not rows:
            rows = db.con.execute(
                f"""
                SELECT cm.cow_number,
                       ROUND(AVG(cm.liters), 2) AS avg_l,
                       ROUND(SUM(cm.liters), 1) AS total_l,
                       COUNT(*) AS n_days,
                       MAX(cm.day) AS last_day
                FROM cow_milk cm
                GROUP BY cm.cow_number
                ORDER BY avg_l {order}, total_l {order}
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        is_top = op == "top"
        title = _loc(
            lang,
            f"{'أعلى' if is_top else 'أقل'} {limit} أبقار إنتاجًا للحليب",
            f"Top {limit} des vaches les {'plus' if is_top else 'moins'} productives",
            f"{'Top' if is_top else 'Lowest'} {limit} milk producing cows",
        )
        if not rows:
            reply = _loc(lang, "لا توجد قياسات حليب فردية للأبقار.", "Aucune donnée individuelle de lait par vache.", "No individual cow milk data recorded.")
            return _pack(
                reply=reply, domain="milk", operation=op, lang=lang, win=win,
                card={"badge": badge, "title": title, "subtitle": p_lbl, "summary": reply, "fields": []},
                quick_actions=[{"label": _loc(lang, "فتح الحليب", "Ouvrir Lait", "Open Milk"), "kind": "nav", "target": "#/milk", "primary": True}],
                slots=slots,
            )
        t_rows = []
        items = []
        for idx, r in enumerate(rows, 1):
            t_rows.append([str(idx), str(r["cow_number"]), _fmt(r["avg_l"]), _fmt(r["total_l"]), str(r["last_day"] or "—")])
            items.append({"label": str(r["cow_number"]), "values": [float(r["avg_l"] or 0)]})
        best = rows[0]
        reply = _loc(
            lang,
            f"{title}: تتصدر القائمة البقرة {best['cow_number']} بمتوسط {_fmt(best['avg_l'])} ل/يوم ({_fmt(best['total_l'])} ل إجماليًا).",
            f"{title} : en tête, la vache {best['cow_number']} avec {_fmt(best['avg_l'])} L/j en moyenne ({_fmt(best['total_l'])} L au total).",
            f"{title}: led by cow {best['cow_number']} at {_fmt(best['avg_l'])} L/day average ({_fmt(best['total_l'])} L total).",
        )
        tbl = {
            "title": title,
            "columns": ["#", _loc(lang, "البقرة", "Vache", "Cow"), _loc(lang, "المتوسط (ل/ي)", "Moy. (L/j)", "Avg (L/d)"), _loc(lang, "الإجمالي (ل)", "Total (L)", "Total (L)"), _loc(lang, "آخر حلبة", "Dernier jour", "Last day")],
            "rows": t_rows,
        }
        chart = {"kind": "bars", "title": title, "subtitle": p_lbl, "unit": "L/d", "colors": ["#2c74a7" if is_top else "#d97706"], "items": items}
        fields = [
            {"label": _loc(lang, "الأولى في القائمة", "1re de la liste", "#1 Ranked"), "value": f"{best['cow_number']} ({_fmt(best['avg_l'])} L/j)"},
            {"label": _loc(lang, "عدد الأبقار", "Vaches classées", "Cows ranked"), "value": str(len(rows))},
        ]
        return _pack(
            reply=reply, domain="milk", operation=op, lang=lang, win=win,
            card={"badge": badge, "title": title, "subtitle": p_lbl, "summary": reply, "fields": fields},
            chart=chart, tables=[tbl],
            quick_actions=[
                {"label": _loc(lang, "مخطط الحليب", "Graphique du lait", "Show milk chart"), "kind": "ask", "target": _loc(lang, "مخطط الحليب آخر 14 يوم", "Graphique du lait sur 14 jours", "Milk chart last 14 days"), "primary": True},
                {"label": _loc(lang, "فتح الحليب", "Ouvrir Lait", "Open Milk"), "kind": "nav", "target": "#/milk"},
            ],
            extra_data={"cows_list": [{"number": str(r["cow_number"]), "avg_milk": r["avg_l"]} for r in rows]},
            slots=slots,
        )

    # Helper for herd milk aggregate over [s, e]
    def _milk_agg(s_iso: str, e_iso: str) -> tuple[list[dict[str, Any]], float, float, float]:
        m_rows = db.con.execute(
            "SELECT day, lactating, delivered, calves_milk, self_milk FROM milk WHERE day BETWEEN ? AND ? ORDER BY day ASC",
            (s_iso, e_iso),
        ).fetchall()
        pts: list[dict[str, Any]] = []
        tot_liters = 0.0
        lact_vals: list[float] = []
        if m_rows:
            for r in m_rows:
                val = float(r["delivered"] or 0.0) + float(r["calves_milk"] or 0.0) + float(r["self_milk"] or 0.0)
                if val <= 0 and r["delivered"] is not None:
                    val = float(r["delivered"] or 0.0)
                tot_liters += val
                if r["lactating"]:
                    lact_vals.append(float(r["lactating"]))
                pts.append({"label": str(r["day"])[5:], "day": str(r["day"]), "value": round(val, 1)})
        else:
            cm_rows = db.con.execute(
                "SELECT day, SUM(liters) AS total_l, COUNT(DISTINCT cow_number) AS n_cows "
                "FROM cow_milk WHERE day BETWEEN ? AND ? GROUP BY day ORDER BY day ASC",
                (s_iso, e_iso),
            ).fetchall()
            for r in cm_rows:
                val = float(r["total_l"] or 0.0)
                tot_liters += val
                if r["n_cows"]:
                    lact_vals.append(float(r["n_cows"]))
                pts.append({"label": str(r["day"])[5:], "day": str(r["day"]), "value": round(val, 1)})
        avg_day = (tot_liters / len(pts)) if pts else 0.0
        avg_lact = mean(lact_vals) if lact_vals else 0.0
        per_cow = (avg_day / avg_lact) if avg_lact > 0 else 0.0
        return pts, tot_liters, avg_day, per_cow

    # 3. Compare milk period vs previous period
    if op == "compare":
        cur_pts, cur_tot, cur_avg, cur_cow = _milk_agg(win["start_iso"], win["end_iso"])
        prv_pts, prv_tot, prv_avg, prv_cow = _milk_agg(win["prev_start_iso"], win["prev_end_iso"])
        diff_tot = cur_tot - prv_tot
        diff_pct = ((diff_tot / prv_tot) * 100.0) if prv_tot > 0 else None
        pct_str = f"{diff_pct:+.1f}%" if diff_pct is not None else "—"
        title = _loc(lang, "مقارنة إنتاج الحليب", "Comparaison de la production laitière", "Milk production comparison")
        cur_lbl = f"{win['start_iso']} → {win['end_iso']}"
        prv_lbl = f"{win['prev_start_iso']} → {win['prev_end_iso']}"
        reply = _loc(
            lang,
            f"مقارنة الحليب ({cur_lbl} مقابل {prv_lbl}): الإجمالي الحالي {_fmt(cur_tot)} ل (متوسط {_fmt(cur_avg)} ل/يوم) مقابل {_fmt(prv_tot)} ل سابقًا (الفارق {_fmt(diff_tot)} ل / {pct_str}).",
            f"Comparaison lait ({cur_lbl} vs {prv_lbl}) : {_fmt(cur_tot)} L (moy. {_fmt(cur_avg)} L/j) contre {_fmt(prv_tot)} L précédemment (écart {_fmt(diff_tot)} L / {pct_str}).",
            f"Milk comparison ({cur_lbl} vs {prv_lbl}): {_fmt(cur_tot)} L (avg {_fmt(cur_avg)} L/d) vs {_fmt(prv_tot)} L previously (diff {_fmt(diff_tot)} L / {pct_str}).",
        )
        chart = {
            "kind": "bars",
            "title": title,
            "subtitle": pct_str,
            "unit": "L",
            "colors": ["#94a3b8", "#2c74a7"],
            "items": [
                {"label": _loc(lang, "الفترة السابقة", "Période préc.", "Previous"), "values": [round(prv_tot, 1)]},
                {"label": _loc(lang, "الفترة الحالية", "Période act.", "Current"), "values": [round(cur_tot, 1)]},
            ],
        }
        tbl = {
            "title": title,
            "columns": [_loc(lang, "المؤشر", "Indicateur", "Metric"), _loc(lang, "الحالي", "Actuel", "Current"), _loc(lang, "السابق", "Précédent", "Previous"), _loc(lang, "الفارق", "Écart", "Change")],
            "rows": [
                [_loc(lang, "الإجمالي (ل)", "Total (L)", "Total (L)"), _fmt(cur_tot), _fmt(prv_tot), f"{diff_tot:+.1f} ({pct_str})"],
                [_loc(lang, "المتوسط اليومي (ل/ي)", "Moyenne / j (L)", "Daily avg (L/d)"), _fmt(cur_avg), _fmt(prv_avg), f"{cur_avg - prv_avg:+.1f}"],
                [_loc(lang, "لتر / بقرة / يوم", "L / vache / j", "L / cow / d"), _fmt(cur_cow), _fmt(prv_cow), f"{cur_cow - prv_cow:+.1f}"],
            ],
        }
        fields = [
            {"label": _loc(lang, "الإجمالي الحالي", "Total actuel", "Current total"), "value": f"{_fmt(cur_tot)} L"},
            {"label": _loc(lang, "الفترة السابقة", "Période préc.", "Previous"), "value": f"{_fmt(prv_tot)} L"},
            {"label": _loc(lang, "التغير", "Variation", "Change"), "value": pct_str},
        ]
        return _pack(
            reply=reply, domain="milk", operation="compare", lang=lang, win=win,
            card={"badge": badge, "title": title, "subtitle": f"{cur_lbl} vs {prv_lbl}", "summary": reply, "fields": fields},
            chart=chart, tables=[tbl],
            quick_actions=[
                {"label": _loc(lang, "مخطط الاتجاه", "Courbe de tendance", "Show trend chart"), "kind": "ask", "target": _loc(lang, "مخطط الحليب هذا الشهر", "Graphique du lait ce mois", "Milk chart this month"), "primary": True},
                {"label": _loc(lang, "أعلى الأبقار", "Top vaches", "Top milk cows"), "kind": "ask", "target": _loc(lang, "أعلى 5 أبقار إنتاجًا للحليب", "Top 5 vaches laitières", "Top 5 milk cows")},
            ],
            slots=slots,
        )

    # 4. Trend / Chart OR Summary / List
    # If trend requested with default 1-day window, expand to 14 days
    if op == "trend" and not slots["period"].get("explicit"):
        win = {
            **win,
            "code": "14d",
            "start": today - timedelta(days=13),
            "start_iso": (today - timedelta(days=13)).isoformat(),
            "days": 14,
        }
        p_lbl = _period_label(win, lang)

    pts, tot_liters, avg_day, per_cow = _milk_agg(win["start_iso"], win["end_iso"])
    if not pts and win["code"] == "today":
        # Check latest milk record so user gets real state instead of empty zero
        last_m = db.con.execute("SELECT day, lactating, delivered, calves_milk, self_milk FROM milk ORDER BY day DESC LIMIT 1").fetchone()
        recent_pts, recent_tot, recent_avg, recent_cow = _milk_agg((today - timedelta(days=6)).isoformat(), today.isoformat())
        if last_m:
            last_val = float(last_m["delivered"] or 0) + float(last_m["calves_milk"] or 0) + float(last_m["self_milk"] or 0)
            reply = _loc(
                lang,
                f"لم يُسجَّل حليب اليوم ({today.isoformat()}) بعد. آخر تسجيل في {last_m['day']}: {_fmt(last_val)} ل (المتوسط خلال 7 أيام: {_fmt(recent_avg)} ل/يوم، {_fmt(recent_cow)} ل/بقرة).",
                f"Aucune saisie de lait pour aujourd’hui ({today.isoformat()}). Dernier relevé le {last_m['day']} : {_fmt(last_val)} L (moy. 7 j : {_fmt(recent_avg)} L/j, {_fmt(recent_cow)} L/vache).",
                f"No milk logged for today ({today.isoformat()}) yet. Latest entry on {last_m['day']}: {_fmt(last_val)} L (7d avg: {_fmt(recent_avg)} L/d, {_fmt(recent_cow)} L/cow).",
            )
            pts, tot_liters, avg_day, per_cow = recent_pts, recent_tot, recent_avg, recent_cow
        else:
            reply = _loc(lang, "لا توجد بيانات حليب مسجلة حاليًا.", "Aucune donnée de lait enregistrée pour le moment.", "No milk data recorded yet.")
    elif op == "trend":
        title = _loc(lang, "مخطط إنتاج الحليب", "Évolution de la production laitière", "Milk production trend")
        reply = _loc(
            lang,
            f"مخطط الحليب ({p_lbl}): الإجمالي {_fmt(tot_liters)} ل، المتوسط اليومي {_fmt(avg_day)} ل/يوم ({_fmt(per_cow)} ل/بقرة).",
            f"Graphique du lait ({p_lbl}) : total {_fmt(tot_liters)} L, moyenne {_fmt(avg_day)} L/j ({_fmt(per_cow)} L/vache).",
            f"Milk chart ({p_lbl}): total {_fmt(tot_liters)} L, daily avg {_fmt(avg_day)} L/d ({_fmt(per_cow)} L/cow).",
        )
    else:
        rev_est = tot_liters * milk_price if milk_price > 0 else None
        rev_txt = _loc(lang, f" (قيمة تقديرية {_fmt(rev_est, 0)} دج)", f" (valeur est. {_fmt(rev_est, 0)} DA)", f" (est. {_fmt(rev_est, 0)} DA)") if rev_est else ""
        reply = _loc(
            lang,
            f"حالة الحليب ({p_lbl}): الإجمالي {_fmt(tot_liters)} ل، المتوسط {_fmt(avg_day)} ل/يوم، {_fmt(per_cow)} ل/بقرة{rev_txt}.",
            f"Situation du lait ({p_lbl}) : total {_fmt(tot_liters)} L, moyenne {_fmt(avg_day)} L/j, {_fmt(per_cow)} L/vache{rev_txt}.",
            f"Milk status ({p_lbl}): total {_fmt(tot_liters)} L, avg {_fmt(avg_day)} L/d, {_fmt(per_cow)} L/cow{rev_txt}.",
        )

    title = _loc(lang, "إنتاج الحليب", "Production laitière", "Milk Production")
    chart = {"kind": "line", "title": title, "subtitle": f"{_fmt(avg_day)} L/d", "unit": "L", "color": "#2c74a7", "points": pts} if pts else None
    tbls = []
    if op in {"list", "detail"} and pts:
        tbls.append({
            "title": title,
            "columns": [_loc(lang, "التاريخ", "Date", "Date"), _loc(lang, "الكمية (ل)", "Volume (L)", "Volume (L)")],
            "rows": [[p["day"], _fmt(p["value"])] for p in reversed(pts[-30:])],
        })
    fields = [
        {"label": _loc(lang, "الإجمالي", "Total", "Total"), "value": f"{_fmt(tot_liters)} L"},
        {"label": _loc(lang, "المتوسط اليومي", "Moyenne / j", "Daily avg"), "value": f"{_fmt(avg_day)} L"},
        {"label": _loc(lang, "لتر / بقرة", "L / vache", "L / cow"), "value": f"{_fmt(per_cow)} L"},
    ]
    if milk_price > 0 and tot_liters > 0:
        fields.append({"label": _loc(lang, "العائد التقديري", "Revenu estimé", "Est. revenue"), "value": f"{_fmt(tot_liters * milk_price, 0)} DA"})
    return _pack(
        reply=reply, domain="milk", operation=op, lang=lang, win=win,
        card={"badge": badge, "title": title, "subtitle": p_lbl, "summary": reply, "fields": fields},
        chart=chart, tables=tbls,
        quick_actions=[
            {"label": _loc(lang, "اعطيني المخطط", "Voir le graphique", "Show chart"), "kind": "ask", "target": _loc(lang, "اعطيني المخطط", "Graphique du lait sur 14 jours", "Show milk chart"), "primary": op != "trend"},
            {"label": _loc(lang, "قارن مع الشهر الماضي", "Comparer au mois dernier", "Compare with last month"), "kind": "ask", "target": _loc(lang, "قارن مع الشهر الماضي", "Comparer avec le mois dernier", "Compare with last month")},
            {"label": _loc(lang, "أعلى 5 أبقار", "Top 5 vaches", "Top 5 cows"), "kind": "ask", "target": _loc(lang, "أعلى 5 أبقار إنتاجًا للحليب", "Top 5 vaches laitières", "Top 5 milk cows")},
        ],
        slots=slots,
    )
