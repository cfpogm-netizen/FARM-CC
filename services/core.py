"""Shared service layer for date, category and reproduction calculations."""
from __future__ import annotations

from datetime import date, datetime, timedelta

from backend.core.config import (
    DEFAULT_BW,
    DRYING_OFF_DAYS_BEFORE_CALVING,
    GESTATION_DAYS,
    HEAT_RETURN_WINDOW,
    MAX_AI_ATTEMPTS,
    PREGNANCY_CHECK_DAYS,
)


def parse_date(value):
    if value in (None, ""):
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y", "%d/%m/%y"):
        try:
            return datetime.strptime(str(value).strip(), fmt).date()
        except ValueError:
            pass
    raise ValueError(f"Date invalide : {value!r}")


def months_between(start, end):
    start_date = parse_date(start)
    end_date = parse_date(end)
    if start_date is None or end_date is None:
        return None
    months = (end_date.year - start_date.year) * 12 + (end_date.month - start_date.month)
    if end_date.day < start_date.day:
        months -= 1
    return months


def get_category(animal, today):
    """Return the current herd category for the animal.

    The rule used here follows the Phase 2 specification in todo.md.
    """
    if not isinstance(animal, dict):
        raise TypeError("animal must be a dict-like object")
    today = parse_date(today)

    if animal.get("has_calved"):
        return "COW"
    if animal.get("is_pregnant_confirmed") or animal.get("pregnant"):
        return "C6"

    birth_date = parse_date(animal.get("birth_date"))
    if birth_date is None:
        return "C5"

    months = months_between(birth_date, today)
    if months is None:
        return "C5"
    if months < 3:
        return "C1"
    if months < 6:
        return "C2"
    if months < 9:
        return "C3"
    if months < 12:
        return "C4"
    return "C5"


def _latest_event(animal, event_type):
    events = animal.get("repro_events") or []
    matches = []
    for event in events:
        if event.get("event_type") == event_type:
            value = parse_date(event.get("date"))
            if value is not None:
                matches.append(value)
    return max(matches, default=None)


def get_category_substate(animal, today):
    """Return the derived sub-state used by Phase 2.

    - C5-A: no recent AI yet, waiting for first service.
    - C5-B: recently inseminated or after a negative pregnancy check.
    - C6-A: pregnant.
    - C6-B: last 2-3 weeks before calving.
    """
    category = get_category(animal, today)
    if category == "COW":
        return "COW"

    if category == "C6":
        calving_date = parse_date(animal.get("expected_calving_date"))
        if calving_date is not None:
            days_until_calving = (calving_date - parse_date(today)).days
            if days_until_calving <= 21:
                return "C6-B"
        return "C6-A"

    most_recent_ai = _latest_event(animal, "ai")
    most_recent_check = _latest_event(animal, "pregnancy_check")
    today_date = parse_date(today)
    if most_recent_ai is not None and (today_date - most_recent_ai).days <= 35:
        return "C5-B"
    if most_recent_check is not None and (today_date - most_recent_check).days <= 35:
        return "C5-B"
    return "C5-A"


def expected_calving_date(ai_date):
    ai = parse_date(ai_date)
    if ai is None:
        return None
    return ai + timedelta(days=GESTATION_DAYS)


def drying_off_date(calving_date):
    calving = parse_date(calving_date)
    if calving is None:
        return None
    return calving - timedelta(days=DRYING_OFF_DAYS_BEFORE_CALVING)


PEN_BY_CATEGORY = {
    "C1": "NURSRIE",
    "C2": "PEN-02",
    "C3": "PEN-03",
    "C4": "PEN-04",
    "C5": "PEN-05",
    "C6": "PEN-06",
    "COW": "PEN-COW",
}

NURSRIE_PEN_CODE = "NURSRIE"
DEFAULT_NURSRIE_MAX_AGE_DAYS = 90


def nursrie_max_age_days(cfg: dict | None = None) -> int:
    """Return configured upper age threshold (days) for NURSRIE, defaulting to 90."""
    raw = (cfg or {}).get("nursrie_max_age_days")
    if raw in (None, ""):
        return DEFAULT_NURSRIE_MAX_AGE_DAYS
    try:
        days = int(float(raw))
    except (TypeError, ValueError):
        return DEFAULT_NURSRIE_MAX_AGE_DAYS
    return max(1, days)


def calf_age_days(birth_date, today=None) -> int | None:
    """Return age in days from birth_date to today (or None if birth_date is missing)."""
    birth = parse_date(birth_date)
    if birth is None:
        return None
    ref = parse_date(today) or date.today()
    return (ref - birth).days


