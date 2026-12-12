"""Dynamic, read-only schema & capability catalog for Agent Mode (/api/mobile/agent/catalog).

Strictly zero Qt imports and zero write operations.
Inspects live SQLite tables (sqlite_master, PRAGMA table_info, PRAGMA foreign_key_list),
backend.schema.SPECS, enabled multi-species / crop modules, and scrubbed operational settings.
"""
from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

from .. import schema as web_schema

# Tables that must NEVER appear in the catalog or be queryable via Agent Mode
EXCLUDED_TABLES = frozenset({
    "mobile_clients",
    "mobile_pairing_sessions",
    "assistant_training",
    "settings",  # exposed only through scrubbed farm_settings_public
})

# Explicit per-table secret/internal columns to exclude
EXCLUDED_COLUMNS_BY_TABLE: dict[str, frozenset[str]] = {
    "workers": frozenset({"token_hash", "api_key_hash"}),
    "app_users": frozenset({"password", "password_hash", "pin", "secret", "token_hash", "api_key_hash"}),
}

_SENSITIVE_COL_RE = re.compile(
    r"(password|passwd|secret|token_hash|api_key_hash|access_hash|private_key|_hash$|_pin$|^pin$)",
    re.IGNORECASE,
)
_SENSITIVE_SETTING_RE = re.compile(
    r"(password|secret|hash|pin|token|api_key|private_key)",
    re.IGNORECASE,
)
_SQL_IDENT_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")

# Column units registry
COLUMN_UNITS: dict[str, str] = {
    "delivered": "L",
    "calves_milk": "L",
    "self_milk": "L",
    "liters": "L",
    "kg": "kg",
    "milk_target": "L/day",
    "milk_yield": "L",
    "lactating": "head",
    "calves_count": "head",
    "head_count": "head",
    "count": "head",
    "number_of_births": "head",
    "weight": "kg",
    "avg_weight_kg": "kg",
    "bw_kg": "kg",
    "w30_kg": "kg",
    "w90_kg": "kg",
    "calf_weight": "kg",
    "target_end_weight_kg": "kg",
    "min_gmq": "g/day",
    "intake_min": "kg MS/day",
    "intake_max": "kg MS/day",
    "ms": "%",
    "dry_matter_pct": "%",
    "moisture_pct": "%",
    "loss_pct": "%",
    "storage_loss_pct": "%",
    "fat": "%",
    "protein": "%",
    "somatic_cell_count": "cells/mL",
    "uel": "UEL",
    "ufl": "UFL",
    "pdin": "g",
    "pdie": "g",
    "p": "g",
    "ca": "g",
    "cb": "%",
    "price": "DA/kg",
    "price_per_kg": "DA/kg",
    "price_per_liter": "DA/L",
    "amount": "DA",
    "amount_paid": "DA",
    "unit_cost": "DA",
    "cost": "DA",
    "production_cost": "DA",
    "revenue_amount": "DA",
    "daily_wage": "DA/day",
    "qty": "kg",
    "max_qty": "kg",
    "quantity": "unit",
    "quantity_delta": "unit",
    "balance_after": "unit",
    "min_stock_threshold": "unit",
    "kg_as_fed": "kg",
    "kg_per_head_day": "kg/head/day",
    "kg_per_unit": "kg",
    "stock_units": "units",
    "actual_consumed_units": "units",
    "area_ha": "ha",
    "area_harvested_ha": "ha",
    "expected_yield_per_ha": "kg/ha",
    "expected_yield_kg": "kg",
    "gross_harvested_kg": "kg",
    "net_yield_kg": "kg",
    "yield_fresh_t_ha": "t/ha",
    "yield_dm_t_ha": "t/ha",
    "length_m": "m",
    "width_m": "m",
    "depth_m": "m",
    "volume_m3": "m3",
    "water_temp_c": "°C",
    "water_ph": "pH",
    "dissolved_oxygen": "mg/L",
    "nitrogen_ppm": "ppm",
    "phosphorus_ppm": "ppm",
    "potassium_ppm": "ppm",
    "ph": "pH",
    "ec_ds_m": "dS/m",
    "vwc_pct": "%",
    "matric_potential_kpa": "kPa",
    "soil_temp_c": "°C",
    "growth_days": "days",
    "payment_term_days": "days",
    "lactation_no": "lactation",
    "age_months": "months",
    "metric_value": "metric",
    "confidence": "score",
}

