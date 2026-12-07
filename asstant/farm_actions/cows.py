"""Cow lookup and per-cow milk average handlers."""
from __future__ import annotations

from datetime import date, timedelta
from statistics import mean
from typing import Any, Callable

from ._common import (
    L,
    _detect_lang,
    _find_cow_row,
    _lbl,
    _phase_label,
    _render,
    _resolve_today,
)

def calc_milk_average(
    entities: dict[str, Any],
    intent_meta: dict[str, Any],
    context: dict[str, Any],
) -> tuple[str, dict[str, Any]]:
    """Calculate average milk yield for a specific cow ID or the herd over X days."""
    lang = _detect_lang(context)
    today = _resolve_today(context)
    days = int(entities.get("days") or (7 if entities.get("period") == "weekly" else 30))
    days = max(1, min(days, 3650))
    since = (today - timedelta(days=days)).isoformat()
    cow_id = entities.get("cow_id")
    group_id = entities.get("group_id")
    db = context.get("db")

    # ------------------------------------------------------------------
    # TODO (Custom DB Hook): If you run farm_actions.py outside this app,
    # replace or supplement the `db is None` branch below with your ORM
    # query for `cow_milk` / `milk_records`.
    # ------------------------------------------------------------------
    if db is None:
        target = cow_id or (f"group {group_id}" if group_id else "herd")
        data = {
            "scope": "cow" if cow_id else "herd",
            "cow_id": cow_id,
            "group_id": group_id,
            "days": days,
            "records_count": 0,
            "avg_liters": 0.0,
        }
        return _render(intent_meta, "no_data", lang, {"target": target, "days": days}), data

    if cow_id:
        cow_row = _find_cow_row(db, cow_id)
        cow_num = cow_row["number"] if cow_row else str(cow_id)
        rows = db.con.execute(
            "SELECT day, liters FROM cow_milk WHERE LOWER(cow_number)=LOWER(?) AND day>=? ORDER BY day",
            (cow_num, since),
        ).fetchall()
        if not rows:
            rows = list(reversed(db.con.execute(
                "SELECT day, liters FROM cow_milk WHERE LOWER(cow_number)=LOWER(?) ORDER BY day DESC LIMIT ?",
                (cow_num, days),
            ).fetchall()))
        if not rows:
            data = {"scope": "cow", "cow_id": cow_num, "days": days, "records_count": 0}
            return _render(intent_meta, "no_data", lang, {"target": cow_num, "days": days}), data

        liters = [float(r["liters"]) for r in rows if r["liters"] is not None]
        avg_l = round(mean(liters), 2)
        min_l = round(min(liters), 2)
        max_l = round(max(liters), 2)
        quick_actions = []
        if cow_row:
            quick_actions.append({
                "label": _lbl(f"Open Cow {cow_num}", f"Fiche vache {cow_num}", f"بطاقة البقرة {cow_num}", lang),
                "kind": "nav",
                "target": f"#/animal/cow/{cow_row['id']}",
            })
        data = {
            "scope": "cow",
            "cow_id": cow_num,
            "days": days,
            "records_count": len(liters),
            "avg_liters": avg_l,
            "min_liters": min_l,
            "max_liters": max_l,
            "quick_actions": quick_actions,
        }
        return _render(intent_meta, "cow_ok", lang, data), data

    milk_rows = db.con.execute(
        "SELECT day, lactating, delivered, calves_milk, self_milk FROM milk WHERE day>=? ORDER BY day",
        (since,),
    ).fetchall()
    if not milk_rows:
        milk_rows = list(reversed(db.con.execute(
            "SELECT day, lactating, delivered, calves_milk, self_milk FROM milk ORDER BY day DESC LIMIT ?",
            (days,),
        ).fetchall()))

    if not milk_rows:
        target = f"{'المجموعة' if lang == 'ar' else 'groupe' if lang == 'fr' else 'group'} {group_id}" if group_id else (
            "القطيع" if lang == "ar" else "le troupeau" if lang == "fr" else "the herd"
        )
        data = {"scope": "herd", "group_id": group_id, "days": days, "records_count": 0}
        return _render(intent_meta, "no_data", lang, {"target": target, "days": days}), data

    daily_totals: list[float] = []
    per_cow_vals: list[float] = []
    for r in milk_rows:
        total = float(r["delivered"] or 0) + float(r["calves_milk"] or 0) + float(r["self_milk"] or 0)
        daily_totals.append(total)
        lact = float(r["lactating"] or 0)
        if lact > 0:
            per_cow_vals.append(total / lact)

    avg_total = round(mean(daily_totals), 1) if daily_totals else 0.0
    avg_per_cow = round(mean(per_cow_vals), 2) if per_cow_vals else 0.0
    data = {
        "scope": "group" if group_id else "herd",
        "group_id": group_id,
        "days": days,
        "records_count": len(milk_rows),
        "avg_total": avg_total,
        "avg_per_cow": avg_per_cow,
        "quick_actions": [
            {"label": _lbl("Open Milk Page", "Ouvrir Lait", "فتح صفحة الحليب", lang), "kind": "nav", "target": "#/milk"},
        ],
    }
    return _render(intent_meta, "herd_ok", lang, data), data


