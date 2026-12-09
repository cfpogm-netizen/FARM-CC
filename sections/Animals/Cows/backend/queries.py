"""Cattle queries & persistence helpers (facade over db & species queries)."""
from __future__ import annotations

from services.farm_expansion.species import (
    get_species_settings,
    habitats_for_species,
    reset_species_settings,
    save_species_settings,
    species_overview,
)


def cows_overview(db) -> dict:
    return species_overview(db, "cows")


def cows_habitats(db) -> list[dict]:
    return habitats_for_species(db, "cows")


def get_cows_settings(db) -> dict:
    return get_species_settings(db, "cows")


def save_cows_settings(db, data: dict) -> dict:
    return save_species_settings(db, "cows", data)


def reset_cows_settings(db) -> dict:
    return reset_species_settings(db, "cows")