# Dataset overlay metadata (provides human titles, categories, scopes, date columns, sorts, relationships)
DATASET_META: dict[str, dict[str, Any]] = {
    # Cattle & Herd
    "cows": {
        "category": "herd",
        "title": "Cows Registry",
        "description": "Lactating and dry cows with breed, calving history, insemination dates, and dry-off dates.",
        "scope": "operational",
        "date_column": "last_calving",
        "default_sort": "number ASC, id ASC",
        "default_fields": ["id", "number", "race", "lactation_no", "last_calving", "iaf", "dry_date", "group_id", "animal_type_code"],
        "relationships": [
            {"field": "group_id", "target_dataset": "cow_groups", "target_field": "id"},
        ],
    },
    "heifers": {
        "category": "herd",
        "title": "Heifers Registry",
        "description": "Replacement heifers with birth dates and insemination records.",
        "scope": "operational",
        "date_column": "birth",
        "default_sort": "number ASC, id ASC",
        "default_fields": ["id", "number", "birth", "ia1", "ia2", "iaf", "animal_type_code"],
    },
    "calves": {
        "category": "herd",
        "title": "Calves Registry",
        "description": "Calves with ear tag, sex, dam reference, and birth date.",
        "scope": "operational",
        "date_column": "birth",
        "default_sort": "birth DESC, id DESC",
        "default_fields": ["id", "number", "sex", "mother", "birth", "animal_type_code"],
    },
    "animals": {
        "category": "herd",
        "title": "Unified Herd Animals",
        "description": "Unified animal records with genealogy links, current category, and pen placement.",
        "scope": "operational",
        "date_column": "birth_date",
        "default_sort": "number ASC, id ASC",
        "relationships": [
            {"field": "dam_id", "target_dataset": "animals", "target_field": "id"},
            {"field": "sire_id", "target_dataset": "animals", "target_field": "id"},
            {"field": "current_category_code", "target_dataset": "categories", "target_field": "code"},
            {"field": "current_pen_id", "target_dataset": "pens", "target_field": "id"},
        ],
    },
    "categories": {
        "category": "herd",
        "title": "Animal Categories",
        "description": "Age and lifecycle category definitions (C1-C6, COW).",
        "scope": "operational",
        "primary_key": "code",
        "default_sort": "code ASC",
    },
    "category_history": {
        "category": "herd",
        "title": "Category Transition History",
        "description": "Historical category transitions for unified animals.",
        "scope": "operational",
        "date_column": "date",
        "default_sort": "date DESC, id DESC",
        "relationships": [
            {"field": "animal_id", "target_dataset": "animals", "target_field": "id"},
        ],
    },
    "pens": {
        "category": "herd",
        "title": "Pens & Habitats",
        "description": "Barns, pens, coops, lofts, corrals, and fish ponds with capacity, dimensions, and status.",
        "scope": "operational",
        "default_sort": "code ASC, id ASC",
        "relationships": [
            {"field": "group_id", "target_dataset": "cow_groups", "target_field": "id"},
        ],
    },
    "pen_movements": {
        "category": "herd",
        "title": "Pen Movements",
        "description": "Animal transfers between pens/habitats with dates and reasons.",
        "scope": "operational",
        "date_column": "date",
        "default_sort": "date DESC, id DESC",
        "relationships": [
            {"field": "animal_id", "target_dataset": "animals", "target_field": "id"},
            {"field": "from_pen_id", "target_dataset": "pens", "target_field": "id"},
            {"field": "to_pen_id", "target_dataset": "pens", "target_field": "id"},
        ],
    },
    "cow_groups": {
        "category": "feeding",
        "title": "Cow Rationing Groups",
        "description": "Physiological lactation/dry groups with body weight, milk targets, and intake bounds.",
        "scope": "operational",
        "default_sort": "name ASC, id ASC",
    },
    "effectif_monthly": {
        "category": "herd",
        "title": "Monthly Headcount Snapshots",
        "description": "Monthly livestock headcount snapshots per category.",
        "scope": "operational",
        "date_column": "month",
        "default_sort": "month DESC, id DESC",
    },
    "expected_births": {
        "category": "reproduction",
        "title": "Expected Births",
        "description": "Forecasted birth schedule for herd headcount projections.",
        "scope": "operational",
        "date_column": "date",
        "default_sort": "date ASC, id ASC",
    },
    # Dairy
    "milk": {
        "category": "dairy",
        "title": "Daily Herd Milk Production",
        "description": "Daily bulk herd milk totals: lactating headcount, delivered liters, calves milk, self-consumption.",
        "scope": "operational",
        "date_column": "day",
        "default_sort": "day DESC, id DESC",
    },
    "cow_milk": {
        "category": "dairy",
        "title": "Per-Cow Daily Milk & Quality",
        "description": "Individual cow daily liters with fat %, protein %, and somatic cell count.",
        "scope": "operational",
        "date_column": "day",
        "default_sort": "day DESC, id DESC",
    },
    "milk_records": {
        "category": "dairy",
        "title": "Unified Milk Records",
        "description": "Per-animal milk weight records linked to unified animal IDs.",
        "scope": "operational",
        "date_column": "date",
        "default_sort": "date DESC, id DESC",
        "relationships": [
            {"field": "animal_id", "target_dataset": "animals", "target_field": "id"},
        ],
    },
    "milk_center_payments": {
        "category": "finance",
        "title": "Milk Collection Center Payments",
        "description": "Milk deliveries, price per liter, and amounts paid by the dairy collection center.",
        "scope": "financial",
        "sensitive": True,
        "date_column": "day",
        "default_sort": "day DESC, id DESC",
    },
    # Nutrition & Fodder
    "feeds": {
        "category": "feeding",
        "title": "Feed Ingredients & Nutritional Values",
        "description": "Ration feed ingredients with dry matter %, UEL, UFL, PDIN, PDIE, P, Ca, CB, prices, and limits.",
        "scope": "operational",
        "date_column": "analysis_date",
        "default_sort": "name ASC, id ASC",
    },
    "rations": {
        "category": "feeding",
        "title": "Formulated Rations",
        "description": "Saved daily rations by group and physiological state.",
        "scope": "operational",
        "date_column": "date",
        "default_sort": "date DESC, id DESC",
    },
    "ration_items": {
        "category": "feeding",
        "title": "Ration Line Items",
        "description": "As-fed feed quantities (kg/day) per formulated ration.",
        "scope": "operational",
        "default_sort": "ration_id DESC, id ASC",
        "relationships": [
            {"field": "ration_id", "target_dataset": "rations", "target_field": "id"},
            {"field": "feed_id", "target_dataset": "feeds", "target_field": "id"},
        ],
    },
    "inra_requirements": {
        "category": "feeding",
        "title": "INRA Nutrient Requirements",
        "description": "Reference INRA nutritional requirement tables.",
        "scope": "operational",
        "primary_key": "key_name",
        "default_sort": "key_name ASC",
    },
    "growth_targets": {
        "category": "herd",
        "title": "Growth Targets (GMQ)",
        "description": "Minimum daily weight gain and end-weight targets per category.",
        "scope": "operational",
        "primary_key": "category",
        "default_sort": "category ASC",
    },
    "fodder_settings": {
        "category": "feeding",
        "title": "Fodder Planner Settings",
        "description": "Configuration parameters for the multi-month fodder balance planner.",
        "scope": "operational",
        "default_sort": "id ASC",
    },
    "fodder_cow_groups": {
        "category": "feeding",
        "title": "Fodder Planner Cow Groups",
        "description": "Cow groups tracked inside the fodder planner.",
        "scope": "operational",
        "date_column": "last_calving",
        "default_sort": "sort_order ASC, id ASC",
    },
    "fodder_calves": {
        "category": "feeding",
        "title": "Fodder Planner Calf Cohorts",
        "description": "Calf cohorts tracked inside the fodder planner.",
        "scope": "operational",
        "date_column": "birth_date",
        "default_sort": "sort_order ASC, id ASC",
    },
    "fodder_feeds": {
        "category": "feeding",
        "title": "Fodder Stock Feeds",
        "description": "Fodder feed definitions with unit weights and dry matter percentages.",
        "scope": "operational",
        "primary_key": "idx",
        "default_sort": "idx ASC",
    },
    "fodder_rations": {
        "category": "feeding",
        "title": "Fodder Phase Rations",
        "description": "Kg per head/day allocation by physiological phase and feed.",
        "scope": "operational",
        "primary_key": "phase_idx",
        "default_sort": "phase_idx ASC, feed_idx ASC",
    },
    "fodder_plots": {
        "category": "crops",
        "title": "Fodder Plots",
        "description": "Fodder plots with area, sowing/harvest dates, yields, and storage loss.",
        "scope": "operational",
        "date_column": "harvest_date",
        "default_sort": "id DESC",
    },
    "fodder_suppliers": {
        "category": "finance",
        "title": "Fodder Suppliers",
        "description": "Feed suppliers with phone contacts and payment terms.",
        "scope": "financial",
        "sensitive": True,
        "default_sort": "name ASC, id ASC",
    },
    "fodder_supply_lines": {
        "category": "finance",
        "title": "Fodder Supply Deliveries & Contracts",
        "description": "Scheduled/completed feed purchase supply lines linked to suppliers.",
        "scope": "financial",
        "sensitive": True,
        "date_column": "delivery_date",
        "default_sort": "id DESC",
        "relationships": [
            {"field": "supplier_id", "target_dataset": "fodder_suppliers", "target_field": "id"},
        ],
    },
    "fodder_dismissed_alerts": {
        "category": "alerts",
        "title": "Dismissed Fodder Alerts",
        "description": "Fodder stock alerts acknowledged by the user.",
        "scope": "operational",
        "primary_key": "alert_key",
        "default_sort": "alert_key ASC",
    },
    # Health, Reproduction, Care & Alerts
    "events": {
        "category": "health",
        "title": "Health & Reproduction Event Log",
        "description": "Recorded treatments, diseases, mastitis, vaccinations, inseminations, heat checks, pregnancy checks, and calvings.",
        "scope": "operational",
        "date_column": "event_date",
        "default_sort": "event_date DESC, id DESC",
        "default_fields": [
            "id", "animal_type", "animal_id", "event_type", "event_date",
            "withdrawal_until", "somatic_cell_count", "sire", "result", "details",
        ],
    },
    "repro_events": {
        "category": "reproduction",
        "title": "Unified Reproduction Events",
        "description": "Reproduction events linked to unified animal IDs.",
        "scope": "operational",
        "date_column": "date",
        "default_sort": "date DESC, id DESC",
        "relationships": [
            {"field": "animal_id", "target_dataset": "animals", "target_field": "id"},
        ],
    },
    "weights": {
        "category": "herd",
        "title": "Body Weight Measurements",
        "description": "Weigh-in logs per animal for growth rate and GMQ tracking.",
        "scope": "operational",
        "date_column": "day",
        "default_sort": "day DESC, id DESC",
    },
    "health_campaigns": {
        "category": "health",
        "title": "Sanitary & Vaccination Campaigns",
        "description": "Herd-wide official vaccination, screening, and sanitary campaign dates.",
        "scope": "operational",
        "date_column": "campaign_date",
        "default_sort": "campaign_date DESC, id DESC",
    },
    "care_tasks": {
        "category": "health",
        "title": "Care & Treatment Tasks",
        "description": "Scheduled hoof trimming, checkups, and treatment follow-up tasks.",
        "scope": "operational",
        "date_column": "due_date",
        "default_sort": "due_date ASC, id ASC",
    },
    "alerts": {
        "category": "alerts",
        "title": "Operational Farm Alerts",
        "description": "Active and historical rule alerts (open, done, dismissed) with severity and due dates.",
        "scope": "operational",
        "date_column": "due_date",
        "default_sort": "id DESC",
        "relationships": [
            {"field": "animal_id", "target_dataset": "animals", "target_field": "id"},
        ],
    },
    "alert_history": {
        "category": "alerts",
        "title": "Heartbeat Alert History",
        "description": "Triggered alert history with metric values, severity, read state, and timestamps.",
        "scope": "operational",
        "date_column": "created_at",
        "default_sort": "created_at DESC, id DESC",
    },
    "notifications": {
        "category": "alerts",
        "title": "Desktop Notifications Log",
        "description": "Generated farm notifications with read state and severity.",
        "scope": "operational",
        "date_column": "created",
        "default_sort": "created DESC, id DESC",
    },
    # Multi-Species Expansion
    "animal_types": {
        "category": "herd",
        "title": "Configured Livestock Species",
        "description": "Enabled and available animal species modules on this farm (cows, chicken, sheep, etc.).",
        "scope": "operational",
        "default_sort": "sort_order ASC, id ASC",
    },
    "species_animals": {
        "category": "herd",
        "title": "Multi-Species Animals & Batches",
        "description": "Flocks, batches, or individual animals for multi-species modules.",
        "scope": "operational",
        "date_column": "birth_or_stock_date",
        "default_sort": "id DESC",
        "relationships": [
            {"field": "animal_type_code", "target_dataset": "animal_types", "target_field": "code"},
            {"field": "pen_id", "target_dataset": "pens", "target_field": "id"},
        ],
    },
    "species_nutrition_logs": {
        "category": "feeding",
        "title": "Multi-Species Feeding Logs",
        "description": "Feed distribution logs per animal species and pen.",
        "scope": "operational",
        "date_column": "log_date",
        "default_sort": "log_date DESC, id DESC",
        "relationships": [
            {"field": "animal_type_code", "target_dataset": "animal_types", "target_field": "code"},
            {"field": "warehouse_item_id", "target_dataset": "warehouse_items", "target_field": "id"},
        ],
    },
    "species_health_logs": {
        "category": "health",
        "title": "Multi-Species Health Logs",
        "description": "Treatments, dosages, withdrawal dates, and veterinary logs per animal species.",
        "scope": "operational",
        "date_column": "event_date",
        "default_sort": "event_date DESC, id DESC",
        "relationships": [
            {"field": "animal_type_code", "target_dataset": "animal_types", "target_field": "code"},
            {"field": "warehouse_item_id", "target_dataset": "warehouse_items", "target_field": "id"},
        ],
    },
    "species_production_logs": {
        "category": "dairy",
        "title": "Multi-Species Production Logs",
        "description": "Milk, meat, eggs, wool, honey, and live production records per species.",
        "scope": "operational",
        "date_column": "log_date",
        "default_sort": "log_date DESC, id DESC",
        "relationships": [
            {"field": "animal_type_code", "target_dataset": "animal_types", "target_field": "code"},
        ],
    },
    "species_custom_logs": {
        "category": "dairy",
        "title": "Species Custom Tracking Records",
        "description": "User-defined per-species tracking entries (hive inspections, water quality, etc.).",
        "scope": "operational",
        "date_column": "log_date",
        "default_sort": "log_date DESC, id DESC",
        "relationships": [
            {"field": "animal_type_code", "target_dataset": "animal_types", "target_field": "code"},
        ],
    },
    "species_settings": {
        "category": "settings",
        "title": "Species Module Settings",
        "description": "Per-species operational JSON configuration (enabled production types, defaults).",
        "scope": "operational",
        "primary_key": "animal_type_code",
        "default_sort": "animal_type_code ASC",
    },
    "animal_groups": {
        "category": "herd",
        "title": "Multi-Species Animal Groups",
        "description": "Manual and rule-based partitioning groups per species (criteria JSON, descriptions).",
        "scope": "operational",
        "default_sort": "animal_type_code ASC, id ASC",
        "relationships": [
            {"field": "animal_type_code", "target_dataset": "animal_types", "target_field": "code"},
        ],
    },
    "species_feed_links": {
        "category": "feeding",
        "title": "Species-Warehouse Feed Links",
        "description": "Links connecting species rations to central warehouse feed items.",
        "scope": "operational",
        "default_sort": "animal_type_code ASC, id ASC",
        "relationships": [
            {"field": "warehouse_item_id", "target_dataset": "warehouse_items", "target_field": "id"},
        ],
    },
    # Crops & Warehouse
    "crop_types": {
        "category": "crops",
        "title": "Configured Crop Types",
        "description": "Enabled and available crop types (alfalfa, barley, corn, oats, etc.).",
        "scope": "operational",
        "default_sort": "sort_order ASC, id ASC",
    },
    "crop_cultivations": {
        "category": "crops",
        "title": "Crop Cultivations & Fields",
        "description": "Planted fields with area (ha), growth stage, expected harvest, and status.",
        "scope": "operational",
        "date_column": "planting_date",
        "default_sort": "id DESC",
        "relationships": [
            {"field": "crop_type_code", "target_dataset": "crop_types", "target_field": "code"},
        ],
    },
    "crop_care_logs": {
        "category": "crops",
        "title": "Crop Irrigation & Care Logs",
        "description": "Field irrigation, fertilization, and treatment records linked to cultivations.",
        "scope": "operational",
        "date_column": "log_date",
        "default_sort": "log_date DESC, id DESC",
        "relationships": [
            {"field": "cultivation_id", "target_dataset": "crop_cultivations", "target_field": "id"},
            {"field": "warehouse_item_id", "target_dataset": "warehouse_items", "target_field": "id"},
        ],
    },
    "crop_harvests": {
        "category": "crops",
        "title": "Crop Harvests & Yields",
        "description": "Harvest yields (gross/net kg, bales, moisture %, loss %) and warehouse exports.",
        "scope": "operational",
        "date_column": "harvest_date",
        "default_sort": "harvest_date DESC, id DESC",
        "relationships": [
            {"field": "cultivation_id", "target_dataset": "crop_cultivations", "target_field": "id"},
            {"field": "warehouse_item_id", "target_dataset": "warehouse_items", "target_field": "id"},
        ],
    },
    "soil_analyses": {
        "category": "crops",
        "title": "Soil Analyses & Sensor Readings",
        "description": "Historical soil lab & sensor readings: chemical (N, P, K, pH, EC) and physical (VWC %, matric potential kPa, soil temperature °C) with event tags (before/after).",
        "scope": "operational",
        "date_column": "reading_at",
        "default_sort": "reading_at DESC, id DESC",
    },
    "warehouse_items": {
        "category": "inventory",
        "title": "Central Warehouse Inventory",
        "description": "Current stock balances for feeds, harvested crops, supplements, medicines, and equipment.",
        "scope": "operational",
        "date_column": "updated_at",
        "default_sort": "id DESC",
        "relationships": [
            {"field": "source_harvest_id", "target_dataset": "crop_harvests", "target_field": "id"},
        ],
    },
    "warehouse_movements": {
        "category": "inventory",
        "title": "Warehouse Stock Movements",
        "description": "Stock in/out/adjustment ledger with quantity deltas and resulting balances.",
        "scope": "operational",
        "date_column": "movement_date",
        "default_sort": "movement_date DESC, id DESC",
        "relationships": [
            {"field": "item_id", "target_dataset": "warehouse_items", "target_field": "id"},
        ],
    },
    # Finance (financial scope)
    "transactions": {
        "category": "finance",
        "title": "Financial Ledger Transactions",
        "description": "Farm income and expense ledger entries tagged by category, scope, species, or crop.",
        "scope": "financial",
        "sensitive": True,
        "date_column": "day",
        "default_sort": "day DESC, id DESC",
    },
    "costs": {
        "category": "finance",
        "title": "Production Costs",
        "description": "Detailed production cost entries by category, group, species, or crop.",
        "scope": "financial",
        "sensitive": True,
        "date_column": "date",
        "default_sort": "date DESC, id DESC",
    },
    # Personnel & Workers (personnel scope)
    "farm_personnel": {
        "category": "personnel",
        "title": "Farm Personnel Directory",
        "description": "Farm staff roles, assignments, hire dates, phone contacts, and daily wages.",
        "scope": "personnel",
        "sensitive": True,
        "date_column": "hire_date",
        "default_sort": "full_name ASC, id ASC",
    },
    "app_users": {
        "category": "personnel",
        "title": "Desktop Application Users",
        "description": "Desktop operator profiles and roles.",
        "scope": "personnel",
        "sensitive": True,
        "date_column": "created_at",
        "default_sort": "name ASC, id ASC",
    },
    "workers": {
        "category": "personnel",
        "title": "Field Worker Tablets",
        "description": "Registered field worker devices and active status (credentials excluded).",
        "scope": "personnel",
        "sensitive": True,
        "date_column": "last_seen_at",
        "default_sort": "id DESC",
    },
    "worker_jobs": {
        "category": "personnel",
        "title": "Worker Recurring Job Templates",
        "description": "Recurring daily field routine definitions.",
        "scope": "personnel",
        "sensitive": True,
        "default_sort": "id ASC",
    },
    "worker_job_log": {
        "category": "personnel",
        "title": "Worker Job Completion Logs",
        "description": "Completed field job logs submitted by worker tablets.",
        "scope": "personnel",
        "sensitive": True,
        "date_column": "created_at",
        "default_sort": "id DESC",
    },
    "worker_special_tasks": {
        "category": "personnel",
        "title": "Worker Special Task Lists",
        "description": "Targeted special task lists assigned to workers.",
        "scope": "personnel",
        "sensitive": True,
        "date_column": "created_at",
        "default_sort": "id DESC",
    },
    "worker_special_items": {
        "category": "personnel",
        "title": "Worker Special Task Items",
        "description": "Individual checklist items inside worker special tasks.",
        "scope": "personnel",
        "sensitive": True,
        "date_column": "done_at",
        "default_sort": "id DESC",
        "relationships": [
            {"field": "task_id", "target_dataset": "worker_special_tasks", "target_field": "id"},
        ],
    },
    "worker_milk_cows": {
        "category": "personnel",
        "title": "Worker Milking Eligibility Roster",
        "description": "Worker milking roster showing cow milking eligibility and assignments.",
        "scope": "personnel",
        "sensitive": True,
        "default_sort": "id ASC",
    },
    "worker_sync_queue": {
        "category": "personnel",
        "title": "Worker Tablet Sync Queue",
        "description": "Inbound field tablet synchronization audit trail.",
        "scope": "personnel",
        "sensitive": True,
        "date_column": "created_at",
        "default_sort": "id DESC",
    },
    # Operational Metadata & Audit
    "reports": {
        "category": "overview",
        "title": "Saved Farm Reports",
        "description": "Archived periodic farm report snapshots.",
        "scope": "operational",
        "date_column": "period_end",
        "default_sort": "id DESC",
    },
    "audit_log": {
        "category": "audit",
        "title": "Database Change Audit Log",
        "description": "Record-level insert/update/delete audit trail.",
        "scope": "audit",
        "sensitive": True,
        "date_column": "created_at",
        "default_sort": "id DESC",
    },
    "farm_settings_public": {
        "source_table": "settings",
        "virtual": "settings",
        "category": "settings",
        "title": "Public Farm Settings & Thresholds",
        "description": "Non-secret farm identity, language, alert thresholds, and nutrition parameters.",
        "scope": "operational",
        "primary_key": "key",
        "default_sort": "key ASC",
    },
    # Computed read-only analytical datasets & external vet case history
    "farm_overview_computed": {
        "source_table": "virtual:farm_overview",
        "virtual": "farm_overview",
        "category": "overview",
        "title": "Computed Farm Overview & Herd KPIs",
        "description": "Live computed herd KPIs (IVC1, VI1, VIF, IVV, lactation length), counts, 30-day milk average, upcoming calvings, withdrawals, due tasks, multi-species occupancy, crop area, and low-stock summary.",
        "scope": "operational",
        "primary_key": "metric",
        "default_sort": "metric ASC",
    },
    "fodder_balance_computed": {
        "source_table": "virtual:fodder_balance",
        "virtual": "fodder_balance",
        "category": "feeding",
        "title": "Computed Fodder Stock & Ration Balance",
        "description": "Computed multi-month fodder balance from fodder_engine: herd feed needs, stock days remaining, shortages, harvest additions, and active fodder alerts.",
        "scope": "operational",
        "primary_key": "key",
        "default_sort": "key ASC",
    },
    "finance_summary_computed": {
        "source_table": "virtual:finance_summary",
        "virtual": "finance_summary",
        "category": "finance",
        "title": "Computed Financial Profit & Breakdown",
        "description": "Aggregated farm revenue, expenses, net profit, margin %, monthly cashflow curve, and species/crop/overhead cost-profit breakdown.",
        "scope": "financial",
        "sensitive": True,
        "primary_key": "key",
        "default_sort": "key ASC",
    },
    "vet_case_history": {
        "source_table": "virtual:vet_case_history",
        "virtual": "vet_case_history",
        "category": "health",
        "title": "Veterinary Assistant Case History",
        "description": "Recorded veterinary triage/diagnosis sessions with symptoms and confirmed diseases from vet_knowledge.db.",
        "scope": "operational",
        "primary_key": "case_id",
        "date_column": "timestamp",
        "default_sort": "timestamp DESC, case_id DESC",
    },
}


