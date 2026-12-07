"""Reproduction, growth and animal-filtering helpers."""
from __future__ import annotations

import re
from datetime import date, timedelta
from typing import Any, Callable

from ._common import (
    L,
    _lbl,
)

def _repro_period(
    entities: dict[str, Any],
    context: dict[str, Any],
    lang: str,
    today: date,
) -> tuple[str | None, str, int | None]:
    message = str(context.get("message") or "").lower()
    if re.search(r"\b(year|année|annee|cette année|سنة|هذه السنة)\b", message):
        return "year", _lbl("this year", "cette année", "هذه السنة", lang), None
    if re.search(r"\b(month|mois|شهر|هذا الشهر)\b", message) or entities.get("period") == "monthly":
        return "month", _lbl("this month", "ce mois", "هذا الشهر", lang), None
    if re.search(r"\b(semester|semestre|فصل)\b", message):
        return "semester", _lbl("this semester", "ce semestre", "هذا الفصل", lang), None
    days = entities.get("days")
    if days:
        span = max(1, min(int(days), 3650))
        return None, _lbl(f"last {span} days", f"{span} derniers jours", f"آخر {span} يومًا", lang), span
    return None, _lbl("all recorded periods", "toutes les périodes", "كل الفترات المسجّلة", lang), None


def _filter_animals_by_days(animals: list[dict[str, Any]], since: date) -> list[dict[str, Any]]:
    filtered = []
    for animal in animals or []:
        events = []
        for event in animal.get("repro_events") or []:
            event_date = L.parse_date(event.get("date") or event.get("event_date"))
            if event_date is not None and event_date >= since:
                events.append(event)
        if events:
            filtered.append({**animal, "repro_events": events})
    return filtered


def _count_repro_events(
    animals: list[dict[str, Any]],
    event_types: set[str],
    period_type: str | None,
    reference_date: date,
    days_filter: int | None,
) -> int:
    from services import repro as repro_service
    start, end = repro_service.period_bounds(reference_date, period_type)
    if days_filter is not None:
        start = reference_date - timedelta(days=days_filter)
        end = reference_date
    count = 0
    for animal in animals or []:
        for event in animal.get("repro_events") or []:
            if event.get("event_type") not in event_types:
                continue
            event_date = L.parse_date(event.get("date") or event.get("event_date"))
            if event_date is None:
                continue
            if start is not None and event_date < start:
                continue
            if end is not None and event_date > end:
                continue
            count += 1
    return count


def _growth_series(db: Any) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    from services.core import DEFAULT_GROWTH_TARGETS, gmq_per_category
    tables = (("cow", "cows"), ("heifer", "heifers"), ("calf", "calves"))
    animals_by_kind = {kind: {row["id"]: row for row in db.rows(table)} for kind, table in tables}
    weights = db.rows("weights", "day DESC")
    series: list[dict[str, Any]] = []
    for kind, animals in animals_by_kind.items():
        for animal_id, animal in animals.items():
            animal_weights = [
                row for row in weights
                if row.get("animal_type") == kind and row.get("animal_id") == animal_id
            ]
            if len(animal_weights) < 2:
                continue
            birth_date = animal.get("birth") or animal.get("birth_date")
            if not birth_date:
                # Adult cows have no birth date; GMQ growth bands only apply
                # to heifers and calves.
                continue
            gmq_rows = gmq_per_category(
                {
                    "id": animal_id,
                    "birth_date": birth_date,
                    "has_calved": kind == "cow",
                    "weights": animal_weights,
                },
                animal_weights,
            )
            if not gmq_rows:
                continue
            entry = gmq_rows[-1]
            category = entry.get("category") or ("COW" if kind == "cow" else "C1")
            target = DEFAULT_GROWTH_TARGETS.get(category, {})
            minimum = target.get("min_gmq_g_day")
            value = float(entry.get("gmq_g_day") or 0)
            series.append({
                "id": animal_id,
                "kind": kind,
                "number": animal.get("number", ""),
                "category": category,
                "gmq": round(value, 1),
                "target": minimum,
                "below": bool(minimum is not None and value < minimum),
            })
    return series, DEFAULT_GROWTH_TARGETS
