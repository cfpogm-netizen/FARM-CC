"""Migration idempotente, nettoyages & validation SQLite — extrait de services/farm_expansion.py (comportement inchangé).
"""
from __future__ import annotations

import json
import re
import sqlite3
import tempfile
from datetime import date, datetime
from pathlib import Path
from typing import Any

from ._base import (
    WAREHOUSE_CATEGORIES, PRESET_ANIMAL_TYPES, PRESET_CROP_TYPES,
    EXPANSION_SCHEMA, _is_forbidden_pork
)
from .lego_catalog import seed_lego_catalog


def _migrate_sheep_live_production(db) -> None:
    """Ajout strictement additif & idempotent : active ``live_production`` pour les brebis
    sans toucher les autres types, ni les custom types, ni les autres espèces.
    N'a d'effet que sur l'espèce ``sheep`` quand une ligne de réglages existe déjà."""
    con = db.con
    row = con.execute(
        "SELECT settings_json FROM species_settings WHERE animal_type_code='sheep'"
    ).fetchone()
    if not row or not row["settings_json"]:
        return  # aucune ligne enregistrée : les défauts (avec live_production) s'appliquent déjà
    try:
        doc = json.loads(row["settings_json"])
    except Exception:  # noqa: BLE001
        return
    prod = doc.get("production")
    if not isinstance(prod, dict):
        return
    enabled = prod.get("enabled_types")
    if not isinstance(enabled, list) or "live_production" in enabled:
        return  # déjà actif ou section absente : rien à faire
    prod["enabled_types"] = list(enabled) + ["live_production"]
    con.execute(
        "UPDATE species_settings SET settings_json=?, updated_at=CURRENT_TIMESTAMP WHERE animal_type_code='sheep'",
        (json.dumps(doc, ensure_ascii=False),),
    )