def is_sensitive_column(table_name: str, col_name: str) -> bool:
    """True when a column holds hashes, passwords, secrets, or PINs."""
    tbl_excluded = EXCLUDED_COLUMNS_BY_TABLE.get(table_name, frozenset())
    if col_name in tbl_excluded:
        return True
    return bool(_SENSITIVE_COL_RE.search(col_name))


def is_sensitive_setting_key(key: str) -> bool:
    """True when a settings key must never be disclosed to mobile Agent clients."""
    return bool(_SENSITIVE_SETTING_RE.search(str(key or "")))


@contextmanager
def open_readonly_snapshot(db: Any) -> Iterator[tuple[sqlite3.Connection, bool]]:
    """Yield `(con, is_external_ro)` wrapped in a read-only transaction.

    For file-backed DBs, opens a short-lived `mode=ro` SQLite connection so heavy
    Agent Mode queries never block the desktop Qt event loop (`run_sync`).
    For `:memory:` DBs (used in tests), falls back to `db._lock` and `db.con`.
    """
    raw_path = str(getattr(db, "path", "") or "").strip()
    is_memory = not raw_path or raw_path == ":memory:" or raw_path.startswith("file::memory:")
    disk_path: Path | None = None
    if not is_memory:
        try:
            cand = Path(raw_path).resolve()
            if cand.is_file():
                disk_path = cand
        except OSError:
            disk_path = None

    if disk_path is not None:
        uri = f"{disk_path.as_uri()}?mode=ro"
        con = sqlite3.connect(uri, uri=True, timeout=5.0, check_same_thread=False)
        con.row_factory = sqlite3.Row
        try:
            try:
                con.execute("PRAGMA query_only = ON")
            except sqlite3.Error:
                pass
            con.execute("BEGIN DEFERRED")
            yield con, True
        finally:
            try:
                con.rollback()
            except sqlite3.Error:
                pass
            con.close()
        return

    with db._lock:
        con = db.con
        in_tx = bool(getattr(con, "in_transaction", False))
        if not in_tx:
            try:
                con.execute("BEGIN DEFERRED")
            except sqlite3.Error:
                pass
        try:
            yield con, False
        finally:
            if not in_tx:
                try:
                    con.rollback()
                except sqlite3.Error:
                    pass


