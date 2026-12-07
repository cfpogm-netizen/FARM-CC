"""Default domain presets package (animals, plants, and shared app defaults).

Combines with ``preload/backend`` and ``preload/frontend`` to reproduce existing
app behavior out-of-the-box while remaining cleanly separated and optional.
"""
from __future__ import annotations

from .shared import (
    FORBIDDEN_PORK_TOKENS,
    WAREHOUSE_CATEGORIES,
    WAREHOUSE_CATEGORY_CATALOG,
    ICON_CATALOG,
    PHASE_SHARE_TOLERANCE_PCT,
    GLOBAL_APP_DEFAULTS,
)
from .animals import (
    HABITAT_TYPES,
    HABITAT_SHAPES,
    PRODUCTION_TYPES_CATALOG,
    PRODUCTION_ICON_BY_KEY,
    PRODUCTION_TYPE_KEYS,
    PRODUCTION_DISPOSITIONS,
    PRODUCTION_CALCULATION_METHODS,
    PRODUCTION_CALCULATION_KEYS,
    ANIMAL_MODULE_CATALOG,
    ANIMAL_MODULE_KEYS,
    ANIMAL_MODULE_DEFAULT,
    SPECIES_TEMPLATES,
    SPECIES_TEMPLATE_KEYS,
    PRESET_ANIMAL_TYPES,
    DEFAULT_PRODUCTION_BY_SPECIES,
    DEFAULT_BIOLOGY_FALLBACK,
    DEFAULT_BIOLOGY_BY_SPECIES,
    BASE_MENU_ITEMS,
    BASE_MENU_KEYS,
    COW_SETTINGS_DEFAULTS,
    RACES,
    IA_KEYS,
    SHEEP_LOTS,
    SHEEP_LAMB_MILESTONES,
    SHEEP_CYCLE_TASKS,
    SHEEP_LOTS_AR,
    SHEEP_LAMB_MILESTONES_AR,
    SHEEP_CYCLE_TASKS_AR,
    default_sheep_program,
    get_animal_default_profile,
)
from .plants import (
    CROP_DEFAULTS,
    CROP_GROWTH_STAGES,
    CROP_CARE_TYPES,
    PRESET_CROP_TYPES,
)


def compose_app_defaults() -> dict:
    """Return all default domain presets grouped cleanly by layer."""
    default_settings = {**COW_SETTINGS_DEFAULTS, **GLOBAL_APP_DEFAULTS}
    return {
        "default_settings": default_settings,
        "animal_presets": [dict(x) for x in PRESET_ANIMAL_TYPES],
        "crop_presets": [dict(x) for x in PRESET_CROP_TYPES],
        "species_templates": [dict(x) for x in SPECIES_TEMPLATES],
        "production_catalog": [dict(x) for x in PRODUCTION_TYPES_CATALOG],
        "production_calculation_methods": [dict(x) for x in PRODUCTION_CALCULATION_METHODS],
        "animal_modules": [dict(x) for x in ANIMAL_MODULE_CATALOG],
        "icon_catalog": [dict(x) for x in ICON_CATALOG],
        "warehouse_categories": sorted(WAREHOUSE_CATEGORIES),
        "crop_defaults": dict(CROP_DEFAULTS),
    }


__all__ = [
    "FORBIDDEN_PORK_TOKENS", "WAREHOUSE_CATEGORIES", "WAREHOUSE_CATEGORY_CATALOG",
    "ICON_CATALOG", "PHASE_SHARE_TOLERANCE_PCT", "GLOBAL_APP_DEFAULTS",
    "HABITAT_TYPES", "HABITAT_SHAPES", "PRODUCTION_TYPES_CATALOG", "PRODUCTION_ICON_BY_KEY",
    "PRODUCTION_TYPE_KEYS", "PRODUCTION_DISPOSITIONS", "PRODUCTION_CALCULATION_METHODS",
    "PRODUCTION_CALCULATION_KEYS", "ANIMAL_MODULE_CATALOG", "ANIMAL_MODULE_KEYS",
    "ANIMAL_MODULE_DEFAULT", "SPECIES_TEMPLATES", "SPECIES_TEMPLATE_KEYS",
    "PRESET_ANIMAL_TYPES", "DEFAULT_PRODUCTION_BY_SPECIES", "DEFAULT_BIOLOGY_FALLBACK",
    "DEFAULT_BIOLOGY_BY_SPECIES", "BASE_MENU_ITEMS", "BASE_MENU_KEYS",
    "COW_SETTINGS_DEFAULTS", "RACES", "IA_KEYS",
    "SHEEP_LOTS", "SHEEP_LAMB_MILESTONES", "SHEEP_CYCLE_TASKS",
    "SHEEP_LOTS_AR", "SHEEP_LAMB_MILESTONES_AR", "SHEEP_CYCLE_TASKS_AR",
    "default_sheep_program", "get_animal_default_profile",
    "CROP_DEFAULTS", "CROP_GROWTH_STAGES", "CROP_CARE_TYPES", "PRESET_CROP_TYPES",
    "compose_app_defaults",
]