def apply_expansion_migration(db) -> None:
    """Apply idempotent schema updates, seed presets, and migrate legacy cow data."""
    con = db.con
    con.executescript(EXPANSION_SCHEMA)

    # Colonnaires additifs programme ovin (lots, croissance, lait, filiation) & aviculture sur species_animals
    for col, typ in (("lot", "TEXT"), ("bw_kg", "REAL"), ("w30_kg", "REAL"), ("w90_kg", "REAL"),
                     ("milk_yield", "REAL"), ("sire_ref", "TEXT"), ("dam_ref", "TEXT"), ("color", "TEXT"),
                     # Modules optionnels : groupes et généalogie.
                     ("group_name", "TEXT"), ("dam_id", "INTEGER"), ("sire_id", "INTEGER"),
                     # Organisation avicole / lots optionnelle (objectif, stade d'âge, cycle, attributs libres).
                     ("production_purpose", "TEXT"), ("age_stage", "TEXT"),
                     ("batch_cycle", "TEXT"), ("custom_attrs_json", "TEXT"),
                     ("photo_path", "TEXT")):
        db._ensure_column("species_animals", col, typ)
    # Index sur group_name : créé ici (et non dans EXPANSION_SCHEMA) car la
    # colonne vient d'être ajoutée de façon additive aux bases existantes.
    con.execute(
        "CREATE INDEX IF NOT EXISTS idx_species_animals_group "
        "ON species_animals(animal_type_code, group_name)"
    )
    # Comptage des têtes vendues en production vivante (agneaux au poids vif)
    db._ensure_column("species_production_logs", "head_count", "INTEGER")
    # Règle de calcul + unité/poids figés au moment du relevé (aucune perte de
    # configuration si le catalogue change ensuite).
    db._ensure_column("species_production_logs", "calculation_method", "TEXT")
    db._ensure_column("species_production_logs", "unit_weight", "REAL")
    db._ensure_column("species_production_logs", "computed_value", "REAL")
    # Gestion par produit : prix unitaire, destination (sold/stored/used),
    # lot/client, export entrepôt et lien vers la transaction financière.
    db._ensure_column("species_production_logs", "unit_price", "REAL")
    db._ensure_column("species_production_logs", "disposition", "TEXT DEFAULT 'sold'")
    db._ensure_column("species_production_logs", "lot_or_batch", "TEXT")
    db._ensure_column("species_production_logs", "warehouse_item_id", "INTEGER")
    db._ensure_column("species_production_logs", "transaction_id", "INTEGER")
    db._ensure_column("species_production_logs", "metric_key", "TEXT")
    db._ensure_column("species_production_logs", "revenue_pinned", "INTEGER NOT NULL DEFAULT 0")
    db._ensure_column("animal_groups", "priority", "INTEGER NOT NULL DEFAULT 100")
    db._ensure_column("care_tasks", "source", "TEXT")
    db._ensure_column("care_tasks", "stage_key", "TEXT")
    db._ensure_column("species_nutrition_logs", "transaction_id", "INTEGER")
    db._ensure_column("species_health_logs", "transaction_id", "INTEGER")
    con.execute(
        "UPDATE species_production_logs SET disposition='sold' WHERE disposition IS NULL OR disposition=''"
    )
    # Activer live_production pour le réglage ovin existant (additif, idempotent)
    _migrate_sheep_live_production(db)

    # Extend existing cow tables cleanly for multi-species + shape + financial tags
    for tbl in ("cows", "heifers", "calves", "cow_groups", "feeds"):
        db._ensure_column(tbl, "animal_type_code", "TEXT DEFAULT 'cows'")
        con.execute(
            f"UPDATE {tbl} SET animal_type_code='cows' WHERE animal_type_code IS NULL OR animal_type_code=''"
        )

    db._ensure_column("pens", "animal_type_code", "TEXT DEFAULT 'cows'")
    db._ensure_column("pens", "habitat_type", "TEXT DEFAULT 'pen'")
    db._ensure_column("pens", "shape", "TEXT DEFAULT 'rectangle'")
    db._ensure_column("pens", "length_m", "REAL")
    db._ensure_column("pens", "width_m", "REAL")
    db._ensure_column("pens", "depth_m", "REAL")
    db._ensure_column("pens", "volume_m3", "REAL")
    db._ensure_column("pens", "water_temp_c", "REAL")
    db._ensure_column("pens", "water_ph", "REAL")
    db._ensure_column("pens", "dissolved_oxygen", "REAL")
    db._ensure_column("pens", "notes", "TEXT")
    con.execute("UPDATE pens SET animal_type_code='cows' WHERE animal_type_code IS NULL OR animal_type_code=''")
    con.execute("UPDATE pens SET habitat_type='pen' WHERE habitat_type IS NULL OR habitat_type=''")
    con.execute("UPDATE pens SET shape='rectangle' WHERE shape IS NULL OR shape=''")

    for tbl in ("transactions", "costs"):
        db._ensure_column(tbl, "tx_type", "TEXT DEFAULT 'expense'")
        db._ensure_column(tbl, "scope", "TEXT DEFAULT 'species'")
        db._ensure_column(tbl, "animal_type_code", "TEXT DEFAULT 'cows'")
        db._ensure_column(tbl, "crop_type_code", "TEXT")
        con.execute(f"UPDATE {tbl} SET tx_type='expense' WHERE tx_type IS NULL OR tx_type=''")
        con.execute(f"UPDATE {tbl} SET scope='species' WHERE scope IS NULL OR scope=''")
        con.execute(
            f"UPDATE {tbl} SET animal_type_code='cows' WHERE (animal_type_code IS NULL OR animal_type_code='') AND scope='species'"
        )

    for col, typ in (
        ("title", "TEXT"),
        ("subcategory", "TEXT"),
        ("custom_category", "TEXT"),
        ("is_recurring", "INTEGER NOT NULL DEFAULT 0"),
        ("recurrence_interval", "TEXT NOT NULL DEFAULT 'monthly'"),
        ("payment_status", "TEXT NOT NULL DEFAULT 'paid'"),
        ("amount_paid", "REAL"),
        ("due_date", "TEXT"),
    ):
        db._ensure_column("costs", col, typ)
    con.execute("UPDATE costs SET is_recurring=0 WHERE is_recurring IS NULL")
    con.execute("UPDATE costs SET recurrence_interval='monthly' WHERE recurrence_interval IS NULL OR recurrence_interval=''")
    con.execute("UPDATE costs SET payment_status='paid' WHERE payment_status IS NULL OR payment_status=''")

    # Upgrade legacy default farm_name silently when it is literally old "Cows farm"
    row_fn = con.execute("SELECT value FROM settings WHERE key='farm_name'").fetchone()
    if row_fn and str(row_fn["value"] or "").strip().lower() in ("cows farm", "caws farm", ""):
        con.execute("UPDATE settings SET value='Animals farm' WHERE key='farm_name'")

    # Seed animal presets once (strictly excluding pork). The marker makes the
    # first-start default removable: once the user deletes/hides "Cows" it is
    # never silently re-created on the next startup.
    seeded = con.execute(
        "SELECT value FROM settings WHERE key='animal_presets_seeded'"
    ).fetchone()
    if seeded is None:
        for p in PRESET_ANIMAL_TYPES:
            assert not _is_forbidden_pork(p["code"]) and not _is_forbidden_pork(p["name"])
            con.execute(
                """INSERT INTO animal_types(
                    code, name, name_fr, name_ar, icon, is_preset, enabled,
                    habitat_type, default_shape, unit_label, tracking_mode, sort_order
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)
                ON CONFLICT(code) DO NOTHING""",
                (
                    p["code"], p["name"], p["name_fr"], p["name_ar"], p["icon"],
                    p["is_preset"], p["enabled"], p["habitat_type"], p["default_shape"],
                    p["unit_label"], p["tracking_mode"], p["sort_order"],
                ),
            )
        con.execute(
            "INSERT INTO settings(key,value) VALUES('animal_presets_seeded','1') "
            "ON CONFLICT(key) DO UPDATE SET value='1'"
        )
    # Aucun verrou : « Cows » est un animal par défaut comme un autre, que
    # l'utilisateur peut masquer ou supprimer sans perdre ses données.

    # Seed crop presets
    for c in PRESET_CROP_TYPES:
        con.execute(
            """INSERT INTO crop_types(
                code, name, name_fr, name_ar, icon, is_preset, enabled,
                default_unit, expected_yield_per_ha, growth_days, dry_matter_pct, sort_order
            ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)
            ON CONFLICT(code) DO NOTHING""",
            (
                c["code"], c["name"], c["name_fr"], c["name_ar"], c["icon"],
                c["is_preset"], c["enabled"], c["default_unit"], c["expected_yield_per_ha"],
                c["growth_days"], c["dry_matter_pct"], c["sort_order"],
            ),
        )

    # Clean invalid/corrupted placeholder rows in central warehouse without touching real user or harvested stock
    clean_warehouse_placeholders(db, commit=False)
    seed_lego_catalog(db, commit=False)
    con.commit()


