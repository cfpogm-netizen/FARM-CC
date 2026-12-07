from __future__ import annotations

from datetime import date


def build_animal(**overrides):
    animal = {
        "birth_date": date(2024, 1, 15),
        "has_calved": False,
        "is_pregnant_confirmed": False,
        "pregnant": False,
        "repro_events": [],
    }
    animal.update(overrides)
    return animal
