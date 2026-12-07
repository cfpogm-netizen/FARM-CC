"""Report building and period-over-period comparison."""
from __future__ import annotations

from datetime import date, timedelta

from services.core import parse_date, get_category, pen_occupancy, gmq
from services.repro import (
    first_service_conception_rate,
    overall_conception_rate,
    ai_per_conception,
    herd_pregnancy_rate,
)
from services.costs import cost_kpis


#: Which direction is an improvement for each indicator. Anything unlisted is neutral.
INDICATOR_DIRECTIONS = {
    "milk_per_cow_day": "higher",
    "milk_total": "higher",
    "conception_rate": "higher",
    "first_service_conception_rate": "higher",
    "pregnancy_rate": "higher",
    "gmq": "higher",
    "margin": "higher",
    "revenue": "higher",
    "head_count": "higher",
    "ai_per_conception": "lower",
    "calving_interval_days": "lower",
    "days_open": "lower",
    "feed_cost_per_cow_day": "lower",
    "cost_per_litre": "lower",
    "total_cost": "lower",
    "feed_share_pct": "lower",
    "replacement_cost": "lower",
}

REPORT_TYPES = ("monthly", "semi_annual", "annual")

#: Raccourci pour les KPIs de services.repro qui parlent « month/semester/year ».
_REPRO_PERIOD_NAMES = {"monthly": "month", "semi_annual": "semester", "annual": "year"}


def report_period_bounds(period_type, reference_date=None):
    """Bornes (début, fin) de la période mensuelle / semestrielle / annuelle de
    ``reference_date`` (aujourd'hui si non fournie)."""
    period = str(period_type or "monthly").lower()
    if period not in REPORT_TYPES:
        raise ValueError(f"Type de rapport invalide : {period_type!r}")
    ref = parse_date(reference_date) or date.today()
    if period == "monthly":
        start = date(ref.year, ref.month, 1)
        next_month = date(ref.year + 1, 1, 1) if ref.month == 12 else date(ref.year, ref.month + 1, 1)
        end = next_month - timedelta(days=1)
    elif period == "semi_annual":
        start_month = 1 if ref.month <= 6 else 7
        start = date(ref.year, start_month, 1)
        end = date(ref.year, 6, 30) if start_month == 1 else date(ref.year, 12, 31)
    else:  # annual
        start, end = date(ref.year, 1, 1), date(ref.year, 12, 31)
    return start, end


def previous_period(period_type, start):
    """Période calendaire précédente du même type (ex. : mois dernier, semestre
    précédent) — c'est-à-dire celle qui finit la veille de ``start``. On ne se contente
    pas de décaler sur le même nombre de jours : les mois/semestres n'ont pas tous la
    même durée.
    """
    prev_end = start - timedelta(days=1)
    return report_period_bounds(period_type, prev_end)


def herd_report(db, period_type="monthly", reference_date=None, milk_price=None):
    """Rapport d'élevage complet : sections calculées depuis la base ``db``.

    Sections : structure du troupeau par catégorie, production, alimentation,
    croissance (GMQ par catégorie), reproduction, coûts et marge, occupation des
    parcs, alertes ouvertes. Retourne la structure de ``build_report`` (+ ``previous``
    : mêmes sections pour la période précédente, prêtes pour ``compare``).
    """
    start, end = report_period_bounds(period_type, reference_date)
    prev_start, prev_end = previous_period(period_type, start)
    period_days = (end - start).days + 1

    cfg = db.settings()
    if milk_price is None:
        milk_price = cfg.get("milk_price") or 0.0

    animals = db.repro_animals()
    month_key = end.strftime("%Y-%m")
    effectif_rows = (db.effectif_for_month_or_latest(month_key)
                     if hasattr(db, "effectif_for_month_or_latest") else [])
    herd = _herd_section(animals, end, effectif_rows)
    head_count = herd["head_count"]
    sections = {
        "herd": herd,
        "production": _production_section(db, animals, start, end, period_days),
        "feeding": _feeding_section(db, start, end, period_days, head_count),
        "growth": _growth_section(db, animals, start, end),
        "reproduction": _reproduction_section(animals, period_type, start),
        "costs": _costs_section(db, start, end, period_days, head_count, milk_price),
        "pens": _pens_section(db),
        "alerts": _alerts_section(db),
    }

    report = build_report(period_type, start, end, sections)
    # période précédente, même calcul : pour la comparaison côte à côte
    prev_days = (prev_end - prev_start).days + 1
    prev_report = build_report(period_type, prev_start, prev_end,
                               _previous_sections(db, period_type, prev_start, prev_end, prev_days, milk_price))
    report["previous"] = prev_report
    return report