_PLACEHOLDER_WH_RE = re.compile(
    r"^(?:test(?:\s*\d+)?|demo(?:\s*\d+)?|sample(?:\s*\d+)?|placeholder(?:\s*\d+)?|dummy(?:\s*\d+)?|"
    r"item\s*\d*|article\s*test|foo|bar|baz|xxx+|n/a|none|null|undefined|تجربة|مثال\s*\d*)$",
    re.IGNORECASE,
)


def _is_placeholder_warehouse_row(row: sqlite3.Row | dict) -> bool:
    name = str(row["name"] or "").strip()
    if not name:
        return True
    # Protect any item exported from a real crop harvest
    if row["source_harvest_id"] not in (None, "", 0, "0"):
        return False
    # Migrated legacy animal-feed rows keep their stock here: never clean them
    if _is_migrated_feed_batch(row["batch_id"]):
        return False
    qty = float(row["quantity"] or 0)
    if qty < 0:
        return True
    if _PLACEHOLDER_WH_RE.match(name):
        return qty <= 0
    cat = str(row["category"] or "").strip().lower()
    notes = str(row["notes"] or "").strip().lower()
    if cat not in WAREHOUSE_CATEGORIES and ("placeholder" in notes or "dummy" in notes) and qty <= 0:
        return True
    if ("placeholder" in name.lower() or "dummy" in name.lower()) and qty <= 0:
        return True
    return False


def clean_warehouse_placeholders(db, *, commit: bool = True) -> dict:
    """Remove invalid/corrupted placeholder rows from warehouse_items safely."""
    rows = db.con.execute("SELECT * FROM warehouse_items").fetchall()
    removed_ids: list[int] = []
    removed_names: list[str] = []
    for r in rows:
        if _is_placeholder_warehouse_row(r):
            removed_ids.append(int(r["id"]))
            removed_names.append(str(r["name"] or f"#{r['id']}"))
    if removed_ids:
        ph = ",".join("?" for _ in removed_ids)
        db.con.execute(f"DELETE FROM warehouse_movements WHERE item_id IN ({ph})", removed_ids)
        db.con.execute(f"DELETE FROM species_feed_links WHERE warehouse_item_id IN ({ph})", removed_ids)
        db.con.execute(f"DELETE FROM warehouse_items WHERE id IN ({ph})", removed_ids)
    if commit:
        db.con.commit()
    return {"removed_count": len(removed_ids), "removed_ids": removed_ids, "removed_names": removed_names}


