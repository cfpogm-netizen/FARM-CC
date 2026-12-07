"""Clinical and herd SQLite queries."""
from __future__ import annotations

import re
from datetime import date, timedelta
from typing import Any, Callable

from ._common import (
    L,
    _loc,
)
from .localize import (
    _animal_tag_map,
    localize_animal_kind,
    localize_event_type,
    localize_phase,
)

def query_sick_cows(db: Any, today: date, lookback_days: int = 14) -> list[dict[str, Any]]:
    """Aggregate sick cows across active withdrawals, clinical events, high SCC, and open health tasks."""
    if db is None:
        return []
    today_iso = today.isoformat()
    since_iso = (today - timedelta(days=max(1, lookback_days))).isoformat()
    tags = _animal_tag_map(db)

    try:
        all_events = db.health_events()
    except Exception:
        all_events = []

    try:
        withdrawals = db.active_withdrawals(today)
    except Exception:
        withdrawals = []

    clinical_types = {"disease", "mastitis", "treatment", "vet_visit", "fever", "illness", "injury"}
    clinical_kw_re = re.compile(
        r"mammite|mastitis|fievre|fièvre|fever|malad|sick|infect|abces|boiterie|diarrh|"
        r"حمى|التهاب|مرض|مريض|ضرع|علاج|بيطر|عدوى|عرج",
        re.IGNORECASE,
    )

    by_animal: dict[tuple[str, str], dict[str, Any]] = {}

    # 1. Active milk withdrawals (highest priority clinical indicator)
    for ev in withdrawals:
        kind = str(ev.get("animal_type") or "cow")
        aid = int(ev.get("animal_id") or 0)
        num = str(ev.get("animal_number") or tags.get((kind, aid)) or aid or "—")
        key = (kind, num)
        entry = by_animal.setdefault(key, {
            "cow_id": num,
            "animal_type": kind,
            "animal_id": aid,
            "symptoms": [],
            "treatments": [],
            "date": str(ev.get("event_date") or today_iso),
            "withdrawal_until": str(ev.get("withdrawal_until") or ""),
            "sources": set(),
        })
        entry["sources"].add("withdrawal")
        detail = str(ev.get("details") or "").strip()
        if detail and detail not in entry["symptoms"]:
            entry["symptoms"].append(detail)
        elif str(ev.get("event_type") or "") and str(ev.get("event_type")) not in entry["symptoms"]:
            entry["symptoms"].append(str(ev.get("event_type")))
        if ev.get("event_type") == "treatment" and detail and detail not in entry["treatments"]:
            entry["treatments"].append(detail)

    # 2. Recent clinical events (even if no withdrawal_until was recorded)
    for ev in all_events:
        ev_date = str(ev.get("event_date") or "")
        ev_type = str(ev.get("event_type") or "").lower()
        details = str(ev.get("details") or "").strip()
        scc = ev.get("somatic_cell_count")
        is_recent = ev_date >= since_iso
        w_until = str(ev.get("withdrawal_until") or "")
        w_active = bool(w_until and w_until >= today_iso)
        is_clinical = (
            ev_type in clinical_types
            or (scc is not None and float(scc or 0) >= 200000)
            or bool(details and clinical_kw_re.search(details))
        )
        if not (w_active or (is_recent and is_clinical)):
            continue
        kind = str(ev.get("animal_type") or "cow")
        aid = int(ev.get("animal_id") or 0)
        num = str(ev.get("animal_number") or tags.get((kind, aid)) or aid or "—")
        key = (kind, num)
        entry = by_animal.setdefault(key, {
            "cow_id": num,
            "animal_type": kind,
            "animal_id": aid,
            "symptoms": [],
            "treatments": [],
            "date": ev_date or today_iso,
            "withdrawal_until": w_until,
            "sources": set(),
        })
        entry["sources"].add("event")
        if scc is not None and float(scc or 0) >= 200000:
            scc_note = f"SCC {int(float(scc)):,}/mL"
            if scc_note not in entry["symptoms"]:
                entry["symptoms"].append(scc_note)
        if ev_type == "treatment":
            if details and details not in entry["treatments"]:
                entry["treatments"].append(details)
        elif details and details not in entry["symptoms"]:
            entry["symptoms"].append(details)
        elif ev_type and ev_type not in entry["symptoms"]:
            entry["symptoms"].append(ev_type)

    # 3. Open health/vet care tasks linked to animals
    try:
        open_tasks = [t for t in db.rows("care_tasks") if not t.get("completed")]
    except Exception:
        open_tasks = []
    for tk in open_tasks:
        title = str(tk.get("title") or "").strip()
        details = str(tk.get("details") or "").strip()
        if not clinical_kw_re.search(f"{title} {details}"):
            continue
        aid = tk.get("animal_id")
        kind = str(tk.get("animal_type") or "cow")
        if aid is None:
            continue
        num = str(tags.get((kind, int(aid))) or aid)
        key = (kind, num)
        entry = by_animal.setdefault(key, {
            "cow_id": num,
            "animal_type": kind,
            "animal_id": int(aid),
            "symptoms": [],
            "treatments": [],
            "date": str(tk.get("due_date") or today_iso),
            "withdrawal_until": "",
            "sources": set(),
        })
        entry["sources"].add("task")
        note = title or details
        if note and note not in entry["symptoms"]:
            entry["symptoms"].append(note)

    # Attach historical treatment notes for matched sick cows
    for (kind, num), entry in by_animal.items():
        if not entry["treatments"]:
            tr_evs = [
                e for e in all_events
                if str(e.get("event_type") or "").lower() == "treatment"
                and str(e.get("animal_number") or tags.get((str(e.get("animal_type") or "cow"), int(e.get("animal_id") or 0))) or "") == num
            ]
            if tr_evs and tr_evs[0].get("details"):
                entry["treatments"].append(str(tr_evs[0]["details"]))

    rows: list[dict[str, Any]] = []
    for (kind, num), entry in sorted(by_animal.items(), key=lambda kv: str(kv[0][1])):
        rows.append({
            "cow_id": num,
            "animal_type": kind,
            "animal_id": entry["animal_id"],
            "symptom": " · ".join(entry["symptoms"]) or localize_event_type("disease", "en"),
            "treatment": " · ".join(entry["treatments"]) or "—",
            "date": entry["date"],
            "withdrawal_until": entry["withdrawal_until"],
            "sources": sorted(entry["sources"]),
        })
    return rows