def is_nursrie_eligible(birth_date, today=None, max_age_days: int | None = None,
                        cfg: dict | None = None) -> bool:
    """Return True when a calf's age falls inside the NURSRIE range [0, max_age_days]."""
    age = calf_age_days(birth_date, today=today)
    if age is None or age < 0:
        return False
    limit = int(max_age_days) if max_age_days is not None else nursrie_max_age_days(cfg)
    return age <= max(1, limit)


def suggest_pen(category):
    if category is None:
        return None
    return PEN_BY_CATEGORY.get(str(category).upper(), "PEN-UNASSIGNED")


def pen_occupancy(pens, animals):
    rows = []
    for pen in pens:
        pen_id = pen.get("id")
        occupied = sum(1 for animal in animals if animal.get("current_pen_id") == pen_id)
        rows.append({
            "pen_id": pen_id,
            "code": pen.get("code"),
            "capacity": pen.get("capacity", 0),
            "occupied": occupied,
            "available": max((pen.get("capacity", 0) - occupied), 0),
        })
    return rows


def update_categories(animals, today):
    updates = []
    for animal in animals:
        previous = animal.get("current_category_code")
        new_category = get_category(animal, today)
        if previous != new_category:
            change = {
                "animal_id": animal.get("id"),
                "from": previous,
                "to": new_category,
                "date": parse_date(today),
            }
            updates.append(change)
            animal["current_category_code"] = new_category
            animal.setdefault("category_history", []).append(change)
    return {"updates": updates, "animals": animals}


DEFAULT_GROWTH_TARGETS = {
    "C1": {"min_gmq_g_day": 500, "target_end_weight_kg": 90},
    "C2": {"min_gmq_g_day": 650, "target_end_weight_kg": 150},
    "C3": {"min_gmq_g_day": 700, "target_end_weight_kg": 220},
    "C4": {"min_gmq_g_day": 750, "target_end_weight_kg": 300},
    "C5": {"min_gmq_g_day": 600, "target_end_weight_kg": 350},
    "C6": {"min_gmq_g_day": 450, "target_end_weight_kg": 500},
    "COW": {"min_gmq_g_day": 300, "target_end_weight_kg": 550},
}


def gmq(w1, d1, w2, d2):
    """Average daily gain in grams/day between two weights."""
    weight_start = float(w1)
    weight_end = float(w2)
    date_start = parse_date(d1)
    date_end = parse_date(d2)
    if date_start is None or date_end is None:
        raise ValueError("Dates de pesée invalides.")
    days = (date_end - date_start).days
    if days <= 0:
        raise ValueError("La date de fin doit être après la date de début.")
    return ((weight_end - weight_start) * 1000.0) / days


def _coerce_weight_rows(rows):
    cleaned = []
    for row in rows or []:
        if not isinstance(row, dict):
            continue
        date_value = parse_date(row.get("date") or row.get("day"))
        weight_value = row.get("weight_kg")
        if weight_value is None:
            weight_value = row.get("weight")
        if date_value is None or weight_value is None:
            continue
        cleaned.append({
            "animal_id": row.get("animal_id"),
            "date": date_value,
            "weight_kg": float(weight_value),
        })
    return sorted(cleaned, key=lambda item: item["date"])


def _interpolate_weight_at_date(rows, target_date):
    if not rows:
        return None
    previous = None
    next_row = None
    for row in rows:
        if row["date"] <= target_date:
            previous = row
        if row["date"] >= target_date and next_row is None:
            next_row = row
    if previous is not None and next_row is not None and previous["date"] == next_row["date"]:
        return previous["weight_kg"]
    if previous is not None and next_row is not None:
        span = (next_row["date"] - previous["date"]).days
        if span <= 0:
            return previous["weight_kg"]
        ratio = (target_date - previous["date"]).days / span
        return previous["weight_kg"] + (next_row["weight_kg"] - previous["weight_kg"]) * ratio
    if previous is not None:
        return previous["weight_kg"]
    if next_row is not None:
        return next_row["weight_kg"]
    return None