def _infer_field_type(col_name: str, sql_type: str, schema_spec: dict | None = None) -> str:
    if schema_spec:
        for f in schema_spec.get("fields") or []:
            if f.get("key") == col_name:
                t = str(f.get("type") or "").lower()
                if t == "int":
                    return "integer"
                if t == "float":
                    return "number"
                if t == "bool":
                    return "boolean"
                if t == "date":
                    return "date"
    st = str(sql_type or "").upper()
    ln = col_name.lower()
    if ln in {"day", "date", "birth", "birth_date", "event_date", "log_date", "harvest_date",
              "planting_date", "expected_harvest_date", "due_date", "campaign_date",
              "withdrawal_until", "last_calving", "prev_calving", "heat1", "iaf", "dry_date",
              "analysis_date", "sowing_date", "delivery_date", "movement_date", "expiry_date",
              "hire_date", "period_start", "period_end"} or re.fullmatch(r"ia[1-7]", ln):
        return "date"
    if ln in {"created_at", "updated_at", "last_seen_at", "done_at", "completed_at", "created", "read_at", "reading_at"}:
        return "datetime"
    if ln.endswith("_json"):
        return "json"
    if "INT" in st:
        if ln in {"completed", "enabled", "is_read", "is_preset", "is_active", "undone",
                  "exported_to_storage", "exported_to_warehouse", "deduct_stock", "allowed"}:
            return "boolean"
        return "integer"
    if any(tok in st for tok in ("REAL", "FLOAT", "DOUB", "NUM", "DEC")):
        return "number"
    return "string"