def query_events_list(
    db: Any,
    today: date,
    *,
    start_date: str | None = None,
    end_date: str | None = None,
    limit: int = 25,
    lang: str = "fr",
) -> dict[str, Any]:
    """Query events in [start_date, end_date] with resolved tag numbers & localized labels."""
    if db is None:
        return {"events": [], "start_date": start_date, "end_date": end_date, "fallback_recent": False}
    tags = _animal_tag_map(db)
    fallback_recent = False
    if start_date and end_date:
        rows = db.con.execute(
            "SELECT id, animal_type, animal_id, event_type, event_date, details, withdrawal_until, somatic_cell_count "
            "FROM events WHERE event_date BETWEEN ? AND ? ORDER BY event_date DESC, id DESC LIMIT ?",
            (start_date, end_date, max(1, min(int(limit), 100))),
        ).fetchall()
    else:
        rows = db.con.execute(
            "SELECT id, animal_type, animal_id, event_type, event_date, details, withdrawal_until, somatic_cell_count "
            "FROM events ORDER BY event_date DESC, id DESC LIMIT ?",
            (max(1, min(int(limit), 100)),),
        ).fetchall()
        fallback_recent = True

    events: list[dict[str, Any]] = []
    for r in rows:
        kind = str(r["animal_type"] or "cow")
        aid = int(r["animal_id"] or 0)
        num = tags.get((kind, aid), f"#{aid}")
        ev_type = str(r["event_type"] or "other")
        events.append({
            "id": int(r["id"]),
            "event_date": str(r["event_date"] or ""),
            "animal_type": kind,
            "animal_label": localize_animal_kind(kind, lang),
            "animal_id": aid,
            "animal_number": num,
            "event_type": ev_type,
            "event_type_label": localize_event_type(ev_type, lang),
            "details": str(r["details"] or "—"),
            "withdrawal_until": str(r["withdrawal_until"] or ""),
            "somatic_cell_count": r["somatic_cell_count"],
        })
    return {
        "events": events,
        "start_date": start_date,
        "end_date": end_date,
        "fallback_recent": fallback_recent,
    }


