"""Initialisation SQLite, migrations de phase 1, CRUD générique, parcs, paramètres et sauvegardes."""
from __future__ import annotations

import csv
import hashlib
import hmac
import json
import math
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
from backend.code_preload import (
    normalize_straw_type as _preload_normalize_straw_type,
    validate_insemination_entry as _preload_validate_insemination,
)
from backend.code_preload.default_values import STRAW_TYPE_KEYS
from .schema import (
    ANIMAL_TYPES,
    CATEGORY_FR_NAMES,
    HEALTH_EVENT_TYPES,
    LEGACY_EVENT_FIELDS,
    SCHEMA,
    TABLES,
)


class CoreCrudMixin:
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