def _spec_map_by_table() -> dict[str, dict]:
    by_table: dict[str, dict] = {}
    for _key, sp in (getattr(web_schema, "SPECS", {}) or {}).items():
        tbl = str(sp.get("table") or _key)
        by_table.setdefault(tbl, sp)
    return by_table


def _compute_supported_filters(
    dataset_id: str,
    columns: list[str],
    date_column: str | None,
) -> list[str]:
    col_set = set(columns)
    filters: list[str] = []
    if date_column and date_column in col_set:
        filters.extend(["date_from", "date_to"])
    if dataset_id == "alerts" and "created_at" in col_set and "date_from" not in filters:
        filters.extend(["date_from", "date_to"])
    if {"updated_at", "created_at", "day", "date", "event_date", "log_date", "created", "reading_at"} & col_set:
        filters.append("updated_since")
    for cand in ("animal_type_code", "crop_type_code", "status", "category", "pen_id",
                 "current_pen_id", "animal_id", "event_type", "severity", "sex", "race",
                 "cow_number", "number", "cultivation_id", "item_id", "ration_id",
                 "zone_code", "sensor_id", "event_tag"):
        if cand in col_set:
            if cand == "current_pen_id" and "pen_id" not in filters:
                filters.append("pen_id")
            elif cand not in filters:
                filters.append(cand)
    if dataset_id == "warehouse_items":
        filters.append("low_stock_only")
    return filters


def scope_allows(granted_scopes: list[str] | set[str], required_scope: str) -> bool:
    granted = {str(s).strip().lower() for s in (granted_scopes or []) if str(s).strip()}
    if "full" in granted:
        return True
    req = str(required_scope or "operational").strip().lower()
    return req in granted


def _safe_table_exists(con: sqlite3.Connection, table_name: str) -> bool:
    if not _SQL_IDENT_RE.match(table_name):
        return False
    row = con.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
        (table_name,),
    ).fetchone()
    return row is not None


def _date_bounds(con: sqlite3.Connection, table_name: str, date_col: str | None) -> dict[str, str | None]:
    if not date_col or not _SQL_IDENT_RE.match(table_name) or not _SQL_IDENT_RE.match(date_col):
        return {"min": None, "max": None}
    try:
        row = con.execute(
            f"SELECT MIN({date_col}) AS dmin, MAX({date_col}) AS dmax "
            f"FROM {table_name} WHERE {date_col} IS NOT NULL AND {date_col} != ''"
        ).fetchone()
        if row is None:
            return {"min": None, "max": None}
        return {
            "min": str(row["dmin"]) if row["dmin"] is not None else None,
            "max": str(row["dmax"]) if row["dmax"] is not None else None,
        }
    except sqlite3.Error:
        return {"min": None, "max": None}


