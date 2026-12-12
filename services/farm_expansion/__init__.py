"""Multi-species livestock, habitat shapes, crop cultivation, warehouse & farm analytics services.

Strict guarantees:
- Backward compatible with existing cow tables (`cows`, `heifers`, `calves`, `pens`, etc.).
- Strict pork/pig exclusion in all built-in presets and user-created animal catalogs.
- Crop Cultivation is strictly separated from Animal Nutrition; connected cleanly via
  Warehouse / Storage (`harvest_export` -> `warehouse_items` <- `feeding` / `treatment` deduction).
- All SQL queries use parameterized placeholders and strict column/table whitelists.

Le package est découpé par domaine (migrations, catalogs, warehouse, species, crops,
dashboard, personnel) ; ce module ré-exporte l'intégralité de l'ancien module de telle
sorte que ``from services import farm_expansion as fe`` et les imports explicites de
``backend/core/db.py`` restent validés sans changement.
"""
from __future__ import annotations

from ._base import (
    FORBIDDEN_PORK_TOKENS, HABITAT_TYPES, HABITAT_SHAPES,
    ICON_CATALOG, PRODUCTION_TYPES_CATALOG, PRODUCTION_TYPE_KEYS,
    PRODUCTION_CALCULATION_METHODS, PRODUCTION_CALCULATION_KEYS,
    ANIMAL_MODULE_CATALOG, ANIMAL_MODULE_KEYS, ANIMAL_MODULE_DEFAULT,
    SPECIES_TEMPLATES, SPECIES_TEMPLATE_KEYS,
    WAREHOUSE_CATEGORIES, PRESET_ANIMAL_TYPES, PRESET_CROP_TYPES,
    EXPANSION_SCHEMA, _is_forbidden_pork, _slugify,
    _f, _pos
)
from .migrations import (
    apply_expansion_migration, _is_placeholder_warehouse_row,
    clean_warehouse_placeholders, _is_migrated_feed_batch,
    _migrate_feed_batch_to_warehouse, migrate_animal_feeds_to_warehouse,
    validate_and_restore_sqlite, _PLACEHOLDER_WH_RE,
    _FODDER_MIGRATION_PREFIX, _FEED_MIGRATION_PREFIX,
    _MIGRATED_FEED_MARKERS
)
from .catalogs import (
    list_animal_types, save_animal_type,
    toggle_animal_type, delete_animal_type,
    list_crop_types, save_crop_type,
    toggle_crop_type, delete_crop_type
)
from .warehouse import (
    _low_stock_items, adjust_warehouse_item,
    warehouse_overview, save_warehouse_item,
    _fodder_plot_net_fresh_kg, export_fodder_plot_harvest,
    record_supplier_delivery, warehouse_forage_overview,
    _FODDER_PLOT_PREFIX
)
from .species import (
    habitats_for_species, save_habitat, delete_habitat,
    species_overview, list_species_feeds,
    link_species_feed, unlink_species_feed,
    default_species_settings, _deep_merge,
    get_species_settings, save_species_settings,
    reset_species_settings, save_species_animal, delete_species_animal,
    VALID_SPECIES_ANIMAL_STATUSES, normalize_species_status,
    set_species_headcount, set_species_animal_status,
    save_species_nutrition, delete_species_nutrition,
    save_species_health, delete_species_health,
    save_species_production, delete_species_production,
    export_species_production_to_warehouse, PRODUCTION_DISPOSITIONS,
    _DEFAULT_PRODUCTION_BY_SPECIES,
    _DEFAULT_BIOLOGY_BY_SPECIES, BASE_MENU_ITEMS, BASE_MENU_KEYS,
    resolve_species_menu, list_species_custom_logs,
    save_species_custom_log, delete_species_custom_log,
    species_characteristics_summary, list_species_templates,
    apply_species_template, list_animal_groups, save_animal_group,
    delete_animal_group, evaluate_animal_groups, species_genealogy,
    species_growth_summary, save_species_weight, delete_species_weight,
    sync_stage_health_tasks,
    list_species_inseminations, save_species_insemination,
    delete_species_insemination, species_insemination_alerts,
    get_species_animal_profile,
)
from .crops import (
    crop_overview, save_crop_cultivation,
    save_crop_care, calculate_harvest_yield,
    export_harvest_to_storage, record_crop_harvest
)
from .sheep_program import (
    SHEEP_LOTS, SHEEP_LAMB_MILESTONES, SHEEP_CYCLE_TASKS,
    SHEEP_LOTS_AR, SHEEP_LAMB_MILESTONES_AR, SHEEP_CYCLE_TASKS_AR,
    sheep_lots, lamb_milestones, cycle_tasks, lot_cycle_label,
    gmq_0_30, gmq_30_90, animal_view, selection_ranking,
    progeny_summary, mating_cycles, repro_kpis, health_tasks,
    ancestors, inbreeding_warning, animal_card,
    sheep_program_summary, save_sheep_program, toggle_sheep_task
)
from .dashboard import _in_range, financial_summary, farm_dashboard
from .personnel import personnel_overview, save_personnel
from .soil import (
    CHEMICAL_METRICS, PHYSICAL_METRICS, ALL_SOIL_METRICS,
    SOIL_EVENT_TAGS, SOIL_SOURCES,
    list_soil_analyses, save_soil_analysis, delete_soil_analysis,
    ingest_soil_readings, diagnose_soil_reading, compare_soil_readings,
    soil_overview, generate_soil_lab_report,
)
from .soil_devices import (
    VALID_SENSOR_PROTOCOLS, VALID_ELEMENT_TYPES,
    VALID_SENSOR_ACTIONS, VALID_ELEMENT_ACTIONS,
    detect_soil_materials, list_soil_sensors, register_soil_sensor,
    control_soil_sensor, list_soil_page_elements, manage_soil_page_element,
    list_soil_audit_logs,
)
from .lego_catalog import (
    LEGO_BLOCK_TYPES, LEGO_BLOCK_TYPE_KEYS, LEGO_EMPTY_STARTERS,
    seed_lego_catalog, list_lego_block_types, list_lego_templates,
    save_lego_template, list_lego_page_blocks, save_lego_page_block,
    delete_lego_page_block, lego_catalog_state,
)

