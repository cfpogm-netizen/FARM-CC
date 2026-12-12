"""Couche SQLite : tables, CRUD générique, paramètres."""
from __future__ import annotations

import math
import json
import csv
import hashlib
import hmac
import os
import secrets
import shutil
import sqlite3
import sys
import threading
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from backend.core import logic as L
from backend.core.logic import DEFAULT_SETTINGS
from services.core import (
    NURSRIE_PEN_CODE,
    get_category as _get_category,
    is_nursrie_eligible,
    nursrie_max_age_days,
)
from services.ration_planner import timeframe_for_state
from backend.code_preload import normalize_straw_type as _preload_normalize_straw_type, validate_insemination_entry as _preload_validate_insemination
from backend.code_preload.default_values import STRAW_TYPE_KEYS

SCHEMA = """
CREATE TABLE IF NOT EXISTS cows(
  id INTEGER PRIMARY KEY AUTOINCREMENT, number TEXT NOT NULL, race TEXT, lactation_no INTEGER,
  prev_calving TEXT, last_calving TEXT, heat1 TEXT,
  ia1 TEXT, ia2 TEXT, ia3 TEXT, ia4 TEXT, ia5 TEXT, ia6 TEXT, ia7 TEXT,
  iaf TEXT, dry_date TEXT, notes TEXT, photo_path TEXT);
CREATE TABLE IF NOT EXISTS heifers(
  id INTEGER PRIMARY KEY AUTOINCREMENT, number TEXT NOT NULL, birth TEXT,
  ia1 TEXT, ia2 TEXT, ia3 TEXT, ia4 TEXT, ia5 TEXT, iaf TEXT, notes TEXT);
CREATE TABLE IF NOT EXISTS calves(
  id INTEGER PRIMARY KEY AUTOINCREMENT, number TEXT NOT NULL, sex TEXT, mother TEXT, birth TEXT, notes TEXT);
CREATE TABLE IF NOT EXISTS milk(
  id INTEGER PRIMARY KEY AUTOINCREMENT, day TEXT NOT NULL UNIQUE, lactating REAL, delivered REAL,
  calves_count REAL, calves_milk REAL, self_milk REAL);
CREATE TABLE IF NOT EXISTS feeds(
  id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, ms REAL, uel REAL, ufl REAL, pdin REAL,
  pdie REAL, p REAL, ca REAL, cb REAL, price REAL, qty REAL DEFAULT 0, analysis_date TEXT);
CREATE TABLE IF NOT EXISTS cow_groups(
  id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL UNIQUE, weight REAL, milk_target REAL,
  intake_min REAL, intake_max REAL, physio_state TEXT);
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS cow_milk(
  id INTEGER PRIMARY KEY AUTOINCREMENT, cow_number TEXT NOT NULL, day TEXT NOT NULL, liters REAL NOT NULL,
  fat REAL, protein REAL, somatic_cell_count REAL,
  UNIQUE(cow_number, day));
CREATE TABLE IF NOT EXISTS notifications(
  id INTEGER PRIMARY KEY AUTOINCREMENT, key TEXT NOT NULL UNIQUE, created TEXT NOT NULL,
  category TEXT, severity TEXT, title TEXT, message TEXT, is_read INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS alerts(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  type TEXT NOT NULL,
  animal_id INTEGER,
  message_ar TEXT NOT NULL,
  severity TEXT NOT NULL DEFAULT 'info',
  due_date TEXT,
  status TEXT NOT NULL DEFAULT 'open',
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  CHECK(status IN ('open', 'done', 'dismissed')),
  CHECK(severity IN ('info', 'warning', 'critical'))
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_alerts_open_dedupe
  ON alerts(type, animal_id, message_ar, status)
  WHERE status = 'open';
CREATE TABLE IF NOT EXISTS growth_targets(
  category TEXT PRIMARY KEY,
  min_gmq REAL NOT NULL,
  target_end_weight_kg REAL NOT NULL,
  notes TEXT
);
CREATE TABLE IF NOT EXISTS events(
  id INTEGER PRIMARY KEY AUTOINCREMENT, animal_type TEXT NOT NULL, animal_id INTEGER NOT NULL,
  event_type TEXT NOT NULL, event_date TEXT NOT NULL, details TEXT, user TEXT, legacy_field TEXT,
  withdrawal_until TEXT, somatic_cell_count REAL,
  sire TEXT, straw_serial TEXT, straw_type TEXT, inseminator TEXT, result TEXT, calving_ease TEXT, calf_sex TEXT, calf_weight REAL,
  linked_calf_id INTEGER,
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  UNIQUE(animal_type, animal_id, legacy_field));
CREATE INDEX IF NOT EXISTS idx_events_animal_date ON events(animal_type, animal_id, event_date, id);
CREATE TABLE IF NOT EXISTS health_campaigns(
  id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL, campaign_type TEXT NOT NULL,
  campaign_date TEXT NOT NULL, details TEXT);
CREATE TABLE IF NOT EXISTS transactions(
  id INTEGER PRIMARY KEY AUTOINCREMENT, day TEXT NOT NULL, category TEXT NOT NULL,
  amount REAL NOT NULL, cow_number TEXT, description TEXT, animal_type TEXT, animal_id INTEGER);
CREATE TABLE IF NOT EXISTS weights(
  id INTEGER PRIMARY KEY AUTOINCREMENT, animal_type TEXT NOT NULL, animal_id INTEGER NOT NULL,
  day TEXT NOT NULL, weight REAL NOT NULL, details TEXT,
  UNIQUE(animal_type,animal_id,day));
CREATE TABLE IF NOT EXISTS care_tasks(
  id INTEGER PRIMARY KEY AUTOINCREMENT, animal_type TEXT NOT NULL, animal_id INTEGER NOT NULL,
  title TEXT NOT NULL, due_date TEXT NOT NULL, completed INTEGER NOT NULL DEFAULT 0, details TEXT);
CREATE TABLE IF NOT EXISTS app_users(
  id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL UNIQUE, role TEXT NOT NULL,
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS audit_log(
  id INTEGER PRIMARY KEY AUTOINCREMENT, table_name TEXT NOT NULL, row_id INTEGER NOT NULL,
  action TEXT NOT NULL, before_json TEXT, after_json TEXT, user TEXT,
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, undone INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS milk_center_payments(
  id INTEGER PRIMARY KEY AUTOINCREMENT, day TEXT NOT NULL, liters REAL NOT NULL,
  price_per_liter REAL NOT NULL, amount_paid REAL NOT NULL DEFAULT 0, details TEXT);
CREATE TABLE IF NOT EXISTS animals(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  number TEXT NOT NULL UNIQUE,
  dam_id INTEGER,
  sire_id INTEGER,
  sire_or_semen TEXT,
  birth_date TEXT,
  sex TEXT,
  status TEXT,
  current_category_code TEXT,
  current_pen_id INTEGER,
  FOREIGN KEY(dam_id) REFERENCES animals(id));
CREATE TABLE IF NOT EXISTS categories(
  code TEXT PRIMARY KEY,
  name_ar TEXT,
  start_rule TEXT,
  end_rule TEXT,
  type TEXT CHECK(type IN ('age', 'event'))
);
CREATE TABLE IF NOT EXISTS pens(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  code TEXT NOT NULL UNIQUE,
  name TEXT,
  category_code TEXT,
  capacity INTEGER,
  status TEXT DEFAULT 'available'
);
CREATE TABLE IF NOT EXISTS pen_movements(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  animal_id INTEGER NOT NULL,
  from_pen_id INTEGER,
  to_pen_id INTEGER,
  date TEXT NOT NULL,
  reason TEXT
);
CREATE TABLE IF NOT EXISTS repro_events(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  animal_id INTEGER NOT NULL,
  event_type TEXT NOT NULL,
  date TEXT NOT NULL,
  sire_or_semen TEXT,
  inseminator TEXT,
  result TEXT,
  notes TEXT
);
CREATE TABLE IF NOT EXISTS milk_records(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  animal_id INTEGER NOT NULL,
  date TEXT NOT NULL,
  kg REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS costs(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  date TEXT NOT NULL,
  category TEXT NOT NULL,
  amount REAL NOT NULL,
  animal_group_code TEXT,
  notes TEXT
);
CREATE TABLE IF NOT EXISTS rations(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  group_name TEXT,
  physio_state TEXT,
  date TEXT NOT NULL,
  notes TEXT
);
CREATE TABLE IF NOT EXISTS ration_items(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  ration_id INTEGER NOT NULL,
  feed_id INTEGER NOT NULL,
  kg_as_fed REAL NOT NULL,
  FOREIGN KEY(ration_id) REFERENCES rations(id)
);
CREATE TABLE IF NOT EXISTS inra_requirements(
  key_name TEXT PRIMARY KEY,
  value_json TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS reports(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  type TEXT NOT NULL,
  period_start TEXT,
  period_end TEXT,
  payload_json TEXT
);
CREATE TABLE IF NOT EXISTS category_history(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  animal_id INTEGER NOT NULL,
  from_code TEXT,
  to_code TEXT,
  date TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_repro_events_animal_date ON repro_events(animal_id, date);
CREATE INDEX IF NOT EXISTS idx_pen_movements_animal_date ON pen_movements(animal_id, date);
CREATE TABLE IF NOT EXISTS effectif_monthly(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  month TEXT NOT NULL,
  category TEXT NOT NULL,
  head_count INTEGER NOT NULL DEFAULT 0,
  notes TEXT,
  UNIQUE(month, category)
);
CREATE INDEX IF NOT EXISTS idx_effectif_monthly_month ON effectif_monthly(month, category);
CREATE TABLE IF NOT EXISTS expected_births(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  date TEXT NOT NULL,
  number_of_births INTEGER NOT NULL DEFAULT 0,
  notes TEXT,
  UNIQUE(date)
);
CREATE INDEX IF NOT EXISTS idx_expected_births_date ON expected_births(date);
CREATE TABLE IF NOT EXISTS agricultural_plans(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  owner_name TEXT NOT NULL,
  plot_number TEXT NOT NULL,
  coordinates TEXT NOT NULL,
  boundary_coords TEXT,
  map_url TEXT,
  area_ha REAL NOT NULL,
  season TEXT NOT NULL,
  current_status TEXT NOT NULL,
  target_crop TEXT NOT NULL,
  previous_crop TEXT NOT NULL,
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_agricultural_plans_plot ON agricultural_plans(plot_number);
"""
TABLES = {"cows", "heifers", "calves", "milk", "feeds", "cow_groups", "cow_milk", "notifications", "events",
          "health_campaigns", "transactions", "weights", "care_tasks", "app_users", "audit_log",
          "milk_center_payments", "animals", "categories", "pens", "pen_movements", "repro_events",
          "milk_records", "costs", "rations", "ration_items", "inra_requirements", "reports",
          "category_history", "alerts", "alert_history", "growth_targets",
          "effectif_monthly", "expected_births",
          "mobile_clients", "mobile_pairing_sessions",
          "workers", "worker_sync_queue", "worker_jobs", "worker_special_tasks",
          "worker_special_items", "worker_job_log", "worker_milk_cows",
          "assistant_training",
          "fodder_settings", "fodder_cow_groups", "fodder_calves", "fodder_feeds",
          "fodder_rations", "fodder_plots", "fodder_suppliers", "fodder_supply_lines",
          "fodder_dismissed_alerts",
          "animal_types", "species_animals", "animal_groups", "species_inseminations",
          "species_nutrition_logs", "species_health_logs",
          "species_production_logs", "species_settings", "species_feed_links", "species_custom_logs",
          "crop_types", "crop_cultivations", "crop_care_logs",
          "crop_harvests", "warehouse_items", "warehouse_movements", "farm_personnel",
          "soil_analyses", "soil_sensors", "soil_page_elements", "agricultural_plans",
          "lego_block_types", "lego_templates", "lego_page_blocks"}
ANIMAL_TYPES = {"cows": "cow", "heifers": "heifer", "calves": "calf"}
CATEGORY_FR_NAMES = {
    "C1": "Veaux (0–3 mois)",
    "C2": "Génisses 1 (3–6 mois)",
    "C3": "Génisses 2 (6–9 mois)",
    "C4": "Génisses (9–12 mois)",
    "C5": "Génisses ≥ 12 mois",
    "C6": "Génisses gestantes",
    "COW": "Vaches laitières",
}
HEALTH_EVENT_TYPES = {"disease", "treatment", "vet_visit", "vaccination", "mastitis", "somatic_cell_count"}
LEGACY_EVENT_FIELDS = {
    "cows": {
        "prev_calving": "calving", "last_calving": "calving", "heat1": "heat",
        **{f"ia{i}": "insemination" for i in range(1, 8)},
        "iaf": "insemination", "dry_date": "dry_off",
    },
    "heifers": {
        **{f"ia{i}": "insemination" for i in range(1, 6)},
        "iaf": "insemination",
    },
    "calves": {"birth": "birth"},
}


def app_root_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def default_db_path() -> Path:
    env = os.environ.get("ANIMALS_FARM_DB") or os.environ.get("GESTION_TROUPEAU_DB")
    if env:
        p = Path(env)
        if str(p) != ":memory:":
            p.parent.mkdir(parents=True, exist_ok=True)
        return p
    app_dir = app_root_dir()
    base = app_dir / "Data"
    base.mkdir(parents=True, exist_ok=True)
    target = base / "animals_farm.db"
    if not target.exists():
        legacy_candidates = [
            base / "troupeau.db",
            app_dir / "data" / "troupeau.db",
            Path.home() / ".animals_farm" / "animals_farm.db",
            Path.home() / ".gestion_troupeau" / "troupeau.db",
        ]
        for legacy in legacy_candidates:
            try:
                if legacy.exists() and legacy.resolve() != target.resolve():
                    shutil.copy2(legacy, target)
                    break
            except OSError:
                pass
    return target