def _build_field_descriptor(
    table_name: str,
    col_info: sqlite3.Row,
    spec: dict | None,
    fk_map: dict[str, dict[str, str]],
) -> dict[str, Any]:
    col_name = str(col_info["name"])
    sql_type = str(col_info["type"] or "TEXT")
    is_pk = bool(int(col_info["pk"] or 0))
    nullable = not bool(int(col_info["notnull"] or 0)) and not is_pk
    ftype = _infer_field_type(col_name, sql_type, spec)
    unit = COLUMN_UNITS.get(col_name)
    label = None
    enum_values: list[str] | None = None
    if spec:
        for f in spec.get("fields") or []:
            if f.get("key") == col_name:
                label = f.get("label")
                choices = f.get("choices")
                if isinstance(choices, list) and choices:
                    enum_values = [str(c.get("value")) for c in choices if str(c.get("value") or "") != ""]
                break
    ref_target = None
    if col_name in fk_map:
        fk = fk_map[col_name]
        ref_target = f"{fk['target_dataset']}.{fk['target_field']}"
    elif col_name == "crop_type_code" and table_name != "crop_types":
        ref_target = "crop_types.code"
    elif col_name == "animal_type_code" and table_name != "animal_types":
        ref_target = "animal_types.code"

    desc = label or col_name.replace("_", " ").capitalize()
    field_obj: dict[str, Any] = {
        "name": col_name,
        "key": col_name,
        "type": ftype,
        "nullable": nullable,
        "description": desc,
        "label": label or desc,
        "filterable": ftype in {"string", "integer", "boolean", "date", "datetime"} and not col_name.endswith("_json"),
        "sortable": ftype in {"string", "integer", "number", "boolean", "date", "datetime"} and not col_name.endswith("_json"),
    }
    if is_pk:
        field_obj["primary_key"] = True
    if unit:
        field_obj["unit"] = unit
    if enum_values:
        field_obj["enum_values"] = enum_values
    if ref_target:
        field_obj["ref"] = ref_target
    return field_obj


