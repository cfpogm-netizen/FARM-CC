"""Multi-species livestock, habitat shapes, crop cultivation, warehouse & farm analytics services.

Strict guarantees:
- Backward compatible with existing cow tables (`cows`, `heifers`, `calves`, `pens`, etc.).
- Strict pork/pig exclusion in all built-in presets and user-created animal catalogs.
- Crop Cultivation is strictly separated from Animal Nutrition; connected cleanly via
  Warehouse / Storage (`harvest_export` -> `warehouse_items` <- `feeding` / `treatment` deduction).
- All SQL queries use parameterized placeholders and strict column/table whitelists.
"""
from __future__ import annotations

import json
import math
import re
import sqlite3
import tempfile
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

from backend.code_preload import is_forbidden_token, slugify, to_float, to_pos_float
from backend.code_preload.default_values import (
    ANIMAL_MODULE_CATALOG,
    ANIMAL_MODULE_DEFAULT,
    ANIMAL_MODULE_KEYS,
    FORBIDDEN_PORK_TOKENS,
    HABITAT_SHAPES,
    HABITAT_TYPES,
    ICON_CATALOG,
    PRESET_ANIMAL_TYPES,
    PRESET_CROP_TYPES,
    PRODUCTION_CALCULATION_KEYS,
    PRODUCTION_CALCULATION_METHODS,
    PRODUCTION_ICON_BY_KEY,
    PRODUCTION_TYPES_CATALOG,
    PRODUCTION_TYPE_KEYS,
    SPECIES_TEMPLATE_KEYS,
    SPECIES_TEMPLATES,
    WAREHOUSE_CATEGORIES,
)