def query_cows_table(
    db: Any,
    today: date,
    *,
    filters: list[str] | None = None,
    limit: int | None = None,
    lang: str = "fr",
) -> dict[str, Any]:
    """Query structured herd rows with status, 7d milk average, group, and clinical flags."""
    if db is None:
        return {"rows": [], "total_cows": 0, "matched_total": 0}
    cfg = db.settings()
    raw_cows = db.rows("cows", "number")
    groups_map = {str(g["id"]): str(g.get("name") or "") for g in db.rows("cow_groups")}
    sick_map = {
        str(r["cow_id"]).lower(): r
        for r in query_sick_cows(db, today)
        if r.get("animal_type") == "cow"
    }

    since_7 = (today - timedelta(days=7)).isoformat()
    milk_avg_map: dict[str, float] = {}
    try:
        mrows = db.con.execute(
            "SELECT LOWER(cow_number) AS cnum, ROUND(AVG(liters), 1) AS avg_l "
            "FROM cow_milk WHERE day >= ? GROUP BY LOWER(cow_number)",
            (since_7,),
        ).fetchall()
        for mr in mrows:
            if mr["avg_l"] is not None:
                milk_avg_map[str(mr["cnum"])] = float(mr["avg_l"])
    except Exception:
        pass

    active_filters = set(filters or [])
    enriched: list[dict[str, Any]] = []
    for cow in raw_cows:
        num = str(cow.get("number") or f"#{cow.get('id')}")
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

        sick_info = sick_map.get(num.lower())
        is_sick = sick_info is not None
        avg_milk = milk_avg_map.get(num.lower())

        # Apply filters
        if "sick" in active_filters and not is_sick:
            continue
        if "pregnant" in active_filters and phase != "pregnant":
            continue
        if "dry" in active_filters and phase != "dry":
            continue
        if "open" in active_filters and phase in {"pregnant", "dry"}:
            continue
        if "lactating" in active_filters and phase == "dry":
            continue
        if "low_milk" in active_filters and (avg_milk is None or avg_milk >= 12.0):
            continue

        alerts_list = list(st.get("alerts") or [])
        if sick_info:
            health_str = f"{_loc(lang, 'مريضة', 'Malade', 'Sick')}: {sick_info['symptom']}"
        elif alerts_list:
            health_str = ", ".join(alerts_list)
        else:
            health_str = _loc(lang, "سليمة", "Saine", "Healthy")

        enriched.append({
            "id": cow.get("id"),
            "number": num,
            "race": str(cow.get("race") or "—"),
            "group": groups_map.get(str(cow.get("group_id") or ""), "—"),
            "lactation_no": cow.get("lactation_no") if cow.get("lactation_no") is not None else "—",
            "phase": phase,
            "phase_label": localize_phase(phase, lang),
            "avg_milk": f"{avg_milk:.1f} L" if avg_milk is not None else "—",
            "health": health_str,
            "is_sick": is_sick,
        })

    matched_total = len(enriched)
    shown = enriched[:limit] if (limit is not None and limit > 0) else enriched
    return {
        "rows": shown,
        "total_cows": len(raw_cows),
        "matched_total": matched_total,
    }


def _vaccines_due(db: Any, today: date, horizon_days: int = 7) -> list[dict[str, Any]]:
    if db is None:
        return []
    horizon = (today + timedelta(days=horizon_days)).isoformat()
    try:
        return [
            dict(c) for c in db.rows("health_campaigns", "campaign_date")
            if str(c.get("campaign_date") or "") <= horizon
        ]
    except Exception:
        return []