__all__ = [
    'FORBIDDEN_PORK_TOKENS', 'HABITAT_TYPES', 'HABITAT_SHAPES', 'ICON_CATALOG',
    'PRODUCTION_TYPES_CATALOG', 'PRODUCTION_TYPE_KEYS', 'WAREHOUSE_CATEGORIES', 'PRESET_ANIMAL_TYPES',
    'PRESET_CROP_TYPES', 'EXPANSION_SCHEMA', '_is_forbidden_pork', '_slugify',
    '_f', '_pos', 'apply_expansion_migration', '_is_placeholder_warehouse_row',
    'clean_warehouse_placeholders', '_is_migrated_feed_batch', '_migrate_feed_batch_to_warehouse', 'migrate_animal_feeds_to_warehouse',
    'validate_and_restore_sqlite', '_PLACEHOLDER_WH_RE', '_FODDER_MIGRATION_PREFIX', '_FEED_MIGRATION_PREFIX',
    '_MIGRATED_FEED_MARKERS', 'list_animal_types', 'save_animal_type', 'toggle_animal_type',
    'delete_animal_type', 'list_crop_types', 'save_crop_type', 'toggle_crop_type',
    'delete_crop_type', '_low_stock_items', 'adjust_warehouse_item', 'warehouse_overview',
    'save_warehouse_item', '_fodder_plot_net_fresh_kg', 'export_fodder_plot_harvest', 'record_supplier_delivery',
    'warehouse_forage_overview', '_FODDER_PLOT_PREFIX', 'habitats_for_species', 'save_habitat', 'delete_habitat',
    'species_overview', 'list_species_feeds', 'link_species_feed', 'unlink_species_feed',
    'default_species_settings', '_deep_merge', 'get_species_settings', 'save_species_settings',
    'reset_species_settings', 'save_species_animal', 'delete_species_animal',
    'VALID_SPECIES_ANIMAL_STATUSES', 'normalize_species_status',
    'set_species_headcount', 'set_species_animal_status',
    'save_species_nutrition', 'delete_species_nutrition',
    'save_species_health', 'delete_species_health',
    'save_species_production', 'delete_species_production',
    'export_species_production_to_warehouse', 'PRODUCTION_DISPOSITIONS',
    '_DEFAULT_PRODUCTION_BY_SPECIES', '_DEFAULT_BIOLOGY_BY_SPECIES', 'crop_overview',
    'BASE_MENU_ITEMS', 'BASE_MENU_KEYS', 'resolve_species_menu', 'list_species_custom_logs',
    'save_species_custom_log', 'delete_species_custom_log',
    'SPECIES_TEMPLATES', 'SPECIES_TEMPLATE_KEYS',
    'species_characteristics_summary', 'list_species_templates', 'apply_species_template',
    'list_animal_groups', 'save_animal_group', 'delete_animal_group', 'evaluate_animal_groups',
    'species_genealogy', 'species_growth_summary', 'save_species_weight', 'delete_species_weight', 'sync_stage_health_tasks',
    'list_species_inseminations', 'save_species_insemination', 'delete_species_insemination', 'species_insemination_alerts',
    'get_species_animal_profile',
    'save_crop_cultivation', 'save_crop_care', 'calculate_harvest_yield', 'export_harvest_to_storage',
    'record_crop_harvest', 'SHEEP_LOTS', 'SHEEP_LAMB_MILESTONES', 'SHEEP_CYCLE_TASKS',
    'SHEEP_LOTS_AR', 'SHEEP_LAMB_MILESTONES_AR', 'SHEEP_CYCLE_TASKS_AR',
    'sheep_lots', 'lamb_milestones', 'cycle_tasks', 'lot_cycle_label',
    'gmq_0_30', 'gmq_30_90', 'animal_view', 'selection_ranking', 'progeny_summary',
    'mating_cycles', 'repro_kpis', 'health_tasks', 'ancestors', 'inbreeding_warning',
    'animal_card', 'sheep_program_summary', 'save_sheep_program', 'toggle_sheep_task',
    '_in_range', 'financial_summary', 'farm_dashboard',
    'personnel_overview', 'save_personnel',
    'CHEMICAL_METRICS', 'PHYSICAL_METRICS', 'ALL_SOIL_METRICS',
    'SOIL_EVENT_TAGS', 'SOIL_SOURCES',
    'list_soil_analyses', 'save_soil_analysis', 'delete_soil_analysis',
    'ingest_soil_readings', 'diagnose_soil_reading', 'compare_soil_readings',
    'soil_overview', 'generate_soil_lab_report',
    'VALID_SENSOR_PROTOCOLS', 'VALID_ELEMENT_TYPES',
    'VALID_SENSOR_ACTIONS', 'VALID_ELEMENT_ACTIONS',
    'detect_soil_materials', 'list_soil_sensors', 'register_soil_sensor',
    'control_soil_sensor', 'list_soil_page_elements', 'manage_soil_page_element',
    'list_soil_audit_logs',
    'LEGO_BLOCK_TYPES', 'LEGO_BLOCK_TYPE_KEYS', 'LEGO_EMPTY_STARTERS',
    'seed_lego_catalog', 'list_lego_block_types', 'list_lego_templates',
    'save_lego_template', 'list_lego_page_blocks', 'save_lego_page_block',
    'delete_lego_page_block', 'lego_catalog_state',
]