class DB:
    def __init__(self, path: str | Path | None = None, *, check_same_thread: bool = False):
        self.path = Path(path) if path else default_db_path()
        self._lock = threading.RLock()
        self.con = sqlite3.connect(self.path, check_same_thread=check_same_thread)
        self.con.row_factory = sqlite3.Row
        # Un fil arrière-plan (heartbeat) ouvre une 2e connexion sur le même
        # fichier : sans busy_timeout, un chevauchement d'écriture provoque
        # "database is locked" au lieu d'un simple attente.
        self.con.execute("PRAGMA busy_timeout=5000")
        if str(self.path) != ":memory:":
            try:
                self.con.execute("PRAGMA journal_mode=WAL")
            except sqlite3.Error:
                pass
        self._schema_sql = SCHEMA
        self.con.executescript(SCHEMA)
        self._ensure_column("events", "withdrawal_until", "TEXT")
        self._ensure_column("events", "somatic_cell_count", "REAL")
        for column, data_type in (
            ("sire", "TEXT"), ("straw_serial", "TEXT"), ("straw_type", "TEXT"),
            ("inseminator", "TEXT"), ("result", "TEXT"), ("calving_ease", "TEXT"),
            ("calf_sex", "TEXT"), ("calf_weight", "REAL"), ("linked_calf_id", "INTEGER"),
        ):
            self._ensure_column("events", column, data_type)
        self._ensure_column("cows", "photo_path", "TEXT")
        self._ensure_column("heifers", "birth", "TEXT")
        self._ensure_column("transactions", "animal_type", "TEXT")
        self._ensure_column("transactions", "animal_id", "INTEGER")
        for column in ("fat", "protein", "somatic_cell_count"):
            self._ensure_column("cow_milk", column, "REAL")
        self._ensure_column("milk", "worker", "TEXT")
        self._ensure_column("milk", "barn", "TEXT")
        self.con.execute("CREATE TABLE IF NOT EXISTS alerts("
                         "id INTEGER PRIMARY KEY AUTOINCREMENT,"
                         "type TEXT NOT NULL,"
                         "animal_id INTEGER,"
                         "message_ar TEXT NOT NULL,"
                         "severity TEXT NOT NULL DEFAULT 'info',"
                         "due_date TEXT,"
                         "status TEXT NOT NULL DEFAULT 'open',"
                         "created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP"
                         ")")
        self.con.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_alerts_open_dedupe "
                         "ON alerts(type, animal_id, message_ar, status) WHERE status='open'")
        self.con.execute("CREATE TABLE IF NOT EXISTS growth_targets("
                         "category TEXT PRIMARY KEY,"
                         "min_gmq REAL NOT NULL,"
                         "target_end_weight_kg REAL NOT NULL,"
                         "notes TEXT"
                         ")")
        self.con.execute("CREATE TABLE IF NOT EXISTS alert_history("
                         "id INTEGER PRIMARY KEY AUTOINCREMENT,"
                         "rule_id TEXT NOT NULL,"
                         "subject_key TEXT NOT NULL DEFAULT 'herd',"
                         "metric TEXT,"
                         "metric_value REAL,"
                         "severity TEXT NOT NULL DEFAULT 'info',"
                         "title TEXT NOT NULL,"
                         "body TEXT NOT NULL,"
                         "intent_id TEXT,"
                         "cow_id INTEGER,"
                         "report_type TEXT,"
                         "ask_query TEXT,"
                         "navigate_to TEXT,"
                         "lang TEXT NOT NULL DEFAULT 'fr',"
                         "is_read INTEGER NOT NULL DEFAULT 0,"
                         "read_at TEXT,"
                         "created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP"
                         ")")
        self.con.execute("CREATE INDEX IF NOT EXISTS idx_alert_history_cooldown "
                         "ON alert_history(rule_id, subject_key, created_at DESC)")
        self.con.execute("CREATE TABLE IF NOT EXISTS mobile_clients("
                         "id INTEGER PRIMARY KEY AUTOINCREMENT,"
                         "device_id TEXT NOT NULL UNIQUE,"
                         "device_name TEXT NOT NULL,"
                         "user_name TEXT,"
                         "platform TEXT NOT NULL DEFAULT 'android',"
                         "token_hash TEXT NOT NULL,"
                         "pairing_mode TEXT NOT NULL DEFAULT 'lan',"
                         "last_ip TEXT DEFAULT '',"
                         "last_seen_at TEXT,"
                         "created_at TEXT NOT NULL,"
                         "revoked INTEGER NOT NULL DEFAULT 0"
                         ")")
        self.con.execute("CREATE INDEX IF NOT EXISTS idx_mobile_clients_token "
                         "ON mobile_clients(token_hash)")
        self.con.execute("CREATE TABLE IF NOT EXISTS mobile_pairing_sessions("
                         "id INTEGER PRIMARY KEY AUTOINCREMENT,"
                         "code TEXT NOT NULL,"
                         "expires_at TEXT NOT NULL,"
                         "consumed INTEGER NOT NULL DEFAULT 0,"
                         "created_at TEXT NOT NULL"
                         ")")
        self._ensure_column("mobile_pairing_sessions", "connection_type", "TEXT NOT NULL DEFAULT 'both'")
        self._ensure_column("mobile_clients", "user_name", "TEXT")
        self._ensure_column("mobile_clients", "api_key_hash", "TEXT")
        self._ensure_column("mobile_clients", "api_key_prefix", "TEXT")
        self._ensure_column("mobile_clients", "key_generated_at", "TEXT")
        self._ensure_column("mobile_clients", "status", "TEXT NOT NULL DEFAULT 'active'")
        self._ensure_column("mobile_clients", "agent_enabled", "INTEGER NOT NULL DEFAULT 1")
        self._ensure_column("mobile_clients", "agent_scopes", "TEXT NOT NULL DEFAULT 'full'")
        self.con.execute(
            "UPDATE mobile_clients SET status = CASE WHEN revoked = 1 THEN 'revoked' ELSE 'active' END "
            "WHERE status IS NULL OR status = ''"
        )
        self.con.execute(
            "UPDATE mobile_clients SET agent_scopes = 'full' "
            "WHERE agent_scopes IS NULL OR TRIM(agent_scopes) = ''"
        )
        if self.con.execute(
            "SELECT value FROM settings WHERE key='mobile_agent_default_full_v1'"
        ).fetchone() is None:
            self.con.execute(
                "UPDATE mobile_clients SET agent_scopes = 'full' "
                "WHERE agent_scopes = 'operational'"
            )
            self.con.execute(
                "INSERT OR REPLACE INTO settings(key, value) VALUES('mobile_agent_default_full_v1', '1')"
            )
        self.con.execute(
            "CREATE INDEX IF NOT EXISTS idx_mobile_clients_api_key ON mobile_clients(api_key_hash)"
        )
        # --- Tablet worker devices (separate registry from mobile phones) ---
        self.con.execute("CREATE TABLE IF NOT EXISTS workers("
                         "id INTEGER PRIMARY KEY AUTOINCREMENT,"
                         "device_id TEXT NOT NULL UNIQUE,"
                         "device_name TEXT NOT NULL,"
                         "user_name TEXT NOT NULL,"
                         "platform TEXT NOT NULL DEFAULT 'tablet',"
                         "token_hash TEXT NOT NULL,"
                         "api_key_hash TEXT,"
                         "api_key_prefix TEXT,"
                         "key_generated_at TEXT,"
                         "pairing_mode TEXT NOT NULL DEFAULT 'lan',"
                         "last_ip TEXT DEFAULT '',"
                         "last_seen_at TEXT,"
                         "created_at TEXT NOT NULL,"
                         "revoked INTEGER NOT NULL DEFAULT 0,"
                         "status TEXT NOT NULL DEFAULT 'active'"
                         ")")
        self.con.execute("CREATE INDEX IF NOT EXISTS idx_workers_token ON workers(token_hash)")
        self.con.execute("CREATE INDEX IF NOT EXISTS idx_workers_api_key ON workers(api_key_hash)")
        self.con.execute("CREATE TABLE IF NOT EXISTS worker_sync_queue("
                         "id INTEGER PRIMARY KEY AUTOINCREMENT,"
                         "worker_device_id TEXT NOT NULL,"
                         "kind TEXT NOT NULL,"
                         "payload_json TEXT NOT NULL,"
                         "synced INTEGER NOT NULL DEFAULT 0,"
                         "created_at TEXT NOT NULL"
                         ")")
        self.con.execute("CREATE INDEX IF NOT EXISTS idx_worker_sync_queue_device "
                         "ON worker_sync_queue(worker_device_id, synced)")
        # Client-side outbox id → makes replays idempotent (P2).
        self._ensure_column("worker_sync_queue", "client_item_id", "TEXT")
        self.con.execute("CREATE INDEX IF NOT EXISTS idx_worker_sync_queue_client "
                         "ON worker_sync_queue(worker_device_id, client_item_id)")
        # Daily jobs (recurring routines) + special tasks (targeted lists)
        self.con.execute("CREATE TABLE IF NOT EXISTS worker_jobs("
                         "id INTEGER PRIMARY KEY AUTOINCREMENT,"
                         "code TEXT NOT NULL UNIQUE,"
                         "title_fr TEXT NOT NULL,"
                         "title_ar TEXT NOT NULL,"
                         "kind TEXT NOT NULL DEFAULT 'routine',"
                         "unit TEXT DEFAULT '',"
                         "icon TEXT DEFAULT 'tasks',"
                         "sort_order INTEGER NOT NULL DEFAULT 0,"
                         "active INTEGER NOT NULL DEFAULT 1"
                         ")")
        self.con.execute("CREATE TABLE IF NOT EXISTS worker_special_tasks("
                         "id INTEGER PRIMARY KEY AUTOINCREMENT,"
                         "title_fr TEXT NOT NULL,"
                         "title_ar TEXT NOT NULL,"
                         "kind TEXT NOT NULL DEFAULT 'vet',"
                         "pen_id INTEGER,"
                         "notes TEXT DEFAULT '',"
                         "due_date TEXT DEFAULT '',"
                         "status TEXT NOT NULL DEFAULT 'open',"
                         "created_at TEXT NOT NULL"
                         ")")
        self.con.execute("CREATE TABLE IF NOT EXISTS worker_special_items("
                         "id INTEGER PRIMARY KEY AUTOINCREMENT,"
                         "task_id INTEGER NOT NULL,"
                         "animal_id INTEGER,"
                         "animal_number TEXT DEFAULT '',"
                         "kind TEXT DEFAULT 'cow',"
                         "done INTEGER NOT NULL DEFAULT 0"
                         ")")
        self.con.execute("CREATE INDEX IF NOT EXISTS idx_worker_special_items_task "
                         "ON worker_special_items(task_id, done)")
        self._ensure_column("worker_special_tasks", "done_by", "TEXT")
        self._ensure_column("worker_special_tasks", "done_at", "TEXT")
        # Worker the task is aimed at. Empty/NULL = sent to every tablet
        # (tasks created before this column existed keep working).
        self._ensure_column("worker_special_tasks", "assigned_device_id", "TEXT")
        self._ensure_column("worker_special_tasks", "assigned_name", "TEXT")
        # Worker attribution on care tasks completed from the tablet (P4).
        self._ensure_column("care_tasks", "completed_by", "TEXT")
        self._ensure_column("care_tasks", "completed_at", "TEXT")
        self.con.execute("CREATE TABLE IF NOT EXISTS worker_job_log("
                         "id INTEGER PRIMARY KEY AUTOINCREMENT,"
                         "worker_device_id TEXT NOT NULL,"
                         "job_code TEXT NOT NULL,"
                         "values_json TEXT NOT NULL,"
                         "created_at TEXT NOT NULL"
                         ")")
        self.con.execute("CREATE INDEX IF NOT EXISTS idx_worker_job_log_device "
                         "ON worker_job_log(worker_device_id, job_code)")
        # Milk-collection cow list (per-cow eligibility + expected yield).
        # A cow with allowed=0 must NOT be milked (dry / withdrawal / sick…).
        self.con.execute("CREATE TABLE IF NOT EXISTS worker_milk_cows("
                         "id INTEGER PRIMARY KEY AUTOINCREMENT,"
                         "job_code TEXT NOT NULL DEFAULT 'milk',"
                         "cow_code TEXT NOT NULL,"
                         "cow_name TEXT DEFAULT '',"
                         "allowed INTEGER NOT NULL DEFAULT 1,"
                         "reason TEXT DEFAULT '',"
                         "reason_ar TEXT DEFAULT '',"
                         "expected_kg REAL DEFAULT 0,"
                         "sort_order INTEGER NOT NULL DEFAULT 0"
                         ")")
        self.con.execute("CREATE INDEX IF NOT EXISTS idx_worker_milk_cows_job "
                         "ON worker_milk_cows(job_code, sort_order)")
        self._ensure_column("worker_milk_cows", "group_name", "TEXT")
        self._ensure_column("worker_milk_cows", "pen_name", "TEXT")
        self.con.execute(
            "CREATE TABLE IF NOT EXISTS assistant_training("
            "id INTEGER PRIMARY KEY AUTOINCREMENT,"
            "entry_type TEXT NOT NULL DEFAULT 'fact',"
            "lang TEXT NOT NULL DEFAULT 'fr',"
            "title TEXT NOT NULL,"
            "triggers TEXT NOT NULL DEFAULT '[]',"
            "content TEXT NOT NULL DEFAULT '',"
            "else_content TEXT NOT NULL DEFAULT '',"
            "condition_expr TEXT NOT NULL DEFAULT '',"
            "formula_expr TEXT NOT NULL DEFAULT '',"
            "unit TEXT NOT NULL DEFAULT '',"
            "category TEXT NOT NULL DEFAULT 'general',"
            "enabled INTEGER NOT NULL DEFAULT 1,"
            "created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,"
            "updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP"
            ")"
        )
        self._write_hooks = []
        self._seed_growth_targets()
        self._seed_inra_requirements()
        self._seed_worker_jobs()
        self._apply_phase_1_migration()
        self._ensure_column("categories", "name_fr", "TEXT")
        self._ensure_column("feeds", "name_fr", "TEXT")
        self._ensure_column("feeds", "name_ar", "TEXT")
        self._ensure_column("feeds", "fodder_idx", "INTEGER")
        self._ensure_column("feeds", "category", "TEXT")   # concentrate | hay | forage
        self._ensure_column("feeds", "max_qty", "REAL")    # plafond max (kg brut/vache/jour)
        self._ensure_column("cows", "group_id", "INTEGER")  # groupe de rationnement (cow_groups)
        self._ensure_column("cow_groups", "phase_override", "TEXT")  # règle de phase personnalisée (5+)
        self._ensure_column("rations", "phase_conflicts", "TEXT")   # conflits de phase journalisés à l'enregistrement
        self._ensure_column("agricultural_plans", "boundary_coords", "TEXT")
        from services.farm_expansion import apply_expansion_migration, migrate_animal_feeds_to_warehouse
        apply_expansion_migration(self)
        self._ensure_cow_group_phase()
        self._ensure_group_pens()
        self.ensure_nursrie_pen()
        self._backfill_localized_names()
        self._apply_fodder_migration()
        # Move legacy animal-storage feed stock (feeds / fodder_feeds) into the central warehouse.
        # Idempotent (batch markers), and runs after _apply_fodder_migration so fodder_feeds
        # exists; clean_warehouse_placeholders (inside apply_expansion_migration) never deletes
        # migrated rows thanks to their batch markers.
        migrate_animal_feeds_to_warehouse(self)
        self.con.commit()
        self._backfill_feed_categories()
        self._migrate_legacy_events()
        self.current_user = "owner"
        self.con.commit()

    def register_write_hook(self, fn) -> None:
        if fn not in self._write_hooks:
            self._write_hooks.append(fn)

    def _emit_write_hook(self, table: str) -> None:
        if table in {"audit_log", "notifications", "alert_history", "settings", "mobile_clients", "mobile_pairing_sessions"}:
            return
        for fn in list(getattr(self, "_write_hooks", ())):
            try:
                fn(table)
            except Exception:
                pass

    def _apply_phase_1_migration(self) -> None:
        """Apply the Phase 1 migration scaffold for the consolidated herd model."""
        self.con.executescript("""
            CREATE TABLE IF NOT EXISTS animals(
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              number TEXT NOT NULL UNIQUE,
              dam_id INTEGER,
              sire_id INTEGER,
              sire_or_semen TEXT,
              birth_date TEXT,
              sex TEXT,
              status TEXT,
              current_category_code TEXT,
              current_pen_id INTEGER,
              FOREIGN KEY(dam_id) REFERENCES animals(id)
            );
            CREATE TABLE IF NOT EXISTS categories(
              code TEXT PRIMARY KEY,
              name_ar TEXT,
              start_rule TEXT,
              end_rule TEXT,
              type TEXT CHECK(type IN ('age', 'event'))
            );
            CREATE TABLE IF NOT EXISTS pens(
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              code TEXT NOT NULL UNIQUE,
              name TEXT,
              category_code TEXT,
              capacity INTEGER,
              status TEXT DEFAULT 'available'
            );
            CREATE TABLE IF NOT EXISTS pen_movements(
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              animal_id INTEGER NOT NULL,
              from_pen_id INTEGER,
              to_pen_id INTEGER,
              date TEXT NOT NULL,
              reason TEXT
            );
            CREATE TABLE IF NOT EXISTS repro_events(
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              animal_id INTEGER NOT NULL,
              event_type TEXT NOT NULL,
              date TEXT NOT NULL,
              sire_or_semen TEXT,
              inseminator TEXT,
              result TEXT,
              notes TEXT
            );
            CREATE TABLE IF NOT EXISTS milk_records(
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              animal_id INTEGER NOT NULL,
              date TEXT NOT NULL,
              kg REAL NOT NULL
            );
            CREATE TABLE IF NOT EXISTS costs(
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              date TEXT NOT NULL,
              category TEXT NOT NULL,
              amount REAL NOT NULL,
              animal_group_code TEXT,
              notes TEXT
            );
            CREATE TABLE IF NOT EXISTS rations(
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              group_name TEXT,
              physio_state TEXT,
              date TEXT NOT NULL,
              notes TEXT
            );
            CREATE TABLE IF NOT EXISTS ration_items(
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              ration_id INTEGER NOT NULL,
              feed_id INTEGER NOT NULL,
              kg_as_fed REAL NOT NULL,
              FOREIGN KEY(ration_id) REFERENCES rations(id)
            );
            CREATE TABLE IF NOT EXISTS inra_requirements(
              key_name TEXT PRIMARY KEY,
              value_json TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS reports(
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              type TEXT NOT NULL,
              period_start TEXT,
              period_end TEXT,
              payload_json TEXT
            );
            CREATE INDEX IF NOT EXISTS idx_repro_events_animal_date ON repro_events(animal_id, date);
            CREATE INDEX IF NOT EXISTS idx_pen_movements_animal_date ON pen_movements(animal_id, date);
            CREATE INDEX IF NOT EXISTS idx_milk_records_animal_date ON milk_records(animal_id, date);
        """)
        for column, data_type in (
            ("date", "TEXT"), ("weight_kg", "REAL"), ("animal_id", "INTEGER"),
            ("type", "TEXT"), ("price_per_kg", "REAL"), ("dm_pct", "REAL"),
            ("ufl", "REAL"), ("pdin", "REAL"), ("pdie", "REAL"), ("uel", "REAL"),
            ("mg", "REAL"), ("ndf", "REAL"), ("starch", "REAL"), ("analysis_date", "TEXT"),
        ):
            self._ensure_column("weights", column, data_type)
            self._ensure_column("feeds", column, data_type)
        self.con.execute("CREATE INDEX IF NOT EXISTS idx_weights_animal_date ON weights(animal_id, date)")
        self._seed_categories()
        self.backfill_current_category_code()

    def _backfill_feed_categories(self) -> None:
        """Classe les aliments de la liste de référence dans les catégories de rationnement.

        Seules les catégories vides sont remplies : le choix fait par l'utilisateur dans
        la fiche aliment n'est jamais écrasé. Idempotent, donc rejoué après chaque
        synchronisation du stock de fourrages.
        """
        from services.nutrition import FEED_CATEGORY_BY_FODDER_IDX
        for fodder_idx, category in FEED_CATEGORY_BY_FODDER_IDX.items():
            self.con.execute(
                "UPDATE feeds SET category=? WHERE fodder_idx=? AND (category IS NULL OR category='')",
                (category, fodder_idx))
        self.con.commit()

    def _seed_categories(self) -> None:
        category_rows = [
            ("C1", "عجول رضيعة", "age 0–<3 months", "age <3 months", "age"),
            ("C2", "عجول نامية 1", "age 3–<6 months", "age <6 months", "age"),
            ("C3", "عجول نامية 2", "age 6–<9 months", "age <9 months", "age"),
            ("C4", "عجلات حولية", "age 9–<12 months", "age <12 months", "age"),
            ("C5", "عجلات الاستبدال", "age >=12 months until confirmed pregnancy", "age >=12 months", "age"),
            ("C6", "ريخات", "confirmed pregnancy until first calving", "pregnancy until calving", "event"),
        ]
        self.con.executemany(
            "INSERT OR IGNORE INTO categories(code, name_ar, start_rule, end_rule, type) VALUES(?,?,?,?,?)",
            category_rows,
        )

    def backfill_current_category_code(self) -> None:
        """Populate category values for existing animals without breaking the legacy schema."""
        self._seed_categories()
        existing = self.con.execute("SELECT id, birth_date, current_category_code FROM animals").fetchall()
        for row in existing:
            current = row["current_category_code"]
            if not current:
                category = self._category_for_legacy_record(row["birth_date"])
                if category:
                    self.con.execute(
                        "UPDATE animals SET current_category_code=? WHERE id=?",
                        (category, row["id"]),
                    )

        heifer_cols = {row["name"] for row in self.con.execute("PRAGMA table_info(heifers)")}
        if "birth" in heifer_cols and "number" in heifer_cols:
            for row in self.con.execute("SELECT id, birth, number FROM heifers"):
                if self.con.execute("SELECT 1 FROM animals WHERE number=?", (row["number"],)).fetchone():
                    continue
                category = self._category_for_legacy_record(row["birth"])
                self.con.execute(
                    "INSERT OR IGNORE INTO animals(number, birth_date, current_category_code) VALUES(?,?,?)",
                    (row["number"], row["birth"], category),
                )

    def _category_for_legacy_record(self, birth_date):
        if not birth_date:
            return None
        try:
            birth = L.parse_date(birth_date)
        except ValueError:
            return None
        today = date.today()
        months = (today.year - birth.year) * 12 + (today.month - birth.month)
        if today.day < birth.day:
            months -= 1
        if months < 3:
            return "C1"
        if months < 6:
            return "C2"
        if months < 9:
            return "C3"
        if months < 12:
            return "C4"
        return "C5"

    def _ensure_column(self, table: str, column: str, data_type: str) -> None:
        columns = {row["name"] for row in self.con.execute(f"PRAGMA table_info({table})")}
        if column not in columns:
            self.con.execute(f"ALTER TABLE {table} ADD COLUMN {column} {data_type}")

    def _ensure_cow_group_phase(self) -> None:
        """Ajoute la période physiologique des groupes (migration unique).

        La colonne ``physio_state`` existait déjà dans les calculs de ration
        (``services.nutrition``) mais n'était pas stockée. On la crée une fois et
        on donne une période aux groupes existants d'après leur nom/objectif
        laitier ; l'utilisateur peut ensuite la modifier dans le formulaire du
        groupe (création ou modification).
        """
        columns = {row["name"] for row in self.con.execute("PRAGMA table_info(cow_groups)")}
        if "physio_state" in columns:
            return
        self.con.execute("ALTER TABLE cow_groups ADD COLUMN physio_state TEXT")
        for row in self.con.execute("SELECT id, name, milk_target FROM cow_groups").fetchall():
            name = str(row["name"] or "").strip().lower()
            milk = float(row["milk_target"] or 0)
            if "tarie" in name or "جاف" in name or milk <= 0:
                state = "dry_period"
            elif milk >= 25:
                state = "early_lactation"
            else:
                state = "mid_lactation"
            self.con.execute("UPDATE cow_groups SET physio_state=? WHERE id=?", (state, row["id"]))
        self.con.commit()

    def _ensure_group_pens(self) -> None:
        """Crée un parc par groupe de rationnement (relation 1 groupe = 1 parc)."""
        self._ensure_column("pens", "group_id", "INTEGER")
        self.sync_group_pens()

    def ensure_nursrie_pen(self) -> dict:
        """Ensure the built-in NURSRIE barn/pen for neonatal & suckling calves (0–3 months) exists."""
        self._ensure_column("pens", "group_id", "INTEGER")
        row = self.con.execute(
            "SELECT * FROM pens WHERE UPPER(code)=?", (NURSRIE_PEN_CODE,)
        ).fetchone()
        if row is not None:
            return dict(row)
        cur = self.con.execute(
            "INSERT INTO pens(code, name, category_code, capacity, status, group_id) VALUES(?,?,?,?,?,?)",
            (NURSRIE_PEN_CODE, NURSRIE_PEN_CODE, "C1", 0, "available", None),
        )
        self.con.commit()
        created = self.con.execute("SELECT * FROM pens WHERE id=?", (cur.lastrowid,)).fetchone()
        return dict(created)

    def assign_calves_to_nursrie(self, today=None) -> int:
        """Auto-assign eligible calves (0 to nursrie_max_age_days) to NURSRIE and clear aged-out ones."""
        nursrie = self.ensure_nursrie_pen()
        day = L.parse_date(today) or date.today()
        max_age = nursrie_max_age_days(self.settings())
        changed = 0
        # Ensure legacy calves rows have matching unified animals rows if missing
        for calf in self.rows("calves", "number"):
            num = str(calf.get("number") or "").strip()
            if not num:
                continue
            birth = calf.get("birth")
            existing = self.con.execute(
                "SELECT id, current_pen_id, birth_date FROM animals WHERE number=?", (num,)
            ).fetchone()
            eligible = is_nursrie_eligible(birth, today=day, max_age_days=max_age)
            if existing is None:
                pen_id = nursrie["id"] if eligible else None
                self.con.execute(
                    "INSERT INTO animals(number, birth_date, sex, status, current_category_code, current_pen_id)"
                    " VALUES(?,?,?,'calf',?,?)",
                    (num, birth, calf.get("sex"), "C1" if eligible else "C2", pen_id),
                )
                changed += 1
            else:
                b_val = existing["birth_date"] or birth
                eligible = is_nursrie_eligible(b_val, today=day, max_age_days=max_age)
                cur_pen = existing["current_pen_id"]
                if eligible and cur_pen is None:
                    self.con.execute(
                        "UPDATE animals SET current_pen_id=?, current_category_code=? WHERE id=?",
                        (nursrie["id"], "C1", existing["id"]),
                    )
                    changed += 1
                elif not eligible and cur_pen == nursrie["id"]:
                    self.con.execute(
                        "UPDATE animals SET current_pen_id=NULL WHERE id=?",
                        (existing["id"],),
                    )
                    changed += 1
        if changed:
            self.con.commit()
        return changed

    def sync_group_pens(self) -> int:
        """Aligne les parcs sur les groupes : un parc par groupe, même nom.

        Le parc ``group_id`` relie le parc au groupe. Les parcs historiques ne
        sont jamais supprimés : s'ils portent le nom d'un groupe, ils sont
        rattachés à ce groupe ; sinon un nouveau parc est créé.
        """
        self._ensure_column("pens", "group_id", "INTEGER")
        groups = self.rows("cow_groups", "name")
        pens = [p for p in self.rows("pens", "code") if (p.get("animal_type_code") or "cows") == "cows"]
        by_group = {p["group_id"]: p for p in pens if p.get("group_id") is not None}
        used_codes = {str(p["code"] or "").strip().upper() for p in pens}
        changed = 0
        for group in groups:
            pen = by_group.get(group["id"])
            if pen is None:
                same_name = next(
                    (p for p in pens if p.get("group_id") is None
                     and str(p.get("name") or "").strip().casefold()
                     == str(group["name"] or "").strip().casefold()),
                    None)
                if same_name is not None:
                    self.con.execute(
                        "UPDATE pens SET group_id=?, name=?, category_code=? WHERE id=?",
                        (group["id"], group["name"], "COW", same_name["id"]))
                    changed += 1
                    continue
                base = f"G{group['id']}"
                code, suffix = base, 2
                while code.strip().upper() in used_codes:
                    code, suffix = f"{base}-{suffix}", suffix + 1
                self.con.execute(
                    "INSERT INTO pens(code,name,category_code,capacity,status,group_id)"
                    " VALUES(?,?,?,?,?,?)",
                    (code, group["name"], "COW", 0, "available", group["id"]))
                used_codes.add(code.strip().upper())
                changed += 1
            elif (str(pen.get("name") or "") != str(group["name"] or "")
                  or str(pen.get("category_code") or "") != "COW"):
                self.con.execute(
                    "UPDATE pens SET name=?, category_code=? WHERE id=?",
                    (group["name"], "COW", pen["id"]))
                changed += 1
        if changed:
            self.con.commit()
        return changed

    def assign_cows_to_groups(self, today=None) -> int:
        """Affecte chaque vache au groupe dont la période couvre son jour de lactation.

        La période de chaque groupe vient des règles configurables
        (``inra_requirements.phase_rules`` + paramètres). Le tarissement
        (phase 4) est prioritaire dès que la date de tarissement est atteinte ou
        que le vêlage est prévu dans la fenêtre configurée. Une vache dont la
        date de vêlage ne tombe dans aucune plage n'est pas déplacée.
        """
        groups = self.rows("cow_groups", "name")
        if not groups:
            return 0
        self.sync_group_pens()
        day = L.parse_date(today) or date.today()
        rules = self.inra_requirements()
        cfg = self.settings()
        frames = []
        for group in groups:
            frame = timeframe_for_state(group.get("physio_state"), rules, cfg)
            if frame:
                frames.append((group, frame))
        if not frames:
            return 0
        dry_before = next((int(frame["days_before_calving"])
                           for _group, frame in frames if frame["phase"] == 4),
                          int(cfg.get("dry_before_calving", 60)))
        pens_by_group = {p["group_id"]: p for p in self.rows("pens")
                         if p.get("group_id") is not None}
        changed = 0
        for cow in self.rows("cows", "number"):
            last_calving = L.parse_date(cow.get("last_calving"))
            days_in_milk = (day - last_calving).days if last_calving is not None else None
            status = L.cow_status(cow, day, cfg)
            dry_date = L.parse_date(cow.get("dry_date"))
            is_dry = bool(dry_date and dry_date <= day)
            days_to_calving = status.get("days_to_calving")
            if not is_dry and days_to_calving is not None and days_to_calving <= dry_before:
                is_dry = True
            if is_dry:
                candidates = [group for group, frame in frames if frame["phase"] == 4]
            elif days_in_milk is not None and days_in_milk >= 0:
                candidates = [group for group, frame in frames
                              if frame.get("start") is not None
                              and frame["start"] <= days_in_milk <= frame["end"]]
            else:
                candidates = []
            if not candidates:
                continue
            # Conserve le groupe déjà choisi tant qu'il appartient à la période.
            chosen = next((group for group in candidates
                           if group["id"] == cow.get("group_id")), candidates[0])
            pen = pens_by_group.get(chosen["id"])
            updates = {}
            if cow.get("group_id") != chosen["id"]:
                updates["group_id"] = chosen["id"]
            if cow.get("group_id") != chosen["id"]:
                self.con.execute("UPDATE cows SET group_id=? WHERE id=?",
                                 (chosen["id"], cow["id"]))
                changed += 1
            if pen is not None:
                current = self.con.execute(
                    "SELECT current_pen_id FROM animals WHERE number=?",
                    (cow["number"],)).fetchone()
                if current is not None and current["current_pen_id"] != pen["id"]:
                    self.con.execute("UPDATE animals SET current_pen_id=? WHERE number=?",
                                     (pen["id"], cow["number"]))
                    changed += 1
        if changed:
            self.con.commit()
        return changed

    def latest_weight(self, animal_type: str, animal_id: int) -> float | None:
        """Dernier poids enregistré pour un animal (table ``weights``)."""
        row = self.con.execute(
            "SELECT weight FROM weights WHERE animal_type=? AND animal_id=?"
            " ORDER BY day DESC, id DESC LIMIT 1",
            (animal_type, int(animal_id))).fetchone()
        return float(row["weight"]) if row and row["weight"] is not None else None

    def _backfill_localized_names(self) -> None:
        """Complete ``name_fr``/``name_ar`` sans modifier les noms existants."""
        for code, name_fr in CATEGORY_FR_NAMES.items():
            self.con.execute(
                "UPDATE categories SET name_fr=? WHERE code=? AND (name_fr IS NULL OR name_fr='')",
                (name_fr, code))
        self.con.execute("UPDATE feeds SET name_fr=name WHERE name_fr IS NULL OR name_fr=''")

    def _migrate_legacy_events(self) -> None:
        marker = "legacy_events_migrated_v1"
        if self.con.execute("SELECT 1 FROM settings WHERE key=?", (marker,)).fetchone():
            return
        self.con.execute("BEGIN")
        try:
            for table, fields in LEGACY_EVENT_FIELDS.items():
                for row in self.con.execute(f"SELECT * FROM {table}"):
                    for field, event_type in fields.items():
                        value = row[field]
                        if not value:
                            continue
                        try:
                            event_date = L.parse_date(value).isoformat()
                        except ValueError:
                            continue
                        self.con.execute(
                            "INSERT OR IGNORE INTO events"
                            "(animal_type,animal_id,event_type,event_date,legacy_field) VALUES(?,?,?,?,?)",
                            (ANIMAL_TYPES[table], row["id"], event_type, event_date, field))
            self.con.execute("INSERT INTO settings(key,value) VALUES(?,?)", (marker, "1"))
            self.con.commit()
        except Exception:
            self.con.rollback()
            raise

    def _sync_legacy_events(self, table: str, row_id: int, data: dict) -> None:
        fields = LEGACY_EVENT_FIELDS.get(table)
        if not fields:
            return
        animal_type = ANIMAL_TYPES[table]
        for field, event_type in fields.items():
            if field not in data:
                continue
            if data[field]:
                event_date = L.parse_date(data[field]).isoformat()
                existing = self.con.execute(
                    "SELECT id FROM events WHERE animal_type=? AND animal_id=? AND legacy_field=?",
                    (animal_type, row_id, field),
                ).fetchone()
                if existing:
                    self.con.execute(
                        "UPDATE events SET event_type=?, event_date=? WHERE id=?",
                        (event_type, event_date, existing["id"]),
                    )
                else:
                    self.con.execute(
                        "INSERT INTO events"
                        "(animal_type,animal_id,event_type,event_date,legacy_field) VALUES(?,?,?,?,?)",
                        (animal_type, row_id, event_type, event_date, field),
                    )
            else:
                self.con.execute(
                    "DELETE FROM events WHERE animal_type=? AND animal_id=? AND legacy_field=?",
                    (animal_type, row_id, field),
                )

    def _audit(self, table: str, row_id: int, action: str, before, after) -> None:
        if table in {"audit_log", "notifications", "settings"}:
            return
        self.con.execute(
            "INSERT INTO audit_log(table_name,row_id,action,before_json,after_json,user) VALUES(?,?,?,?,?,?)",
            (table, row_id, action,
             json.dumps(before, ensure_ascii=False, default=str) if before is not None else None,
             json.dumps(after, ensure_ascii=False, default=str) if after is not None else None,
             self.current_user))

    # -- CRUD générique ---------------------------------------------------
    def rows(self, table: str, order: str = "id") -> list[dict]:
        assert table in TABLES
        return [dict(r) for r in self.con.execute(f"SELECT * FROM {table} ORDER BY {order}")]

    def insert(self, table: str, data: dict) -> int:
        assert table in TABLES
        cols = ",".join(data)
        q = ",".join("?" * len(data))
        try:
            cur = self.con.execute(f"INSERT INTO {table}({cols}) VALUES({q})", list(data.values()))
            row_id = cur.lastrowid
            self._sync_legacy_events(table, row_id, data)
            self._audit(table, row_id, "insert", None, {**data, "id": row_id})
            self.con.commit()
            self._emit_write_hook(table)
            return row_id
        except Exception:
            self.con.rollback()
            raise

    def update(self, table: str, row_id: int, data: dict) -> None:
        assert table in TABLES
        sets = ",".join(f"{k}=?" for k in data)
        try:
            before_row = self.con.execute(f"SELECT * FROM {table} WHERE id=?", (row_id,)).fetchone()
            before = dict(before_row) if before_row else None
            self.con.execute(f"UPDATE {table} SET {sets} WHERE id=?", [*data.values(), row_id])
            self._sync_legacy_events(table, row_id, data)
            after = self.con.execute(f"SELECT * FROM {table} WHERE id=?", (row_id,)).fetchone()
            self._audit(table, row_id, "update", before, dict(after) if after else None)
            self.con.commit()
            self._emit_write_hook(table)
        except Exception:
            self.con.rollback()
            raise

    def update_many(self, table: str, updates: list[tuple[int, dict]]) -> None:
        assert table in TABLES
        if not updates:
            return
        try:
            before_rows = []
            after_rows = []
            for row_id, data in updates:
                if not data:
                    raise ValueError("Aucune donnée à modifier.")
                before_row = self.con.execute(
                    f"SELECT * FROM {table} WHERE id=?", (row_id,)
                ).fetchone()
                if before_row is None:
                    raise ValueError(f"Enregistrement introuvable : {table} #{row_id}")
                before_rows.append(dict(before_row))
                sets = ",".join(f"{key}=?" for key in data)
                self.con.execute(f"UPDATE {table} SET {sets} WHERE id=?", [*data.values(), row_id])
                self._sync_legacy_events(table, row_id, data)
                after_row = self.con.execute(
                    f"SELECT * FROM {table} WHERE id=?", (row_id,)
                ).fetchone()
                after_rows.append(dict(after_row))
            self._audit(table, updates[0][0], "batch_update", before_rows, after_rows)
            self.con.commit()
            self._emit_write_hook(table)
        except Exception:
            self.con.rollback()
            raise

    def delete(self, table: str, row_id: int) -> None:
        assert table in TABLES
        try:
            before_row = self.con.execute(f"SELECT * FROM {table} WHERE id=?", (row_id,)).fetchone()
            before = dict(before_row) if before_row else None
            if table in ANIMAL_TYPES:
                related_events = [dict(event) for event in self.con.execute(
                    "SELECT * FROM events WHERE animal_type=? AND animal_id=?",
                    (ANIMAL_TYPES[table], row_id))]
                if before is not None:
                    before["__related_events__"] = related_events
                self.con.execute("DELETE FROM events WHERE animal_type=? AND animal_id=?",
                                 (ANIMAL_TYPES[table], row_id))
            self.con.execute(f"DELETE FROM {table} WHERE id=?", (row_id,))
            self._audit(table, row_id, "delete", before, None)
            self.con.commit()
            self._emit_write_hook(table)
        except Exception:
            self.con.rollback()
            raise

    def clear(self, table: str) -> None:
        assert table in TABLES
        try:
            if table in LEGACY_EVENT_FIELDS:
                self.con.execute("DELETE FROM events WHERE animal_type=?", (ANIMAL_TYPES[table],))
            self.con.execute(f"DELETE FROM {table}")
            self.con.commit()
        except Exception:
            self.con.rollback()
            raise

    def count(self, table: str) -> int:
        return self.con.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]

    def undo_last_change(self) -> bool:
        row = self.con.execute("SELECT * FROM audit_log WHERE undone=0 ORDER BY id DESC LIMIT 1").fetchone()
        if not row:
            return False
        table, row_id, action = row["table_name"], row["row_id"], row["action"]
        if table not in TABLES or table == "audit_log":
            raise ValueError("Cette modification ne peut pas être annulée.")
        before = json.loads(row["before_json"]) if row["before_json"] else None
        try:
            if action == "insert":
                if table in ANIMAL_TYPES:
                    self.con.execute("DELETE FROM events WHERE animal_type=? AND animal_id=?",
                                     (ANIMAL_TYPES[table], row_id))
                self.con.execute(f"DELETE FROM {table} WHERE id=?", (row_id,))
            elif action == "calving" and table in ANIMAL_TYPES and before:
                animal = before["animal"]
                animal_data = {key: value for key, value in animal.items() if key != "id"}
                sets = ",".join(f"{key}=?" for key in animal_data)
                self.con.execute(f"UPDATE {table} SET {sets} WHERE id=?", [*animal_data.values(), row_id])
                animal_type = ANIMAL_TYPES[table]
                if animal_type == "cow":
                    self.con.execute(
                        "DELETE FROM events WHERE animal_type='cow' AND animal_id=? AND legacy_field='last_calving'",
                        (row_id,))
                    for event in before["legacy_events"]:
                        columns = ",".join(event)
                        placeholders = ",".join("?" for _ in event)
                        self.con.execute(f"INSERT INTO events({columns}) VALUES({placeholders})", list(event.values()))
                else:
                    self.con.execute("DELETE FROM events WHERE id=?", (before["event_id"],))
                self.con.execute("DELETE FROM calves WHERE id=?", (before["calf_id"],))
            elif action == "delete" and before:
                related_events = before.pop("__related_events__", [])
                columns = ",".join(before)
                placeholders = ",".join("?" for _ in before)
                self.con.execute(f"INSERT INTO {table}({columns}) VALUES({placeholders})", list(before.values()))
                for event in related_events:
                    event_columns = ",".join(event)
                    event_placeholders = ",".join("?" for _ in event)
                    self.con.execute(
                        f"INSERT INTO events({event_columns}) VALUES({event_placeholders})", list(event.values()))
            elif action == "update" and before:
                data = {key: value for key, value in before.items() if key != "id"}
                sets = ",".join(f"{key}=?" for key in data)
                self.con.execute(f"UPDATE {table} SET {sets} WHERE id=?", [*data.values(), row_id])
                self._sync_legacy_events(table, row_id, data)
            elif action == "batch_update" and isinstance(before, list):
                for previous in before:
                    previous_id = previous["id"]
                    data = {key: value for key, value in previous.items() if key != "id"}
                    sets = ",".join(f"{key}=?" for key in data)
                    self.con.execute(f"UPDATE {table} SET {sets} WHERE id=?", [*data.values(), previous_id])
                    self._sync_legacy_events(table, previous_id, data)
            else:
                raise ValueError(f"Action d'annulation inconnue : {action}")
            if table == "events":
                ref = before or (json.loads(row["after_json"]) if row["after_json"] else None)
                if isinstance(ref, dict) and ref.get("animal_type") in {"cow", "heifer"} and ref.get("animal_id"):
                    self.sync_animal_insemination_slots(ref["animal_type"], int(ref["animal_id"]))
            self.con.execute("UPDATE audit_log SET undone=1 WHERE id=?", (row["id"],))
            self.con.commit()
        except Exception:
            self.con.rollback()
            raise
        return True

    def add_pen(self, code: str, name: str | None = None, category_code: str | None = None,
                capacity: int = 0, status: str = "available") -> int:
        if not code or not str(code).strip():
            raise ValueError("Le code du box est obligatoire.")
        if capacity < 0:
            raise ValueError("La capacité ne peut pas être négative.")
        return self.insert("pens", {
            "code": str(code).strip(),
            "name": name,
            "category_code": category_code,
            "capacity": int(capacity),
            "status": status,
        })

    def suggest_pen_for_category(self, category_code: str | None) -> str | None:
        return L.suggest_pen(category_code) if hasattr(L, "suggest_pen") else None

    def move_animal(self, animal_id: int, to_pen_id: int, reason: str | None = None, event_date=None) -> dict:
        row = self.con.execute("SELECT * FROM animals WHERE id=?", (animal_id,)).fetchone()
        if row is None:
            raise ValueError(f"Animal introuvable : #{animal_id}")
        pen = self.con.execute("SELECT * FROM pens WHERE id=?", (to_pen_id,)).fetchone()
        if pen is None:
            raise ValueError(f"Box introuvable : #{to_pen_id}")
        if (pen["status"] or "available").lower() not in {"available", "open"}:
            raise ValueError(f"Le box {pen['code']} n'est pas disponible.")
        occupied = self.con.execute(
            "SELECT COUNT(*) FROM animals WHERE current_pen_id=? AND id!=?",
            (to_pen_id, animal_id),
        ).fetchone()[0]
        if pen["capacity"] and occupied + 1 > int(pen["capacity"]):
            raise ValueError(f"Le box {pen['code']} dépasse sa capacité.")
        category_code = row["current_category_code"]
        warnings = []
        if pen["category_code"] and category_code and pen["category_code"] != category_code:
            warnings.append(f"Le box {pen['code']} n'est pas adapté à la catégorie {category_code}.")
        date_value = L.parse_date(event_date) if event_date is not None else date.today()
        from_pen_id = row["current_pen_id"]
        self.con.execute(
            "INSERT INTO pen_movements(animal_id, from_pen_id, to_pen_id, date, reason) VALUES(?,?,?,?,?)",
            (animal_id, from_pen_id, to_pen_id, date_value.isoformat(), reason),
        )
        self.con.execute(
            "UPDATE animals SET current_pen_id=? WHERE id=?",
            (to_pen_id, animal_id),
        )
        self.con.commit()
        return {"animal_id": animal_id, "from_pen_id": from_pen_id, "to_pen_id": to_pen_id,
                "warnings": warnings}

    def category_history_for_animal(self, animal_id: int) -> list[dict]:
        return [dict(row) for row in self.con.execute(
            "SELECT * FROM category_history WHERE animal_id=? ORDER BY date,id",
            (animal_id,))]

    def refresh_categories(self, animal_rows: list[dict], today=None) -> list[dict]:
        if today is None:
            today = date.today()
        updates = []
        for animal in animal_rows:
            previous = animal.get("current_category_code")
            new_category = _get_category(animal, today)
            if previous != new_category:
                self.con.execute(
                    "INSERT INTO category_history(animal_id, from_code, to_code, date) VALUES(?,?,?,?)",
                    (animal.get("id"), previous, new_category, L.parse_date(today).isoformat()),
                )
                self.con.execute(
                    "UPDATE animals SET current_category_code=? WHERE id=?",
                    (new_category, animal.get("id")),
                )
                animal["current_category_code"] = new_category
                updates.append({"animal_id": animal.get("id"), "from": previous, "to": new_category})
        self.con.commit()
        return updates

    def events_for_animal(self, animal_type: str, animal_id: int) -> list[dict]:
        if animal_type not in set(ANIMAL_TYPES.values()):
            raise ValueError(f"Type d'animal invalide : {animal_type}")
        return [dict(row) for row in self.con.execute(
            "SELECT * FROM events WHERE animal_type=? AND animal_id=? ORDER BY event_date,id",
            (animal_type, animal_id))]

    def all_events(self, event_type: str | None = None) -> list[dict]:
        if event_type:
            rows = self.con.execute("SELECT * FROM events WHERE event_type=? ORDER BY event_date,id", (event_type,))
        else:
            rows = self.con.execute("SELECT * FROM events ORDER BY event_date,id")
        return [dict(row) for row in rows]

    def all_cow_milk(self) -> list[dict]:
        return [dict(row) for row in self.con.execute(
            "SELECT * FROM cow_milk ORDER BY cow_number,day")]

    def repro_animals(self) -> list[dict]:
        """Animaux du modèle unifié prêts pour ``services.repro.repro_alerts`` :
        lignes de ``animals`` + ``repro_events`` + ``has_calved`` déduit des vêlages."""
        out = []
        for row in self.rows("animals"):
            animal = dict(row)
            animal["repro_events"] = [dict(e) for e in self.con.execute(
                "SELECT * FROM repro_events WHERE animal_id=? ORDER BY date,id", (animal["id"],))]
            animal["has_calved"] = any(e["event_type"] == "calving" for e in animal["repro_events"])
            out.append(animal)
        return out

    def due_tasks(self, today) -> list[dict]:
        day = L.parse_date(today).isoformat()
        return [dict(row) for row in self.con.execute(
            "SELECT * FROM care_tasks WHERE completed=0 AND due_date<=? ORDER BY due_date,id", (day,))]

    @staticmethod
    def _normalize_straw_type(value: str | None) -> str | None:
        if value is None or not str(value).strip():
            return None
        return _preload_normalize_straw_type(value, allowed=STRAW_TYPE_KEYS, default="standard")

    def add_event(self, animal_type: str, animal_id: int, event_type: str, event_date,
                  details: str | None = None, user: str | None = None, withdrawal_until=None,
                  somatic_cell_count: float | None = None, sire: str | None = None,
                  inseminator: str | None = None, result: str | None = None,
                  calving_ease: str | None = None, calf_sex: str | None = None,
                  calf_weight: float | None = None, linked_calf_id: int | None = None,
                  straw_serial: str | None = None, straw_type: str | None = None) -> int:
        if animal_type not in set(ANIMAL_TYPES.values()):
            raise ValueError(f"Type d'animal invalide : {animal_type}")
        if not isinstance(event_type, str) or not event_type.strip():
            raise ValueError("Le type d'événement est obligatoire.")
        parsed_date = L.parse_date(event_date)
        if parsed_date is None:
            raise ValueError("La date de l'événement est obligatoire.")
        parsed_withdrawal = L.parse_date(withdrawal_until)
        if parsed_withdrawal and parsed_withdrawal < parsed_date:
            raise ValueError("La fin du délai d'attente ne peut pas précéder la date de l'événement.")
        if somatic_cell_count is not None:
            cell_count = float(somatic_cell_count)
            if not math.isfinite(cell_count) or cell_count < 0:
                raise ValueError("Le comptage des cellules somatiques doit être un nombre positif valide.")
            somatic_cell_count = cell_count
        clean_serial = str(straw_serial).strip() or None if straw_serial is not None else None
        clean_type = self._normalize_straw_type(straw_type)
        clean_sire = (str(sire).strip() or None) if sire is not None else None
        if clean_serial and not clean_sire:
            clean_sire = clean_serial
        table = next(table for table, kind in ANIMAL_TYPES.items() if kind == animal_type)
        if not self.con.execute(f"SELECT 1 FROM {table} WHERE id=?", (animal_id,)).fetchone():
            raise ValueError(f"Animal introuvable : {animal_type} #{animal_id}")
        return self.insert("events", {
            "animal_type": animal_type, "animal_id": animal_id, "event_type": event_type.strip(),
            "event_date": parsed_date.isoformat(), "details": details, "user": user,
            "withdrawal_until": parsed_withdrawal.isoformat() if parsed_withdrawal else None,
            "somatic_cell_count": somatic_cell_count,
            "sire": clean_sire, "straw_serial": clean_serial, "straw_type": clean_type,
            "inseminator": inseminator, "result": result,
            "calving_ease": calving_ease, "calf_sex": calf_sex, "calf_weight": calf_weight,
            "linked_calf_id": linked_calf_id,
        })

    def record_calving(self, animal_id: int, event_date, calf_number: str, calf_sex: str | None = None,
                       calf_weight: float | None = None, calving_ease: str | None = None,
                       details: str | None = None, animal_type: str = "cow") -> int:
        day = L.parse_date(event_date)
        if day is None or not calf_number.strip():
            raise ValueError("La date de vêlage et le numéro du veau sont obligatoires.")
        if self.con.execute("SELECT 1 FROM calves WHERE number=?", (calf_number.strip(),)).fetchone():
            raise ValueError(f"Le numéro de veau existe déjà : {calf_number}")
        if calf_weight is not None:
            calf_weight = float(calf_weight)
            if not math.isfinite(calf_weight) or not 1 <= calf_weight <= 100:
                raise ValueError("Le poids du veau doit être compris entre 1 et 100 kg.")
        if animal_type not in {"cow", "heifer"}:
            raise ValueError(f"Type d'animal invalide pour un vêlage : {animal_type}")
        table = next(table for table, kind in ANIMAL_TYPES.items() if kind == animal_type)
        before_animal_row = self.con.execute(f"SELECT * FROM {table} WHERE id=?", (animal_id,)).fetchone()
        if before_animal_row is None:
            raise ValueError(f"Animal introuvable : {animal_type} #{animal_id}")
        before_animal = dict(before_animal_row)
        old_events = [dict(row) for row in self.con.execute(
            "SELECT * FROM events WHERE animal_type='cow' AND animal_id=? AND legacy_field='last_calving'",
            (animal_id,))] if animal_type == "cow" else []
        try:
            self.con.execute("BEGIN")
            calf_cursor = self.con.execute(
                "INSERT INTO calves(number,sex,mother,birth) VALUES(?,?,?,?)",
                (calf_number.strip(), calf_sex, before_animal["number"], day.isoformat()))
            calf_id = calf_cursor.lastrowid
            calf_row = self.con.execute("SELECT * FROM calves WHERE id=?", (calf_id,)).fetchone()

            if animal_type == "cow":
                self.con.execute("UPDATE cows SET last_calving=? WHERE id=?", (day.isoformat(), animal_id))
                self._sync_legacy_events("cows", animal_id, {"last_calving": day.isoformat()})
                event = self.con.execute(
                    "SELECT * FROM events WHERE animal_type='cow' AND animal_id=? AND legacy_field='last_calving'",
                    (animal_id,)).fetchone()
                self.con.execute(
                    "UPDATE events SET details=?,user=?,calving_ease=?,calf_sex=?,calf_weight=?,linked_calf_id=? WHERE id=?",
                    (details, self.current_user, calving_ease, calf_sex, calf_weight, calf_id, event["id"]))
                event_id = event["id"]
            else:
                cursor = self.con.execute(
                    "INSERT INTO events(animal_type,animal_id,event_type,event_date,details,user,calving_ease,"
                    "calf_sex,calf_weight,linked_calf_id) VALUES(?,?,?,?,?,?,?,?,?,?)",
                    (animal_type, animal_id, "calving", day.isoformat(), details, self.current_user,
                     calving_ease, calf_sex, calf_weight, calf_id))
                event_id = cursor.lastrowid
            event_row = self.con.execute("SELECT * FROM events WHERE id=?", (event_id,)).fetchone()

            # Modèle consolidé : si la mère existe dans animals, créer automatiquement
            # le veau (linked dam_id + père de la dernière IA) avec son premier poids.
            unified_calf_id = None
            dam_unified = self.con.execute(
                "SELECT id FROM animals WHERE number=?", (before_animal["number"],)).fetchone()
            if dam_unified and not self.con.execute(
                    "SELECT 1 FROM animals WHERE number=?", (calf_number.strip(),)).fetchone():
                sire_or_semen = None
                ai_sire = self.con.execute(
                    "SELECT sire FROM events WHERE animal_type=? AND animal_id=? "
                    "AND event_type IN ('ai','insemination') AND sire IS NOT NULL "
                    "ORDER BY event_date DESC LIMIT 1", (animal_type, animal_id)).fetchone()
                if ai_sire:
                    sire_or_semen = ai_sire["sire"]
                nursrie = self.ensure_nursrie_pen()
                max_age = nursrie_max_age_days(self.settings())
                pen_id = nursrie["id"] if is_nursrie_eligible(day, today=date.today(), max_age_days=max_age) else None
                cursor2 = self.con.execute(
                    "INSERT INTO animals(number, birth_date, sex, dam_id, sire_or_semen, status,"
                    " current_category_code, current_pen_id) VALUES(?,?,?,?,?,'calf','C1',?)",
                    (calf_number.strip(), day.isoformat(), calf_sex, dam_unified["id"], sire_or_semen, pen_id))
                unified_calf_id = cursor2.lastrowid
                if calf_weight is not None:
                    self.con.execute(
                        "INSERT INTO weights(animal_type, animal_id, day, weight, date, weight_kg)"
                        " VALUES('calf',?,?,?,?,?)",
                        (unified_calf_id, day.isoformat(), calf_weight, day.isoformat(), calf_weight))
            after_animal = self.con.execute(f"SELECT * FROM {table} WHERE id=?", (animal_id,)).fetchone()
            self._audit(table, animal_id, "calving",
                        {"animal": before_animal, "legacy_events": old_events,
                         "calf_id": calf_id, "event_id": event_id,
                         "unified_calf_id": unified_calf_id},
                        {"animal": dict(after_animal), "event": dict(event_row), "calf": dict(calf_row)})
            self.con.commit()
            return calf_id
        except Exception:
            self.con.rollback()
            raise

    def create_calf(self, calf_number: str, birth_date, sex: str | None = None,
                    dam_id: int | None = None, sire_or_semen: str | None = None,
                    weight_kg: float | None = None) -> int:
        """Crée un veau dans le modèle consolidé (animals C1) avec son premier poids.

        Sert à saisir un vêlage manuellement : le veau est lié à sa mère (dam_id)
        et porte le père/sperme de la dernière insémination si fourni.
        """
        day = L.parse_date(birth_date)
        if day is None or not calf_number.strip():
            raise ValueError("Le numéro du veau et la date de naissance sont obligatoires.")
        if self.con.execute("SELECT 1 FROM animals WHERE number=?", (calf_number.strip(),)).fetchone():
            raise ValueError(f"L'animal existe déjà : {calf_number}")
        if dam_id is not None and not self.con.execute(
                "SELECT 1 FROM animals WHERE id=?", (dam_id,)).fetchone():
            raise ValueError("Mère introuvable dans le modèle consolidé.")
        if weight_kg is not None:
            weight = float(weight_kg)
            if not math.isfinite(weight) or not 1 <= weight <= 100:
                raise ValueError("Le poids du veau doit être compris entre 1 et 100 kg.")
        try:
            self.con.execute("BEGIN")
            nursrie = self.ensure_nursrie_pen()
            max_age = nursrie_max_age_days(self.settings())
            pen_id = nursrie["id"] if is_nursrie_eligible(day, today=date.today(), max_age_days=max_age) else None
            cursor = self.con.execute(
                "INSERT INTO animals(number, birth_date, sex, dam_id, sire_or_semen,"
                " status, current_category_code, current_pen_id) VALUES(?,?,?,?,?,'calf','C1',?)",
                (calf_number.strip(), day.isoformat(), sex, dam_id, sire_or_semen, pen_id))
            animal_id = cursor.lastrowid
            if weight_kg is not None:
                self.con.execute(
                    "INSERT INTO weights(animal_type, animal_id, day, weight, date, weight_kg)"
                    " VALUES('calf',?,?,?,?,?)",
                    (animal_id, day.isoformat(), weight, day.isoformat(), weight))
            self.con.commit()
            return animal_id
        except Exception:
            self.con.rollback()
            raise

    def add_health_event(self, animal_type: str, animal_id: int, event_type: str, event_date,
                         details: str | None = None, user: str | None = None, withdrawal_until=None,
                         somatic_cell_count: float | None = None) -> int:
        if event_type not in HEALTH_EVENT_TYPES:
            raise ValueError(f"Type d'événement sanitaire invalide : {event_type}")
        return self.add_event(animal_type, animal_id, event_type, event_date, details, user,
                              withdrawal_until, somatic_cell_count)

    def health_events(self) -> list[dict]:
        placeholders = ",".join("?" for _ in HEALTH_EVENT_TYPES)
        animal_names = "CASE e.animal_type " + " ".join(
            f"WHEN '{kind}' THEN (SELECT number FROM {table} WHERE id=e.animal_id)"
            for table, kind in ANIMAL_TYPES.items()) + " END"
        cur = self.con.execute(
            f"SELECT e.*, {animal_names} AS animal_number "
            f"FROM events e WHERE e.event_type IN ({placeholders}) ORDER BY e.event_date DESC,e.id DESC",
            tuple(HEALTH_EVENT_TYPES))
        return [dict(row) for row in cur]

    def active_withdrawals(self, today) -> list[dict]:
        day = L.parse_date(today).isoformat()
        return [event for event in self.health_events()
                if event["withdrawal_until"] and event["event_date"] <= day <= event["withdrawal_until"]]

    def _insemination_rows_raw(self, animal_type: str, animal_id: int) -> list[dict]:
        rows = [dict(r) for r in self.con.execute(
            "SELECT * FROM events WHERE animal_type=? AND animal_id=? "
            "AND event_type IN ('insemination','ai') ORDER BY event_date, id",
            (animal_type, animal_id),
        )]
        non_iaf_dates = {r["event_date"] for r in rows if r.get("legacy_field") != "iaf"}
        filtered = []
        for r in rows:
            if r.get("legacy_field") == "iaf" and r["event_date"] in non_iaf_dates:
                continue
            filtered.append(r)
        return filtered

    def inseminations_for_animal(self, animal_type: str, animal_id: int) -> list[dict]:
        if animal_type not in {"cow", "heifer"}:
            raise ValueError("Les inséminations ne concernent que les vaches et les génisses.")
        table = next(t for t, k in ANIMAL_TYPES.items() if k == animal_type)
        animal = self.con.execute(f"SELECT * FROM {table} WHERE id=?", (animal_id,)).fetchone()
        if animal is None:
            raise ValueError(f"Animal introuvable : {animal_type} #{animal_id}")
        iaf_date = None
        if animal["iaf"]:
            parsed = L.parse_date(animal["iaf"])
            iaf_date = parsed.isoformat() if parsed else str(animal["iaf"])[:10]
        rows = self._insemination_rows_raw(animal_type, animal_id)
        out = []
        for idx, r in enumerate(rows, start=1):
            serial = r.get("straw_serial") or r.get("sire") or ""
            out.append({
                "id": r["id"],
                "index": idx,
                "animal_type": animal_type,
                "animal_id": animal_id,
                "event_date": r["event_date"],
                "straw_serial": serial,
                "straw_type": r.get("straw_type") or "standard",
                "sire": r.get("sire") or serial,
                "inseminator": r.get("inseminator") or "",
                "details": r.get("details") or "",
                "legacy_field": r.get("legacy_field"),
                "is_fertile": bool(iaf_date and r["event_date"] == iaf_date),
            })
        return out

    def sync_animal_insemination_slots(self, animal_type: str, animal_id: int) -> None:
        if animal_type not in {"cow", "heifer"}:
            return
        table = "cows" if animal_type == "cow" else "heifers"
        max_slots = 7 if animal_type == "cow" else 5
        animal = self.con.execute(f"SELECT * FROM {table} WHERE id=?", (animal_id,)).fetchone()
        if animal is None:
            return
        rows = self._insemination_rows_raw(animal_type, animal_id)
        # Clear existing ia1..iaN legacy_field markers first to avoid UNIQUE constraint clashes
        self.con.execute(
            "UPDATE events SET legacy_field=NULL WHERE animal_type=? AND animal_id=? "
            "AND legacy_field GLOB 'ia[0-9]*'",
            (animal_type, animal_id),
        )
        slot_values: dict[str, str | None] = {f"ia{i}": None for i in range(1, max_slots + 1)}
        for idx, r in enumerate(rows[:max_slots], start=1):
            field = f"ia{idx}"
            slot_values[field] = r["event_date"]
            if r.get("legacy_field") != "iaf":
                self.con.execute("UPDATE events SET legacy_field=? WHERE id=?", (field, r["id"]))
        sets = ",".join(f"{k}=?" for k in slot_values)
        self.con.execute(f"UPDATE {table} SET {sets} WHERE id=?", [*slot_values.values(), animal_id])
        self.con.commit()

    def save_insemination(self, animal_type: str, animal_id: int, data: dict) -> dict:
        if animal_type not in {"cow", "heifer"}:
            raise ValueError("Les inséminations ne concernent que les vaches et les génisses.")
        table = "cows" if animal_type == "cow" else "heifers"
        if not self.con.execute(f"SELECT 1 FROM {table} WHERE id=?", (animal_id,)).fetchone():
            raise ValueError(f"Animal introuvable : {animal_type} #{animal_id}")
        payload = dict(data or {})
        cleaned = _preload_validate_insemination(
            payload,
            require_straw_serial=True,
            allowed_straw_types=STRAW_TYPE_KEYS,
            default_straw_type="standard",
        )
        parsed_date = L.parse_date(cleaned["event_date"])
        straw_serial = cleaned["straw_serial"]
        straw_type = cleaned["straw_type"]
        inseminator = cleaned["inseminator"]
        details = cleaned["details"]
        sire = cleaned["sire"]
        event_id = payload.get("id")
        if event_id not in (None, "", 0, "0"):
            eid = int(event_id)
            existing = self.con.execute(
                "SELECT * FROM events WHERE id=? AND animal_type=? AND animal_id=? AND event_type IN ('insemination','ai')",
                (eid, animal_type, animal_id),
            ).fetchone()
            if existing is None:
                raise ValueError("Insémination introuvable.")
            old_date = existing["event_date"]
            self.update("events", eid, {
                "event_type": "insemination",
                "event_date": parsed_date.isoformat(),
                "straw_serial": straw_serial,
                "straw_type": straw_type,
                "sire": sire,
                "inseminator": inseminator,
                "details": details,
            })
            if existing["legacy_field"] == "iaf" or (
                self.con.execute(f"SELECT iaf FROM {table} WHERE id=?", (animal_id,)).fetchone()["iaf"] == old_date
            ):
                self.con.execute(f"UPDATE {table} SET iaf=? WHERE id=?", (parsed_date.isoformat(), animal_id))
                self.con.commit()
        else:
            eid = self.insert("events", {
                "animal_type": animal_type,
                "animal_id": animal_id,
                "event_type": "insemination",
                "event_date": parsed_date.isoformat(),
                "straw_serial": straw_serial,
                "straw_type": straw_type,
                "sire": sire,
                "inseminator": inseminator,
                "details": details,
                "user": self.current_user,
            })
        self.sync_animal_insemination_slots(animal_type, animal_id)
        self._emit_write_hook("events")
        saved = next((item for item in self.inseminations_for_animal(animal_type, animal_id) if item["id"] == eid), None)
        return saved or {"id": eid}

    def delete_insemination(self, animal_type: str, animal_id: int, event_id: int) -> None:
        if animal_type not in {"cow", "heifer"}:
            raise ValueError("Type d'animal invalide.")
        row = self.con.execute(
            "SELECT * FROM events WHERE id=? AND animal_type=? AND animal_id=? AND event_type IN ('insemination','ai')",
            (int(event_id), animal_type, int(animal_id)),
        ).fetchone()
        if row is None:
            raise ValueError("Insémination introuvable.")
        self.delete_event(int(event_id))

    def enrich_insemination_counts(self, cows: list[dict], heifers: list[dict]) -> tuple[list[dict], list[dict]]:
        """Attache ``_cycle_ia_dates`` et ``_pregnant_confirmed`` depuis ``events``."""
        by_animal: dict[tuple[str, int], list[dict]] = {}
        pos_checks: dict[tuple[str, int], list[str]] = {}
        for ev in self.con.execute(
            "SELECT animal_type, animal_id, event_type, event_date, legacy_field, result "
            "FROM events WHERE animal_type IN ('cow','heifer') "
            "AND event_type IN ('insemination','ai','pregnancy_check') ORDER BY event_date, id"
        ):
            key = (ev["animal_type"], int(ev["animal_id"]))
            if ev["event_type"] == "pregnancy_check":
                if L.pregnancy_result_positive(ev["result"]):
                    pos_checks.setdefault(key, []).append(ev["event_date"])
            else:
                by_animal.setdefault(key, []).append(dict(ev))

        def enrich(rows: list[dict], kind: str) -> list[dict]:
            out = []
            for r in rows:
                copy_r = dict(r)
                key = (kind, int(r["id"]))
                evs = by_animal.get(key, [])
                non_iaf_dates = {e["event_date"] for e in evs if e.get("legacy_field") != "iaf"}
                ia_dates = []
                for e in evs:
                    if e.get("legacy_field") == "iaf" and e["event_date"] in non_iaf_dates:
                        continue
                    d = L.parse_date(e["event_date"])
                    if d:
                        ia_dates.append(d)
                if not ia_dates:
                    limit = 7 if kind == "cow" else 5
                    ia_dates = [d for d in (L._d(r, f"ia{i}") for i in range(1, limit + 1)) if d]
                copy_r["_cycle_ia_dates"] = ia_dates
                checks = [L.parse_date(c) for c in pos_checks.get(key, [])]
                checks = [c for c in checks if c]
                last_ia = max(ia_dates) if ia_dates else None
                copy_r["_pregnant_confirmed"] = bool(
                    L._d(r, "iaf") or (checks and (last_ia is None or max(checks) >= last_ia))
                )
                out.append(copy_r)
            return out

        return enrich(cows, "cow"), enrich(heifers, "heifer")

    def delete_event(self, event_id: int) -> None:
        row = self.con.execute("SELECT * FROM events WHERE id=?", (event_id,)).fetchone()
        self.delete("events", event_id)
        if row and row["animal_type"] in {"cow", "heifer"} and row["event_type"] in {"insemination", "ai"}:
            kind = row["animal_type"]
            aid = int(row["animal_id"])
            table = "cows" if kind == "cow" else "heifers"
            animal = self.con.execute(f"SELECT iaf FROM {table} WHERE id=?", (aid,)).fetchone()
            if animal and (row["legacy_field"] == "iaf" or animal["iaf"] == row["event_date"]):
                other_same = self.con.execute(
                    "SELECT 1 FROM events WHERE animal_type=? AND animal_id=? "
                    "AND event_type IN ('insemination','ai') AND event_date=?",
                    (kind, aid, row["event_date"]),
                ).fetchone()
                if not other_same:
                    self.con.execute(f"UPDATE {table} SET iaf=NULL WHERE id=?", (aid,))
                    self.con.commit()
            self.sync_animal_insemination_slots(kind, aid)

    def add_health_campaign(self, title: str, campaign_type: str, campaign_date, details: str | None = None) -> int:
        if not title.strip() or not campaign_type.strip():
            raise ValueError("Le nom et le type de campagne sont obligatoires.")
        day = L.parse_date(campaign_date)
        if day is None:
            raise ValueError("La date de campagne est obligatoire.")
        return self.insert("health_campaigns", {
            "title": title.strip(), "campaign_type": campaign_type.strip(),
            "campaign_date": day.isoformat(), "details": details,
        })

    # -- lait par vache ---------------------------------------------------
    def cow_milk_rows(self, number: str) -> list[dict]:
        cur = self.con.execute("SELECT * FROM cow_milk WHERE cow_number=? ORDER BY day", (number,))
        return [dict(r) for r in cur]

    def set_cow_milk(self, number: str, day: str, liters) -> None:
        """Ajoute/remplace le relevé du jour ; litres vides = suppression du relevé."""
        self.set_cow_milk_record(number, day, liters)

    def set_cow_milk_record(self, number: str, day: str, liters, fat=None, protein=None,
                            somatic_cell_count=None) -> None:
        parsed_day = L.parse_date(day)
        if parsed_day is None:
            raise ValueError("La date de production est obligatoire.")
        before_row = self.con.execute(
            "SELECT * FROM cow_milk WHERE cow_number=? AND day=?", (number, parsed_day.isoformat())
        ).fetchone()
        try:
            if liters is None:
                if before_row:
                    self.con.execute("DELETE FROM cow_milk WHERE id=?", (before_row["id"],))
                    self._audit("cow_milk", before_row["id"], "delete", dict(before_row), None)
            else:
                liters = float(liters)
                if not math.isfinite(liters) or not (0 < liters <= 120):
                    raise ValueError("La quantité de lait doit être comprise entre 0 et 120 L.")
                metrics = [fat, protein, somatic_cell_count]
                for value in metrics:
                    if value is not None and (not math.isfinite(float(value)) or float(value) < 0):
                        raise ValueError("Les données de qualité doivent être des nombres positifs valides.")
                self.con.execute(
                    "INSERT INTO cow_milk(cow_number,day,liters,fat,protein,somatic_cell_count) VALUES(?,?,?,?,?,?) "
                    "ON CONFLICT(cow_number,day) DO UPDATE SET liters=excluded.liters,fat=excluded.fat,"
                    "protein=excluded.protein,somatic_cell_count=excluded.somatic_cell_count",
                    (number, parsed_day.isoformat(), liters, fat, protein, somatic_cell_count))
                after_row = self.con.execute(
                    "SELECT * FROM cow_milk WHERE cow_number=? AND day=?", (number, parsed_day.isoformat())
                ).fetchone()
                self._audit("cow_milk", after_row["id"], "update" if before_row else "insert",
                            dict(before_row) if before_row else None, dict(after_row))
            self.con.commit()
            self._emit_write_hook("cow_milk")
        except Exception:
            self.con.rollback()
            raise

    def import_milking_csv(self, path: str | Path) -> int:
        imported = 0
        cows = {row["number"] for row in self.rows("cows")}
        with open(path, newline="", encoding="utf-8-sig") as source:
            reader = csv.DictReader(source)
            required = {"cow_number", "day", "liters"}
            if not reader.fieldnames or not required.issubset({name.strip() for name in reader.fieldnames}):
                raise ValueError("CSV requis : colonnes cow_number, day, liters; fat, protein et somatic_cell_count sont facultatives.")
            try:
                self.con.execute("BEGIN")
                for line, raw in enumerate(reader, 2):
                    row = {key.strip(): (value.strip() if value else "") for key, value in raw.items() if key}
                    number = row.get("cow_number", "")
                    if number not in cows:
                        raise ValueError(f"Ligne {line} : vache inconnue « {number} ».")
                    optional = {
                        key: (float(row[key].replace(",", ".")) if row.get(key) else None)
                        for key in ("fat", "protein", "somatic_cell_count")
                    }
                    day, liters = L.parse_date(row.get("day")), float(row.get("liters", "").replace(",", "."))
                    if day is None or not math.isfinite(liters) or not (0 < liters <= 120):
                        raise ValueError(f"Ligne {line} : date ou quantité invalide (0–120 L).")
                    if any(value is not None and (not math.isfinite(value) or value < 0) for value in optional.values()):
                        raise ValueError(f"Ligne {line} : données de qualité invalides.")
                    before_row = self.con.execute(
                        "SELECT * FROM cow_milk WHERE cow_number=? AND day=?", (number, day.isoformat())
                    ).fetchone()
                    self.con.execute(
                        "INSERT INTO cow_milk(cow_number,day,liters,fat,protein,somatic_cell_count) "
                        "VALUES(?,?,?,?,?,?) ON CONFLICT(cow_number,day) DO UPDATE SET "
                        "liters=excluded.liters,fat=excluded.fat,protein=excluded.protein,"
                        "somatic_cell_count=excluded.somatic_cell_count",
                        (number, day.isoformat(), liters, optional["fat"], optional["protein"],
                         optional["somatic_cell_count"]))
                    after_row = self.con.execute(
                        "SELECT * FROM cow_milk WHERE cow_number=? AND day=?", (number, day.isoformat())
                    ).fetchone()
                    self._audit("cow_milk", after_row["id"], "update" if before_row else "insert",
                                dict(before_row) if before_row else None, dict(after_row))
                    imported += 1
                self.con.commit()
            except Exception:
                self.con.rollback()
                raise
        return imported

    def import_feeds_csv(self, path: str | Path) -> int:
        """Import d'analyses d'aliments (phase 6.1) : une ligne par aliment.
        Colonne obligatoire ``name`` ; nutriments facultatifs ``ms, uel, ufl, pdin,
        pdie, p, ca, cb, price, qty`` et ``analysis_date``. Les aliments inconnus sont
        créés, les connus sont mis à jour (upsert par nom) : on ne duplique jamais."""
        importable = ("ms", "uel", "ufl", "pdin", "pdie", "p", "ca", "cb", "price", "qty")
        by_name = {row["name"]: row["id"] for row in self.rows("feeds")}
        imported = 0
        with open(path, newline="", encoding="utf-8-sig") as source:
            reader = csv.DictReader(source)
            if not reader.fieldnames or "name" not in {col.strip() for col in reader.fieldnames}:
                raise ValueError(
                    "CSV requis : colonne name (nom de l'aliment) ; colonnes facultatives : "
                    "ms, uel, ufl, pdin, pdie, p, ca, cb, price, qty, analysis_date.")
            try:
                self.con.execute("BEGIN")
                for line, raw in enumerate(reader, 2):
                    row = {key.strip(): (value.strip() if value else "") for key, value in raw.items() if key}
                    name = row.get("name", "")
                    if not name:
                        raise ValueError(f"Ligne {line} : nom de l'aliment manquant (name).")
                    values = {"name": name}
                    for key in importable:
                        if row.get(key):
                            values[key] = float(row[key].replace(",", "."))
                    parsed_day = L.parse_date(row.get("analysis_date"))
                    if parsed_day:
                        values["analysis_date"] = parsed_day.isoformat()
                    before = self.con.execute("SELECT * FROM feeds WHERE name=?", (name,)).fetchone()
                    if before:
                        self.update("feeds", before["id"], {k: v for k, v in values.items() if k != "name"})
                        action, row_id = "update", before["id"]
                    else:
                        row_id = self.insert("feeds", values)
                        action = "insert"
                    after = self.con.execute("SELECT * FROM feeds WHERE id=?", (row_id,)).fetchone()
                    self._audit("feeds", row_id, action, dict(before) if before else None, dict(after))
                    by_name[name] = row_id
                    imported += 1
                self.con.commit()
            except Exception:
                self.con.rollback()
                raise
        return imported

    def record_feed_cost(self, group_code: str, per_feed: list[dict], head_count: float,
                        days: float, date_value, notes: str = None) -> int:
        """Coût alimentaire automatique (phase 7) : lignes ``costs`` (catégorie ``feed``),
        une par aliment de la ration, au montant ration × têtes × jours. Il reste ainsi
        séparé des coûts manuels, qui portent les autres catégories. Retourne le nombre
        de lignes créées."""
        from services.costs import feed_cost_entries
        entries = feed_cost_entries(group_code, per_feed, head_count, days, date_value, notes)
        for entry in entries:
            self.insert("costs", entry)
        return len(entries)

    def import_costs_csv(self, path: str | Path) -> int:
        """Import des coûts (phase 7) : colonnes obligatoires ``date`` et ``amount`` ;
        facultatives ``category`` (feed, vet, labor, energy, bedding, other),
        ``animal_group_code`` et ``notes``. Chaque ligne est insérée dans ``costs``."""
        from services.costs import COST_CATEGORIES
        imported = 0
        with open(path, newline="", encoding="utf-8-sig") as source:
            reader = csv.DictReader(source)
            if not reader.fieldnames or not {"date", "amount"}.issubset({col.strip() for col in reader.fieldnames}):
                raise ValueError(
                    "CSV requis : colonnes date, amount ; facultatives : category, animal_group_code, notes.")
            for line, raw in enumerate(reader, 2):
                row = {key.strip(): (value.strip() if value else "") for key, value in raw.items() if key}
                try:
                    parsed_day = L.parse_date(row.get("date"))
                except ValueError:
                    parsed_day = None
                if parsed_day is None:
                    raise ValueError(f"Ligne {line} : date invalide « {row.get('date')} ».")
                try:
                    amount = float((row.get("amount") or "0").replace(",", "."))
                except ValueError:
                    raise ValueError(f"Ligne {line} : montant invalide « {row.get('amount')} ».")
                if amount <= 0:
                    raise ValueError(f"Ligne {line} : montant doit être positif.")
                category = (row.get("category") or "other").lower()
                if category not in COST_CATEGORIES:
                    raise ValueError(f"Ligne {line} : catégorie inconnue « {category} » "
                                     f"(choisir : {', '.join(COST_CATEGORIES)}).")
                self.insert("costs", {
                    "date": parsed_day.isoformat(), "category": category, "amount": amount,
                    "animal_group_code": row.get("animal_group_code") or None,
                    "notes": row.get("notes") or None,
                })
                imported += 1
        return imported

    def costs_between(self, start=None, end=None) -> list[dict]:
        """Lignes de coûts d'une période (bornes facultatives) pour les KPIs."""
        parsed_start, parsed_end = L.parse_date(start), L.parse_date(end)
        start_iso, end_iso = (parsed_start.isoformat() if parsed_start else None,
                              parsed_end.isoformat() if parsed_end else None)
        rows = self.con.execute(
            "SELECT * FROM costs WHERE (? IS NULL OR date >= ?) AND (? IS NULL OR date <= ?) ORDER BY date, id",
            (start_iso, start_iso, end_iso, end_iso))
        return [dict(r) for r in rows]

    def heifer_replacement_costs(self) -> list[dict]:
        """Coût de remplacement (phase 7) : pour chaque génisse du modèle unifié, coûts
        cumulés affectés à son numéro (colonne ``animal_group_code``), coupés à son
        premier vêlage (repro_events). Classé du coût le plus élevé au moins élevé."""
        first_calving = {row["animal_id"]: row["d"] for row in self.con.execute(
            "SELECT animal_id, MIN(date) d FROM repro_events WHERE event_type='calving' GROUP BY animal_id")}
        from services.costs import replacement_cost
        results = []
        for animal in self.rows("animals"):
            number = animal.get("number")
            if not number:
                continue
            rows = [dict(r) for r in self.con.execute(
                "SELECT * FROM costs WHERE animal_group_code=?", (number,))]
            if not rows:
                continue
            entry = replacement_cost(rows, first_calving.get(animal["id"]))
            results.append({"animal_id": animal["id"], "number": number,
                            "first_calving": first_calving.get(animal["id"]), **entry})
        results.sort(key=lambda row: row["total"], reverse=True)
        return results

    def save_report(self, report: dict) -> int:
        """Enregistre un rapport généré (``services.reports.herd_report``) dans la
        table ``reports`` pour pouvoir le rouvrir ; ``payload_json`` porte le rapport
        entier (sections + période)."""
        period = report.get("period") or {}
        payload = json.dumps(report, default=str, ensure_ascii=False)
        return self.insert("reports", {
            "type": str(period.get("type") or "monthly"),
            "period_start": str(period.get("start") or ""),
            "period_end": str(period.get("end") or ""),
            "payload_json": payload,
        })

    def list_reports(self) -> list[dict]:
        """Rapports enregistrés, du plus récent au plus ancien."""
        rows = self.rows("reports", order="id DESC")
        return rows

    def load_report(self, report_id: int) -> dict:
        """Rapport sauvegardé par identifiant (payload dé-sérialisé)."""
        row = self.con.execute("SELECT * FROM reports WHERE id=?", (report_id,)).fetchone()
        if row is None:
            raise ValueError(f"Rapport introuvable : {report_id}")
        data = dict(row)
        data["payload"] = json.loads(row["payload_json"] or "{}")
        return data

    def add_transaction(self, day, category: str, amount: float, cow_number: str | None = None,
                        description: str | None = None, animal_type: str | None = None,
                        animal_id: int | None = None, *, tx_type: str = "expense",
                        scope: str = "species", animal_type_code: str | None = None,
                        crop_type_code: str | None = None) -> int:
        parsed_day = L.parse_date(day)
        amount = float(amount)
        if parsed_day is None or not category.strip() or not math.isfinite(amount) or amount <= 0:
            raise ValueError("Date, catégorie et montant positif sont requis.")
        if cow_number and not self.con.execute("SELECT 1 FROM cows WHERE number=?", (cow_number,)).fetchone():
            raise ValueError(f"Vache introuvable : {cow_number}")
        if animal_type == "herd":
            if animal_id not in (None, 0):
                raise ValueError("Une dépense de troupeau ne doit pas référencer un animal.")
            animal_id = 0
        elif animal_type:
            if animal_type not in set(ANIMAL_TYPES.values()) or animal_id is None:
                raise ValueError("Type et animal de dépense invalides.")
            table = next(table for table, kind in ANIMAL_TYPES.items() if kind == animal_type)
            animal = self.con.execute(f"SELECT number FROM {table} WHERE id=?", (animal_id,)).fetchone()
            if not animal:
                raise ValueError(f"Animal introuvable : {animal_type} #{animal_id}")
            if animal_type == "cow":
                cow_number = animal["number"]
        elif animal_id is not None:
            raise ValueError("Un identifiant d'animal nécessite son type.")
        norm_tx_type = str(tx_type or "expense").strip().lower()
        if norm_tx_type not in {"expense", "income"}:
            norm_tx_type = "expense"
        norm_scope = str(scope or "species").strip().lower()
        if norm_scope not in {"species", "crop", "overhead"}:
            norm_scope = "species"
        return self.insert("transactions", {
            "day": parsed_day.isoformat(), "category": category.strip(), "amount": amount,
            "cow_number": cow_number, "description": description,
            "animal_type": animal_type, "animal_id": animal_id,
            "tx_type": norm_tx_type, "scope": norm_scope,
            "animal_type_code": (animal_type_code or "cows") if norm_scope == "species" else None,
            "crop_type_code": crop_type_code if norm_scope == "crop" else None,
        })

    def add_weight(self, animal_type: str, animal_id: int, day, weight: float, details=None) -> int:
        if animal_type not in set(ANIMAL_TYPES.values()):
            raise ValueError(f"Type d'animal invalide : {animal_type}")
        parsed_day, weight = L.parse_date(day), float(weight)
        if parsed_day is None or not math.isfinite(weight) or not (1 <= weight <= 1500):
            raise ValueError("Date et poids valide (1–1500 kg) requis.")
        table = next(table for table, kind in ANIMAL_TYPES.items() if kind == animal_type)
        if not self.con.execute(f"SELECT 1 FROM {table} WHERE id=?", (animal_id,)).fetchone():
            raise ValueError(f"Animal introuvable : {animal_type} #{animal_id}")
        existing = self.con.execute(
            "SELECT id FROM weights WHERE animal_type=? AND animal_id=? AND day=?",
            (animal_type, animal_id, parsed_day.isoformat())).fetchone()
        if existing:
            self.update("weights", existing["id"], {"weight": weight, "details": details})
            return existing["id"]
        return self.insert("weights", {
            "animal_type": animal_type, "animal_id": animal_id, "day": parsed_day.isoformat(),
            "weight": weight, "details": details,
        })

    def save_ration(self, group_name: str, per_feed: list[dict], date_value=None,
                    notes: str = None, physio_state: str = None,
                    phase_conflicts: list[dict] | None = None) -> int:
        """Persiste une ration optimisée (rations + ration_items), une ligne par aliment.

        ``per_feed`` est la liste produite par le moteur de rationnement : chaque entrée
        porte ``id`` (aliment de la table feeds) et la quantité en kg brut/vache/jour
        (``kg_brut`` ou ``kg_as_fed``). Les aliments inconnus ou à quantité nulle sont
        ignorés ; l'identifiant retourné permet de retrouver la ration stockée.

        ``phase_conflicts`` : conflits de règles de phase (liste structurée du moteur,
        section 5 du plan : contrainte violée, valeur requise, meilleure atteignable)
        journalisés dans ``rations.phase_conflicts`` quand la ration est enregistrée
        malgré un écart confirmé par l'utilisateur.
        """
        parsed_day = L.parse_date(date_value or date.today())
        items = []
        feed_map = {row["id"]: row for row in self.rows("feeds")}
        for entry in per_feed or []:
            feed_id = entry.get("feed_id") or entry.get("id")
            if feed_id not in feed_map:
                continue
            kg_as_fed = float(entry.get("kg_as_fed") if entry.get("kg_as_fed") is not None
                              else entry.get("kg_brut") or 0.0)
            if kg_as_fed <= 0:
                continue
            items.append({"feed_id": feed_id, "kg_as_fed": round(kg_as_fed, 3)})
        conflicts_json = json.dumps(phase_conflicts, ensure_ascii=False) if phase_conflicts else None
        ration_id = self.insert("rations", {
            "group_name": group_name, "physio_state": physio_state,
            "date": parsed_day.isoformat(), "notes": notes,
            "phase_conflicts": conflicts_json,
        })
        for item in items:
            self.insert("ration_items", {"ration_id": ration_id, **item})
        return ration_id

    def add_care_task(
        self,
        animal_type: str,
        animal_id: int,
        title: str,
        due_date,
        details=None,
        *,
        source: str | None = None,
        stage_key: str | None = None,
    ) -> int:
        parsed = L.parse_date(due_date)
        animal_type = str(animal_type or "").strip()
        try:
            animal_id = int(animal_id or 0)
        except (TypeError, ValueError):
            animal_id = -1
        if animal_type == "herd":
            valid_animal = animal_id == 0
        elif animal_type in set(ANIMAL_TYPES.values()):
            table = next(table for table, kind in ANIMAL_TYPES.items() if kind == animal_type)
            valid_animal = bool(self.con.execute(f"SELECT 1 FROM {table} WHERE id=?", (animal_id,)).fetchone())
        else:
            # Multi-espèces : tout type d'animal configuré accepte une tâche
            # « espèce entière » (animal_id == 0) ou rattachée à un sujet/lot.
            species_row = (self.con.execute(
                "SELECT 1 FROM animal_types WHERE code=?", (animal_type,)).fetchone()
                if animal_type else None)
            if species_row and animal_id == 0:
                valid_animal = True
            elif species_row and animal_id > 0:
                valid_animal = bool(self.con.execute(
                    "SELECT 1 FROM species_animals WHERE id=? AND animal_type_code=?",
                    (animal_id, animal_type)).fetchone())
            else:
                valid_animal = False
        if not valid_animal or not title.strip() or parsed is None:
            raise ValueError("Animal, tâche et échéance sont obligatoires.")
        payload = {
            "animal_type": animal_type,
            "animal_id": animal_id,
            "title": title.strip(),
            "due_date": parsed.isoformat(),
            "details": details,
        }
        if source is not None:
            self._ensure_column("care_tasks", "source", "TEXT")
            payload["source"] = source
        if stage_key is not None:
            self._ensure_column("care_tasks", "stage_key", "TEXT")
            payload["stage_key"] = stage_key
        return self.insert("care_tasks", payload)

    def record_milk_payment(self, day, liters: float, price_per_liter: float,
                            amount_paid: float = 0, details=None) -> int:
        parsed = L.parse_date(day)
        liters, price_per_liter, amount_paid = float(liters), float(price_per_liter), float(amount_paid)
        if (parsed is None or not all(math.isfinite(value) for value in (liters, price_per_liter, amount_paid))
                or liters <= 0 or price_per_liter < 0 or amount_paid < 0):
            raise ValueError("La date et le volume doivent être valides; prix et montant reçu ne peuvent pas être négatifs.")
        return self.insert("milk_center_payments", {
            "day": parsed.isoformat(), "liters": liters, "price_per_liter": price_per_liter,
            "amount_paid": amount_paid, "details": details,
        })

    def _seed_growth_targets(self) -> None:
        targets = [
            ("C1", 500.0, 90.0, "Holstein calf target"),
            ("C2", 650.0, 150.0, "Early heifer target"),
            ("C3", 700.0, 220.0, "Mid heifer target"),
            ("C4", 750.0, 300.0, "Late heifer target"),
            ("C5", 600.0, 350.0, "Pre-breeding target"),
            ("C6", 450.0, 500.0, "Pre-calving target"),
            ("COW", 300.0, 550.0, "Mature cow target"),
        ]
        self.con.executemany(
            "INSERT OR IGNORE INTO growth_targets(category, min_gmq, target_end_weight_kg, notes) VALUES(?,?,?,?)",
            targets,
        )
        self.con.commit()

    def growth_targets(self) -> list[dict]:
        return [dict(row) for row in self.con.execute("SELECT * FROM growth_targets ORDER BY category")]

    def _seed_inra_requirements(self) -> None:
        """Seed the INRA reference parameters used by the nutrition service.

        Values come from DEFAULT_SETTINGS (maintenance and per-litre requirements for a
        600 kg cow) plus intake-capacity and gestation/growth coefficients. They are stored
        as JSON so an agronomist can adjust them from the UI without a code change.
        """
        from services.ration_planner import DEFAULT_PHASE_RULES
        seed = {
            "maintenance": {
                "ufl": float(DEFAULT_SETTINGS["maint_ufl"]),
                "pdin": float(DEFAULT_SETTINGS["maint_pdin"]),
                "pdie": float(DEFAULT_SETTINGS["maint_pdie"]),
                "p": float(DEFAULT_SETTINGS["maint_p"]),
                "ca": float(DEFAULT_SETTINGS["maint_ca"]),
                "mg": 10.0,
            },
            "per_litre": {
                "ufl": float(DEFAULT_SETTINGS["litre_ufl"]),
                "pdin": float(DEFAULT_SETTINGS["litre_pdin"]),
                "pdie": float(DEFAULT_SETTINGS["litre_pdie"]),
                "p": float(DEFAULT_SETTINGS["litre_p"]),
                "ca": float(DEFAULT_SETTINGS["litre_ca"]),
                "mg": 0.20,
            },
            "gestation": {
                "ufl": 1.5, "pdin": 75.0, "pdie": 60.0, "ca": 8.0, "p": 5.0, "mg": 2.0,
            },
            "intake_per_100kg_bw": {
                "early_lactation": 2.3, "mid_lactation": 2.1, "late_lactation": 2.0, "dry_period": 2.2,
            },
            "intake_per_litre": {
                "early_lactation": 0.45, "mid_lactation": 0.35, "late_lactation": 0.25, "dry_period": 0.0,
            },
            # Coefficients de croissance pour les rations C1-C6 (indicatif INRA, à valider).
            "growth": {
                "ufl_per_kg_gain": 2.8, "pdin_per_kg_gain": 45.0, "pdie_per_kg_gain": 40.0,
                "p_per_kg_gain": 1.0, "ca_per_kg_gain": 8.0, "mg_per_kg_gain": 0.8,
            },
            # Règles de rationnement par phase (section 3 du cahier des charges).
            "phase_rules": DEFAULT_PHASE_RULES,
        }
        self.con.executemany(
            "INSERT OR IGNORE INTO inra_requirements(key_name, value_json) VALUES(?,?)",
            [(key, json.dumps(value, sort_keys=True)) for key, value in seed.items()],
        )
        self.con.commit()

    def inra_requirements(self) -> dict:
        return {
            row["key_name"]: json.loads(row["value_json"])
            for row in self.con.execute("SELECT key_name, value_json FROM inra_requirements")
        }

    def set_inra_requirement(self, key_name: str, value: dict) -> None:
        """Met à jour (ou crée) une référence INRA persistée.

        C'est le chemin d'écriture des règles configurables (ex. ``phase_rules``) :
        l'interface « Paramètres → Règles de ration par phase » y stocke les règles
        modifiées ou ajoutées par l'utilisateur ; le calcul de ration en use ensuite.
        """
        self.con.execute(
            "INSERT INTO inra_requirements(key_name, value_json) VALUES(?,?) "
            "ON CONFLICT(key_name) DO UPDATE SET value_json = excluded.value_json",
            (key_name, json.dumps(value, sort_keys=True, ensure_ascii=False)),
        )
        self.con.commit()

    # -- notifications ----------------------------------------------------
    def add_notification(self, key, category, severity, title, message) -> bool:
        """True si la notification est nouvelle (la clé unique évite les doublons)."""
        cur = self.con.execute(
            "INSERT OR IGNORE INTO notifications(key,created,category,severity,title,message) VALUES(?,?,?,?,?,?)",
            (key, datetime.now().isoformat(timespec="seconds"), category, severity, title, message))
        self.con.commit()
        return cur.rowcount > 0

    def add_alert(self, alert_type: str, message_ar: str, animal_id: int | None = None,
                 severity: str = "info", due_date=None, status: str = "open") -> bool:
        if not alert_type or not message_ar.strip():
            raise ValueError("Le type et le message de l'alerte sont obligatoires.")
        if severity not in {"info", "warning", "critical"}:
            raise ValueError("Niveau de gravité invalide.")
        if status not in {"open", "done", "dismissed"}:
            raise ValueError("Statut d'alerte invalide.")
        payload = {
            "type": alert_type,
            "animal_id": animal_id,
            "message_ar": message_ar.strip(),
            "severity": severity,
            "due_date": L.parse_date(due_date).isoformat() if due_date is not None else None,
            "status": status,
        }
        cur = self.con.execute(
            "INSERT OR IGNORE INTO alerts(type, animal_id, message_ar, severity, due_date, status) "
            "VALUES(:type, :animal_id, :message_ar, :severity, :due_date, :status)",
            payload,
        )
        self.con.commit()
        return cur.rowcount > 0

    def recent_notifications(self, n: int = 20) -> list[dict]:
        cur = self.con.execute("SELECT * FROM notifications ORDER BY created DESC, id DESC LIMIT ?", (n,))
        return [dict(r) for r in cur]

    def unread_count(self) -> int:
        return self.con.execute("SELECT COUNT(*) FROM notifications WHERE is_read=0").fetchone()[0]

    def mark_notifications_read(self) -> None:
        self.con.execute("UPDATE notifications SET is_read=1 WHERE is_read=0")
        self.con.commit()

    def clear_notifications(self) -> int:
        cur = self.con.execute("DELETE FROM notifications")
        self.con.commit()
        return cur.rowcount

    def prune_notifications(self, keep: int = 300) -> None:
        self.con.execute("DELETE FROM notifications WHERE id NOT IN (SELECT id FROM notifications ORDER BY id DESC LIMIT ?)", (keep,))
        self.con.commit()

    def recent_alert_history(self, limit: int = 30, unread_only: bool = False) -> list[dict]:
        sql = "SELECT * FROM alert_history"
        if unread_only:
            sql += " WHERE is_read=0"
        sql += " ORDER BY id DESC LIMIT ?"
        return [dict(r) for r in self.con.execute(sql, (int(limit),))]

    def unread_alert_history_count(self) -> int:
        return int(self.con.execute("SELECT COUNT(*) FROM alert_history WHERE is_read=0").fetchone()[0])

    def mark_alert_history_read(self, alert_id: int | None = None) -> None:
        now_iso = datetime.now().isoformat(timespec="seconds")
        if alert_id is not None:
            self.con.execute(
                "UPDATE alert_history SET is_read=1, read_at=? WHERE id=? AND is_read=0",
                (now_iso, int(alert_id)),
            )
        else:
            self.con.execute(
                "UPDATE alert_history SET is_read=1, read_at=? WHERE is_read=0",
                (now_iso,),
            )
        self.con.commit()

    # -- effectif (phase 10) ---------------------------------------------
    def effectif_for_month(self, month) -> list[dict]:
        """Effectifs saisis pour un mois ``AAAA-MM`` (toutes catégories)."""
        from services.effectif import normalize_month
        key = normalize_month(month)
        return [dict(row) for row in self.con.execute(
            "SELECT * FROM effectif_monthly WHERE month=? ORDER BY category", (key,))]

    def effectif_for_month_or_latest(self, month) -> list[dict]:
        """Effectif du mois, ou du dernier mois connu avant celui-ci."""
        from services.effectif import normalize_month
        key = normalize_month(month)
        row = self.con.execute(
            "SELECT month FROM effectif_monthly WHERE month<=? ORDER BY month DESC LIMIT 1",
            (key,)).fetchone()
        return self.effectif_for_month(row["month"]) if row else []

    def effectif_months(self) -> list[str]:
        return [row[0] for row in self.con.execute(
            "SELECT DISTINCT month FROM effectif_monthly ORDER BY month DESC")]

    def set_effectif(self, month, category, head_count, notes=None) -> int:
        """Crée ou met à jour le couple (mois, catégorie)."""
        from services.effectif import normalize_category, normalize_count, normalize_month
        key = normalize_month(month)
        code = normalize_category(category)
        count = normalize_count(head_count, "effectif")
        try:
            before = self.con.execute(
                "SELECT * FROM effectif_monthly WHERE month=? AND category=?", (key, code)).fetchone()
            self.con.execute(
                "INSERT INTO effectif_monthly(month, category, head_count, notes) VALUES(?,?,?,?) "
                "ON CONFLICT(month, category) DO UPDATE SET "
                "head_count=excluded.head_count, notes=excluded.notes",
                (key, code, count, notes))
            after = self.con.execute(
                "SELECT * FROM effectif_monthly WHERE month=? AND category=?", (key, code)).fetchone()
            self._audit("effectif_monthly", after["id"], "update" if before else "insert",
                        dict(before) if before else None, dict(after))
            self.con.commit()
            return after["id"]
        except Exception:
            self.con.rollback()
            raise

    def delete_effectif(self, row_id: int) -> None:
        self.delete("effectif_monthly", row_id)

    def expected_birth_rows(self, start=None, end=None) -> list[dict]:
        """Naissances prévues, éventuellement bornées par deux dates."""
        if start is not None and end is not None:
            first = L.parse_date(start).isoformat()
            last = L.parse_date(end).isoformat()
            rows = self.con.execute(
                "SELECT * FROM expected_births WHERE date>=? AND date<=? ORDER BY date, id",
                (first, last))
        else:
            rows = self.con.execute("SELECT * FROM expected_births ORDER BY date, id")
        return [dict(row) for row in rows]

    def set_expected_birth(self, day, number_of_births, notes=None) -> int:
        """Crée ou met à jour une date de naissance prévue (nombre explicite)."""
        from services.effectif import normalize_count
        parsed = L.parse_date(day)
        if parsed is None:
            raise ValueError("La date de naissance prévue est obligatoire.")
        count = normalize_count(number_of_births, "nombre de naissances")
        try:
            before = self.con.execute("SELECT * FROM expected_births WHERE date=?",
                                      (parsed.isoformat(),)).fetchone()
            self.con.execute(
                "INSERT INTO expected_births(date, number_of_births, notes) VALUES(?,?,?) "
                "ON CONFLICT(date) DO UPDATE SET number_of_births=excluded.number_of_births, "
                "notes=excluded.notes",
                (parsed.isoformat(), count, notes))
            after = self.con.execute("SELECT * FROM expected_births WHERE date=?",
                                     (parsed.isoformat(),)).fetchone()
            self._audit("expected_births", after["id"], "update" if before else "insert",
                        dict(before) if before else None, dict(after))
            self.con.commit()
            return after["id"]
        except Exception:
            self.con.rollback()
            raise

    def delete_expected_birth(self, row_id: int) -> None:
        self.delete("expected_births", row_id)

    def import_effectif_csv(self, path: str | Path) -> dict:
        """Importe un fichier d'effectif et/ou de naissances prévues (CSV ou Excel).

        Formats : large (``month,C1…COW``), long (``month,category,head_count``),
        naissances (``date,number_of_births``) ou combiné (modèle exporté).
        """
        from services.effectif import parse_effectif_file
        parsed = parse_effectif_file(path)
        if not parsed["effectif"] and not parsed["births"]:
            raise ValueError("Le fichier ne contient aucune ligne exploitable.")
        try:
            self.con.execute("BEGIN")
            for record in parsed["effectif"]:
                before = self.con.execute(
                    "SELECT * FROM effectif_monthly WHERE month=? AND category=?",
                    (record["month"], record["category"])).fetchone()
                self.con.execute(
                    "INSERT INTO effectif_monthly(month, category, head_count, notes) VALUES(?,?,?,?) "
                    "ON CONFLICT(month, category) DO UPDATE SET "
                    "head_count=excluded.head_count, notes=excluded.notes",
                    (record["month"], record["category"], record["head_count"], record["notes"]))
                after = self.con.execute(
                    "SELECT * FROM effectif_monthly WHERE month=? AND category=?",
                    (record["month"], record["category"])).fetchone()
                self._audit("effectif_monthly", after["id"], "update" if before else "insert",
                            dict(before) if before else None, dict(after))
            for record in parsed["births"]:
                before = self.con.execute("SELECT * FROM expected_births WHERE date=?",
                                          (record["date"],)).fetchone()
                self.con.execute(
                    "INSERT INTO expected_births(date, number_of_births, notes) VALUES(?,?,?) "
                    "ON CONFLICT(date) DO UPDATE SET number_of_births=excluded.number_of_births, "
                    "notes=excluded.notes",
                    (record["date"], record["number_of_births"], record["notes"]))
                after = self.con.execute("SELECT * FROM expected_births WHERE date=?",
                                         (record["date"],)).fetchone()
                self._audit("expected_births", after["id"], "update" if before else "insert",
                            dict(before) if before else None, dict(after))
            self.con.commit()
        except Exception:
            self.con.rollback()
            raise
        return {"effectif": len(parsed["effectif"]), "births": len(parsed["births"])}

    def export_effectif_template(self, path: str | Path, language: str = "fr") -> Path:
        """Écrit un modèle d'import (CSV ou Excel) avec en-têtes FR ou AR."""
        from services.effectif import template_headers
        destination = Path(path)
        destination.parent.mkdir(parents=True, exist_ok=True)
        headers = template_headers(language)
        if destination.suffix.lower() in {".xlsx", ".xlsm"}:
            try:
                from backend.core.localization import translated
                sheet_title = translated("Effectif", language)[:31]
            except Exception:
                sheet_title = "Effectif"
            try:
                import openpyxl
                workbook = openpyxl.Workbook()
                sheet = workbook.active
                sheet.title = sheet_title
                sheet.sheet_view.rightToLeft = language == "ar"
                sheet.append(headers)
                workbook.save(destination)
            except ImportError:
                from services._xlsx_fallback import write_xlsx
                write_xlsx(destination, [{"title": sheet_title, "rows": [headers], "rtl": language == "ar"}])
            return destination
        with open(destination, "w", newline="", encoding="utf-8-sig") as target:
            writer = csv.writer(target)
            writer.writerow(headers)
        return destination

    def seed_effectif_from_animals(self, month=None) -> int:
        """Pré-remplit l'effectif d'un mois à partir des animaux enregistrés.

        Action explicite de l'utilisateur : elle remplace les lignes du mois
        pour les sept catégories officielles, sans toucher aux autres mois.
        """
        from services.core import get_category
        from services.effectif import CATEGORY_CODES, month_start, normalize_month
        key = normalize_month(month or date.today())
        snapshot = month_start(key)          # même convention que le moteur : début de mois
        counts = {code: 0 for code in CATEGORY_CODES}
        if self.count("animals"):
            for animal in self.repro_animals():
                code = get_category(animal, snapshot)
                if code in counts:
                    counts[code] += 1
        else:
            counts["COW"] = self.count("cows")
            for row in self.rows("heifers"):
                counts[self._category_for_legacy_record(row.get("birth")) or "C5"] += 1
            counts["C1"] += self.count("calves")
        if not any(counts.values()):
            return 0
        try:
            self.con.execute("BEGIN")
            for code in CATEGORY_CODES:
                before = self.con.execute(
                    "SELECT * FROM effectif_monthly WHERE month=? AND category=?", (key, code)).fetchone()
                self.con.execute(
                    "INSERT INTO effectif_monthly(month, category, head_count, notes) VALUES(?,?,?,?) "
                    "ON CONFLICT(month, category) DO UPDATE SET head_count=excluded.head_count",
                    (key, code, counts[code], None))
                after = self.con.execute(
                    "SELECT * FROM effectif_monthly WHERE month=? AND category=?", (key, code)).fetchone()
                self._audit("effectif_monthly", after["id"], "update" if before else "insert",
                            dict(before) if before else None, dict(after))
            self.con.commit()
        except Exception:
            self.con.rollback()
            raise
        return len(CATEGORY_CODES)

    def expected_calving_suggestions(self, today=None) -> list[dict]:
        """Dates de vêlage prévues (suggestions, sans hypothèse de nombre de veaux)."""
        from services.effectif import expected_calving_suggestions
        return expected_calving_suggestions(self.repro_animals(), today or date.today())

    # -- paramètres -------------------------------------------------------
    def settings(self) -> dict:
        cfg = dict(DEFAULT_SETTINGS)
        for r in self.con.execute("SELECT key,value FROM settings"):
            default = DEFAULT_SETTINGS.get(r["key"])
            try:
                cfg[r["key"]] = type(default)(float(r["value"])) if isinstance(default, (int, float)) else r["value"]
            except (TypeError, ValueError):
                pass
        return cfg

    def set_setting(self, key: str, value) -> None:
        self.con.execute("INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                         (key, str(value)))
        self.con.commit()

    def backup(self, dest: str | Path) -> None:
        destination = Path(dest)
        if destination.resolve() == self.path.resolve():
            raise ValueError("Le fichier de sauvegarde ne peut pas remplacer la base active.")
        destination.parent.mkdir(parents=True, exist_ok=True)
        self.con.commit()
        target = sqlite3.connect(destination)
        try:
            self.con.backup(target)
        finally:
            target.close()

    def restore_from_bytes(self, payload: bytes) -> dict:
        from services.farm_expansion import validate_and_restore_sqlite
        return validate_and_restore_sqlite(self, payload)

    # -- fodder stock planning (3.0) --------------------------------------
    def _apply_fodder_migration(self) -> None:
        """Create fodder planning tables and seed reference feeds/rations/settings if empty."""
        self.con.executescript("""
            CREATE TABLE IF NOT EXISTS fodder_settings(
              id INTEGER PRIMARY KEY CHECK(id=1),
              data TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS fodder_cow_groups(
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              label TEXT NOT NULL,
              count REAL NOT NULL DEFAULT 1,
              last_calving TEXT,
              ai_date TEXT,
              sort_order INTEGER NOT NULL DEFAULT 0
            );
            CREATE TABLE IF NOT EXISTS fodder_calves(
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              label TEXT NOT NULL,
              birth_date TEXT,
              count REAL NOT NULL DEFAULT 1,
              sex TEXT NOT NULL DEFAULT 'M',
              measured_weight REAL,
              sort_order INTEGER NOT NULL DEFAULT 0
            );
            CREATE TABLE IF NOT EXISTS fodder_feeds(
              idx INTEGER PRIMARY KEY,
              name TEXT NOT NULL,
              name_ar TEXT,
              name_fr TEXT,
              unit TEXT NOT NULL,
              kg_per_unit REAL NOT NULL,
              price_per_kg REAL NOT NULL DEFAULT 0,
              stock_units REAL NOT NULL DEFAULT 0,
              dry_matter_pct REAL NOT NULL DEFAULT 88,
              actual_consumed_units REAL NOT NULL DEFAULT 0
            );
            CREATE TABLE IF NOT EXISTS fodder_rations(
              phase_idx INTEGER NOT NULL,
              feed_idx INTEGER NOT NULL,
              kg_per_head_day REAL NOT NULL DEFAULT 0,
              days_limit REAL,
              PRIMARY KEY(phase_idx, feed_idx)
            );
            CREATE TABLE IF NOT EXISTS fodder_plots(
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              label TEXT NOT NULL,
              crop_feed_idx INTEGER NOT NULL DEFAULT 3,
              area_ha REAL NOT NULL DEFAULT 0,
              sowing_date TEXT,
              harvest_date TEXT,
              yield_fresh_t_ha REAL NOT NULL DEFAULT 0,
              yield_dm_t_ha REAL NOT NULL DEFAULT 0,
              storage_loss_pct REAL NOT NULL DEFAULT 10
            );
            CREATE TABLE IF NOT EXISTS fodder_suppliers(
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              name TEXT NOT NULL,
              phone TEXT,
              payment_term_days INTEGER NOT NULL DEFAULT 30,
              note TEXT
            );
            CREATE TABLE IF NOT EXISTS fodder_supply_lines(
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              supplier_id INTEGER NOT NULL,
              feed_idx INTEGER NOT NULL,
              share_pct REAL NOT NULL DEFAULT 100,
              agreed_price_per_kg REAL NOT NULL DEFAULT 0,
              delivered_units REAL NOT NULL DEFAULT 0,
              delivery_date TEXT,
              paid_amount REAL NOT NULL DEFAULT 0
            );
            CREATE TABLE IF NOT EXISTS fodder_dismissed_alerts(
              alert_key TEXT PRIMARY KEY,
              dismissed_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
        """)
        # Lien parcelle -> entrepôt central (export de récolte, consolidation 3.0)
        self._ensure_column("fodder_plots", "exported_to_warehouse", "INTEGER NOT NULL DEFAULT 0")
        self._ensure_column("fodder_plots", "warehouse_item_id", "INTEGER")
        self._seed_fodder_defaults()

    def _seed_fodder_defaults(self, force: bool = False) -> None:
        from services import fodder_engine as fe
        if force or self.con.execute("SELECT COUNT(*) FROM fodder_settings").fetchone()[0] == 0:
            self.con.execute(
                "INSERT INTO fodder_settings(id, data) VALUES(1, ?) "
                "ON CONFLICT(id) DO UPDATE SET data=excluded.data",
                (json.dumps(fe.default_settings(), ensure_ascii=False),),
            )
        if force or self.con.execute("SELECT COUNT(*) FROM fodder_feeds").fetchone()[0] == 0:
            if force:
                self.con.execute("DELETE FROM fodder_feeds")
            self.con.executemany(
                "INSERT INTO fodder_feeds(idx, name, name_ar, name_fr, unit, kg_per_unit, price_per_kg, stock_units, dry_matter_pct, actual_consumed_units) "
                "VALUES(:idx, :name, :name_ar, :name_fr, :unit, :kg_per_unit, :price_per_kg, :stock_units, :dry_matter_pct, :actual_consumed_units)",
                fe.DEFAULT_FEEDS,
            )
        if force or self.con.execute("SELECT COUNT(*) FROM fodder_rations").fetchone()[0] == 0:
            if force:
                self.con.execute("DELETE FROM fodder_rations")
            rations = fe.default_rations()
            limits = fe.DEFAULT_LIMITS
            rows = []
            for p_idx, feed_vals in enumerate(rations):
                lim_map = limits.get(p_idx) or {}
                for f_idx, kg_val in enumerate(feed_vals):
                    lim = lim_map.get(f_idx)
                    if kg_val != 0 or lim is not None:
                        rows.append((p_idx, f_idx, float(kg_val), float(lim) if lim is not None else None))
            self.con.executemany(
                "INSERT INTO fodder_rations(phase_idx, feed_idx, kg_per_head_day, days_limit) VALUES(?,?,?,?)",
                rows,
            )

    def fodder_get_state(self) -> dict:
        from services import fodder_engine as fe
        defaults = fe.default_settings()
        row = self.con.execute("SELECT data FROM fodder_settings WHERE id=1").fetchone()
        settings = dict(defaults)
        if row and row["data"]:
            try:
                loaded = json.loads(row["data"])
                if isinstance(loaded, dict):
                    settings.update(loaded)
            except (json.JSONDecodeError, TypeError):
                pass
        # Always normalize 6-element arrays
        for arr_key in ("calf_gmq_target_g", "calf_sale_price_per_kg"):
            val = settings.get(arr_key)
            if not isinstance(val, list) or len(val) != 6:
                settings[arr_key] = list(defaults[arr_key])

        feeds = [dict(r) for r in self.con.execute("SELECT * FROM fodder_feeds ORDER BY idx")]
        # Le stock et le coût unitaire vivent dans l'entrepôt central
        # (warehouse_items, marque de lot « fodder-migration-<idx> ») : on les
        # réinjecte dans l'état pour que le moteur planifie sur le stock réel,
        # pas sur le stock legacy (zéroé après migration).
        wh_by_idx: dict[int, dict] = {}
        for r in self.con.execute(
            "SELECT batch_id, quantity, unit_cost FROM warehouse_items WHERE batch_id LIKE 'fodder-migration-%'"
        ):
            b = dict(r)
            marker = str(b.get("batch_id") or "")
            if marker.startswith("fodder-migration-"):
                try:
                    wh_by_idx[int(marker[len("fodder-migration-"):])] = b
                except ValueError:
                    continue
        for f in feeds:
            wh = wh_by_idx.get(int(f["idx"]))
            if not wh:
                continue
            kg = float(wh.get("quantity") or 0.0)
            kgu = float(f.get("kg_per_unit") or 0.0)
            f["warehouse_stock_kg"] = kg
            f["stock_units"] = round(kg / kgu, 6) if kgu > 0 else 0.0
            uc = float(wh.get("unit_cost") or 0.0)
            f["warehouse_unit_cost"] = uc
            if uc > 0:
                f["price_per_kg"] = uc
        n_f = len(feeds)
        rations = [[0.0] * n_f for _ in range(9)]
        limits: dict[int, dict[int, float]] = {}
        for r in self.con.execute("SELECT phase_idx, feed_idx, kg_per_head_day, days_limit FROM fodder_rations"):
            p_i, f_i = int(r["phase_idx"]), int(r["feed_idx"])
            if 0 <= p_i < 9 and 0 <= f_i < n_f:
                rations[p_i][f_i] = float(r["kg_per_head_day"] or 0.0)
                if r["days_limit"] is not None:
                    limits.setdefault(p_i, {})[f_i] = float(r["days_limit"])

        cows = [dict(r) for r in self.con.execute("SELECT * FROM fodder_cow_groups ORDER BY sort_order, id")]
        calves = [dict(r) for r in self.con.execute("SELECT * FROM fodder_calves ORDER BY sort_order, id")]
        plots = [dict(r) for r in self.con.execute("SELECT * FROM fodder_plots ORDER BY id")]
        suppliers = [dict(r) for r in self.con.execute("SELECT * FROM fodder_suppliers ORDER BY id")]
        supply_lines = [dict(r) for r in self.con.execute("SELECT * FROM fodder_supply_lines ORDER BY id")]
        dismissed = [r["alert_key"] for r in self.con.execute("SELECT alert_key FROM fodder_dismissed_alerts ORDER BY dismissed_at, alert_key")]
        return {
            "settings": settings,
            "feeds": feeds,
            "rations": rations,
            "limits": limits,
            "cows": cows,
            "calves": calves,
            "plots": plots,
            "suppliers": suppliers,
            "supply_lines": supply_lines,
            "dismissed_alerts": dismissed,
        }

    def fodder_save_settings(self, updates: dict) -> dict:
        from services import fodder_engine as fe
        cur = self.fodder_get_state()["settings"]
        defaults = fe.default_settings()
        for k, v in (updates or {}).items():
            if k not in defaults:
                continue
            if k in ("calf_gmq_target_g", "calf_sale_price_per_kg"):
                if isinstance(v, list) and len(v) == 6:
                    cur[k] = [float(x or 0) for x in v]
            elif k in ("ref_date", "actual_period_start", "actual_period_end"):
                cur[k] = str(v or "")
            elif k in ("horizon_days", "gestation", "dry_days", "high_lactation_days", "cycle_days", "forecast_births", "alert_days", "sale_alert_days", "weaning_age_days"):
                cur[k] = int(float(v)) if v not in (None, "") else defaults[k]
            else:
                cur[k] = float(v) if v not in (None, "") else 0.0
        self.con.execute(
            "INSERT INTO fodder_settings(id, data) VALUES(1, ?) "
            "ON CONFLICT(id) DO UPDATE SET data=excluded.data",
            (json.dumps(cur, ensure_ascii=False),),
        )
        self.con.commit()
        return cur

    def fodder_save_cow_group(self, payload: dict) -> int:
        gid = payload.get("id")
        label = str(payload.get("label") or "").strip() or "V"
        count = max(0.0, float(payload.get("count") if payload.get("count") not in (None, "") else 1.0))
        last_calving = str(payload.get("last_calving") or "").strip() or None
        ai_date = str(payload.get("ai_date") or "").strip() or None
        sort_order = int(payload.get("sort_order") or 0)
        if gid:
            self.con.execute(
                "UPDATE fodder_cow_groups SET label=?, count=?, last_calving=?, ai_date=?, sort_order=? WHERE id=?",
                (label, count, last_calving, ai_date, sort_order, int(gid)),
            )
            self.con.commit()
            return int(gid)
        cur = self.con.execute(
            "INSERT INTO fodder_cow_groups(label, count, last_calving, ai_date, sort_order) VALUES(?,?,?,?,?)",
            (label, count, last_calving, ai_date, sort_order),
        )
        self.con.commit()
        return int(cur.lastrowid)

    def fodder_delete_cow_group(self, gid: int) -> None:
        self.con.execute("DELETE FROM fodder_cow_groups WHERE id=?", (int(gid),))
        self.con.commit()

    def fodder_clear_cows(self) -> None:
        self.con.execute("DELETE FROM fodder_cow_groups")
        self.con.commit()

    def fodder_import_cows(self, rows: list[dict], replace: bool = False) -> int:
        if replace:
            self.con.execute("DELETE FROM fodder_cow_groups")
        n = 0
        for r in rows:
            label = str(r.get("label") or "").strip() or f"V{n + 1}"
            count = max(0.0, float(r.get("count") if r.get("count") not in (None, "") else 1.0))
            last_calving = str(r.get("last_calving") or "").strip() or None
            ai_date = str(r.get("ai_date") or "").strip() or None
            self.con.execute(
                "INSERT INTO fodder_cow_groups(label, count, last_calving, ai_date, sort_order) VALUES(?,?,?,?,?)",
                (label, count, last_calving, ai_date, n),
            )
            n += 1
        self.con.commit()
        return n

    def fodder_save_calf(self, payload: dict) -> int:
        cid = payload.get("id")
        lang = self.settings().get("language", "fr")
        default_lbl = "Lot" if lang == "fr" else "دفعة"
        label = str(payload.get("label") or "").strip() or default_lbl
        birth_date = str(payload.get("birth_date") or "").strip() or None
        count = max(0.0, float(payload.get("count") if payload.get("count") not in (None, "") else 1.0))
        sex = "F" if str(payload.get("sex") or "M").upper().startswith("F") else "M"
        mw = payload.get("measured_weight")
        measured_weight = float(mw) if mw not in (None, "") and float(mw) > 0 else None
        sort_order = int(payload.get("sort_order") or 0)
        if cid:
            self.con.execute(
                "UPDATE fodder_calves SET label=?, birth_date=?, count=?, sex=?, measured_weight=?, sort_order=? WHERE id=?",
                (label, birth_date, count, sex, measured_weight, sort_order, int(cid)),
            )
            self.con.commit()
            return int(cid)
        cur = self.con.execute(
            "INSERT INTO fodder_calves(label, birth_date, count, sex, measured_weight, sort_order) VALUES(?,?,?,?,?,?)",
            (label, birth_date, count, sex, measured_weight, sort_order),
        )
        self.con.commit()
        return int(cur.lastrowid)

    def fodder_delete_calf(self, cid: int) -> None:
        self.con.execute("DELETE FROM fodder_calves WHERE id=?", (int(cid),))
        self.con.commit()

    def fodder_clear_calves(self) -> None:
        self.con.execute("DELETE FROM fodder_calves")
        self.con.commit()

    def fodder_import_calves(self, rows: list[dict], replace: bool = False) -> int:
        if replace:
            self.con.execute("DELETE FROM fodder_calves")
        lang = self.settings().get("language", "fr")
        prefix = "Lot" if lang == "fr" else "دفعة"
        n = 0
        for r in rows:
            label = str(r.get("label") or "").strip() or f"{prefix} {n + 1}"
            birth_date = str(r.get("birth_date") or "").strip() or None
            count = max(0.0, float(r.get("count") if r.get("count") not in (None, "") else 1.0))
            sex = "F" if str(r.get("sex") or "M").upper().startswith("F") else "M"
            mw = r.get("measured_weight")
            measured_weight = float(mw) if mw not in (None, "") and float(mw) > 0 else None
            self.con.execute(
                "INSERT INTO fodder_calves(label, birth_date, count, sex, measured_weight, sort_order) VALUES(?,?,?,?,?,?)",
                (label, birth_date, count, sex, measured_weight, n),
            )
            n += 1
        self.con.commit()
        return n

    def fodder_save_feed(self, payload: dict) -> int:
        idx = int(payload["idx"])
        existing = self.con.execute("SELECT * FROM fodder_feeds WHERE idx=?", (idx,)).fetchone()
        if not existing:
            raise ValueError("Feed introuvable.")
        unit = str(payload.get("unit") if payload.get("unit") is not None else existing["unit"]).strip() or existing["unit"]
        kg_per_unit = max(0.01, float(payload.get("kg_per_unit") if payload.get("kg_per_unit") not in (None, "") else existing["kg_per_unit"]))
        price_per_kg = max(0.0, float(payload.get("price_per_kg") if payload.get("price_per_kg") not in (None, "") else existing["price_per_kg"]))
        # Le stock vit désormais dans l'entrepôt central (warehouse_items) : les
        # modifications de stock_units envoyées depuis le stockage animal sont
        # ignorées — toute variation de stock passe par l'entrepôt (ajustements).
        dry_matter_pct = max(0.0, min(100.0, float(payload.get("dry_matter_pct") if payload.get("dry_matter_pct") not in (None, "") else existing["dry_matter_pct"])))
        actual_consumed_units = max(0.0, float(payload.get("actual_consumed_units") if payload.get("actual_consumed_units") not in (None, "") else existing["actual_consumed_units"]))
        self.con.execute(
            "UPDATE fodder_feeds SET unit=?, kg_per_unit=?, price_per_kg=?, dry_matter_pct=?, actual_consumed_units=? WHERE idx=?",
            (unit, kg_per_unit, price_per_kg, dry_matter_pct, actual_consumed_units, idx),
        )
        # Le coût unitaire vit dans l'entrepôt : on propage le prix du catalogue
        # sur l'article lié (marque « fodder-migration-<idx> ») seulement si son
        # coût est encore inconnu (0) — un prix d'entrepôt explicite fait foi.
        if price_per_kg > 0:
            self.con.execute(
                "UPDATE warehouse_items SET unit_cost=? WHERE batch_id=? AND unit_cost=0",
                (price_per_kg, f"fodder-migration-{idx}"),
            )
        self.con.commit()
        self.sync_fodder_feeds_to_ration()
        return idx

    def fodder_save_ration(self, phase_idx: int, feed_idx: int, kg_per_head_day: float, days_limit: float | None = None, update_limit: bool = False) -> None:
        p_i, f_i = int(phase_idx), int(feed_idx)
        if not (0 <= p_i < 9):
            raise ValueError("Phase invalide.")
        qty = max(0.0, float(kg_per_head_day or 0.0))
        existing = self.con.execute(
            "SELECT days_limit FROM fodder_rations WHERE phase_idx=? AND feed_idx=?",
            (p_i, f_i),
        ).fetchone()
        lim = (float(days_limit) if days_limit not in (None, "") else None) if update_limit else (existing["days_limit"] if existing else None)
        self.con.execute(
            "INSERT INTO fodder_rations(phase_idx, feed_idx, kg_per_head_day, days_limit) VALUES(?,?,?,?) "
            "ON CONFLICT(phase_idx, feed_idx) DO UPDATE SET kg_per_head_day=excluded.kg_per_head_day, days_limit=excluded.days_limit",
            (p_i, f_i, qty, lim),
        )
        self.con.commit()
        self._emit_write_hook("fodder_rations")

    def fodder_save_plot(self, payload: dict) -> int:
        pid = payload.get("id")
        lang = self.settings().get("language", "fr")
        default_lbl = "Nouvelle parcelle" if lang == "fr" else "قطعة جديدة"
        label = str(payload.get("label") or "").strip() or default_lbl
        crop_feed_idx = int(payload.get("crop_feed_idx") if payload.get("crop_feed_idx") not in (None, "") else 3)
        area_ha = max(0.0, float(payload.get("area_ha") or 0.0))
        sowing_date = str(payload.get("sowing_date") or "").strip() or None
        harvest_date = str(payload.get("harvest_date") or "").strip() or None
        yield_fresh = max(0.0, float(payload.get("yield_fresh_t_ha") or 0.0))
        yield_dm = max(0.0, float(payload.get("yield_dm_t_ha") or 0.0))
        loss = max(0.0, min(100.0, float(payload.get("storage_loss_pct") if payload.get("storage_loss_pct") not in (None, "") else 10.0)))
        if pid:
            self.con.execute(
                "UPDATE fodder_plots SET label=?, crop_feed_idx=?, area_ha=?, sowing_date=?, harvest_date=?, yield_fresh_t_ha=?, yield_dm_t_ha=?, storage_loss_pct=? WHERE id=?",
                (label, crop_feed_idx, area_ha, sowing_date, harvest_date, yield_fresh, yield_dm, loss, int(pid)),
            )
            self.con.commit()
            return int(pid)
        cur = self.con.execute(
            "INSERT INTO fodder_plots(label, crop_feed_idx, area_ha, sowing_date, harvest_date, yield_fresh_t_ha, yield_dm_t_ha, storage_loss_pct) VALUES(?,?,?,?,?,?,?,?)",
            (label, crop_feed_idx, area_ha, sowing_date, harvest_date, yield_fresh, yield_dm, loss),
        )
        self.con.commit()
        return int(cur.lastrowid)

    def fodder_delete_plot(self, pid: int) -> None:
        self.con.execute("DELETE FROM fodder_plots WHERE id=?", (int(pid),))
        self.con.commit()

    def fodder_save_supplier(self, payload: dict) -> int:
        sid = payload.get("id")
        lang = self.settings().get("language", "fr")
        default_name = "Nouveau fournisseur" if lang == "fr" else "مورد جديد"
        name = str(payload.get("name") or "").strip() or default_name
        phone = str(payload.get("phone") or "").strip()
        term = max(0, int(float(payload.get("payment_term_days") if payload.get("payment_term_days") not in (None, "") else 30)))
        note = str(payload.get("note") or "").strip()
        if sid:
            self.con.execute(
                "UPDATE fodder_suppliers SET name=?, phone=?, payment_term_days=?, note=? WHERE id=?",
                (name, phone, term, note, int(sid)),
            )
            self.con.commit()
            return int(sid)
        cur = self.con.execute(
            "INSERT INTO fodder_suppliers(name, phone, payment_term_days, note) VALUES(?,?,?,?)",
            (name, phone, term, note),
        )
        self.con.commit()
        return int(cur.lastrowid)

    def fodder_delete_supplier(self, sid: int) -> None:
        self.con.execute("DELETE FROM fodder_supply_lines WHERE supplier_id=?", (int(sid),))
        self.con.execute("DELETE FROM fodder_suppliers WHERE id=?", (int(sid),))
        self.con.commit()

    def fodder_save_supply_line(self, payload: dict) -> int:
        lid = payload.get("id")
        supplier_id = int(payload["supplier_id"])
        feed_idx = int(payload["feed_idx"])
        share_pct = max(0.0, min(100.0, float(payload.get("share_pct") if payload.get("share_pct") not in (None, "") else 100.0)))
        agreed_price = max(0.0, float(payload.get("agreed_price_per_kg") or 0.0))
        delivered_units = max(0.0, float(payload.get("delivered_units") or 0.0))
        delivery_date = str(payload.get("delivery_date") or "").strip() or None
        paid_amount = max(0.0, float(payload.get("paid_amount") or 0.0))
        if lid:
            self.con.execute(
                "UPDATE fodder_supply_lines SET supplier_id=?, feed_idx=?, share_pct=?, agreed_price_per_kg=?, delivered_units=?, delivery_date=?, paid_amount=? WHERE id=?",
                (supplier_id, feed_idx, share_pct, agreed_price, delivered_units, delivery_date, paid_amount, int(lid)),
            )
            self.con.commit()
            return int(lid)
        cur = self.con.execute(
            "INSERT INTO fodder_supply_lines(supplier_id, feed_idx, share_pct, agreed_price_per_kg, delivered_units, delivery_date, paid_amount) VALUES(?,?,?,?,?,?,?)",
            (supplier_id, feed_idx, share_pct, agreed_price, delivered_units, delivery_date, paid_amount),
        )
        self.con.commit()
        return int(cur.lastrowid)

    def fodder_delete_supply_line(self, lid: int) -> None:
        self.con.execute("DELETE FROM fodder_supply_lines WHERE id=?", (int(lid),))
        self.con.commit()

    def fodder_dismiss_alert(self, key: str) -> None:
        self.con.execute(
            "INSERT OR IGNORE INTO fodder_dismissed_alerts(alert_key) VALUES(?)",
            (str(key),),
        )
        self.con.commit()

    def fodder_restore_alerts(self) -> None:
        self.con.execute("DELETE FROM fodder_dismissed_alerts")
        self.con.commit()

    def fodder_seed_demo(self, lang: str | None = None) -> dict:
        from services import fodder_engine as fe
        eff_lang = lang if lang in ("fr", "ar") else self.settings().get("language", "fr")
        demo = fe.demo_seed(lang=eff_lang)
        self.con.execute("DELETE FROM fodder_cow_groups")
        self.con.execute("DELETE FROM fodder_calves")
        self.con.execute("DELETE FROM fodder_plots")
        self.con.execute("DELETE FROM fodder_supply_lines")
        self.con.execute("DELETE FROM fodder_suppliers")
        self.con.execute("DELETE FROM fodder_dismissed_alerts")
        for idx, c in enumerate(demo["cows"]):
            self.con.execute(
                "INSERT INTO fodder_cow_groups(label, count, last_calving, ai_date, sort_order) VALUES(?,?,?,?,?)",
                (c["label"], c["count"], c["last_calving"], c["ai_date"], idx),
            )
        for idx, c in enumerate(demo["calves"]):
            self.con.execute(
                "INSERT INTO fodder_calves(label, birth_date, count, sex, measured_weight, sort_order) VALUES(?,?,?,?,?,?)",
                (c["label"], c["birth_date"], c["count"], c["sex"], c["measured_weight"], idx),
            )
        for p in demo["plots"]:
            self.con.execute(
                "INSERT INTO fodder_plots(label, crop_feed_idx, area_ha, sowing_date, harvest_date, yield_fresh_t_ha, yield_dm_t_ha, storage_loss_pct) VALUES(?,?,?,?,?,?,?,?)",
                (p["label"], p["crop_feed_idx"], p["area_ha"], p["sowing_date"], p["harvest_date"], p["yield_fresh_t_ha"], p["yield_dm_t_ha"], p["storage_loss_pct"]),
            )
        sup_id_map: dict[int, int] = {}
        for s in demo["suppliers"]:
            cur = self.con.execute(
                "INSERT INTO fodder_suppliers(name, phone, payment_term_days, note) VALUES(?,?,?,?)",
                (s["name"], s["phone"], s["payment_term_days"], s["note"]),
            )
            sup_id_map[int(s["id"])] = int(cur.lastrowid)
        for ln in demo["supply_lines"]:
            real_sid = sup_id_map.get(int(ln["supplier_id"]))
            if real_sid:
                self.con.execute(
                    "INSERT INTO fodder_supply_lines(supplier_id, feed_idx, share_pct, agreed_price_per_kg, delivered_units, delivery_date, paid_amount) VALUES(?,?,?,?,?,?,?)",
                    (real_sid, ln["feed_idx"], ln["share_pct"], ln["agreed_price_per_kg"], ln["delivered_units"], ln["delivery_date"] or None, ln["paid_amount"]),
                )
        self.con.commit()
        return {"cows": len(demo["cows"]), "calves": len(demo["calves"]), "plots": len(demo["plots"]), "suppliers": len(demo["suppliers"])}

    def fodder_seed_from_herd(self) -> dict:
        """Populate fodder cows and calves/heifers cohorts from real DB herd tables."""
        self.con.execute("DELETE FROM fodder_cow_groups")
        self.con.execute("DELETE FROM fodder_calves")
        cow_count = 0
        calf_count = 0
        for row in self.rows("cows", "number"):
            ias = [row.get(f"ia{i}") for i in range(1, 8) if row.get(f"ia{i}")]
            ai = row.get("iaf") or (ias[-1] if ias else None)
            self.con.execute(
                "INSERT INTO fodder_cow_groups(label, count, last_calving, ai_date, sort_order) VALUES(?,?,?,?,?)",
                (row["number"], 1.0, row.get("last_calving") or None, ai or None, cow_count),
            )
            cow_count += 1
        # Map latest recorded weights for calves/heifers if any
        latest_w: dict[tuple[str, int], float] = {}
        for w in self.con.execute("SELECT animal_type, animal_id, weight FROM weights ORDER BY day ASC, id ASC"):
            if w["animal_type"] and w["animal_id"] is not None:
                latest_w[(str(w["animal_type"]), int(w["animal_id"]))] = float(w["weight"])
        for row in self.rows("heifers", "number"):
            ias = [row.get(f"ia{i}") for i in range(1, 6) if row.get(f"ia{i}")]
            ai = row.get("iaf") or (ias[-1] if ias else None)
            if ai:
                # Inseminated heifer: enters dry-off 60d before calving and forecasts calf
                self.con.execute(
                    "INSERT INTO fodder_cow_groups(label, count, last_calving, ai_date, sort_order) VALUES(?,?,?,?,?)",
                    (row["number"], 1.0, None, ai, cow_count),
                )
                cow_count += 1
            elif row.get("birth"):
                mw = latest_w.get(("heifer", int(row["id"])))
                self.con.execute(
                    "INSERT INTO fodder_calves(label, birth_date, count, sex, measured_weight, sort_order) VALUES(?,?,?,?,?,?)",
                    (row["number"], row["birth"], 1.0, "F", mw, calf_count),
                )
                calf_count += 1
        for row in self.rows("calves", "number"):
            sex = "F" if str(row.get("sex") or "").lower().startswith("f") else "M"
            mw = latest_w.get(("calf", int(row["id"])))
            self.con.execute(
                "INSERT INTO fodder_calves(label, birth_date, count, sex, measured_weight, sort_order) VALUES(?,?,?,?,?,?)",
                (row["number"], row.get("birth") or None, 1.0, sex, mw, calf_count),
            )
            calf_count += 1
        self.con.commit()
        return {"cows": cow_count, "calves": calf_count}

    def fodder_reset_defaults(self) -> None:
        self._seed_fodder_defaults(force=True)
        self.con.execute("DELETE FROM fodder_dismissed_alerts")
        self.con.commit()
        self.sync_fodder_feeds_to_ration()

    def sync_fodder_feeds_to_ration(self) -> None:
        """Synchronize feeds from fodder stock (`fodder_feeds`) into `feeds` with INRA nutrient profiles."""
        from services import fodder_engine as fe
        self._seed_fodder_defaults(force=False)
        ff_rows = [dict(r) for r in self.con.execute("SELECT * FROM fodder_feeds ORDER BY idx")]
        existing = [dict(r) for r in self.con.execute("SELECT * FROM feeds ORDER BY id")]
        by_fidx = {int(r["fodder_idx"]): r for r in existing if r.get("fodder_idx") is not None}
        by_name = {str(r.get("name") or "").strip(): r for r in existing}
        nut_keys = ("uel", "ufl", "pdin", "pdie", "p", "ca", "cb")

        for ff in ff_rows:
            idx = int(ff["idx"])
            nut = fe.FODDER_NUTRIENTS.get(idx, {})
            ms_val = float(ff.get("dry_matter_pct") or 88.0)
            price_val = float(ff.get("price_per_kg") or 0.0)
            row = by_fidx.get(idx) or by_name.get(str(ff.get("name") or "").strip())
            if row is not None:
                has_nutrients = any(float(row.get(k) or 0.0) != 0.0 for k in ("ufl", "pdin", "pdie", "p", "ca", "cb"))
                fields: dict[str, Any] = {
                    "fodder_idx": idx,
                    "name": ff["name"],
                    "name_ar": ff.get("name_ar") or ff["name"],
                    "name_fr": ff.get("name_fr") or ff["name"],
                    "ms": ms_val,
                    "dm_pct": ms_val,
                    "price": price_val,
                    "price_per_kg": price_val,
                }
                if not has_nutrients and nut:
                    for k in nut_keys:
                        fields[k] = float(nut.get(k, 0.0))
                cols = ", ".join(f"{k}=?" for k in fields)
                self.con.execute(
                    f"UPDATE feeds SET {cols} WHERE id=?",
                    (*fields.values(), row["id"]),
                )
            else:
                self.con.execute(
                    "INSERT INTO feeds(fodder_idx, name, name_ar, name_fr, ms, dm_pct, uel, ufl, pdin, pdie, p, ca, cb, price, price_per_kg, qty) "
                    "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,0)",
                    (
                        idx,
                        ff["name"],
                        ff.get("name_ar") or ff["name"],
                        ff.get("name_fr") or ff["name"],
                        ms_val,
                        ms_val,
                        float(nut.get("uel", 0.0)),
                        float(nut.get("ufl", 0.0)),
                        float(nut.get("pdin", 0.0)),
                        float(nut.get("pdie", 0.0)),
                        float(nut.get("p", 0.0)),
                        float(nut.get("ca", 0.0)),
                        float(nut.get("cb", 0.0)),
                        price_val,
                        price_val,
                    ),
                )
        self.con.commit()
        self._backfill_feed_categories()

    def ensure_default_cow_groups(self) -> None:
        """Seed starter dairy cow groups when `cow_groups` is empty so ration optimization works out of the box."""
        if self.con.execute("SELECT COUNT(*) FROM cow_groups").fetchone()[0] > 0:
            self.sync_group_pens()
            return
        is_ar = self.settings().get("language", "fr") == "ar"
        groups = [
            ("إنتاج عالٍ (30 لتر)" if is_ar else "Haute production (30 L)", 650.0, 30.0, 18.0, 25.0,
             "early_lactation"),
            ("إنتاج متوسط (20 لتر)" if is_ar else "Production moyenne (20 L)", 600.0, 20.0, 15.0, 22.0,
             "mid_lactation"),
            ("أبقار جافة (0 لتر)" if is_ar else "Vaches taries (0 L)", 620.0, 0.0, 10.0, 15.0,
             "dry_period"),
        ]
        self.con.executemany(
            "INSERT OR IGNORE INTO cow_groups(name, weight, milk_target, intake_min, intake_max, physio_state) "
            "VALUES(?,?,?,?,?,?)",
            groups,
        )
        self.con.commit()
        self.sync_group_pens()

    # -- compagnon mobile & appairage sécurisé ----------------------------
    @staticmethod
    def _utc_now() -> datetime:
        return datetime.now(timezone.utc)

    @staticmethod
    def _hash_token(raw_token: str) -> str:
        return hashlib.sha256(str(raw_token or "").encode("utf-8")).hexdigest()

    @staticmethod
    def _hash_api_key(raw_key: str) -> str:
        return hashlib.sha256(str(raw_key or "").encode("utf-8")).hexdigest()

    @staticmethod
    def _hash_access_password(password: str) -> str:
        salt = secrets.token_bytes(16)
        digest = hashlib.scrypt(
            str(password).encode("utf-8"),
            salt=salt,
            n=2**14,
            r=8,
            p=1,
            dklen=32,
        )
        return f"scrypt${salt.hex()}${digest.hex()}"

    def set_mobile_access_password(self, password: str) -> None:
        pwd = str(password or "").strip()
        with self._lock:
            if not pwd:
                self.set_setting("mobile_access_password_hash", "")
                return
            if len(pwd) < 4:
                raise ValueError("Le mot de passe d'accès mobile doit contenir au moins 4 caractères.")
            self.set_setting("mobile_access_password_hash", self._hash_access_password(pwd))

    def has_mobile_access_password(self) -> bool:
        with self._lock:
            stored = str(self.settings().get("mobile_access_password_hash") or "").strip()
            return stored.startswith("scrypt$")

    def verify_mobile_access_password(self, password: str) -> bool:
        pwd = str(password or "")
        if not pwd:
            return False
        with self._lock:
            stored = str(self.settings().get("mobile_access_password_hash") or "").strip()
        parts = stored.split("$")
        if len(parts) != 3 or parts[0] != "scrypt":
            return False
        try:
            salt = bytes.fromhex(parts[1])
            expected = bytes.fromhex(parts[2])
        except ValueError:
            return False
        candidate = hashlib.scrypt(
            pwd.encode("utf-8"),
            salt=salt,
            n=2**14,
            r=8,
            p=1,
            dklen=len(expected),
        )
        return hmac.compare_digest(candidate, expected)

    def create_mobile_pairing_session(self, ttl_seconds: int = 300, connection_type: str = "both") -> dict:
        ttl = max(30, min(int(ttl_seconds or 300), 3600))
        ctype = str(connection_type or "both").strip().lower()
        if ctype not in {"both", "local", "internet"}:
            ctype = "both"
        now = self._utc_now()
        expires = now + timedelta(seconds=ttl)
        code = f"{secrets.randbelow(1_000_000):06d}"
        with self._lock:
            self.con.execute("UPDATE mobile_pairing_sessions SET consumed=1 WHERE consumed=0")
            cur = self.con.execute(
                "INSERT INTO mobile_pairing_sessions(code, expires_at, consumed, created_at, connection_type) "
                "VALUES(?,?,0,?,?)",
                (code, expires.isoformat(), now.isoformat(), ctype),
            )
            self.con.commit()
            return {
                "id": int(cur.lastrowid),
                "code": code,
                "expires_at": expires.isoformat(),
                "ttl_seconds": ttl,
                "connection_type": ctype,
            }

    def active_mobile_pairing_session(self) -> dict | None:
        now = self._utc_now()
        with self._lock:
            rows = self.con.execute(
                "SELECT id, code, expires_at, created_at, connection_type FROM mobile_pairing_sessions "
                "WHERE consumed=0 ORDER BY id DESC LIMIT 5"
            ).fetchall()
        for row in rows:
            try:
                exp = datetime.fromisoformat(str(row["expires_at"]))
                if exp.tzinfo is None:
                    exp = exp.replace(tzinfo=timezone.utc)
            except ValueError:
                continue
            if exp > now:
                return {
                    "id": int(row["id"]),
                    "code": str(row["code"]),
                    "expires_at": str(row["expires_at"]),
                    "created_at": str(row["created_at"]),
                    "connection_type": str(row["connection_type"] or "both"),
                    "ttl_seconds": max(0, int((exp - now).total_seconds())),
                }
        return None

    def consume_mobile_pairing_code(self, code: str) -> bool:
        candidate = "".join(str(code or "").split())
        if not candidate:
            return False
        now = self._utc_now()
        with self._lock:
            rows = self.con.execute(
                "SELECT id, code, expires_at FROM mobile_pairing_sessions "
                "WHERE consumed=0 ORDER BY id DESC LIMIT 5"
            ).fetchall()
            matched_id: int | None = None
            for row in rows:
                try:
                    exp = datetime.fromisoformat(str(row["expires_at"]))
                    if exp.tzinfo is None:
                        exp = exp.replace(tzinfo=timezone.utc)
                except ValueError:
                    continue
                if exp > now and hmac.compare_digest(str(row["code"]), candidate):
                    matched_id = int(row["id"])
                    break
            if matched_id is None:
                return False
            self.con.execute("UPDATE mobile_pairing_sessions SET consumed=1 WHERE id=?", (matched_id,))
            self.con.commit()
            return True

    AGENT_VALID_SCOPES = ("operational", "financial", "personnel", "settings", "audit", "full")

    @classmethod
    def normalize_agent_scopes(
        cls,
        raw_scopes: list[str] | tuple[str, ...] | str | None,
        *,
        strict: bool = False,
    ) -> list[str]:
        if raw_scopes is None:
            return ["full"]
        if isinstance(raw_scopes, str):
            text = raw_scopes.strip()
            if not text:
                return []
            if text.startswith("["):
                try:
                    parsed = json.loads(text)
                    items = parsed if isinstance(parsed, (list, tuple)) else [text]
                except ValueError:
                    items = [p.strip() for p in text.split(",")]
            else:
                items = [p.strip() for p in text.split(",")]
        elif isinstance(raw_scopes, (list, tuple, set)):
            items = [str(p or "").strip() for p in raw_scopes]
        else:
            if strict:
                raise ValueError("Format des permissions Agent invalide.")
            return ["full"]

        valid_set = set(cls.AGENT_VALID_SCOPES)
        out: list[str] = []
        seen: set[str] = set()
        for item in items:
            code = str(item or "").strip().lower()
            if not code:
                continue
            if code not in valid_set:
                if strict:
                    raise ValueError(f"Permission Agent inconnue : {code}")
                continue
            if code not in seen:
                seen.add(code)
                out.append(code)
        return out

    def upsert_mobile_client(
        self,
        device_id: str,
        device_name: str,
        platform: str = "android",
        pairing_mode: str = "lan",
        last_ip: str = "",
        user_name: str = "",
    ) -> dict:
        did = str(device_id or "").strip()[:128] or secrets.token_hex(8)
        dname = str(device_name or "Téléphone").strip()[:80] or "Téléphone"
        uname = str(user_name or "").strip()[:120]
        plat = str(platform or "android").strip().lower()
        if plat not in {"android", "ios", "web"}:
            plat = "android"
        mode = str(pairing_mode or "lan").strip().lower()
        if mode not in {"hotspot", "lan", "manual", "internet"}:
            mode = "lan"
        ip = str(last_ip or "").strip()[:64]
        raw_token = secrets.token_urlsafe(32)
        token_hash = self._hash_token(raw_token)
        now_iso = self._utc_now().isoformat()
        agent_enabled = True
        agent_scopes = ["full"]
        with self._lock:
            existing = self.con.execute(
                "SELECT id, user_name, COALESCE(agent_enabled, 1) AS agent_enabled, "
                "COALESCE(agent_scopes, 'full') AS agent_scopes "
                "FROM mobile_clients WHERE device_id=?",
                (did,),
            ).fetchone()
            if existing is not None:
                client_id = int(existing["id"])
                if not uname:
                    uname = str(existing["user_name"] or "")
                agent_enabled = bool(int(existing["agent_enabled"] if existing["agent_enabled"] is not None else 1))
                agent_scopes = self.normalize_agent_scopes(existing["agent_scopes"])
                self.con.execute(
                    "UPDATE mobile_clients SET device_name=?, user_name=?, platform=?, token_hash=?, "
                    "pairing_mode=?, last_ip=?, last_seen_at=?, revoked=0 WHERE id=?",
                    (dname, uname, plat, token_hash, mode, ip, now_iso, client_id),
                )
            else:
                cur = self.con.execute(
                    "INSERT INTO mobile_clients(device_id, device_name, user_name, platform, token_hash, "
                    "pairing_mode, last_ip, last_seen_at, created_at, revoked, agent_enabled, agent_scopes) "
                    "VALUES(?,?,?,?,?,?,?,?,?,0,1,'full')",
                    (did, dname, uname, plat, token_hash, mode, ip, now_iso, now_iso),
                )
                client_id = int(cur.lastrowid)
            self.con.commit()
        key_info = self.issue_mobile_api_key(did)
        return {
            "client_id": client_id,
            "device_id": did,
            "device_name": dname,
            "user_name": uname,
            "platform": plat,
            "pairing_mode": mode,
            "token": raw_token,
            **key_info,
            "status": "active",
            "agent_enabled": agent_enabled,
            "agent_scopes": agent_scopes,
        }

    def issue_mobile_api_key(self, device_id: str) -> dict:
        """Génère une clé API forte, n'en stocke que le hash et renvoie la clé brute une fois."""
        did = str(device_id or "").strip()[:128]
        raw_key = "gt_live_" + secrets.token_urlsafe(32)
        prefix = raw_key[:18]
        key_hash = self._hash_api_key(raw_key)
        now_iso = self._utc_now().isoformat()
        with self._lock:
            self.con.execute(
                "UPDATE mobile_clients SET api_key_hash=?, api_key_prefix=?, key_generated_at=?, status='active' "
                "WHERE device_id=?",
                (key_hash, prefix, now_iso, did),
            )
            self.con.commit()
        return {
            "api_key": raw_key,
            "api_key_prefix": prefix,
            "key_generated_at": now_iso,
            "status": "active",
        }

    def verify_mobile_api_key(self, raw_key: str, remote_ip: str = "") -> tuple[str, dict | None]:
        key = str(raw_key or "").strip()
        if not key:
            return "invalid", None
        candidate_hash = self._hash_api_key(key)
        with self._lock:
            row = self.con.execute(
                "SELECT id, device_id, device_name, user_name, platform, pairing_mode, last_ip, "
                "last_seen_at, created_at, revoked, status, api_key_hash, api_key_prefix, "
                "COALESCE(agent_enabled, 1) AS agent_enabled, COALESCE(agent_scopes, 'full') AS agent_scopes "
                "FROM mobile_clients WHERE api_key_hash=?",
                (candidate_hash,),
            ).fetchone()
            if row is None or not hmac.compare_digest(str(row["api_key_hash"]), candidate_hash):
                return "invalid", None
            if str(row["status"] or "") == "revoked" or int(row["revoked"] or 0) != 0:
                return "revoked", None
            now_iso = self._utc_now().isoformat()
            ip = str(remote_ip or row["last_ip"] or "").strip()[:64]
            self.con.execute(
                "UPDATE mobile_clients SET last_ip=?, last_seen_at=? WHERE id=?",
                (ip, now_iso, int(row["id"])),
            )
            self.con.commit()
            return "valid", {
                "id": int(row["id"]),
                "device_id": str(row["device_id"]),
                "device_name": str(row["device_name"]),
                "user_name": str(row["user_name"] or ""),
                "platform": str(row["platform"]),
                "pairing_mode": str(row["pairing_mode"]),
                "last_ip": ip,
                "last_seen_at": now_iso,
                "created_at": str(row["created_at"]),
                "api_key_prefix": str(row["api_key_prefix"] or ""),
                "revoked": False,
                "status": "active",
                "agent_enabled": bool(int(row["agent_enabled"] if row["agent_enabled"] is not None else 1)),
                "agent_scopes": self.normalize_agent_scopes(row["agent_scopes"]),
            }

    def verify_mobile_token(self, raw_token: str, remote_ip: str = "") -> tuple[str, dict | None]:
        tok = str(raw_token or "").strip()
        if not tok:
            return "invalid", None
        candidate_hash = self._hash_token(tok)
        with self._lock:
            row = self.con.execute(
                "SELECT id, device_id, device_name, user_name, platform, pairing_mode, last_ip, "
                "last_seen_at, created_at, revoked, status, token_hash, "
                "COALESCE(agent_enabled, 1) AS agent_enabled, COALESCE(agent_scopes, 'full') AS agent_scopes "
                "FROM mobile_clients WHERE token_hash=?",
                (candidate_hash,),
            ).fetchone()
            if row is None or not hmac.compare_digest(str(row["token_hash"]), candidate_hash):
                return "invalid", None
            if str(row["status"] or "") == "revoked" or int(row["revoked"] or 0) != 0:
                return "revoked", None
            now_iso = self._utc_now().isoformat()
            ip = str(remote_ip or row["last_ip"] or "").strip()[:64]
            self.con.execute(
                "UPDATE mobile_clients SET last_ip=?, last_seen_at=? WHERE id=?",
                (ip, now_iso, int(row["id"])),
            )
            self.con.commit()
            return "valid", {
                "id": int(row["id"]),
                "device_id": str(row["device_id"]),
                "device_name": str(row["device_name"]),
                "user_name": str(row["user_name"] or ""),
                "platform": str(row["platform"]),
                "pairing_mode": str(row["pairing_mode"]),
                "last_ip": ip,
                "last_seen_at": now_iso,
                "created_at": str(row["created_at"]),
                "revoked": False,
                "status": "active",
                "agent_enabled": bool(int(row["agent_enabled"] if row["agent_enabled"] is not None else 1)),
                "agent_scopes": self.normalize_agent_scopes(row["agent_scopes"]),
            }

    def list_mobile_clients(self) -> list[dict]:
        with self._lock:
            rows = self.con.execute(
                "SELECT id, device_id, device_name, user_name, platform, pairing_mode, "
                "last_ip, last_seen_at, created_at, revoked, status, api_key_prefix, key_generated_at, "
                "COALESCE(agent_enabled, 1) AS agent_enabled, COALESCE(agent_scopes, 'full') AS agent_scopes "
                "FROM mobile_clients ORDER BY revoked ASC, COALESCE(last_seen_at, created_at) DESC, id DESC"
            ).fetchall()
        return [
            {
                "id": int(r["id"]),
                "device_id": str(r["device_id"]),
                "device_name": str(r["device_name"]),
                "user_name": str(r["user_name"] or ""),
                "platform": str(r["platform"]),
                "pairing_mode": str(r["pairing_mode"]),
                "last_ip": str(r["last_ip"] or ""),
                "last_seen_at": str(r["last_seen_at"] or ""),
                "created_at": str(r["created_at"] or ""),
                "revoked": bool(int(r["revoked"] or 0)),
                "status": str(r["status"] or ("revoked" if int(r["revoked"] or 0) else "active")),
                "api_key_prefix": str(r["api_key_prefix"] or ""),
                "has_api_key": bool(str(r["api_key_prefix"] or "")),
                "key_generated_at": str(r["key_generated_at"] or ""),
                "paired_at": str(r["created_at"] or ""),
                "last_seen": str(r["last_seen_at"] or ""),
                "agent_enabled": bool(int(r["agent_enabled"] if r["agent_enabled"] is not None else 1)),
                "agent_scopes": self.normalize_agent_scopes(r["agent_scopes"]),
            }
            for r in rows
        ]

    def update_mobile_client_agent_policy(
        self,
        client_id: int,
        agent_enabled: bool | None = None,
        agent_scopes: list[str] | tuple[str, ...] | str | None = None,
    ) -> dict:
        cid = int(client_id)
        with self._lock:
            existing = self.con.execute(
                "SELECT id, COALESCE(agent_enabled, 1) AS agent_enabled, "
                "COALESCE(agent_scopes, 'full') AS agent_scopes "
                "FROM mobile_clients WHERE id=?",
                (cid,),
            ).fetchone()
            if existing is None:
                raise ValueError("Client mobile introuvable.")
            new_enabled = (
                int(bool(agent_enabled))
                if agent_enabled is not None
                else int(existing["agent_enabled"] if existing["agent_enabled"] is not None else 1)
            )
            if agent_scopes is not None:
                normalized = self.normalize_agent_scopes(agent_scopes, strict=True)
                new_scopes_str = ",".join(normalized)
            else:
                new_scopes_str = str(existing["agent_scopes"] or "full")
            self.con.execute(
                "UPDATE mobile_clients SET agent_enabled=?, agent_scopes=? WHERE id=?",
                (new_enabled, new_scopes_str, cid),
            )
            self.con.commit()
        updated = next((c for c in self.list_mobile_clients() if int(c["id"]) == cid), None)
        if updated is None:
            raise ValueError("Client mobile introuvable.")
        return updated

    def revoke_mobile_client(self, client_id: int) -> bool:
        with self._lock:
            cur = self.con.execute(
                "UPDATE mobile_clients SET revoked=1, status='revoked' WHERE id=?",
                (int(client_id),),
            )
            self.con.commit()
            return cur.rowcount > 0

    def revoke_mobile_client_by_token(self, raw_token: str) -> bool:
        tok = str(raw_token or "").strip()
        if not tok:
            return False
        th = self._hash_token(tok)
        with self._lock:
            cur = self.con.execute(
                "UPDATE mobile_clients SET revoked=1, status='revoked' WHERE token_hash=?",
                (th,),
            )
            self.con.commit()
            return cur.rowcount > 0

    def revoke_mobile_client_by_api_key(self, raw_key: str) -> bool:
        key = str(raw_key or "").strip()
        if not key:
            return False
        kh = self._hash_api_key(key)
        with self._lock:
            cur = self.con.execute(
                "UPDATE mobile_clients SET revoked=1, status='revoked' WHERE api_key_hash=?",
                (kh,),
            )
            self.con.commit()
            return cur.rowcount > 0

    def delete_mobile_client(self, client_id: int) -> bool:
        with self._lock:
            cur = self.con.execute(
                "DELETE FROM mobile_clients WHERE id=?",
                (int(client_id),),
            )
            self.con.commit()
            return cur.rowcount > 0

    # ======================================================= Tablet workers
    def upsert_worker(
        self,
        device_id: str,
        device_name: str,
        user_name: str,
        platform: str = "tablet",
        pairing_mode: str = "lan",
        last_ip: str = "",
    ) -> dict:
        """Register / re-register a tablet worker device in the dedicated
        `workers` table (completely separate from `mobile_clients`)."""
        did = str(device_id or "").strip()[:128] or secrets.token_hex(8)
        dname = str(device_name or "Tablette").strip()[:80] or "Tablette"
        uname = str(user_name or "").strip()[:120]
        if not uname:
            raise ValueError("user_name is required for worker registration")
        plat = str(platform or "tablet").strip().lower()
        if plat not in {"tablet", "android", "web"}:
            plat = "tablet"
        mode = str(pairing_mode or "lan").strip().lower()
        if mode not in {"hotspot", "lan", "manual", "internet"}:
            mode = "lan"
        ip = str(last_ip or "").strip()[:64]
        raw_token = secrets.token_urlsafe(32)
        token_hash = self._hash_token(raw_token)
        now_iso = self._utc_now().isoformat()
        with self._lock:
            existing = self.con.execute(
                "SELECT id FROM workers WHERE device_id=?", (did,)
            ).fetchone()
            if existing is not None:
                worker_id = int(existing["id"])
                self.con.execute(
                    "UPDATE workers SET device_name=?, user_name=?, platform=?, token_hash=?, "
                    "pairing_mode=?, last_ip=?, last_seen_at=?, revoked=0, status='active' WHERE id=?",
                    (dname, uname, plat, token_hash, mode, ip, now_iso, worker_id),
                )
            else:
                cur = self.con.execute(
                    "INSERT INTO workers(device_id, device_name, user_name, platform, token_hash, "
                    "pairing_mode, last_ip, last_seen_at, created_at, revoked, status) "
                    "VALUES(?,?,?,?,?,?,?,?,?,0,'active')",
                    (did, dname, uname, plat, token_hash, mode, ip, now_iso, now_iso),
                )
                worker_id = int(cur.lastrowid)
            self.con.commit()
        key_info = self.issue_worker_api_key(did)
        return {
            "worker_id": worker_id,
            "device_id": did,
            "device_name": dname,
            "user_name": uname,
            "platform": plat,
            "pairing_mode": mode,
            "token": raw_token,
            **key_info,
            "status": "active",
        }

    def issue_worker_api_key(self, device_id: str) -> dict:
        did = str(device_id or "").strip()[:128]
        raw_key = "gt_worker_" + secrets.token_urlsafe(32)
        prefix = raw_key[:18]
        key_hash = self._hash_api_key(raw_key)
        now_iso = self._utc_now().isoformat()
        with self._lock:
            self.con.execute(
                "UPDATE workers SET api_key_hash=?, api_key_prefix=?, key_generated_at=?, status='active' "
                "WHERE device_id=?",
                (key_hash, prefix, now_iso, did),
            )
            self.con.commit()
        return {"api_key": raw_key, "api_key_prefix": prefix, "key_generated_at": now_iso, "status": "active"}

    def _worker_from_row(self, row, now_iso: str, ip: str) -> dict:
        return {
            "id": int(row["id"]),
            "device_id": str(row["device_id"]),
            "device_name": str(row["device_name"]),
            "user_name": str(row["user_name"] or ""),
            "platform": str(row["platform"]),
            "pairing_mode": str(row["pairing_mode"]),
            "last_ip": ip,
            "last_seen_at": now_iso,
            "created_at": str(row["created_at"]),
            "api_key_prefix": str(row["api_key_prefix"] or ""),
            "revoked": False,
            "status": "active",
        }

    def list_workers(self) -> list[dict]:
        """All registered tablet/worker devices (for the connectivity view)."""
        with self._lock:
            rows = self.con.execute(
                "SELECT id, device_id, device_name, user_name, platform, pairing_mode, "
                "last_ip, last_seen_at, created_at, api_key_prefix, revoked, status "
                "FROM workers ORDER BY last_seen_at DESC, id"
            ).fetchall()
        out = []
        for r in rows:
            out.append({
                "id": int(r["id"]),
                "device_id": str(r["device_id"]),
                "device_name": str(r["device_name"]),
                "user_name": str(r["user_name"] or ""),
                "platform": str(r["platform"] or "tablet"),
                "pairing_mode": str(r["pairing_mode"] or ""),
                "last_ip": str(r["last_ip"] or ""),
                "last_seen_at": str(r["last_seen_at"] or ""),
                "created_at": str(r["created_at"] or ""),
                "api_key_prefix": str(r["api_key_prefix"] or ""),
                "revoked": bool(int(r["revoked"] or 0)) or str(r["status"] or "") == "revoked",
                "status": str(r["status"] or "active"),
            })
        return out

    def verify_worker_api_key(self, raw_key: str, remote_ip: str = "") -> tuple[str, dict | None]:
        key = str(raw_key or "").strip()
        if not key:
            return "invalid", None
        candidate_hash = self._hash_api_key(key)
        with self._lock:
            row = self.con.execute(
                "SELECT id, device_id, device_name, user_name, platform, pairing_mode, last_ip, "
                "last_seen_at, created_at, revoked, status, api_key_hash, api_key_prefix "
                "FROM workers WHERE api_key_hash=?",
                (candidate_hash,),
            ).fetchone()
            if row is None or not hmac.compare_digest(str(row["api_key_hash"]), candidate_hash):
                return "invalid", None
            if str(row["status"] or "") == "revoked" or int(row["revoked"] or 0) != 0:
                return "revoked", None
            now_iso = self._utc_now().isoformat()
            ip = str(remote_ip or row["last_ip"] or "").strip()[:64]
            self.con.execute(
                "UPDATE workers SET last_ip=?, last_seen_at=? WHERE id=?",
                (ip, now_iso, int(row["id"])),
            )
            self.con.commit()
            return "valid", self._worker_from_row(row, now_iso, ip)

    def verify_worker_token(self, raw_token: str, remote_ip: str = "") -> tuple[str, dict | None]:
        tok = str(raw_token or "").strip()
        if not tok:
            return "invalid", None
        candidate_hash = self._hash_token(tok)
        with self._lock:
            row = self.con.execute(
                "SELECT id, device_id, device_name, user_name, platform, pairing_mode, last_ip, "
                "last_seen_at, created_at, revoked, token_hash "
                "FROM workers WHERE token_hash=?",
                (candidate_hash,),
            ).fetchone()
            if row is None or not hmac.compare_digest(str(row["token_hash"]), candidate_hash):
                return "invalid", None
            if int(row["revoked"] or 0) != 0:
                return "revoked", None
            now_iso = self._utc_now().isoformat()
            ip = str(remote_ip or row["last_ip"] or "").strip()[:64]
            self.con.execute(
                "UPDATE workers SET last_ip=?, last_seen_at=? WHERE id=?",
                (ip, now_iso, int(row["id"])),
            )
            self.con.commit()
            return "valid", self._worker_from_row(row, now_iso, ip)

    def list_workers(self) -> list[dict]:
        with self._lock:
            rows = self.con.execute(
                "SELECT id, device_id, device_name, user_name, platform, pairing_mode, "
                "last_ip, last_seen_at, created_at, revoked, status, api_key_prefix, key_generated_at "
                "FROM workers ORDER BY revoked ASC, COALESCE(last_seen_at, created_at) DESC, id DESC"
            ).fetchall()
        return [
            {
                "id": int(r["id"]), "device_id": str(r["device_id"]),
                "device_name": str(r["device_name"]), "user_name": str(r["user_name"] or ""),
                "platform": str(r["platform"]), "pairing_mode": str(r["pairing_mode"]),
                "last_ip": str(r["last_ip"] or ""), "last_seen_at": str(r["last_seen_at"] or ""),
                "created_at": str(r["created_at"] or ""),
                "revoked": bool(int(r["revoked"] or 0)),
                "status": str(r["status"] or ("revoked" if int(r["revoked"] or 0) else "active")),
                "api_key_prefix": str(r["api_key_prefix"] or ""),
                "key_generated_at": str(r["key_generated_at"] or ""),
            }
            for r in rows
        ]

    def revoke_worker(self, worker_id: int) -> bool:
        with self._lock:
            cur = self.con.execute(
                "UPDATE workers SET revoked=1, status='revoked' WHERE id=?", (int(worker_id),)
            )
            self.con.commit()
            return cur.rowcount > 0

    def revoke_worker_by_api_key(self, raw_key: str) -> bool:
        key = str(raw_key or "").strip()
        if not key:
            return False
        kh = self._hash_api_key(key)
        with self._lock:
            cur = self.con.execute(
                "UPDATE workers SET revoked=1, status='revoked' WHERE api_key_hash=?", (kh,)
            )
            self.con.commit()
            return cur.rowcount > 0

    def revoke_worker_by_token(self, raw_token: str) -> bool:
        tok = str(raw_token or "").strip()
        if not tok:
            return False
        th = self._hash_token(tok)
        with self._lock:
            cur = self.con.execute(
                "UPDATE workers SET revoked=1, status='revoked' WHERE token_hash=?", (th,)
            )
            self.con.commit()
            return cur.rowcount > 0

    # -- worker offline sync queue ------------------------------------------
    def enqueue_worker_sync(self, device_id: str, kind: str, payload: dict) -> int:
        did = str(device_id or "").strip()[:128]
        k = str(kind or "note").strip()[:40] or "note"
        now_iso = self._utc_now().isoformat()
        with self._lock:
            cur = self.con.execute(
                "INSERT INTO worker_sync_queue(worker_device_id, kind, payload_json, synced, created_at) "
                "VALUES(?,?,?,0,?)",
                (did, k, json.dumps(payload, ensure_ascii=False, default=str), now_iso),
            )
            self.con.commit()
            return int(cur.lastrowid)

    def pending_worker_sync(self, device_id: str) -> list[dict]:
        did = str(device_id or "").strip()[:128]
        with self._lock:
            rows = self.con.execute(
                "SELECT id, kind, payload_json, created_at FROM worker_sync_queue "
                "WHERE worker_device_id=? AND synced=0 ORDER BY id ASC",
                (did,),
            ).fetchall()
        out = []
        for r in rows:
            try:
                payload = json.loads(r["payload_json"])
            except Exception:
                payload = {}
            out.append({"id": int(r["id"]), "kind": str(r["kind"]),
                        "payload": payload, "created_at": str(r["created_at"])})
        return out

    def mark_worker_sync_done(self, queue_ids: list[int]) -> int:
        ids = [int(i) for i in queue_ids if i is not None]
        if not ids:
            return 0
        with self._lock:
            cur = self.con.execute(
                "UPDATE worker_sync_queue SET synced=1 WHERE id IN (%s)" % ",".join("?" * len(ids)),
                ids,
            )
            self.con.commit()
            return cur.rowcount

    def _drain_legacy_sync_queue(self) -> None:
        """One-time cleanup: rows queued before the apply path existed were
        never applied. Applying them now would mis-date milk (the collector
        logs against *today*), so they are marked synced=1 to clear the dead
        letter. Guarded by a settings marker so it runs once."""
        try:
            cfg = self.settings()
            if str(cfg.get("worker_sync_legacy_drained") or "").strip():
                return
        except Exception:
            return
        with self._lock:
            self.con.execute("UPDATE worker_sync_queue SET synced=1 WHERE synced=0")
            self.con.execute(
                "INSERT INTO settings(key,value) VALUES('worker_sync_legacy_drained','1') "
                "ON CONFLICT(key) DO UPDATE SET value=excluded.value")
            self.con.commit()

    def _resolve_client_dt(self, client_timestamp: str | None = None) -> datetime:
        """Parse an offline client ISO timestamp/date, falling back to server UTC now."""
        raw = str(client_timestamp or "").strip()
        if raw:
            try:
                norm = raw[:-1] + "+00:00" if raw.endswith("Z") else raw
                dt = datetime.fromisoformat(norm)
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=timezone.utc)
                return dt
            except Exception:
                pass
            try:
                d = date.fromisoformat(raw[:10])
                return datetime(d.year, d.month, d.day, 12, 0, 0, tzinfo=timezone.utc)
            except Exception:
                pass
        return self._utc_now()

    # -- applying queued worker actions (P1 + P2) ---------------------------
    def apply_worker_sync(self, device_id: str, kind: str, payload: dict,
                          client_item_id: str = "",
                          client_timestamp: str = "") -> dict:
        """Apply one worker action to the real tables (idempotent).

        The action is recorded in ``worker_sync_queue`` with ``synced=1`` as an
        audit trail; ``client_item_id`` (the tablet's outbox item id) makes
        replays safe — an id that was already applied is skipped, so milk and
        job logs are never counted twice.
        Returns {"applied": bool, "skipped": "duplicate"|"error"|None}.
        """
        did = str(device_id or "").strip()[:128]
        cid = str(client_item_id or "").strip()[:64]
        k = str(kind or "note").strip()[:40] or "note"
        p = payload if isinstance(payload, dict) else {}
        ts = str(client_timestamp or p.get("client_timestamp") or p.get("created_at") or "").strip()
        if cid and self._client_item_applied(did, cid):
            return {"applied": False, "skipped": "duplicate"}
        try:
            if k == "task_complete":
                self._apply_task_complete(did, p, client_timestamp=ts)
            elif k == "job_log":
                self._apply_job_log(did, p, client_timestamp=ts)
            elif k == "field_log":
                self._apply_field_log(did, p, client_timestamp=ts)
            elif k == "species_log":
                self.worker_collect_species_production(
                    did, p.get("entries") or p.get("species_entries") or [p],
                    client_timestamp=ts,
                )
            # other kinds (animal_note, …) are recorded only — no target table
        except Exception:
            return {"applied": False, "skipped": "error"}
        self._record_applied(did, k, p, cid, client_timestamp=ts)
        return {"applied": True, "skipped": None}

    def _client_item_applied(self, device_id: str, client_item_id: str) -> bool:
        """True when this tablet outbox id already reached the server."""
        cid = str(client_item_id or "").strip()[:64]
        if not cid:
            return False
        with self._lock:
            row = self.con.execute(
                "SELECT id FROM worker_sync_queue "
                "WHERE worker_device_id=? AND client_item_id=? LIMIT 1",
                (str(device_id or "").strip()[:128], cid),
            ).fetchone()
        return row is not None

    def _record_applied(self, device_id: str, kind: str, payload: dict,
                        client_item_id: str, client_timestamp: str = "") -> None:
        ts_val = client_timestamp or (payload.get("client_timestamp") if isinstance(payload, dict) else "")
        now_iso = self._resolve_client_dt(ts_val).isoformat()
        with self._lock:
            self.con.execute(
                "INSERT INTO worker_sync_queue(worker_device_id, kind, payload_json, "
                "synced, created_at, client_item_id) VALUES(?,?,?,1,?,?)",
                (str(device_id or "").strip()[:128], str(kind or "note")[:40] or "note",
                 json.dumps(payload, ensure_ascii=False, default=str), now_iso,
                 str(client_item_id or "").strip()[:64] or None),
            )
            self.con.commit()

    def _apply_task_complete(self, device_id: str, p: dict,
                             client_timestamp: str = "") -> None:
        tid = p.get("task_id")
        if tid is None:
            return
        tid = int(tid)
        who = self._worker_name(device_id) or device_id or "Worker"
        now_iso = self._resolve_client_dt(
            client_timestamp or p.get("client_timestamp") or p.get("completed_at")
        ).isoformat()
        title = ""
        with self._lock:
            row = self.con.execute(
                "SELECT title, completed FROM care_tasks WHERE id=?", (tid,)
            ).fetchone()
            if row is None:
                return
            title = str(row["title"] or "")
            if int(row["completed"] or 0) == 0:
                self.con.execute(
                    "UPDATE care_tasks SET completed=1, completed_by=?, completed_at=? "
                    "WHERE id=?",
                    (who, now_iso, tid),
                )
                self.con.commit()
        try:
            self.add_notification(
                key=f"care_task_{tid}",
                category="task",
                severity="info",
                title="Tâche terminée",
                message=f"Le worker {who} a terminé la tâche « {title} ».",
            )
        except Exception:
            pass

    def _apply_job_log(self, device_id: str, p: dict,
                       client_timestamp: str = "") -> None:
        code = str(p.get("job_code") or "").strip()[:40]
        if not code:
            return
        ts = str(client_timestamp or p.get("client_timestamp") or p.get("created_at") or "").strip()
        # Milk collections go through the validating collector; non-cattle
        # production goes through worker_collect_species_production.
        if code == "milk" and (p.get("entries") or p.get("groups")):
            self.worker_collect_milk(device_id, p.get("entries") or [], p.get("groups"), client_timestamp=ts)
            return
        if code == "species_production" or isinstance(p.get("species_entries"), list) or (
            isinstance(p.get("entries"), list)
            and any(isinstance(e, dict) and str(e.get("animal_type_code") or "").strip() not in ("", "cow", "cows")
                    for e in p.get("entries"))
        ):
            sp_entries = p.get("species_entries") if isinstance(p.get("species_entries"), list) else (
                p.get("entries") if isinstance(p.get("entries"), list) else [p]
            )
            self.worker_collect_species_production(device_id, sp_entries, client_timestamp=ts)
            return
        values = p.get("values") if isinstance(p.get("values"), dict) else p
        self.worker_job_log(device_id, code, values, client_timestamp=ts)

    def _apply_field_log(self, device_id: str, p: dict,
                         client_timestamp: str = "") -> None:
        sub = str(p.get("kind") or "").strip()
        if sub != "special_item":
            return
        tid = p.get("task_id")
        iid = p.get("item_id")
        if tid is None or iid is None:
            return
        ts = str(client_timestamp or p.get("client_timestamp") or "").strip()
        self.worker_special_item_done(
            int(tid), int(iid), bool(p.get("done", True)), device_id,
            client_timestamp=ts,
        )

    def _species_worker_entries(self, day_iso: str | None = None) -> list[dict]:
        """Active/sick non-cattle animal batches enriched with withdrawal checks."""
        today_str = (day_iso or self._utc_now().date().isoformat())[:10]
        try:
            with self._lock:
                rows = self.con.execute(
                    """SELECT sa.id, sa.animal_type_code, sa.tag_or_batch, sa.name, sa.pen_id,
                              sa.count, sa.status,
                              COALESCE(at.name_fr, sa.animal_type_code) AS species_name_fr,
                              COALESCE(at.name_ar, sa.animal_type_code) AS species_name_ar,
                              COALESCE(at.unit_label, 'têtes') AS unit_label,
                              COALESCE(p.name, p.code, '') AS pen_name
                       FROM species_animals sa
                       JOIN animal_types at ON LOWER(at.code) = LOWER(sa.animal_type_code)
                       LEFT JOIN pens p ON p.id = sa.pen_id
                       WHERE at.enabled=1 AND LOWER(sa.animal_type_code) != 'cows'
                         AND LOWER(COALESCE(sa.status,'active')) IN ('active', 'sick', 'quarantine')
                       ORDER BY at.sort_order, sa.animal_type_code, sa.tag_or_batch, sa.id"""
                ).fetchall()
                wd_rows = self.con.execute(
                    """SELECT animal_type_code, animal_ref_id, pen_id, withdrawal_until
                       FROM species_health_logs
                       WHERE withdrawal_until IS NOT NULL AND withdrawal_until != ''
                         AND withdrawal_until >= ?""",
                    (today_str,),
                ).fetchall()
        except Exception:
            return []

        wd_by_animal: dict[tuple[str, int], str] = {}
        wd_by_pen: dict[tuple[str, int], str] = {}
        for w in wd_rows:
            sp = str(w["animal_type_code"] or "").strip().lower()
            until = str(w["withdrawal_until"] or "")
            if w["animal_ref_id"] is not None:
                key = (sp, int(w["animal_ref_id"]))
                if until > wd_by_animal.get(key, ""):
                    wd_by_animal[key] = until
            elif w["pen_id"] is not None:
                key_p = (sp, int(w["pen_id"]))
                if until > wd_by_pen.get(key_p, ""):
                    wd_by_pen[key_p] = until

        out: list[dict] = []
        for r in rows:
            sp = str(r["animal_type_code"] or "").strip().lower()
            aid = int(r["id"])
            pid = int(r["pen_id"]) if r["pen_id"] is not None else None
            st = str(r["status"] or "active").strip().lower()
            wd_until = wd_by_animal.get((sp, aid)) or (wd_by_pen.get((sp, pid)) if pid is not None else None)
            allowed, reason, reason_ar = 1, "", ""
            if wd_until:
                allowed = 0
                reason = f"Délai d'attente actif ({wd_until})"
                reason_ar = f"فترة انتظار سارية ({wd_until})"
            elif st in ("sick", "quarantine"):
                allowed = 0
                reason = "Animal malade / isolé" if st == "sick" else "Quarantaine"
                reason_ar = "مريض / معزول" if st == "sick" else "حجر صحي"
            out.append({
                "id": aid,
                "animal_type_code": str(r["animal_type_code"]),
                "species_name_fr": str(r["species_name_fr"]),
                "species_name_ar": str(r["species_name_ar"]),
                "unit_label": str(r["unit_label"] or "têtes"),
                "tag_or_batch": str(r["tag_or_batch"]),
                "name": str(r["name"] or r["tag_or_batch"]),
                "pen_id": pid,
                "pen_name": str(r["pen_name"] or ""),
                "count": int(r["count"] or 1),
                "status": st,
                "allowed": allowed,
                "reason": reason,
                "reason_ar": reason_ar,
            })
        return out

    # -- worker daily jobs & special tasks ---------------------------------
    # Daily jobs are recurring routine operations (milk collection, feeding,
    # counting, watering, enclosure checks). Special tasks are targeted
    # assignments with an attached list of animals/items to check off.
    def worker_jobs(self) -> list[dict]:
        """All daily job definitions (recurring routines) for the tablet.

        The milk job carries its per-cow eligibility list (`cows`) so the
        tablet can block collection from cows not allowed to be milked, plus
        `species_animals` for enabled non-cattle species."""
        self._sync_milk_cows()
        self._drain_legacy_sync_queue()
        with self._lock:
            rows = self.con.execute(
                "SELECT id, code, title_fr, title_ar, kind, unit, icon, "
                "sort_order, active FROM worker_jobs WHERE active=1 ORDER BY sort_order, id"
            ).fetchall()
            cows = self.con.execute(
                "SELECT id, cow_code, cow_name, allowed, reason, reason_ar, expected_kg, group_name, pen_name "
                "FROM worker_milk_cows WHERE job_code='milk' ORDER BY sort_order, id"
            ).fetchall()
        out = [dict(r) for r in rows]
        cows_d = [dict(c) for c in cows]
        species_d = self._species_worker_entries()
        for j in out:
            if j.get("kind") == "milk" or j.get("code") == "milk":
                j["cows"] = cows_d
                # Ordered list of pens (barns) so the tablet renders one table
                # per pen, in the server's order.
                seen: list[str] = []
                for c in cows_d:
                    pn = str(c.get("pen_name") or "").strip()
                    if pn and pn not in seen:
                        seen.append(pn)
                j["pens"] = seen
            if j.get("code") in ("milk", "feed", "count", "water", "pen_check"):
                j["species_animals"] = species_d
        return out

    def worker_special_tasks(self, device_id: str | None = None) -> list[dict]:
        """Special (targeted) tasks with their attached item lists.

        Without ``device_id``: every task (server side). With a tablet's
        ``device_id``: only the tasks aimed at that worker, plus the ones
        assigned to nobody (whole team)."""
        sql = ("SELECT id, title_fr, title_ar, kind, pen_id, notes, due_date, "
               "status, created_at, done_by, done_at, assigned_device_id, assigned_name "
               "FROM worker_special_tasks ")
        params: tuple = ()
        if device_id is not None:
            sql += "WHERE COALESCE(assigned_device_id, '') IN ('', ?) "
            params = (str(device_id),)
        sql += ("ORDER BY CASE WHEN status='done' THEN 1 ELSE 0 END, "
                "CASE status WHEN 'open' THEN 0 ELSE 1 END, id")
        with self._lock:
            rows = self.con.execute(sql, params).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            with self._lock:
                items = self.con.execute(
                    "SELECT id, animal_id, animal_number, kind, done FROM worker_special_items "
                    "WHERE task_id=? ORDER BY id", (d["id"],)
                ).fetchall()
            d["items"] = [dict(i) for i in items]
            out.append(d)
        return out

    def worker_job_log(self, device_id: str, job_code: str, values: dict,
                       client_timestamp: str = "") -> int:
        """Record a daily-job completion (offline-first; synced via queue)."""
        did = str(device_id or "").strip()[:128]
        code = str(job_code or "").strip()[:40]
        ts = client_timestamp or (values.get("client_timestamp") if isinstance(values, dict) else "")
        now_iso = self._resolve_client_dt(ts).isoformat()
        with self._lock:
            cur = self.con.execute(
                "INSERT INTO worker_job_log(worker_device_id, job_code, values_json, created_at) "
                "VALUES(?,?,?,?)",
                (did, code, json.dumps(values, ensure_ascii=False, default=str), now_iso),
            )
            self.con.commit()
            return int(cur.lastrowid)

    def _worker_name(self, device_id: str) -> str:
        try:
            with self._lock:
                wrow = self.con.execute(
                    "SELECT user_name FROM workers WHERE device_id=?", (str(device_id or ""),)
                ).fetchone()
            if wrow is not None:
                return str(wrow["user_name"] or "").strip()
        except Exception:
            pass
        return ""

    def worker_job_log_entry(self, log_id: int) -> dict | None:
        """Return a worker_job_log row with parsed entries (for the detail modal)."""
        row = self.con.execute(
            "SELECT * FROM worker_job_log WHERE id=?", (int(log_id),)
        ).fetchone()
        if row is None:
            return None
        d = dict(row)
        try:
            payload = json.loads(d.get("values_json") or "{}")
        except Exception:
            payload = {}
        d["entries"] = payload.get("entries") or []
        d["total_kg"] = payload.get("total_kg")
        return d

    def worker_collect_species_production(self, device_id: str, entries: list,
                                          client_timestamp: str = "") -> tuple[int, list[dict]]:
        """Validate & log multi-species production entries from worker devices."""
        did = str(device_id or "").strip()[:128]
        eff_dt = self._resolve_client_dt(client_timestamp)
        now_iso = eff_dt.isoformat()
        day_iso = eff_dt.date().isoformat()

        known_codes = {"sheep", "chicken", "turkey", "pigeons", "camels", "fish"}
        try:
            with self._lock:
                at_rows = self.con.execute("SELECT code FROM animal_types").fetchall()
            known_codes.update(
                str(r["code"]).strip().lower() for r in at_rows
                if r["code"] and str(r["code"]).strip().lower() not in ("cows", "cow")
            )
        except Exception:
            pass

        species_entries = self._species_worker_entries(day_iso=day_iso)
        by_id = {int(s["id"]): s for s in species_entries}
        by_tag = {
            (str(s["animal_type_code"]).lower(), str(s["tag_or_batch"]).lower()): s
            for s in species_entries
        }
        any_by_tag = {str(s["tag_or_batch"]).lower(): s for s in species_entries}

        food_metrics = {"milk", "eggs", "meat", "honey", "cheese", "production"}
        kept: list[dict] = []
        rejected: list[dict] = []

        for e in entries or []:
            if not isinstance(e, dict):
                continue
            sp_code = str(e.get("animal_type_code") or e.get("species") or "").strip().lower()
            tag = str(e.get("tag_or_batch") or e.get("lot_or_batch") or e.get("animal_number") or "").strip()
            ref_id = e.get("animal_ref_id") if e.get("animal_ref_id") is not None else e.get("animal_id")
            sa = None
            if ref_id is not None:
                try:
                    sa = by_id.get(int(ref_id))
                except (TypeError, ValueError):
                    sa = None
            if sa is None and sp_code and tag:
                sa = by_tag.get((sp_code, tag.lower()))
            if sa is None and tag:
                sa = any_by_tag.get(tag.lower())
            if sa is not None:
                if not sp_code:
                    sp_code = str(sa["animal_type_code"]).lower()
                if not tag:
                    tag = str(sa["tag_or_batch"])
            if not sp_code or sp_code in ("cow", "cows") or sp_code not in known_codes:
                rejected.append({
                    "animal_type_code": sp_code,
                    "tag_or_batch": tag,
                    "reason": "unknown_species",
                    "reason_ar": "نوع غير معروف",
                })
                continue

            metric = str(e.get("metric_type") or "production").strip()[:40] or "production"
            raw_qty = e.get("quantity") if e.get("quantity") is not None else e.get("kg")
            try:
                qty = float(raw_qty)
            except (TypeError, ValueError):
                qty = 0.0
            if qty <= 0:
                continue

            if sa is not None and int(sa["allowed"]) == 0 and metric.lower() in food_metrics:
                rejected.append({
                    "animal_type_code": sp_code,
                    "tag_or_batch": tag,
                    "reason": sa["reason"],
                    "reason_ar": sa["reason_ar"],
                })
                continue

            unit = str(e.get("unit") or ("eggs" if metric == "eggs" else "kg")).strip()[:20] or "kg"
            pen_id = e.get("pen_id")
            if pen_id is None and sa is not None:
                pen_id = sa.get("pen_id")
            kept.append({
                "animal_type_code": sp_code,
                "pen_id": int(pen_id) if pen_id is not None and str(pen_id).strip() != "" else None,
                "metric_type": metric,
                "quantity": round(qty, 2),
                "unit": unit,
                "lot_or_batch": tag or None,
                "quality_notes": str(e.get("quality_notes") or "").strip()[:240] or None,
                "notes": str(e.get("notes") or "").strip()[:240] or None,
            })

        logged = 0
        if kept:
            who = self._worker_name(did) or did or "Worker"
            payload = {"entries": kept, "client_timestamp": now_iso}
            with self._lock:
                cur = self.con.execute(
                    "INSERT INTO worker_job_log(worker_device_id, job_code, values_json, created_at) "
                    "VALUES(?,?,?,?)",
                    (did, "species_production", json.dumps(payload, ensure_ascii=False, default=str), now_iso),
                )
                logged = int(cur.lastrowid)
                for k in kept:
                    note_txt = k["notes"] or f"Collecte worker ({who})"
                    self.con.execute(
                        "INSERT INTO species_production_logs("
                        "animal_type_code, pen_id, log_date, metric_type, quantity, unit, "
                        "quality_notes, disposition, lot_or_batch, notes"
                        ") VALUES(?,?,?,?,?,?,?,?,?,?)",
                        (
                            k["animal_type_code"], k["pen_id"], day_iso,
                            k["metric_type"], k["quantity"], k["unit"],
                            k["quality_notes"], "harvested", k["lot_or_batch"], note_txt,
                        ),
                    )
                self.con.commit()
                try:
                    self._emit_write_hook("species_production_logs")
                except Exception:
                    pass
            summary = ", ".join(
                f"{k['animal_type_code']}" + (f" ({k['lot_or_batch']})" if k["lot_or_batch"] else "")
                + f": {k['quantity']} {k['unit']}"
                for k in kept
            )
            try:
                self.add_notification(
                    key=f"species_prod_{did}_{logged}",
                    category="production",
                    severity="info",
                    title="Collecte multi-espèces",
                    message=f"Le worker {who} a enregistré : {summary}.",
                )
            except Exception:
                pass
        return logged, rejected

    def worker_collect_milk(self, device_id: str, entries: list,
                            groups: list | None = None,
                            client_timestamp: str = "") -> tuple[int, list[dict]]:
        """Validate + record a milk collection (with optional non-cattle entries).

        Each entry is {cow_code, kg}. A cow with allowed=0 (dry, withdrawal,
        sick, heifer…) is rejected and never logged. When ``groups`` is given
        (tablet grouped report: [{name, entries, total_kg}]), it is flattened
        into the per-cow entries and the group names are recorded as the barn.
        Returns (logged_id, rejected).
        """
        did = str(device_id or "").strip()[:128]
        eff_dt = self._resolve_client_dt(client_timestamp)
        # Flatten a grouped report into a flat entry list if provided.
        group_names: list[str] = []
        if isinstance(groups, list) and groups:
            flat: list[dict] = []
            for g in groups:
                if not isinstance(g, dict):
                    continue
                gname = str(g.get("name") or "").strip()
                if gname and gname not in group_names:
                    group_names.append(gname)
                for e in (g.get("entries") if isinstance(g.get("entries"), list) else []):
                    if isinstance(e, dict):
                        flat.append(e)
            if flat:
                entries = flat

        cattle_entries: list[dict] = []
        species_entries: list[dict] = []
        for e in entries or []:
            if not isinstance(e, dict):
                continue
            sp_c = str(e.get("animal_type_code") or "").strip().lower()
            if sp_c and sp_c not in ("cow", "cows"):
                species_entries.append(e)
            else:
                cattle_entries.append(e)

        with self._lock:
            rows = self.con.execute(
                "SELECT cow_code, allowed, reason, reason_ar, group_name, pen_name FROM worker_milk_cows "
                "WHERE job_code='milk'"
            ).fetchall()
        allowed: dict[str, tuple[bool, str, str, str, str]] = {
            str(r["cow_code"]): (int(r["allowed"]) == 1,
                                 str(r["reason"] or ""), str(r["reason_ar"] or ""),
                                 str(r["group_name"] or ""), str(r["pen_name"] or ""))
            for r in rows
        }
        kept: list[dict] = []
        rejected: list[dict] = []
        for e in cattle_entries:
            code = str(e.get("cow_code") or "").strip()[:40]
            try:
                kg = float(e.get("kg"))
            except (TypeError, ValueError):
                kg = 0.0
            if kg < 0:
                kg = 0.0
            info = allowed.get(code)
            if info is None:
                rejected.append({"cow_code": code, "reason": "unknown", "reason_ar": "غير معروف"})
                continue
            if not info[0]:
                rejected.append({"cow_code": code, "reason": info[1], "reason_ar": info[2]})
                continue
            if kg <= 0:
                continue  # nothing entered for an allowed cow → skip silently
            kept.append({"cow_code": code, "kg": round(kg, 2),
                         "group_name": info[3], "pen_name": info[4]})
        logged = 0
        if kept:
            now_iso = eff_dt.isoformat()
            total_kg = round(sum(k["kg"] for k in kept), 2)
            who = self._worker_name(did) or did or "Worker"
            # Barn(s): explicit group names if the tablet sent them, else the
            # distinct pens the kept cows actually belong to (pen_name → group).
            barn = ", ".join(group_names) if group_names else ", ".join(
                dict.fromkeys((k["pen_name"] or k["group_name"]) for k in kept
                              if (k["pen_name"] or k["group_name"])))
            payload = {"entries": [{"cow_code": k["cow_code"], "kg": k["kg"]} for k in kept],
                       "total_kg": total_kg, "groups": groups or [], "barn": barn}
            with self._lock:
                cur = self.con.execute(
                    "INSERT INTO worker_job_log(worker_device_id, job_code, values_json, created_at) "
                    "VALUES(?,?,?,?)",
                    (did, "milk", json.dumps(payload, ensure_ascii=False, default=str), now_iso),
                )
                self.con.commit()
                logged = int(cur.lastrowid)
                # Persist into the REAL production table so the collection feeds
                # milk reports / dashboard. One row per (cow, day); the worker's kg
                # is added to any existing liters for that day (cumulative milking).
                day_iso = eff_dt.date().isoformat()
                for k in kept:
                    try:
                        self.con.execute(
                            "INSERT INTO cow_milk(cow_number, day, liters) VALUES(?,?,?) "
                            "ON CONFLICT(cow_number, day) DO UPDATE SET liters = liters + excluded.liters",
                            (k["cow_code"], day_iso, k["kg"]),
                        )
                    except Exception:
                        pass
                # Record the collection in the herd-level "Relevés laitiers"
                # (milk) table: add to the day's delivered liters + who/where.
                try:
                    mrow = self.con.execute(
                        "SELECT id, delivered FROM milk WHERE day=?", (day_iso,)
                    ).fetchone()
                    if mrow is not None:
                        new_del = float(mrow["delivered"] or 0) + total_kg
                        self.con.execute(
                            "UPDATE milk SET delivered=?, worker=?, barn=? WHERE id=?",
                            (round(new_del, 2), who, barn or None,
                             mrow["id"]))
                    else:
                        self.con.execute(
                            "INSERT INTO milk(day, delivered, worker, barn) VALUES(?,?,?,?)",
                            (day_iso, total_kg, who, barn or None))
                except Exception:
                    pass
                self.con.commit()
                try:
                    self._emit_write_hook("cow_milk")
                    self._emit_write_hook("milk")
                except Exception:
                    pass
            # Server-side notification: "<worker> a collecté <total> L" + details.
            uname = ""
            try:
                with self._lock:
                    wrow = self.con.execute(
                        "SELECT user_name FROM workers WHERE device_id=?", (did,)
                    ).fetchone()
                if wrow is not None:
                    uname = str(wrow["user_name"] or "").strip()
            except Exception:
                uname = ""
            who = uname or did or "Worker"
            details = ", ".join(f"{k['cow_code']}: {k['kg']} L" for k in kept)
            msg = f"Le worker {who} a collecté {total_kg} L de lait. Détails: {details}."
            try:
                self.add_notification(
                    key=f"milk_{did}_{logged}",
                    category="milk",
                    severity="info",
                    title="Collecte du lait",
                    message=msg,
                )
            except Exception:
                pass
        if species_entries:
            sp_logged, sp_rejected = self.worker_collect_species_production(
                did, species_entries, client_timestamp=eff_dt.isoformat()
            )
            if not logged and sp_logged:
                logged = sp_logged
            rejected.extend(sp_rejected)
        return logged, rejected

    def worker_special_item_done(self, task_id: int, item_id: int, done: bool,
                                 device_id: str = "",
                                 client_timestamp: str = "") -> bool:
        """Toggle one special-task item.

        When every item of the task is checked the task is marked done,
        attributed to the worker who finished it (done_by / done_at), and a
        notification is emitted so the server app shows the completion."""
        did = str(device_id or "").strip()[:128]
        done_iso = self._resolve_client_dt(client_timestamp).isoformat()
        with self._lock:
            cur = self.con.execute(
                "UPDATE worker_special_items SET done=? WHERE id=? AND task_id=?",
                (1 if done else 0, int(item_id), int(task_id)),
            )
            # If all items done → mark task done + attribute to the worker
            remaining = self.con.execute(
                "SELECT COUNT(*) AS c FROM worker_special_items WHERE task_id=? AND done=0",
                (int(task_id),),
            ).fetchone()
            just_finished = bool(remaining and int(remaining["c"]) == 0)
            if just_finished:
                who = self._worker_name(did) or did or "Worker"
                self.con.execute(
                    "UPDATE worker_special_tasks SET status='done', done_by=?, done_at=? "
                    "WHERE id=?",
                    (who, done_iso, int(task_id)),
                )
            elif not done:
                # unchecking after completion reopens the task
                self.con.execute(
                    "UPDATE worker_special_tasks SET status='open', done_by='', done_at='' "
                    "WHERE id=?",
                    (int(task_id),),
                )
            task_row = self.con.execute(
                "SELECT id, title_fr, title_ar FROM worker_special_tasks WHERE id=?",
                (int(task_id),),
            ).fetchone()
            self.con.commit()
            updated = cur.rowcount > 0
        if updated and just_finished and task_row is not None:
            title = str(task_row["title_fr"] or task_row["title_ar"] or "")
            try:
                self.add_notification(
                    key=f"special_done_{int(task_id)}",
                    category="task",
                    severity="info",
                    title="Tâche spéciale terminée",
                    message=f"Le worker {who} a terminé la tâche « {title} ».",
                )
            except Exception:
                pass
        return updated

    def add_worker_special_task(self, title_fr: str, title_ar: str, kind: str, pen_id,
                                notes: str, due_date: str, items: list[dict] | None,
                                device_id: str = "", assigned_device_id: str = "",
                                assigned_name: str = "") -> int:
        """Create a targeted task for a farm worker (shown on their tablet).

        `items` is the checklist the worker ticks off: one entry per animal
        (`{"animal_id", "animal_number", "kind"}`). A task must own at least one
        item — that is what the tablet marks as done to complete the task.

        `assigned_device_id` is the tablet the task is sent to (empty = every
        tablet). `device_id` is only used to record who created the task."""
        who = self._worker_name(device_id) or ""
        target = str(assigned_device_id or "").strip()
        target_name = str(assigned_name or "").strip()
        now_iso = self._utc_now().isoformat()
        with self._lock:
            cur = self.con.execute(
                "INSERT INTO worker_special_tasks(title_fr, title_ar, kind, pen_id, notes, "
                "due_date, status, created_at, assigned_device_id, assigned_name) "
                "VALUES(?,?,?,?,?,?,?,?,?,?)",
                (str(title_fr or "").strip(), str(title_ar or title_fr or "").strip(),
                 str(kind or "vet").strip()[:24], pen_id, str(notes or "").strip()[:500],
                 str(due_date or "").strip()[:10], "open", now_iso, target or None,
                 target_name or None),
            )
            tid = int(cur.lastrowid)
            for it in items or []:
                self.con.execute(
                    "INSERT INTO worker_special_items(task_id, animal_id, animal_number, kind, done) "
                    "VALUES(?,?,?,?,0)",
                    (tid, it.get("animal_id"), str(it.get("animal_number") or ""),
                     str(it.get("kind") or "cow")[:20]),
                )
            self.con.commit()
        try:
            self.add_notification(
                key=f"special_new_{tid}",
                category="task",
                severity="info",
                title="Nouvelle tâche worker",
                message=(f"Tâche « {str(title_fr or title_ar or '').strip()} » créée"
                         + (f" par {who}" if who else "")
                         + (f" et envoyée à {target_name}."
                            if target_name else " et envoyée aux tablettes.")),
            )
        except Exception:
            pass
        return tid

    def delete_worker_special_task(self, task_id: int) -> bool:
        """Delete a target task that has not been executed yet.

        An executed task is kept: it is the worker's history entry (done_by /
        done_at) shown in the Tasks page."""
        tid = int(task_id)
        with self._lock:
            row = self.con.execute(
                "SELECT status FROM worker_special_tasks WHERE id=?", (tid,)
            ).fetchone()
            if row is None:
                raise ValueError("Tâche introuvable.")
            if str(row["status"] or "open") == "done":
                raise ValueError("Tâche déjà exécutée par un worker : elle est conservée dans l'historique.")
            self.con.execute("DELETE FROM worker_special_items WHERE task_id=?", (tid,))
            self.con.execute("DELETE FROM worker_special_tasks WHERE id=?", (tid,))
            self.con.commit()
            return True

    def _milk_cows_missing_pen(self) -> bool:
        """True when any milk cow has no pen_name yet (forces a re-sync so
        existing rows get backfilled after the pen_name column was added)."""
        try:
            with self._lock:
                r = self.con.execute(
                    "SELECT COUNT(*) AS c FROM worker_milk_cows "
                    "WHERE job_code='milk' AND (pen_name IS NULL OR pen_name='')"
                ).fetchone()
            return bool(r and int(r["c"]) > 0)
        except Exception:
            return False

    def _sync_milk_cows(self) -> None:
        """(Re)build the milk-pen cow list from the REAL `cows` table.

        Eligibility is derived with logic.cow_status(): a cow is blocked when
        it is dry (dry_date passed, or calving within dry_before_calving days)
        or has no known lactation. Expected yield = average of its latest
        cow_milk records. Runs once per day (guarded by a settings stamp); the
        demo seed is replaced automatically as soon as the herd has cows.
        """
        today = self._utc_now().date()
        today_iso = today.isoformat()
        with self._lock:
            stamped = self.con.execute(
                "SELECT value FROM settings WHERE key='milk_cows_synced_date'"
            ).fetchone()
            cows = self.con.execute("SELECT * FROM cows ORDER BY number").fetchall()
            existing = self.con.execute(
                "SELECT COUNT(*) AS c FROM worker_milk_cows WHERE job_code='milk'"
            ).fetchone()
            group_names = {int(r["id"]): str(r["name"] or "") for r in
                           self.con.execute("SELECT id, name FROM cow_groups").fetchall()}
            # Physical pen per cow: animals.current_pen_id → pens.name (fallback code).
            pen_names = {int(r["id"]): str(r["name"] or r["code"] or "") for r in
                         self.con.execute("SELECT id, name, code FROM pens").fetchall()}
            pen_by_number: dict[str, int] = {}
            for a in self.con.execute(
                    "SELECT number, current_pen_id FROM animals").fetchall():
                if a["current_pen_id"] is not None:
                    pen_by_number[str(a["number"] or "")] = int(a["current_pen_id"])
        if not cows:
            return
        if (stamped and str(stamped["value"]) == today_iso
                and existing and int(existing["c"]) > 0
                and not self._milk_cows_missing_pen()):
            return
        cfg = self.settings()
        dry_before = int(cfg.get("dry_before_calving", 60) or 60)
        # Recent milk average per cow (latest records first).
        recent: dict[str, list[float]] = {}
        try:
            with self._lock:
                for r in self.con.execute(
                    "SELECT cow_number, liters FROM cow_milk ORDER BY id DESC LIMIT 5000"
                ).fetchall():
                    try:
                        recent.setdefault(str(r["cow_number"]), []).append(float(r["liters"] or 0))
                    except (TypeError, ValueError):
                        continue
        except Exception:
            recent = {}
        rows = []
        for cow in cows:
            num = str(cow["number"] or "").strip()
            if not num:
                continue
            try:
                st = L.cow_status(dict(cow), today, cfg)
            except Exception:
                st = {}
            dry_date = L.parse_date(cow["dry_date"])
            is_dry = bool(dry_date and dry_date <= today)
            d_calv = st.get("days_to_calving")
            if not is_dry and d_calv is not None and d_calv <= dry_before:
                is_dry = True
            if is_dry:
                allowed, reason, reason_ar = 0, "Tarissement", "جفاف"
            elif st.get("lact_avg") is None:
                allowed, reason, reason_ar = 0, "Pas de lactation", "بدون إنتاج"
            else:
                allowed, reason, reason_ar = 1, "", ""
            vals = recent.get(num) or []
            exp = round(sum(vals) / len(vals), 1) if vals else 0.0
            race = (cow["race"] or "").strip()
            name = (race + " · " + num) if race else ("N° " + num)
            gname = ""
            try:
                gid = cow["group_id"]
                if gid is not None:
                    gname = group_names.get(int(gid), "")
            except (KeyError, TypeError, ValueError):
                gname = ""
            # Physical pen the cow currently occupies (individual-pen basis).
            pname = ""
            try:
                pid = pen_by_number.get(num)
                if pid is not None:
                    pname = pen_names.get(pid, "")
            except (KeyError, TypeError, ValueError):
                pname = ""
            if not pname:
                pname = gname  # fall back to the ration group / barn
            rows.append((num, name, allowed, reason, reason_ar, exp, gname, pname))
        with self._lock:
            self.con.execute("DELETE FROM worker_milk_cows WHERE job_code='milk'")
            for order, (code, name, ok, reason, reason_ar, exp, gname, pname) in enumerate(rows, 1):
                self.con.execute(
                    "INSERT INTO worker_milk_cows(job_code,cow_code,cow_name,allowed,reason,reason_ar,expected_kg,sort_order,group_name,pen_name) "
                    "VALUES('milk',?,?,?,?,?,?,?,?,?)",
                    (code, name, ok, reason, reason_ar, exp, order, gname, pname))
            self.con.execute(
                "INSERT INTO settings(key,value) VALUES('milk_cows_synced_date',?) "
                "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                (today_iso,))
            self.con.commit()

    def _seed_worker_jobs(self) -> None:
        """Seed default daily jobs + a demo special task on first run."""
        defaults = [
            ("milk", "Collecte du lait", "جمع الحليب", "milk", "L", "milk", 1),
            ("feed", "Alimentation", "التغذية", "feed", "kg", "feed", 2),
            ("count", "Comptage des animaux", "عدّ الحيوانات", "count", "têtes", "animals", 3),
            ("water", "Eau & abreuvement", "الماء والسقي", "water", "L", "water", 4),
            ("pen_check", "Contrôle des parcs", "فحص الحظائر", "check", "", "pens", 5),
        ]
        with self._lock:
            for code, fr, ar, kind, unit, icon, order in defaults:
                self.con.execute(
                    "INSERT OR IGNORE INTO worker_jobs(code,title_fr,title_ar,kind,unit,icon,sort_order,active) "
                    "VALUES(?,?,?,?,?,?,?,1)", (code, fr, ar, kind, unit, icon, order))
            # Demo special task with attached cow list (only if none exist)
            cnt = self.con.execute("SELECT COUNT(*) AS c FROM worker_special_tasks").fetchone()
            if not cnt or int(cnt["c"]) == 0:
                now_iso = self._utc_now().isoformat()
                cur = self.con.execute(
                    "INSERT INTO worker_special_tasks(title_fr,title_ar,kind,pen_id,notes,due_date,status,created_at) "
                    "VALUES(?,?,?,?,?,?,?,?)",
                    ("Emmener cette liste de vaches au vétérinaire",
                     "أخذ هذه القائمة من الأبقار إلى الطبيب البيطري",
                     "vet", 1, "Liste de contrôle vétérinaire — isolement requis.",
                     now_iso[:10], "open", now_iso),
                )
                tid = int(cur.lastrowid)
                for cow_id, num in [(1, "FR 215"), (2, "FR 402"), (3, "G 118")]:
                    self.con.execute(
                        "INSERT INTO worker_special_items(task_id,animal_id,animal_number,kind,done) "
                        "VALUES(?,?,?,?,0)", (tid, cow_id, num, "cow"))
            # Demo milk-pen cow list: some allowed, some blocked (dry / withdrawal / heifer)
            cnt = self.con.execute("SELECT COUNT(*) AS c FROM worker_milk_cows").fetchone()
            if not cnt or int(cnt["c"]) == 0:
                demo = [
                    ("FR 215", "N° 215", 1, "", "", 12.5, 1),
                    ("FR 402", "N° 402", 1, "", "", 10.0, 2),
                    ("FR 318", "N° 318", 0, "Tarissement", "جفاف", 0.0, 3),
                    ("FR 507", "N° 507", 0, "Délai d'attente (lait)", "فترة سحب الحليب", 0.0, 4),
                    ("G 118", "Génisse 118", 0, "Génisse non allaitante", "عجلة غير مرضعة", 0.0, 5),
                    ("FR 620", "N° 620", 1, "", "", 14.2, 6),
                ]
                for code, name, ok, reason, reason_ar, exp, order in demo:
                    self.con.execute(
                        "INSERT INTO worker_milk_cows(job_code,cow_code,cow_name,allowed,reason,reason_ar,expected_kg,sort_order) "
                        "VALUES('milk',?,?,?,?,?,?,?)",
                        (code, name, ok, reason, reason_ar, exp, order))
            self.con.commit()

    # ======================================================= Assistant Custom Training
    @staticmethod
    def _training_row_to_dict(row) -> dict:
        raw_triggers = row["triggers"] or "[]"
        try:
            triggers = json.loads(raw_triggers)
            if not isinstance(triggers, list):
                triggers = []
        except Exception:
            triggers = []
        return {
            "id": int(row["id"]),
            "entry_type": str(row["entry_type"] or "fact"),
            "lang": str(row["lang"] or "fr"),
            "title": str(row["title"] or ""),
            "triggers": [str(x).strip() for x in triggers if str(x).strip()],
            "content": str(row["content"] or ""),
            "else_content": str(row["else_content"] or ""),
            "condition_expr": str(row["condition_expr"] or ""),
            "formula_expr": str(row["formula_expr"] or ""),
            "unit": str(row["unit"] or ""),
            "category": str(row["category"] or "general"),
            "enabled": bool(int(row["enabled"] if row["enabled"] is not None else 1)),
            "created_at": str(row["created_at"] or ""),
            "updated_at": str(row["updated_at"] or ""),
        }

    def list_assistant_training(self, lang: str | None = None, enabled_only: bool = False) -> list[dict]:
        clauses = []
        params: list = []
        if lang and lang in ("ar", "fr", "en"):
            clauses.append("lang = ?")
            params.append(lang)
        if enabled_only:
            clauses.append("enabled = 1")
        where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
        with self._lock:
            rows = self.con.execute(
                f"SELECT * FROM assistant_training{where} ORDER BY id DESC",
                tuple(params),
            ).fetchall()
        return [self._training_row_to_dict(r) for r in rows]

    def get_assistant_training(self, entry_id: int) -> dict | None:
        with self._lock:
            row = self.con.execute(
                "SELECT * FROM assistant_training WHERE id=?",
                (int(entry_id),),
            ).fetchone()
        return self._training_row_to_dict(row) if row else None

    def save_assistant_training(self, payload: dict) -> dict:
        from asstant import custom_training as ct
        p = dict(payload or {})
        etype = str(p.get("entry_type") or "fact").strip().lower()
        if etype not in ct.SUPPORTED_ENTRY_TYPES:
            raise ValueError(f"Type d'entraînement invalide : {etype}")
        lang = str(p.get("lang") or "fr").strip().lower()
        if lang not in ct.SUPPORTED_LANGS:
            raise ValueError(f"Langue invalide : {lang}")
        title = str(p.get("title") or "").strip()
        if not title:
            raise ValueError("Le titre est obligatoire.")

        raw_trig = p.get("triggers")
        if isinstance(raw_trig, str):
            triggers = [x.strip() for x in raw_trig.splitlines() if x.strip()]
        elif isinstance(raw_trig, list):
            triggers = [str(x).strip() for x in raw_trig if str(x).strip()]
        else:
            triggers = []
        if not triggers:
            triggers = [title]

        content = str(p.get("content") or "").strip()
        else_content = str(p.get("else_content") or "").strip()
        condition_expr = str(p.get("condition_expr") or "").strip()
        formula_expr = str(p.get("formula_expr") or "").strip()
        unit = str(p.get("unit") or "").strip()
        category = str(p.get("category") or "general").strip() or "general"
        enabled = 1 if p.get("enabled", True) else 0

        if etype == "fact" and not content:
            raise ValueError("Le texte de connaissance / réponse est obligatoire.")
        if etype == "condition":
            if not condition_expr:
                raise ValueError("La condition à évaluer est obligatoire.")
            ct.validate_expr(condition_expr, mode="bool")
            if not content:
                raise ValueError("La réponse lorsque la condition est vraie est obligatoire.")
        if etype == "calculation":
            if not formula_expr:
                raise ValueError("La formule de calcul est obligatoire.")
            ct.validate_expr(formula_expr, mode="math")

        trig_json = json.dumps(list(dict.fromkeys(triggers)), ensure_ascii=False)
        entry_id = p.get("id")
        with self._lock:
            if entry_id not in (None, "", 0):
                eid = int(entry_id)
                cur = self.con.execute(
                    "UPDATE assistant_training SET "
                    "entry_type=?, lang=?, title=?, triggers=?, content=?, else_content=?, "
                    "condition_expr=?, formula_expr=?, unit=?, category=?, enabled=?, "
                    "updated_at=CURRENT_TIMESTAMP WHERE id=?",
                    (etype, lang, title, trig_json, content, else_content,
                     condition_expr, formula_expr, unit, category, enabled, eid),
                )
                if cur.rowcount == 0:
                    raise ValueError("Élément introuvable.")
            else:
                cur = self.con.execute(
                    "INSERT INTO assistant_training("
                    "entry_type, lang, title, triggers, content, else_content, "
                    "condition_expr, formula_expr, unit, category, enabled"
                    ") VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                    (etype, lang, title, trig_json, content, else_content,
                     condition_expr, formula_expr, unit, category, enabled),
                )
                eid = int(cur.lastrowid)
            self.con.commit()
        return self.get_assistant_training(eid) or {}

    def toggle_assistant_training(self, entry_id: int, enabled: bool) -> dict:
        with self._lock:
            self.con.execute(
                "UPDATE assistant_training SET enabled=?, updated_at=CURRENT_TIMESTAMP WHERE id=?",
                (1 if enabled else 0, int(entry_id)),
            )
            self.con.commit()
        return self.get_assistant_training(int(entry_id)) or {}

    def delete_assistant_training(self, entry_id: int) -> bool:
        with self._lock:
            cur = self.con.execute("DELETE FROM assistant_training WHERE id=?", (int(entry_id),))
            self.con.commit()
            return cur.rowcount > 0




