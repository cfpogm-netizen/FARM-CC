"""Cows section route & RPC table preserving both modular & rich legacy views."""
from __future__ import annotations

COW_STANDARD_ROUTES = {
    "dashboard": "#/species/cows/overview",
    "list": "#/herd",
    "health": "#/health",
    "food": "#/fodder",
    "incomes_consumption": "#/species/cows/production",
    "settings": "#/species/cows/settings",
}

COW_OPTIONAL_ROUTES = {
    "milk": "#/milk",
    "rations": "#/ration",
    "groups": "#/species/cows/groups",
    "habitats": "#/pens",
    "genealogy": "#/herd/genealogy",
    "growth": "#/milk/growth",
    "tasks": "#/herd/tasks",
}

COW_RPC_METHODS = (
    "dashboard",
    "herd",
    "animal",
    "milk",
    "save_herd_milk",
    "save_cow_milk",
    "repro",
    "add_repro_event",
    "health",
    "add_health_event",
    "pens",
    "genealogy",
    "ration",
    "ration_rules",
    "save_ration_rules",
    "get_species_settings",
    "save_species_settings",
)


def resolve_cow_route(tab: str = "dashboard") -> str:
    clean = str(tab or "dashboard").strip()
    return COW_STANDARD_ROUTES.get(clean) or COW_OPTIONAL_ROUTES.get(clean) or f"#/species/cows/{clean}"