def gmq_between_weighings(weights):
    """Return GMQ for each pair of consecutive weighings sorted by date."""
    rows = _coerce_weight_rows(weights)
    if not rows:
        return []
    out = []
    for previous, current in zip(rows, rows[1:]):
        days = (current["date"] - previous["date"]).days
        if days <= 0:
            continue
        out.append({
            "animal_id": previous.get("animal_id") or current.get("animal_id"),
            "from_date": previous["date"],
            "to_date": current["date"],
            "days": days,
            "weight_gain_kg": current["weight_kg"] - previous["weight_kg"],
            "gmq_g_day": gmq(previous["weight_kg"], previous["date"], current["weight_kg"], current["date"]),
        })
    return out


def gmq_per_category(animal_or_id, weights=None, animal=None, category_ranges=None):
    """GMQ per category based on first/last weights in each category band.

    Interpolation rule: if a boundary date has no exact weighing, linearly interpolate between the
    closest weighing before and after that boundary. If only one side exists, use the nearest weight.
    """
    if isinstance(animal_or_id, dict):
        animal = animal_or_id
        animal_id = animal.get("id")
    else:
        animal_id = animal_or_id
    if weights is None:
        weights = (animal or {}).get("weights") or []
    rows = _coerce_weight_rows(weights)
    if not rows:
        return []
    if category_ranges is None:
        birth_date = parse_date((animal or {}).get("birth_date"))
        if birth_date is None:
            category_ranges = []
        else:
            category_ranges = [
                ("C1", birth_date, birth_date + timedelta(days=90)),
                ("C2", birth_date + timedelta(days=90), birth_date + timedelta(days=180)),
                ("C3", birth_date + timedelta(days=180), birth_date + timedelta(days=270)),
                ("C4", birth_date + timedelta(days=270), birth_date + timedelta(days=365)),
                ("C5", birth_date + timedelta(days=365), birth_date + timedelta(days=730)),
                ("C6", birth_date + timedelta(days=730), birth_date + timedelta(days=7300)),
            ]
    results = []
    for category, start_date, end_date in category_ranges:
        if not isinstance(start_date, date):
            start_date = parse_date(start_date)
        if not isinstance(end_date, date):
            end_date = parse_date(end_date)
        if start_date is None or end_date is None:
            continue
        in_range = [row for row in rows if start_date <= row["date"] <= end_date]
        if not in_range:
            continue
        first_weight = _interpolate_weight_at_date(rows, start_date)
        last_weight = _interpolate_weight_at_date(rows, end_date)
        start_weight = first_weight if first_weight is not None else in_range[0]["weight_kg"]
        end_weight = last_weight if last_weight is not None else in_range[-1]["weight_kg"]
        span = (end_date - start_date).days
        if span <= 0:
            continue
        g = gmq(start_weight, start_date, end_weight, end_date)
        results.append({
            "animal_id": animal_id,
            "category": category,
            "start_date": start_date,
            "end_date": end_date,
            "start_weight_kg": start_weight,
            "end_weight_kg": end_weight,
            "gmq_g_day": g,
        })
    return results



def weight_curve_data(animal, weights, today=None, targets=None):
    """Données de la courbe poids/âge (phase 4.1) : pesées triées, frontières de
    catégories (90/180/270/365 jours, alignées sur les bandes GMQ) et courbe de
    référence issue des cibles de croissance.

    ``animal`` doit porter ``birth_date`` (ISO). ``targets`` : dict catégorie →
    {"target_end_weight_kg": ...} (défaut DEFAULT_GROWTH_TARGETS). La référence est
    None pour un animal déjà vêlé (COW) : la courbe cible n'a pas de sens là.
    """
    cleaned = _coerce_weight_rows(weights or [])
    points = sorted(({"date": row["date"], "weight_kg": row["weight_kg"]} for row in cleaned),
                    key=lambda row: row["date"])
    reference = None
    boundaries = None
    birth_date = parse_date(animal.get("birth_date"))
    if birth_date is not None:
        targets = {**DEFAULT_GROWTH_TARGETS, **(targets or {})}
        boundaries = [
            (birth_date + timedelta(days=90), "C2"),
            (birth_date + timedelta(days=180), "C3"),
            (birth_date + timedelta(days=270), "C4"),
            (birth_date + timedelta(days=365), "C5"),
        ]
        if not animal.get("has_calved"):
            base_weight = points[0]["weight_kg"] if points else 40.0
            reference = [(birth_date, base_weight)]
            for months_days, code in ((90, "C1"), (180, "C2"), (270, "C3"), (365, "C4")):
                end_weight = (targets.get(code) or {}).get("target_end_weight_kg")
                if end_weight:
                    reference.append((birth_date + timedelta(days=months_days), float(end_weight)))
    return {"points": points, "boundaries": boundaries, "reference": reference}