# Batch markers identifying legacy feed rows migrated into the central warehouse
_FODDER_MIGRATION_PREFIX = "fodder-migration-"
_FEED_MIGRATION_PREFIX = "feed-migration-"
_MIGRATED_FEED_MARKERS = (_FODDER_MIGRATION_PREFIX, _FEED_MIGRATION_PREFIX)


def _is_migrated_feed_batch(batch_id: Any) -> bool:
    """True when a batch_id marks a legacy feed row migrated into the central warehouse."""
    return str(batch_id or "").startswith(_MIGRATED_FEED_MARKERS)


def _migrate_feed_batch_to_warehouse(
    db,
    *,
    batch_id: str,
    name: str,
    target_kg: float,
    unit_cost: float,
    animal_type_code: str,
    source_label: str,
    source_id: int,
    notes: str = "",
) -> str:
    """Move ``target_kg`` of legacy animal-storage stock into the central warehouse.

    Creates the warehouse item (plus an ``in`` migration movement and the
    ``species_feed_links`` row for the animal species) when the batch marker is
    new; when the marker already exists it tops the item up (the legacy table
    was restocked since the last migration) and records a second ``in``
    movement. Idempotent: with zero legacy stock it is a no-op.
    Returns ``"created"``, ``"synced"`` or ``"skipped"``.
    """
    con = db.con
    target_kg = round(float(target_kg or 0.0), 3)
    if target_kg <= 0:
        return "skipped"
    animal_code = str(animal_type_code or "cows").strip() or "cows"
    existing = con.execute(
        "SELECT id, quantity FROM warehouse_items WHERE batch_id=?", (batch_id,)
    ).fetchone()
    if existing is None:
        cur = con.execute(
            """INSERT INTO warehouse_items(
                batch_id, name, category, animal_type_code, quantity, unit, unit_cost, notes
            ) VALUES(?,?,?,?,?,?,?,?)""",
            (batch_id, name, "feed", animal_code, target_kg, "kg", round(float(unit_cost or 0.0), 3), notes or None),
        )
        item_id = int(cur.lastrowid)
        new_qty = target_kg
        status = "created"
    else:
        item_id = int(existing["id"])
        new_qty = round(float(existing["quantity"] or 0.0) + target_kg, 3)
        con.execute(
            "UPDATE warehouse_items SET quantity=?, updated_at=CURRENT_TIMESTAMP WHERE id=?",
            (new_qty, item_id),
        )
        status = "synced"
    con.execute(
        """INSERT INTO warehouse_movements(
            item_id, movement_type, quantity_delta, balance_after, unit, ref_type, ref_id, reason, movement_date
        ) VALUES(?,?,?,?,?,?,?,?,?)""",
        (item_id, "in", target_kg, new_qty, "kg", "migration", source_id, source_label, date.today().isoformat()),
    )
    # Keep the feed linked to its animal species so the nutrition page offers it.
    con.execute(
        """INSERT INTO species_feed_links(animal_type_code, warehouse_item_id, is_active)
           VALUES(?,?,1)
           ON CONFLICT(animal_type_code, warehouse_item_id) DO NOTHING""",
        (animal_code, item_id),
    )
    return status


