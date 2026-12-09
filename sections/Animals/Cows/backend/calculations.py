"""Cattle herd, milk & ration calculations (facade over logic.py, zero Qt)."""
from __future__ import annotations

from logic import (
    calf_status,
    cow_history,
    cow_lactation_projection,
    cow_milk_stats,
    cow_status,
    evaluate_manual_ration,
    heifer_status,
    herd_recent_avg,
    herd_stats,
    milk_monthly,
    milk_per_animal,
    milk_series,
    milk_trends,
    optimize_ration,
    suggest_ration_adjustment,
    upcoming_calvings,
)

__all__ = [
    "cow_status",
    "heifer_status",
    "calf_status",
    "herd_stats",
    "cow_history",
    "cow_milk_stats",
    "cow_lactation_projection",
    "herd_recent_avg",
    "milk_series",
    "milk_monthly",
    "milk_per_animal",
    "milk_trends",
    "upcoming_calvings",
    "optimize_ration",
    "evaluate_manual_ration",
    "suggest_ration_adjustment",
]
