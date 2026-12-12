"""Statistiques laitières, séries temporelles, projections et tendances."""
from __future__ import annotations

import calendar
import math
import re
import unicodedata
from datetime import date, datetime, timedelta
from statistics import mean

from backend.code_preload.default_values import (
    COW_SETTINGS_DEFAULTS,
    GLOBAL_APP_DEFAULTS,
    IA_KEYS,
    PHASE_SHARE_TOLERANCE_PCT,
    RACES,
)

from .herd import MONTHS, parse_date, _d, milk_per_animal


def milk_monthly(rows: list[dict], year: int, cfg: dict) -> dict:
    """Équivalent de la feuille PL : moyenne L/vache/jour par mois, puis L et kg par vache et par an."""
    out = []
    for m in range(1, 13):
        sel = [r for r in rows if (d := _d(r, "day")) and d.year == year and d.month == m and r.get("delivered") not in (None, "")]
        dim = calendar.monthrange(year, m)[1]
        if not sel:
            out.append({"month": MONTHS[m - 1], "days": 0, "lactating": None, "delivered": None,
                        "calves": None, "self": None, "avg": None})
            continue
        lact = round(mean(float(r["lactating"]) for r in sel if r.get("lactating")) or 0)
        dl = sum(float(r["delivered"]) for r in sel)
        cv = sum(float(r.get("calves_milk") or 0) for r in sel)
        sf = sum(float(r.get("self_milk") or 0) for r in sel)
        avg = round((dl + cv + sf) / lact / dim, 2) if lact else None
        out.append({"month": MONTHS[m - 1], "days": len(sel), "lactating": lact, "delivered": dl,
                    "calves": cv, "self": sf, "avg": avg})
    avgs = [x["avg"] for x in out if x["avg"] is not None]
    yearly = round(mean(avgs), 2) if avgs else None
    return {"months": out, "avg_day": yearly,
            "l_per_cow_year": round(yearly * cfg["lactation_days"], 0) if yearly else None,
            "kg_per_cow_year": round(yearly * cfg["lactation_days"] * cfg["kg_per_litre"], 0) if yearly else None,
            "total_delivered": sum(x["delivered"] or 0 for x in out)}


def latest_month_avg(rows, cfg):
    years = sorted({d.year for r in rows if (d := _d(r, "day"))})
    for y in reversed(years):
        res = milk_monthly(rows, y, cfg)
        for m in reversed(res["months"]):
            if m["avg"] is not None:
                return m["month"], y, m["avg"]
    return None


def cow_milk_stats(records: list[dict], today: date) -> dict:
    """Statistiques du lait individuel à partir des relevés (table cow_milk)."""
    pts = sorted(((_d(r, "day"), float(r["liters"])) for r in records if _d(r, "day")), key=lambda t: t[0])
    if not pts:
        return {"n": 0, "avg": None, "avg7": None, "avg30": None, "best": None, "last": None, "series": []}

    def window(days):
        v = [l for d, l in pts if 0 <= (today - d).days < days]
        return round(mean(v), 1) if v else None
    return {"n": len(pts), "avg": round(mean(l for _, l in pts), 1), "avg7": window(7), "avg30": window(30),
            "best": max(l for _, l in pts), "last": pts[-1], "series": pts}


def cow_lactation_projection(records: list[dict], calving_date, today: date) -> dict:
    calving = parse_date(calving_date)
    if not calving:
        return {"days_in_milk": None, "peak": None, "projected_305": None, "curve": []}
    points = sorted(
        ((_d(row, "day"), float(row["liters"])) for row in records if _d(row, "day")
         and calving <= _d(row, "day") <= today),
        key=lambda point: point[0])
    if not points:
        return {"days_in_milk": (today - calving).days + 1, "peak": None, "projected_305": None, "curve": []}
    days_in_milk = (today - calving).days + 1
    observed_days = min(days_in_milk, 305)
    total = sum(liters for _, liters in points)
    projected = round(total / len(points) * min(305, max(observed_days, 1)), 1)
    curve = [((day - calving).days + 1, liters) for day, liters in points]
    return {"days_in_milk": days_in_milk, "peak": max(liters for _, liters in points),
            "projected_305": projected, "curve": curve}


def herd_recent_avg(rows: list[dict], today: date, days: int = 30):
    """Moyenne L/vache/jour du troupeau sur les derniers jours saisis (feuille lait)."""
    vals = []
    for r in rows:
        d = _d(r, "day")
        v = milk_per_animal(r)
        if d and v is not None and 0 <= (today - d).days < days:
            vals.append(v)
    return round(mean(vals), 1) if vals else None


def milk_series(rows: list[dict], n: int = 30) -> list[tuple]:
    """Les n derniers jours de lait livré : [(date, litres)]"""
    pts = sorted(((d, float(r["delivered"])) for r in rows if (d := _d(r, "day")) and r.get("delivered") not in (None, "")),
                 key=lambda t: t[0])
    return pts[-n:]