def _herd_section(animals, as_of, effectif_rows=None):
    """Effectif total et par catégorie (C1–C6, COW).

    L'effectif manuel (``effectif_monthly``) est prioritaire dès qu'il existe :
    c'est la source de vérité demandée par la phase 10. Sans effectif saisi, on
    retombe sur les animaux réellement enregistrés, ce qui préserve les rapports
    existants.
    """
    if effectif_rows:
        by_category = {str(row["category"]).upper(): int(row["head_count"] or 0)
                       for row in effectif_rows}
        return {"head_count": sum(by_category.values()), "by_category": by_category,
                "source": "effectif"}
    by_category = {}
    for animal in animals:
        code = get_category(animal, as_of)
        by_category[code] = by_category.get(code, 0) + 1
    return {"head_count": len(animals), "by_category": by_category, "source": "animals"}


def _production_section(db, animals, start, end, period_days):
    """Lait de la période (relevés animaux) et par vache/jour (vaches en production)."""
    start_iso, end_iso = start.isoformat(), end.isoformat()
    records = [dict(r) for r in db.con.execute(
        "SELECT animal_id, kg FROM milk_records WHERE date>=? AND date<=?", (start_iso, end_iso))]
    total_kg = round(sum(float(r["kg"] or 0.0) for r in records), 1)
    cows = [a for a in animals if get_category(a, end) == "COW"]
    cow_days = len(cows) * period_days
    return {
        "milk_total": total_kg,
        "milk_per_cow_day": round(total_kg / cow_days, 2) if cow_days > 0 else None,
        "lactating_head_count": len(cows),
        "milk_records": len(records),
    }


def _feeding_section(db, start, end, period_days, head_count):
    """Coût alimentaire de la période (table costs, catégorie feed)."""
    rows = db.costs_between(start, end)
    feed_rows = [r for r in rows if str(r.get("category") or "").lower() == "feed"]
    feed_total = round(sum(float(r.get("amount") or 0.0) for r in feed_rows), 2)
    return {
        "feed_cost_total": feed_total,
        "feed_cost_per_cow_day": round(feed_total / (head_count * period_days), 2) if head_count * period_days > 0 else None,
        "feed_entries": len(feed_rows),
    }


def _growth_section(db, animals, start, end):
    """GMQ moyen par catégorie sur les pesées de la période (1re → dernière pesée).

    Règle documentée : une seule valeur par animal, calculée entre sa première et sa
    dernière pesée de la période (et non la moyenne des GMQ entre pesées consécutives,
    plus sensible au bruit d'une pesée isolée)."""
    start_iso, end_iso = start.isoformat(), end.isoformat()
    rows = [dict(r) for r in db.con.execute(
        "SELECT animal_id, day, weight FROM weights WHERE day>=? AND day<=? ORDER BY day, id",
        (start_iso, end_iso))]
    per_animal: dict[int, list[dict]] = {}
    for row in rows:
        per_animal.setdefault(row["animal_id"], []).append(row)
    category_map = {a["id"]: a for a in animals}
    per_category: dict[str, list[float]] = {}
    for animal_id, weighings in per_animal.items():
        if len(weighings) < 2:
            continue
        first, last = weighings[0], weighings[-1]
        day1, day2 = parse_date(first["day"]), parse_date(last["day"])
        if day1 is None or day2 is None or day2 <= day1:
            continue
        animal = category_map.get(animal_id)
        if animal is None:
            continue
        value = gmq(first["weight"], day1, last["weight"], day2)
        code = get_category(animal, end)
        per_category.setdefault(code, []).append(value)
    return {f"gmq_{code}": round(sum(vals) / len(vals), 0) for code, vals in sorted(per_category.items())}


def _reproduction_section(animals, period_type, start):
    """KPIs de reproduction sur la période (services.repro, bornes incluses)."""
    period = _REPRO_PERIOD_NAMES.get(str(period_type).lower(), "month")
    return {
        "first_service_conception_rate": round(first_service_conception_rate(animals, period, start), 2),
        "conception_rate": round(overall_conception_rate(animals, period, start), 2),
        "ai_per_conception": round(ai_per_conception(animals, period, start), 2),
        "pregnancy_rate": round(herd_pregnancy_rate(animals, period, start), 2),
    }


def _costs_section(db, start, end, period_days, head_count, milk_price):
    """Coûts, marge et coût de remplacement des génisses sur la période."""
    rows = db.costs_between(start, end)
    start_iso, end_iso = start.isoformat(), end.isoformat()
    litres = float(db.con.execute(
        "SELECT COALESCE(SUM(liters), 0) FROM milk_center_payments WHERE day>=? AND day<=?",
        (start_iso, end_iso)).fetchone()[0] or 0.0)
    kpis = cost_kpis(rows, litres=litres, head_count=head_count, days=period_days, milk_price=milk_price)
    replacements = db.heifer_replacement_costs()
    totals = [float(r.get("total") or 0.0) for r in replacements]
    section = dict(kpis)
    section["milk_litres_period"] = litres
    section["replacement_cost_head_count"] = len(totals)
    section["replacement_cost_avg"] = round(sum(totals) / len(totals), 2) if totals else None
    return section


