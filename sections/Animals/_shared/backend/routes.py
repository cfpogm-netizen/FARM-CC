"""Route & RPC descriptors for modular multi-species livestock tabs."""
from __future__ import annotations

STANDARD_ANIMAL_TABS = (
    "dashboard",
    "list",
    "health",
    "food",
    "incomes_consumption",
    "settings",
)

TAB_ROUTE_ALIASES = {
    "dashboard": "overview",
    "overview": "overview",
    "list": "list",
    "health": "health",
    "food": "nutrition",
    "nutrition": "nutrition",
    "incomes_consumption": "production",
    "production": "production",
    "settings": "settings",
}


def resolve_animal_tab_route(code: str, tab: str = "dashboard") -> str:
    clean_code = str(code or "cows").strip() or "cows"
    mapped = TAB_ROUTE_ALIASES.get(str(tab or "dashboard").strip(), str(tab or "overview").strip())
    return f"species/{clean_code}/{mapped}"


def list_animal_tab_routes(code: str) -> list[dict[str, str]]:
    return [
        {"tab": tab, "route": resolve_animal_tab_route(code, tab)}
        for tab in STANDARD_ANIMAL_TABS
    ]