def lookup_cow(
    entities: dict[str, Any],
    intent_meta: dict[str, Any],
    context: dict[str, Any],
) -> tuple[str, dict[str, Any]]:
    """Look up a specific cow's reproduction phase and active alerts by tag number."""
    lang = _detect_lang(context)
    today = _resolve_today(context)
    cow_id = entities.get("cow_id")
    db = context.get("db")

    if not cow_id:
        return _render(intent_meta, "missing_id", lang, {}), {
            "found": False,
            "quick_actions": [{"label": _lbl("Scan QR", "Scanner QR", "مسح QR", lang), "kind": "qr", "target": "qr"}],
        }

    if db is None:
        return _render(intent_meta, "not_found", lang, {"cow_id": cow_id}), {"found": False, "cow_id": cow_id}

    cow = _find_cow_row(db, cow_id)
    if not cow:
        return _render(intent_meta, "not_found", lang, {"cow_id": cow_id}), {"found": False, "cow_id": cow_id}

    cow = dict(cow)
    cfg = db.settings()
    st = L.cow_status(cow, today, cfg)
    ias = [cow.get(f"ia{i}") for i in range(1, 8) if cow.get(f"ia{i}")]
    if cow.get("iaf"):
        phase = "pregnant"
    elif cow.get("dry_date") and (L._d(cow, "dry_date") or today) <= today:
        phase = "dry"
    elif ias:
        phase = "inseminated"
    elif cow.get("heat1"):
        phase = "heat"
    else:
        phase = "open"

    alerts_text = ", ".join(st.get("alerts") or []) or _lbl("none", "aucune", "لا شيء", lang)
    data = {
        "found": True,
        "id": cow["id"],
        "kind": "cow",
        "number": cow["number"],
        "race": cow.get("race") or "—",
        "phase": phase,
        "phase_label": _phase_label(phase, lang),
        "lactation_no": cow.get("lactation_no") if cow.get("lactation_no") is not None else "—",
        "days_since_calving": st.get("days_since_calving") if st.get("days_since_calving") is not None else "—",
        "alerts": st.get("alerts") or [],
        "alerts_text": alerts_text,
        "quick_actions": [
            {"label": _lbl(f"Open Cow {cow['number']}", f"Ouvrir fiche {cow['number']}", f"فتح بطاقة {cow['number']}", lang), "kind": "nav", "target": f"#/animal/cow/{cow['id']}", "primary": True},
            {"label": _lbl("Milk Graph", "Graphique lait", "مخطط الحليب", lang), "kind": "ask", "target": _lbl(f"Milk graph for cow {cow['number']}", f"Graphique lait vache {cow['number']}", f"مخطط الحليب للبقرة {cow['number']}", lang)},
        ],
    }
    return _render(intent_meta, "ok", lang, data), data