def _pens_section(db):
    """Occupation des parcs : effectif / capacité par parc."""
    pens = db.rows("pens")
    animals = db.rows("animals")
    return {row["code"]: {"occupied": row["occupied"], "capacity": row["capacity"] or 0}
            for row in pen_occupancy(pens, animals)}


def _alerts_section(db):
    """Alertes ouvertes par gravité et par type."""
    open_rows = [r for r in db.rows("alerts") if str(r.get("status") or "open").lower() == "open"]
    by_severity = {}
    by_type = {}
    for row in open_rows:
        severity = str(row.get("severity") or "info").lower()
        by_severity[severity] = by_severity.get(severity, 0) + 1
        alert_type = str(row.get("type") or "other")
        by_type[alert_type] = by_type.get(alert_type, 0) + 1
    return {"open_count": len(open_rows), "by_severity": by_severity, "by_type": by_type}


def _previous_sections(db, period_type, start, end, period_days, milk_price):
    """Sections de la période précédente (mêmes calculs que ``herd_report``)."""
    animals = db.repro_animals()
    effectif_rows = (db.effectif_for_month_or_latest(end.strftime("%Y-%m"))
                     if hasattr(db, "effectif_for_month_or_latest") else [])
    herd = _herd_section(animals, end, effectif_rows)
    head_count = herd["head_count"]
    return {
        "herd": herd,
        "production": _production_section(db, animals, start, end, period_days),
        "feeding": _feeding_section(db, start, end, period_days, head_count),
        "growth": _growth_section(db, animals, start, end),
        "reproduction": _reproduction_section(animals, period_type, start),
        "costs": _costs_section(db, start, end, period_days, head_count, milk_price),
        "pens": _pens_section(db),
        "alerts": _alerts_section(db),
    }



def build_report(period_type, start, end, sections=None):
    """Return a structured report for a period.

    ``sections`` maps a section name to a mapping of indicator key -> value, for example
    ``{"production": {"milk_total": 12500, "milk_per_cow_day": 21.4}}``. Sections are kept
    verbatim and their indicators are also flattened into ``indicators`` for comparisons.
    """
    period = str(period_type or "monthly").lower()
    if period not in REPORT_TYPES:
        raise ValueError(f"Type de rapport invalide : {period_type!r}")
    start_date = parse_date(start)
    end_date = parse_date(end)
    if start_date is None or end_date is None:
        raise ValueError("Les bornes de la période sont obligatoires.")
    if end_date < start_date:
        raise ValueError("La fin de la période ne peut pas précéder son début.")

    clean_sections = {}
    indicators = {}
    for name, values in (sections or {}).items():
        section = dict(values or {})
        clean_sections[name] = section
        for key, value in section.items():
            indicators[key] = value

    return {
        "period": {
            "type": period,
            "start": start_date,
            "end": end_date,
            "days": (end_date - start_date).days + 1,
        },
        "sections": clean_sections,
        "indicators": indicators,
    }


def compare(current, previous):
    """Compare two indicator mappings and describe the change for each key.

    ``current`` and ``previous`` may be reports (with ``sections``) or plain indicator
    mappings. Returns one row per indicator with value, previous value, difference,
    percentage change and whether the change is an improvement.
    """
    current_values = _indicator_values(current)
    previous_values = _indicator_values(previous)
    rows = []
    for key in list(current_values) + [k for k in previous_values if k not in current_values]:
        value = current_values.get(key)
        before = previous_values.get(key)
        difference = None
        pct_change = None
        if isinstance(value, (int, float)) and isinstance(before, (int, float)):
            difference = round(float(value) - float(before), 2)
            if float(before) != 0.0:
                pct_change = round((difference / abs(float(before))) * 100.0, 2)
        rows.append({
            "key": key,
            "value": value,
            "previous": before,
            "difference": difference,
            "pct_change": pct_change,
            "direction": INDICATOR_DIRECTIONS.get(key, "neutral"),
            "better": _is_better(key, difference),
        })
    return rows


def _indicator_values(report):
    if isinstance(report, dict) and "indicators" in report and isinstance(report["indicators"], dict):
        return dict(report["indicators"])
    if isinstance(report, dict) and "sections" in report and isinstance(report["sections"], dict):
        flattened = {}
        for values in report["sections"].values():
            flattened.update(values or {})
        return flattened
    return dict(report or {})


def _is_better(key, difference):
    if difference is None or difference == 0:
        return None
    direction = INDICATOR_DIRECTIONS.get(key, "neutral")
    if direction == "higher":
        return difference > 0
    if direction == "lower":
        return difference < 0
    return None