def milk_trends(rows: list[dict]) -> dict:
    """Agrège la production laitière du troupeau par jour, semaine ISO et mois."""
    by_day: dict[date, dict] = {}
    for r in rows:
        d = _d(r, "day")
        if d is None:
            continue
        if not any(r.get(k) not in (None, "") for k in ("delivered", "calves_milk", "self_milk")):
            continue
        dl = float(r.get("delivered") or 0.0)
        cv = float(r.get("calves_milk") or 0.0)
        sf = float(r.get("self_milk") or 0.0)
        lact = float(r.get("lactating") or 0.0)
        b = by_day.setdefault(d, {"delivered": 0.0, "calves_milk": 0.0, "self_milk": 0.0, "lact_vals": []})
        b["delivered"] += dl
        b["calves_milk"] += cv
        b["self_milk"] += sf
        if lact > 0:
            b["lact_vals"].append(lact)

    daily = []
    weekly_map: dict[tuple[int, int], dict] = {}
    monthly_map: dict[tuple[int, int], dict] = {}

    for d in sorted(by_day):
        b = by_day[d]
        dl = round(b["delivered"], 1)
        cv = round(b["calves_milk"], 1)
        sf = round(b["self_milk"], 1)
        tot = round(b["delivered"] + b["calves_milk"] + b["self_milk"], 1)
        lact = round(mean(b["lact_vals"]), 1) if b["lact_vals"] else None
        per_cow = round((b["delivered"] + b["calves_milk"] + b["self_milk"]) / lact, 2) if lact and lact > 0 else None
        iso_d = d.isoformat()
        daily.append({
            "key": iso_d,
            "start": iso_d,
            "end": iso_d,
            "days": 1,
            "delivered": dl,
            "calves_milk": cv,
            "self_milk": sf,
            "total": tot,
            "avg_daily_total": tot,
            "lactating": lact,
            "per_cow": per_cow,
        })

        iso = d.isocalendar()
        wk_key = (iso[0], iso[1])
        wb = weekly_map.setdefault(wk_key, {
            "days": 0, "delivered": 0.0, "calves_milk": 0.0, "self_milk": 0.0,
            "total_with_lact": 0.0, "lact_sum": 0.0, "lact_vals": [],
        })
        wb["days"] += 1
        wb["delivered"] += b["delivered"]
        wb["calves_milk"] += b["calves_milk"]
        wb["self_milk"] += b["self_milk"]
        if lact and lact > 0:
            wb["total_with_lact"] += (b["delivered"] + b["calves_milk"] + b["self_milk"])
            wb["lact_sum"] += lact
            wb["lact_vals"].append(lact)

        mo_key = (d.year, d.month)
        mb = monthly_map.setdefault(mo_key, {
            "days": 0, "delivered": 0.0, "calves_milk": 0.0, "self_milk": 0.0,
            "total_with_lact": 0.0, "lact_sum": 0.0, "lact_vals": [],
        })
        mb["days"] += 1
        mb["delivered"] += b["delivered"]
        mb["calves_milk"] += b["calves_milk"]
        mb["self_milk"] += b["self_milk"]
        if lact and lact > 0:
            mb["total_with_lact"] += (b["delivered"] + b["calves_milk"] + b["self_milk"])
            mb["lact_sum"] += lact
            mb["lact_vals"].append(lact)

    weekly = []
    for (yr, wk) in sorted(weekly_map):
        wb = weekly_map[(yr, wk)]
        dl = round(wb["delivered"], 1)
        cv = round(wb["calves_milk"], 1)
        sf = round(wb["self_milk"], 1)
        tot = round(wb["delivered"] + wb["calves_milk"] + wb["self_milk"], 1)
        w_start = date.fromisocalendar(yr, wk, 1)
        w_end = w_start + timedelta(days=6)
        lact = round(mean(wb["lact_vals"]), 1) if wb["lact_vals"] else None
        per_cow = round(wb["total_with_lact"] / wb["lact_sum"], 2) if wb["lact_sum"] > 0 else None
        weekly.append({
            "key": f"{yr}-W{wk:02d}",
            "year": yr,
            "week": wk,
            "start": w_start.isoformat(),
            "end": w_end.isoformat(),
            "days": wb["days"],
            "delivered": dl,
            "calves_milk": cv,
            "self_milk": sf,
            "total": tot,
            "avg_daily_total": round(tot / wb["days"], 1) if wb["days"] else 0.0,
            "lactating": lact,
            "per_cow": per_cow,
        })

    monthly = []
    for (yr, mo) in sorted(monthly_map):
        mb = monthly_map[(yr, mo)]
        dl = round(mb["delivered"], 1)
        cv = round(mb["calves_milk"], 1)
        sf = round(mb["self_milk"], 1)
        tot = round(mb["delivered"] + mb["calves_milk"] + mb["self_milk"], 1)
        m_start = date(yr, mo, 1)
        m_end = date(yr, mo, calendar.monthrange(yr, mo)[1])
        lact = round(mean(mb["lact_vals"]), 1) if mb["lact_vals"] else None
        per_cow = round(mb["total_with_lact"] / mb["lact_sum"], 2) if mb["lact_sum"] > 0 else None
        monthly.append({
            "key": f"{yr}-{mo:02d}",
            "year": yr,
            "month": mo,
            "start": m_start.isoformat(),
            "end": m_end.isoformat(),
            "days": mb["days"],
            "delivered": dl,
            "calves_milk": cv,
            "self_milk": sf,
            "total": tot,
            "avg_daily_total": round(tot / mb["days"], 1) if mb["days"] else 0.0,
            "lactating": lact,
            "per_cow": per_cow,
        })

    return {"daily": daily, "weekly": weekly, "monthly": monthly}