def build_catalog(
    db: Any,
    api: Any | None = None,
    client: dict[str, Any] | None = None,
) -> tuple[dict[str, Any], dict[str, dict[str, Any]]]:
    """Discover farm datasets dynamically.

    Returns `(catalog_payload, internal_descriptors_by_id)`.
    `internal_descriptors_by_id` carries query planning metadata (table name,
    whitelisted columns, PK, relationships, permissions) for `agent_provider.py`.
    """
    cfg = db.settings()
    farm_name = str(cfg.get("farm_name") or "Animals farm")
    farm_id = str(cfg.get("farm_id") or "").strip()
    if not farm_id and api is not None and hasattr(api, "_ensure_farm_id"):
        try:
            farm_id = str(api._ensure_farm_id(cfg) or "").strip()
        except Exception:
            farm_id = ""
    if not farm_id:
        farm_id = "farm_local"

    global_agent_enabled = bool(int(cfg.get("mobile_agent_enabled", 1) or 0))
    client_agent_enabled = True if client is None else bool(client.get("agent_enabled", True))
    effective_agent_enabled = global_agent_enabled and client_agent_enabled
    granted_scopes = list(client.get("agent_scopes") or ["full"]) if client else ["full"]

    spec_by_table = _spec_map_by_table()

    datasets: list[dict[str, Any]] = []
    descriptors: dict[str, dict[str, Any]] = {}
    version_tables: list[dict[str, Any]] = []
    enabled_animal_types: list[str] = []
    enabled_crop_types: list[str] = []

    with open_readonly_snapshot(db) as (con, _is_ro):
        tbl_rows = con.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
        ).fetchall()
        present_tables = [str(r["name"]) for r in tbl_rows if _SQL_IDENT_RE.match(str(r["name"]))]

        if "animal_types" in present_tables:
            for r in con.execute(
                "SELECT code, enabled FROM animal_types ORDER BY sort_order ASC, code ASC"
            ).fetchall():
                if int(r["enabled"] or 0) == 1:
                    enabled_animal_types.append(str(r["code"]))
        if not enabled_animal_types:
            enabled_animal_types = ["cows"]

        if "crop_types" in present_tables:
            for r in con.execute(
                "SELECT code, enabled FROM crop_types ORDER BY sort_order ASC, code ASC"
            ).fetchall():
                if int(r["enabled"] or 0) == 1:
                    enabled_crop_types.append(str(r["code"]))

        for tbl in present_tables:
            if tbl in EXCLUDED_TABLES:
                continue

            meta = DATASET_META.get(tbl, {})
            dataset_id = str(meta.get("dataset_id") or tbl)
            spec = spec_by_table.get(tbl)

            pragma_cols = con.execute(f"PRAGMA table_info({tbl})").fetchall()
            fk_rows = con.execute(f"PRAGMA foreign_key_list({tbl})").fetchall()
            fk_map: dict[str, dict[str, str]] = {}
            relationships: list[dict[str, str]] = list(meta.get("relationships") or [])
            seen_rels = {(r["field"], r["target_dataset"], r["target_field"]) for r in relationships}
            for fk in fk_rows:
                from_col = str(fk["from"])
                target_tbl = str(fk["table"])
                to_col = str(fk["to"] or "id")
                if target_tbl in EXCLUDED_TABLES or is_sensitive_column(tbl, from_col):
                    continue
                fk_map[from_col] = {"target_dataset": target_tbl, "target_field": to_col}
                sig = (from_col, target_tbl, to_col)
                if sig not in seen_rels:
                    seen_rels.add(sig)
                    relationships.append({
                        "field": from_col,
                        "target_dataset": target_tbl,
                        "target_field": to_col,
                    })

            safe_cols = [c for c in pragma_cols if not is_sensitive_column(tbl, str(c["name"]))]
            col_names = [str(c["name"]) for c in safe_cols]
            version_tables.append({
                "table": tbl,
                "cols": [[str(c["name"]), str(c["type"] or "")] for c in safe_cols],
            })

            pk_col = str(meta.get("primary_key") or "")
            if not pk_col:
                for c in safe_cols:
                    if int(c["pk"] or 0) == 1:
                        pk_col = str(c["name"])
                        break
            if not pk_col and col_names:
                pk_col = "id" if "id" in col_names else col_names[0]

            fields = [_build_field_descriptor(tbl, c, spec, fk_map) for c in safe_cols]

            row_count = int(con.execute(f"SELECT COUNT(*) FROM {tbl}").fetchone()[0])
            date_col = meta.get("date_column")
            if date_col and date_col not in col_names:
                date_col = None
            date_range = _date_bounds(con, tbl, date_col)
            supported_filters = _compute_supported_filters(dataset_id, col_names, date_col)

            default_sort = str(meta.get("default_sort") or (spec.get("order") if spec else "") or "")
            if not default_sort:
                default_sort = f"{date_col} DESC, {pk_col} DESC" if date_col else f"{pk_col} ASC"

            scope = str(meta.get("scope") or "operational")
            sensitive = bool(meta.get("sensitive") or scope in {"financial", "personnel", "audit"})
            category = str(meta.get("category") or "other")
            title = str(meta.get("title") or (spec.get("noun").capitalize() if spec and spec.get("noun") else tbl.replace("_", " ").title()))
            description = str(meta.get("description") or (spec.get("intro") if spec else "") or f"Raw rows from {tbl}.")

            module_enabled = True
            module_disabled_reason = None
            if tbl in {"crop_cultivations", "crop_care_logs", "crop_harvests"} and "crop_types" in present_tables:
                if len(enabled_crop_types) == 0:
                    module_enabled = False
                    module_disabled_reason = "module_disabled"

            permitted = effective_agent_enabled and scope_allows(granted_scopes, scope)
            restricted = not permitted
            restriction_reason = None
            if not global_agent_enabled:
                restriction_reason = "agent_disabled_globally"
            elif not client_agent_enabled:
                restriction_reason = "agent_disabled_for_client"
            elif not scope_allows(granted_scopes, scope):
                restriction_reason = f"scope_{scope}_required"

            default_fields = [f for f in (meta.get("default_fields") or []) if f in col_names] or None
            entry: dict[str, Any] = {
                "id": dataset_id,
                "dataset_id": dataset_id,
                "source_table": tbl,
                "category": category,
                "title": title,
                "label": title,
                "description": description,
                "scope": scope,
                "sensitivity": scope,
                "sensitive": sensitive,
                "enabled": module_enabled,
                "restricted": restricted,
                "row_count_estimate": row_count,
                "row_count": row_count,
                "date_column": date_col,
                "date_range": date_range,
                "default_sort": default_sort,
                "supported_filters": supported_filters,
                "default_limit": 150,
                "max_limit": 1000,
                "pagination_defaults": {"default_limit": 150, "max_limit": 1000},
                "supports_cursor": True,
                "supports_date_range": bool(date_col or dataset_id == "alerts"),
                "fields": [] if restricted else fields,
                "relationships": [] if restricted else relationships,
            }
            if default_fields and not restricted:
                entry["default_fields"] = default_fields
            if restriction_reason:
                entry["restriction_reason"] = restriction_reason
            elif module_disabled_reason:
                entry["disabled_reason"] = module_disabled_reason

            datasets.append(entry)
            descriptors[dataset_id] = {
                "dataset_id": dataset_id,
                "source_table": tbl,
                "virtual": None,
                "category": category,
                "title": title,
                "scope": scope,
                "sensitive": sensitive,
                "enabled": module_enabled,
                "disabled_reason": module_disabled_reason,
                "primary_key": pk_col,
                "date_column": date_col,
                "default_sort": default_sort,
                "supported_filters": supported_filters,
                "columns": col_names,
                "column_types": {f["name"]: f["type"] for f in fields},
                "fields": fields,
                "relationships": relationships,
                "row_count": row_count,
                "updated_at": date_range.get("max"),
            }

        # Virtual scrubbed settings dataset (`farm_settings_public`)
        if "settings" in present_tables:
            s_meta = DATASET_META["farm_settings_public"]
            public_settings_count = sum(
                1 for k in cfg.keys() if not is_sensitive_setting_key(k)
            )
            s_scope = str(s_meta["scope"])
            s_permitted = effective_agent_enabled and scope_allows(granted_scopes, s_scope)
            s_restricted = not s_permitted
            s_restriction_reason = None
            if not global_agent_enabled:
                s_restriction_reason = "agent_disabled_globally"
            elif not client_agent_enabled:
                s_restriction_reason = "agent_disabled_for_client"
            elif not scope_allows(granted_scopes, s_scope):
                s_restriction_reason = f"scope_{s_scope}_required"

            s_fields = [
                {"name": "key", "key": "key", "type": "string", "nullable": False,
                 "description": "Setting key", "label": "Paramètre", "filterable": True,
                 "sortable": True, "primary_key": True},
                {"name": "value", "key": "value", "type": "string", "nullable": True,
                 "description": "Setting value", "label": "Valeur", "filterable": False,
                 "sortable": False},
            ]
            s_entry: dict[str, Any] = {
                "id": "farm_settings_public",
                "dataset_id": "farm_settings_public",
                "source_table": "settings",
                "category": s_meta["category"],
                "title": s_meta["title"],
                "label": s_meta["title"],
                "description": s_meta["description"],
                "scope": s_scope,
                "sensitivity": s_scope,
                "sensitive": False,
                "enabled": True,
                "restricted": s_restricted,
                "row_count_estimate": public_settings_count,
                "row_count": public_settings_count,
                "date_column": None,
                "date_range": {"min": None, "max": None},
                "default_sort": "key ASC",
                "supported_filters": ["key"],
                "default_limit": 150,
                "max_limit": 1000,
                "pagination_defaults": {"default_limit": 150, "max_limit": 1000},
                "supports_cursor": True,
                "supports_date_range": False,
                "fields": [] if s_restricted else s_fields,
                "relationships": [],
            }
            if s_restriction_reason:
                s_entry["restriction_reason"] = s_restriction_reason
            datasets.append(s_entry)
            descriptors["farm_settings_public"] = {
                "dataset_id": "farm_settings_public",
                "source_table": "settings",
                "virtual": "settings",
                "category": s_meta["category"],
                "title": s_meta["title"],
                "scope": s_scope,
                "sensitive": False,
                "enabled": True,
                "disabled_reason": None,
                "primary_key": "key",
                "date_column": None,
                "default_sort": "key ASC",
                "supported_filters": ["key"],
                "columns": ["key", "value"],
                "column_types": {"key": "string", "value": "string"},
                "fields": s_fields,
                "relationships": [],
                "row_count": public_settings_count,
                "updated_at": None,
            }

        # Virtual computed datasets (overview KPIs, fodder balance, financial summary)
        def _register_virtual_dataset(
            ds_id: str,
            fields_list: list[dict[str, Any]],
            *,
            supported_filters_list: list[str],
            row_est: int = 1,
            date_col_name: str | None = None,
        ) -> None:
            v_meta = DATASET_META[ds_id]
            v_scope = str(v_meta["scope"])
            v_sensitive = bool(v_meta.get("sensitive") or v_scope in {"financial", "personnel", "audit"})
            v_permitted = effective_agent_enabled and scope_allows(granted_scopes, v_scope)
            v_restricted = not v_permitted
            v_reason = None
            if not global_agent_enabled:
                v_reason = "agent_disabled_globally"
            elif not client_agent_enabled:
                v_reason = "agent_disabled_for_client"
            elif not scope_allows(granted_scopes, v_scope):
                v_reason = f"scope_{v_scope}_required"
            pk_name = str(v_meta.get("primary_key") or fields_list[0]["name"])
            def_sort = str(v_meta.get("default_sort") or f"{pk_name} ASC")
            v_entry: dict[str, Any] = {
                "id": ds_id,
                "dataset_id": ds_id,
                "source_table": str(v_meta["source_table"]),
                "category": str(v_meta["category"]),
                "title": str(v_meta["title"]),
                "label": str(v_meta["title"]),
                "description": str(v_meta["description"]),
                "scope": v_scope,
                "sensitivity": v_scope,
                "sensitive": v_sensitive,
                "enabled": True,
                "restricted": v_restricted,
                "row_count_estimate": row_est,
                "row_count": row_est,
                "date_column": date_col_name,
                "date_range": {"min": None, "max": None},
                "default_sort": def_sort,
                "supported_filters": supported_filters_list,
                "default_limit": 150,
                "max_limit": 1000,
                "pagination_defaults": {"default_limit": 150, "max_limit": 1000},
                "supports_cursor": True,
                "supports_date_range": bool(date_col_name),
                "fields": [] if v_restricted else fields_list,
                "relationships": [],
            }
            if v_reason:
                v_entry["restriction_reason"] = v_reason
            datasets.append(v_entry)
            descriptors[ds_id] = {
                "dataset_id": ds_id,
                "source_table": str(v_meta["source_table"]),
                "virtual": str(v_meta["virtual"]),
                "category": str(v_meta["category"]),
                "title": str(v_meta["title"]),
                "scope": v_scope,
                "sensitive": v_sensitive,
                "enabled": True,
                "disabled_reason": None,
                "primary_key": pk_name,
                "date_column": date_col_name,
                "default_sort": def_sort,
                "supported_filters": supported_filters_list,
                "columns": [f["name"] for f in fields_list],
                "column_types": {f["name"]: f["type"] for f in fields_list},
                "fields": fields_list,
                "relationships": [],
                "row_count": row_est,
                "updated_at": None,
            }

        _register_virtual_dataset(
            "farm_overview_computed",
            [
                {"name": "section", "key": "section", "type": "string", "nullable": False, "description": "Overview section", "label": "Section", "filterable": True, "sortable": True},
                {"name": "metric", "key": "metric", "type": "string", "nullable": False, "description": "Metric identifier", "label": "Indicateur", "filterable": True, "sortable": True, "primary_key": True},
                {"name": "value", "key": "value", "type": "string", "nullable": True, "description": "Computed metric value", "label": "Valeur", "filterable": False, "sortable": False},
                {"name": "unit", "key": "unit", "type": "string", "nullable": True, "description": "Unit", "label": "Unité", "filterable": False, "sortable": False},
                {"name": "details_json", "key": "details_json", "type": "json", "nullable": True, "description": "Structured details JSON", "label": "Détails", "filterable": False, "sortable": False},
            ],
            supported_filters_list=["section", "metric"],
            row_est=20,
        )

        if "fodder_settings" in present_tables:
            _register_virtual_dataset(
                "fodder_balance_computed",
                [
                    {"name": "section", "key": "section", "type": "string", "nullable": False, "description": "Fodder balance section", "label": "Section", "filterable": True, "sortable": True},
                    {"name": "key", "key": "key", "type": "string", "nullable": False, "description": "Item key", "label": "Clé", "filterable": True, "sortable": True, "primary_key": True},
                    {"name": "label", "key": "label", "type": "string", "nullable": False, "description": "Human label", "label": "Libellé", "filterable": False, "sortable": True},
                    {"name": "value", "key": "value", "type": "string", "nullable": True, "description": "Computed numeric or text value", "label": "Valeur", "filterable": False, "sortable": False},
                    {"name": "unit", "key": "unit", "type": "string", "nullable": True, "description": "Unit", "label": "Unité", "filterable": False, "sortable": False},
                    {"name": "status", "key": "status", "type": "string", "nullable": True, "description": "Status (ok, warning, critical)", "label": "Statut", "filterable": True, "sortable": True},
                    {"name": "details_json", "key": "details_json", "type": "json", "nullable": True, "description": "Structured details JSON", "label": "Détails", "filterable": False, "sortable": False},
                ],
                supported_filters_list=["section", "status"],
                row_est=25,
            )

        if "transactions" in present_tables:
            _register_virtual_dataset(
                "finance_summary_computed",
                [
                    {"name": "section", "key": "section", "type": "string", "nullable": False, "description": "Summary section (overall, monthly, bucket)", "label": "Section", "filterable": True, "sortable": True},
                    {"name": "key", "key": "key", "type": "string", "nullable": False, "description": "Breakdown key", "label": "Clé", "filterable": True, "sortable": True, "primary_key": True},
                    {"name": "label", "key": "label", "type": "string", "nullable": False, "description": "Breakdown label", "label": "Libellé", "filterable": False, "sortable": True},
                    {"name": "revenue", "key": "revenue", "type": "number", "nullable": True, "unit": "DA", "description": "Revenue (DA)", "label": "Recettes", "filterable": False, "sortable": True},
                    {"name": "expenses", "key": "expenses", "type": "number", "nullable": True, "unit": "DA", "description": "Expenses (DA)", "label": "Dépenses", "filterable": False, "sortable": True},
                    {"name": "profit", "key": "profit", "type": "number", "nullable": True, "unit": "DA", "description": "Net profit (DA)", "label": "Bénéfice", "filterable": False, "sortable": True},
                    {"name": "margin_pct", "key": "margin_pct", "type": "number", "nullable": True, "unit": "%", "description": "Profit margin %", "label": "Marge %", "filterable": False, "sortable": True},
                    {"name": "details_json", "key": "details_json", "type": "json", "nullable": True, "description": "Additional JSON details", "label": "Détails", "filterable": False, "sortable": False},
                ],
                supported_filters_list=["section", "date_from", "date_to"],
                row_est=15,
            )

        vet_db_path = Path(__file__).resolve().parent.parent.parent / "asstant" / "dataset" / "health_system" / "health_engine" / "data" / "vet_knowledge.db"
        if vet_db_path.is_file():
            vet_count = 0
            try:
                vcon = sqlite3.connect(f"{vet_db_path.as_uri()}?mode=ro", uri=True, timeout=2.0)
                vrow = vcon.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='case_history'").fetchone()
                if vrow is not None:
                    vet_count = int(vcon.execute("SELECT COUNT(*) FROM case_history").fetchone()[0])
                vcon.close()
            except sqlite3.Error:
                vet_count = 0
            _register_virtual_dataset(
                "vet_case_history",
                [
                    {"name": "case_id", "key": "case_id", "type": "integer", "nullable": False, "description": "Case ID", "label": "ID", "filterable": True, "sortable": True, "primary_key": True},
                    {"name": "animal_id", "key": "animal_id", "type": "string", "nullable": True, "description": "Animal ID", "label": "Animal", "filterable": True, "sortable": True},
                    {"name": "species", "key": "species", "type": "string", "nullable": False, "description": "Species", "label": "Espèce", "filterable": True, "sortable": True},
                    {"name": "input_symptoms", "key": "input_symptoms", "type": "string", "nullable": False, "description": "Observed symptoms", "label": "Symptômes", "filterable": False, "sortable": False},
                    {"name": "predicted_disease_id", "key": "predicted_disease_id", "type": "string", "nullable": True, "description": "Predicted disease ID", "label": "Diagnostic probable", "filterable": True, "sortable": True},
                    {"name": "confirmed_disease_id", "key": "confirmed_disease_id", "type": "string", "nullable": True, "description": "Confirmed disease ID", "label": "Diagnostic confirmé", "filterable": True, "sortable": True},
                    {"name": "is_verified", "key": "is_verified", "type": "boolean", "nullable": False, "description": "Verified flag", "label": "Vérifié", "filterable": True, "sortable": True},
                    {"name": "timestamp", "key": "timestamp", "type": "datetime", "nullable": False, "description": "Case timestamp", "label": "Date", "filterable": True, "sortable": True},
                ],
                supported_filters_list=["species", "animal_id", "date_from", "date_to"],
                row_est=vet_count,
                date_col_name="timestamp",
            )

    version_basis = {
        "tables": version_tables,
        "animal_types": enabled_animal_types,
        "crop_types": enabled_crop_types,
        "global_agent_enabled": global_agent_enabled,
        "client_agent_enabled": client_agent_enabled,
        "granted_scopes": sorted(set(granted_scopes)),
    }
    digest = hashlib.sha256(
        json.dumps(version_basis, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    ).hexdigest()[:12]
    catalog_version = f"cat_v1_{digest}"

    payload = {
        "farm_id": farm_id,
        "farm_name": farm_name,
        "catalog_version": catalog_version,
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "client_permissions": {
            "agent_enabled": effective_agent_enabled,
            "global_agent_enabled": global_agent_enabled,
            "client_agent_enabled": client_agent_enabled,
            "granted_scopes": granted_scopes,
        },
        "enabled_modules": {
            "animal_types": enabled_animal_types,
            "crop_types": enabled_crop_types,
        },
        "datasets": datasets,
    }
    return payload, descriptors