EXPANSION_SCHEMA = """
CREATE TABLE IF NOT EXISTS animal_types(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  code TEXT NOT NULL UNIQUE,
  name TEXT NOT NULL,
  name_fr TEXT NOT NULL,
  name_ar TEXT NOT NULL,
  icon TEXT NOT NULL DEFAULT 'sheep',
  is_preset INTEGER NOT NULL DEFAULT 0,
  enabled INTEGER NOT NULL DEFAULT 1,
  habitat_type TEXT NOT NULL DEFAULT 'pen',
  default_shape TEXT NOT NULL DEFAULT 'rectangle',
  unit_label TEXT NOT NULL DEFAULT 'têtes',
  tracking_mode TEXT NOT NULL DEFAULT 'batch',
  sort_order INTEGER NOT NULL DEFAULT 50,
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS species_animals(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  animal_type_code TEXT NOT NULL,
  tag_or_batch TEXT NOT NULL,
  name TEXT,
  breed TEXT,
  pen_id INTEGER,
  sex TEXT,
  birth_or_stock_date TEXT,
  count INTEGER NOT NULL DEFAULT 1,
  avg_weight_kg REAL,
  status TEXT NOT NULL DEFAULT 'active',
  notes TEXT,
  group_name TEXT,
  dam_id INTEGER,
  sire_id INTEGER,
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_species_animals_type ON species_animals(animal_type_code, status);
/* L'index sur group_name est créé dans migrations.py APRÈS l'ajout additif de
   la colonne : sur une base existante, la table species_animals est déjà
   créée sans group_name et CREATE INDEX échouerait ici. */

CREATE TABLE IF NOT EXISTS animal_groups(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  animal_type_code TEXT NOT NULL,
  name TEXT NOT NULL,
  description TEXT,
  criteria_json TEXT,
  is_manual INTEGER NOT NULL DEFAULT 1,
  priority INTEGER NOT NULL DEFAULT 100,
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  UNIQUE(animal_type_code, name)
);
CREATE INDEX IF NOT EXISTS idx_animal_groups_type ON animal_groups(animal_type_code);

CREATE TABLE IF NOT EXISTS species_nutrition_logs(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  animal_type_code TEXT NOT NULL,
  pen_id INTEGER,
  log_date TEXT NOT NULL,
  feed_name TEXT NOT NULL,
  warehouse_item_id INTEGER,
  quantity REAL NOT NULL DEFAULT 0,
  unit TEXT NOT NULL DEFAULT 'kg',
  cost REAL NOT NULL DEFAULT 0,
  deduct_stock INTEGER NOT NULL DEFAULT 0,
  transaction_id INTEGER,
  notes TEXT,
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_species_nutrition_type_date ON species_nutrition_logs(animal_type_code, log_date);

CREATE TABLE IF NOT EXISTS species_health_logs(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  animal_type_code TEXT NOT NULL,
  animal_ref_id INTEGER,
  pen_id INTEGER,
  event_type TEXT NOT NULL DEFAULT 'treatment',
  event_date TEXT NOT NULL,
  title TEXT NOT NULL,
  treatment TEXT,
  warehouse_item_id INTEGER,
  dosage_qty REAL NOT NULL DEFAULT 0,
  unit TEXT DEFAULT 'dose',
  cost REAL NOT NULL DEFAULT 0,
  deduct_stock INTEGER NOT NULL DEFAULT 0,
  withdrawal_until TEXT,
  vet_name TEXT,
  transaction_id INTEGER,
  notes TEXT,
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_species_health_type_date ON species_health_logs(animal_type_code, event_date);

CREATE TABLE IF NOT EXISTS species_production_logs(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  animal_type_code TEXT NOT NULL,
  pen_id INTEGER,
  log_date TEXT NOT NULL,
  metric_type TEXT NOT NULL DEFAULT 'production',
  metric_key TEXT,
  quantity REAL NOT NULL DEFAULT 0,
  unit TEXT NOT NULL DEFAULT 'kg',
  quality_notes TEXT,
  revenue_amount REAL NOT NULL DEFAULT 0,
  revenue_pinned INTEGER NOT NULL DEFAULT 0,
  notes TEXT,
  unit_price REAL,
  disposition TEXT NOT NULL DEFAULT 'sold',
  lot_or_batch TEXT,
  warehouse_item_id INTEGER,
  transaction_id INTEGER,
  calculation_method TEXT,
  unit_weight REAL,
  computed_value REAL,
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_species_production_type_date ON species_production_logs(animal_type_code, log_date);

CREATE TABLE IF NOT EXISTS species_custom_logs(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  animal_type_code TEXT NOT NULL,
  section_key TEXT NOT NULL,
  log_date TEXT NOT NULL,
  title TEXT,
  value_num REAL NOT NULL DEFAULT 0,
  unit TEXT NOT NULL DEFAULT '',
  status TEXT NOT NULL DEFAULT '',
  cost REAL NOT NULL DEFAULT 0,
  revenue REAL NOT NULL DEFAULT 0,
  notes TEXT,
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_species_custom_logs ON species_custom_logs(animal_type_code, section_key, log_date);

CREATE TABLE IF NOT EXISTS species_inseminations(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  animal_type_code TEXT NOT NULL,
  animal_id INTEGER NOT NULL,
  event_date TEXT NOT NULL,
  straw_serial TEXT NOT NULL,
  straw_type TEXT NOT NULL DEFAULT 'standard',
  sire TEXT,
  inseminator TEXT,
  is_fertile INTEGER NOT NULL DEFAULT 0,
  details TEXT,
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_species_insem_animal ON species_inseminations(animal_type_code, animal_id, event_date);

CREATE TABLE IF NOT EXISTS crop_types(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  code TEXT NOT NULL UNIQUE,
  name TEXT NOT NULL,
  name_fr TEXT NOT NULL,
  name_ar TEXT NOT NULL,
  icon TEXT NOT NULL DEFAULT 'sprout',
  is_preset INTEGER NOT NULL DEFAULT 0,
  enabled INTEGER NOT NULL DEFAULT 1,
  default_unit TEXT NOT NULL DEFAULT 'kg',
  expected_yield_per_ha REAL NOT NULL DEFAULT 5000,
  growth_days INTEGER NOT NULL DEFAULT 90,
  dry_matter_pct REAL NOT NULL DEFAULT 85,
  sort_order INTEGER NOT NULL DEFAULT 50,
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS crop_cultivations(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  crop_type_code TEXT NOT NULL,
  field_name TEXT NOT NULL,
  area_ha REAL NOT NULL DEFAULT 1.0,
  planting_date TEXT,
  expected_harvest_date TEXT,
  growth_stage TEXT NOT NULL DEFAULT 'planned',
  expected_yield_rate REAL NOT NULL DEFAULT 0,
  status TEXT NOT NULL DEFAULT 'active',
  production_cost REAL NOT NULL DEFAULT 0,
  notes TEXT,
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_crop_cultivations_code ON crop_cultivations(crop_type_code, status);

CREATE TABLE IF NOT EXISTS crop_care_logs(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  cultivation_id INTEGER NOT NULL,
  log_type TEXT NOT NULL DEFAULT 'irrigation',
  log_date TEXT NOT NULL,
  product_used TEXT,
  quantity REAL NOT NULL DEFAULT 0,
  unit TEXT DEFAULT 'kg',
  cost REAL NOT NULL DEFAULT 0,
  warehouse_item_id INTEGER,
  notes TEXT,
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_crop_care_cult ON crop_care_logs(cultivation_id, log_date);

CREATE TABLE IF NOT EXISTS crop_harvests(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  cultivation_id INTEGER NOT NULL,
  crop_type_code TEXT NOT NULL,
  batch_id TEXT NOT NULL UNIQUE,
  harvest_date TEXT NOT NULL,
  area_harvested_ha REAL NOT NULL DEFAULT 0,
  yield_rate REAL NOT NULL DEFAULT 0,
  expected_yield_kg REAL NOT NULL DEFAULT 0,
  gross_harvested_kg REAL NOT NULL DEFAULT 0,
  bales_count INTEGER DEFAULT 0,
  moisture_pct REAL NOT NULL DEFAULT 0,
  loss_pct REAL NOT NULL DEFAULT 0,
  net_yield_kg REAL NOT NULL DEFAULT 0,
  unit TEXT NOT NULL DEFAULT 'kg',
  production_cost REAL NOT NULL DEFAULT 0,
  exported_to_storage INTEGER NOT NULL DEFAULT 0,
  warehouse_item_id INTEGER,
  notes TEXT,
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_crop_harvests_crop ON crop_harvests(crop_type_code, harvest_date);

CREATE TABLE IF NOT EXISTS warehouse_items(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  batch_id TEXT,
  name TEXT NOT NULL,
  category TEXT NOT NULL DEFAULT 'feed',
  crop_type_code TEXT,
  animal_type_code TEXT,
  source_harvest_id INTEGER,
  quantity REAL NOT NULL DEFAULT 0,
  unit TEXT NOT NULL DEFAULT 'kg',
  min_stock_threshold REAL NOT NULL DEFAULT 0,
  unit_cost REAL NOT NULL DEFAULT 0,
  harvest_date TEXT,
  expiry_date TEXT,
  location TEXT,
  notes TEXT,
  updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_warehouse_items_cat ON warehouse_items(category, crop_type_code);

CREATE TABLE IF NOT EXISTS warehouse_movements(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  item_id INTEGER NOT NULL,
  movement_type TEXT NOT NULL,
  quantity_delta REAL NOT NULL,
  balance_after REAL NOT NULL,
  unit TEXT NOT NULL DEFAULT 'kg',
  ref_type TEXT,
  ref_id INTEGER,
  reason TEXT,
  movement_date TEXT NOT NULL,
  created_by TEXT DEFAULT 'system',
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_warehouse_movements_item ON warehouse_movements(item_id, movement_date);

CREATE TABLE IF NOT EXISTS farm_personnel(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  full_name TEXT NOT NULL,
  role TEXT NOT NULL DEFAULT 'worker',
  phone TEXT,
  assigned_scope TEXT DEFAULT 'all',
  worker_device_id TEXT,
  daily_wage REAL DEFAULT 0,
  hire_date TEXT,
  status TEXT NOT NULL DEFAULT 'active',
  notes TEXT,
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS species_settings(
  animal_type_code TEXT PRIMARY KEY,
  settings_json TEXT NOT NULL,
  updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS species_feed_links(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  animal_type_code TEXT NOT NULL,
  warehouse_item_id INTEGER NOT NULL,
  custom_name TEXT,
  ration_share_note TEXT,
  is_active INTEGER NOT NULL DEFAULT 1,
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  UNIQUE(animal_type_code, warehouse_item_id)
);
CREATE INDEX IF NOT EXISTS idx_species_feed_links_type ON species_feed_links(animal_type_code, is_active);

CREATE TABLE IF NOT EXISTS soil_analyses(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  zone_code TEXT NOT NULL DEFAULT 'PLOT-1',
  sensor_id TEXT,
  field_name TEXT,
  crop_type_code TEXT,
  reading_at TEXT NOT NULL,
  event_tag TEXT NOT NULL DEFAULT 'routine',
  intervention_ref TEXT,
  source TEXT NOT NULL DEFAULT 'manual',
  nitrogen_ppm REAL,
  phosphorus_ppm REAL,
  potassium_ppm REAL,
  ph REAL,
  ec_ds_m REAL,
  vwc_pct REAL,
  matric_potential_kpa REAL,
  soil_temp_c REAL,
  notes TEXT,
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_soil_analyses_zone_time ON soil_analyses(zone_code, reading_at);
CREATE INDEX IF NOT EXISTS idx_soil_analyses_time ON soil_analyses(reading_at);
CREATE INDEX IF NOT EXISTS idx_soil_analyses_event ON soil_analyses(event_tag);

CREATE TABLE IF NOT EXISTS soil_sensors(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  sensor_id TEXT NOT NULL UNIQUE,
  name TEXT,
  protocol TEXT NOT NULL DEFAULT 'wifi',
  address TEXT,
  port INTEGER,
  node_id TEXT,
  zone_code TEXT NOT NULL DEFAULT 'PLOT-1',
  supported_metrics_json TEXT NOT NULL DEFAULT '[]',
  driver_status TEXT NOT NULL DEFAULT 'missing',
  driver_addon_id TEXT,
  enabled INTEGER NOT NULL DEFAULT 1,
  sampling_interval_sec INTEGER NOT NULL DEFAULT 900,
  calibration_json TEXT NOT NULL DEFAULT '{}',
  status TEXT NOT NULL DEFAULT 'online',
  last_seen_at TEXT,
  last_reading_at TEXT,
  last_error TEXT,
  metadata_json TEXT NOT NULL DEFAULT '{}',
  updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_soil_sensors_proto ON soil_sensors(protocol, enabled);
CREATE INDEX IF NOT EXISTS idx_soil_sensors_zone ON soil_sensors(zone_code);

CREATE TABLE IF NOT EXISTS soil_page_elements(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  element_key TEXT NOT NULL UNIQUE,
  element_type TEXT NOT NULL DEFAULT 'kpi_card',
  title TEXT NOT NULL,
  title_ar TEXT,
  subtitle TEXT,
  config_json TEXT NOT NULL DEFAULT '{}',
  sort_order INTEGER NOT NULL DEFAULT 100,
  visible INTEGER NOT NULL DEFAULT 1,
  created_by TEXT NOT NULL DEFAULT 'user',
  updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_soil_page_elements_order ON soil_page_elements(visible, sort_order, id);

CREATE TABLE IF NOT EXISTS lego_block_types(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  code TEXT NOT NULL UNIQUE,
  name_fr TEXT NOT NULL,
  name_ar TEXT NOT NULL,
  description_fr TEXT NOT NULL DEFAULT '',
  description_ar TEXT NOT NULL DEFAULT '',
  supports_animation INTEGER NOT NULL DEFAULT 1,
  supports_theme INTEGER NOT NULL DEFAULT 1,
  supports_responsive_slot INTEGER NOT NULL DEFAULT 1,
  default_config_json TEXT NOT NULL DEFAULT '{}',
  sort_order INTEGER NOT NULL DEFAULT 50,
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS lego_templates(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  template_key TEXT NOT NULL UNIQUE,
  block_type TEXT NOT NULL,
  name_fr TEXT NOT NULL,
  name_ar TEXT NOT NULL,
  description_fr TEXT NOT NULL DEFAULT '',
  description_ar TEXT NOT NULL DEFAULT '',
  is_empty_starter INTEGER NOT NULL DEFAULT 1,
  is_system INTEGER NOT NULL DEFAULT 0,
  theme TEXT NOT NULL DEFAULT 'surface',
  animation_mode TEXT NOT NULL DEFAULT 'none',
  slot_mode TEXT NOT NULL DEFAULT 'responsive_flow',
  source_path TEXT NOT NULL DEFAULT '',
  schema_json TEXT NOT NULL DEFAULT '{}',
  default_props_json TEXT NOT NULL DEFAULT '{}',
  enabled INTEGER NOT NULL DEFAULT 1,
  sort_order INTEGER NOT NULL DEFAULT 50,
  updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_lego_templates_type ON lego_templates(block_type, enabled, sort_order);

CREATE TABLE IF NOT EXISTS lego_page_blocks(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  page_route TEXT NOT NULL,
  section_key TEXT NOT NULL DEFAULT 'main',
  block_key TEXT NOT NULL,
  block_type TEXT NOT NULL,
  template_key TEXT NOT NULL,
  title_fr TEXT NOT NULL DEFAULT '',
  title_ar TEXT NOT NULL DEFAULT '',
  theme TEXT NOT NULL DEFAULT 'surface',
  animation_mode TEXT NOT NULL DEFAULT 'none',
  layout_slot TEXT NOT NULL DEFAULT 'flow',
  props_json TEXT NOT NULL DEFAULT '{}',
  config_json TEXT NOT NULL DEFAULT '{}',
  sort_order INTEGER NOT NULL DEFAULT 100,
  visible INTEGER NOT NULL DEFAULT 1,
  created_by TEXT NOT NULL DEFAULT 'user',
  updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  UNIQUE(page_route, block_key)
);
CREATE INDEX IF NOT EXISTS idx_lego_page_blocks_route ON lego_page_blocks(page_route, visible, sort_order, id);
"""


def _is_forbidden_pork(text: str) -> bool:
    return is_forbidden_token(text, FORBIDDEN_PORK_TOKENS)


def _slugify(value: str, fallback: str = "item") -> str:
    return slugify(value, fallback=fallback)


def _f(val: Any, default: float = 0.0) -> float:
    return to_float(val, default=default)


def _pos(val: Any, label: str = "Valeur", default: float = 0.0) -> float:
    return to_pos_float(val, label=label, default=default)