def migrate_animal_feeds_to_warehouse(db, *, commit: bool = True) -> dict:
    """Move legacy animal-storage feed stock into the central warehouse.

    Idempotent: each legacy row is tracked by a batch marker
    (``fodder-migration-<idx>`` / ``feed-migration-<id>``), so re-opening the
    database never duplicates items; restocked legacy rows only top up their
    existing warehouse item. On success the duplicated legacy stock is zeroed
    so ``warehouse_items`` stays the single source of stock truth.
    """
    con = db.con
    summary = {"created": 0, "synced": 0, "zeroed_fodder": 0, "zeroed_feeds": 0, "skipped": 0}

    # 1. fodder_feeds — stock lives in unit counts (stock_units x kg_per_unit -> kg)
    for r in con.execute("SELECT * FROM fodder_feeds ORDER BY idx").fetchall():
        r = dict(r)
        idx = int(r["idx"])
        name = str(r.get("name") or "").strip()
        if not name:
            continue
        target_kg = float(r.get("stock_units") or 0.0) * float(r.get("kg_per_unit") or 0.0)
        notes = []
        if str(r.get("name_fr") or "").strip():
            notes.append(f"FR : {str(r['name_fr']).strip()}")
        if str(r.get("name_ar") or "").strip():
            notes.append(f"AR : {str(r['name_ar']).strip()}")
        notes.append(f"Migré depuis fodder_feeds #{idx}")
        status = _migrate_feed_batch_to_warehouse(
            db,
            batch_id=f"{_FODDER_MIGRATION_PREFIX}{idx}",
            name=name,
            target_kg=target_kg,
            unit_cost=float(r.get("price_per_kg") or 0.0),
            animal_type_code="cows",
            source_label=f"Migration des stocks d'alimentation (fodder_feeds #{idx})",
            source_id=idx,
            notes=" ; ".join(notes),
        )
        if status in ("created", "synced"):
            summary[status] += 1
            con.execute("UPDATE fodder_feeds SET stock_units=0 WHERE idx=?", (idx,))
            summary["zeroed_fodder"] += 1
        else:
            summary["skipped"] += 1

    # 2. feeds — rows linked to fodder_feeds (fodder_idx set) carry duplicate stock
    #    already migrated above: only clear it. Standalone rows migrate on their own.
    for r in con.execute("SELECT * FROM feeds ORDER BY id").fetchall():
        r = dict(r)
        fid = int(r["id"])
        name = str(r.get("name") or "").strip()
        if not name:
            continue
        qty = float(r.get("qty") or 0.0)
        if r.get("fodder_idx") is not None:
            if qty > 0:
                con.execute("UPDATE feeds SET qty=0 WHERE id=?", (fid,))
                summary["zeroed_feeds"] += 1
            continue
        if qty <= 0:
            continue
        animal_code = str(r.get("animal_type_code") or "cows").strip() or "cows"
        notes = []
        if str(r.get("name_fr") or "").strip() and str(r.get("name_fr")).strip() != name:
            notes.append(f"FR : {str(r['name_fr']).strip()}")
        if str(r.get("name_ar") or "").strip() and str(r.get("name_ar")).strip() != name:
            notes.append(f"AR : {str(r['name_ar']).strip()}")
        notes.append(f"Migré depuis feeds #{fid}")
        status = _migrate_feed_batch_to_warehouse(
            db,
            batch_id=f"{_FEED_MIGRATION_PREFIX}{fid}",
            name=name,
            target_kg=qty,
            unit_cost=float(r.get("price_per_kg") or r.get("price") or 0.0),
            animal_type_code=animal_code,
            source_label=f"Migration des stocks d'alimentation (feeds #{fid})",
            source_id=fid,
            notes=" ; ".join(notes),
        )
        if status in ("created", "synced"):
            summary[status] += 1
            con.execute("UPDATE feeds SET qty=0 WHERE id=?", (fid,))
            summary["zeroed_feeds"] += 1
        else:
            summary["skipped"] += 1

    if commit:
        con.commit()
    return summary


def validate_and_restore_sqlite(db, payload: bytes) -> dict:
    """Safely validate uploaded SQLite bytes, save a pre-restore backup, and restore atomically."""
    if not payload or len(payload) < 100:
        raise ValueError("Fichier de sauvegarde vide ou invalide.")
    if not payload.startswith(b"SQLite format 3\x00"):
        raise ValueError("Le fichier sélectionné n'est pas une base de données SQLite valide.")

    with tempfile.TemporaryDirectory(prefix="af_restore_") as tmpdir:
        tmp_path = Path(tmpdir) / "uploaded.db"
        tmp_path.write_bytes(payload)
        try:
            src = sqlite3.connect(tmp_path)
            src.row_factory = sqlite3.Row
            qc = src.execute("PRAGMA quick_check").fetchone()
            if not qc or str(qc[0]).lower() != "ok":
                src.close()
                raise ValueError("La base de données importée est corrompue.")
            tables = {
                r[0] for r in src.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                ).fetchall()
            }
            if not ({"cows", "settings"} <= tables):
                src.close()
                raise ValueError("Cette base ne provient pas d'Animals farm / Gestion de Troupeau.")
        except sqlite3.DatabaseError as err:
            raise ValueError(f"Base SQLite illisible : {err}") from None

        # Pre-restore safety backup if DB is on disk
        safety_path = ""
        if str(db.path) != ":memory:" and Path(db.path).exists():
            backup_dir = Path(db.path).parent / "backups"
            backup_dir.mkdir(parents=True, exist_ok=True)
            safety_dest = backup_dir / f"pre_restore_{datetime.now().strftime('%Y%m%d_%H%M%S')}.db"
            db.backup(safety_dest)
            safety_path = str(safety_dest)

        with db._lock:
            db.con.commit()
            src.backup(db.con)
            src.close()
            db.con.executescript(getattr(db, "_schema_sql", "") or "")
            apply_expansion_migration(db)
            db.con.commit()

    return {"restored": True, "safety_backup": safety_path}
