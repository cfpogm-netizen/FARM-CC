"""Sujets par espèce, effectifs, nutrition et santé (hors bovins historiques)."""
from __future__ import annotations

import json
import re
from datetime import date, timedelta

from backend.code_preload.default_values import (
    AGGREGATE_HEADCOUNT_ROW,
    BASE_MENU_ITEMS,
    BASE_MENU_KEYS,
    DEFAULT_BIOLOGY_BY_SPECIES,
    DEFAULT_PRODUCTION_BY_SPECIES,
    LIST_DISPLAY_MODES,
    LIST_DISPLAY_MODE_ALIASES,
    LIST_ORG_FLAG_KEY,
    POULTRY_PURPOSE_CHOICES,
    POULTRY_STAGE_CHOICES,
    PRODUCTION_DISPOSITIONS,
    default_sheep_program as _preload_default_sheep_program,
    get_animal_default_profile,
    get_animal_groups_profile,
    get_animal_list_profile,
    INSEMINATION_MAX_ATTEMPTS,
    STRAW_TYPE_KEYS,
    is_female_sex,
    is_male_sex,
)
from backend.code_preload import (
    apply_template_patch,
    build_neutral_settings,
    build_pedigree_tree,
    build_template_metadata,
    calculate_production_metrics,
    compute_habitat_volume,
    deep_merge,
    default_characteristics,
    entity_matches_criteria,
    evaluate_entity_groups,
    normalize_characteristics,
    normalize_custom_sections,
    normalize_custom_types,
    normalize_group_criteria,
    normalize_groups_config,
    normalize_item_prefs,
    normalize_list_config,
    normalize_menu_config,
    normalize_straw_type,
    normalize_traits,
    opt_num,
    opt_str,
    parse_age_range_days,
    parse_iso_date,
    partition_entities_by_groups,
    plan_headcount_update,
    slug_hash,
    summarize_characteristics,
    summarize_growth,
    summarize_insemination_attempts,
    unique_key,
    validate_insemination_entry,
    validate_parent_links,
)

from .._base import (
    HABITAT_TYPES, HABITAT_SHAPES, PRODUCTION_TYPES_CATALOG,
    PRODUCTION_TYPE_KEYS, PRODUCTION_CALCULATION_METHODS,
    PRODUCTION_CALCULATION_KEYS, ANIMAL_MODULE_CATALOG, ANIMAL_MODULE_KEYS,
    ANIMAL_MODULE_DEFAULT, SPECIES_TEMPLATES, SPECIES_TEMPLATE_KEYS,
    _slugify, _f, _pos,
)
from ..warehouse import adjust_warehouse_item

from .settings_menu import get_species_settings
from .habitats import _legacy_cattle_projection


_opt_num = opt_num


_opt_str = opt_str


def _normalize_custom_attrs(raw) -> dict[str, str]:
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except Exception:  # noqa: BLE001
            raw = {}
    if not isinstance(raw, dict):
        return {}
    out: dict[str, str] = {}
    for k, v in raw.items():
        ks = str(k or "").strip()
        vs = str(v or "").strip()
        if ks and vs:
            out[ks] = vs
    return out


def _hydrate_species_animal(row: dict) -> dict:
    raw_json = row.get("custom_attrs_json")
    parsed = _normalize_custom_attrs(row.get("custom_attrs") if "custom_attrs" in row else raw_json)
    row["custom_attrs"] = parsed
    row["batch_cycle"] = _opt_str(row.get("batch_cycle")) or _opt_str(row.get("lot"))
    return row


VALID_SPECIES_ANIMAL_STATUSES = ("active", "closed", "sold", "sick", "dead", "deceased")


_SPECIES_STATUS_ALIASES = {
    "décédé": "deceased",
    "decede": "deceased",
    "mort": "dead",
}


def normalize_species_status(value, default: str = "active") -> str:
    st = str(value or default).strip().lower()
    if not st:
        st = default
    st = _SPECIES_STATUS_ALIASES.get(st, st)
    if st not in VALID_SPECIES_ANIMAL_STATUSES:
        raise ValueError(f"Statut invalide : {st}")
    return st


def save_species_animal(db, data: dict) -> dict:
    code = str(data.get("animal_type_code") or "").strip()
    if not code or not db.con.execute("SELECT 1 FROM animal_types WHERE code=?", (code,)).fetchone():
        raise ValueError("Espèce invalide.")
    tag = str(data.get("tag_or_batch") or "").strip()
    if not tag:
        raise ValueError("Le numéro de lot / boucle est obligatoire.")
    count = int(_pos(data.get("count"), "Effectif / quantité", 1))
    avg_w = _pos(data.get("avg_weight_kg"), "Poids moyen", 0.0) if data.get("avg_weight_kg") not in (None, "") else None
    pen_id = int(data["pen_id"]) if data.get("pen_id") not in (None, "", 0, "0") else None
    status = normalize_species_status(data.get("status"), "active")
    purpose = _opt_str(data.get("production_purpose"))
    if purpose is not None:
        p_clean = purpose.strip().lower()
        purpose = p_clean if p_clean in POULTRY_PURPOSE_CHOICES else purpose
    stage = _opt_str(data.get("age_stage"))
    if stage is not None:
        s_clean = stage.strip().lower()
        stage = s_clean if s_clean in POULTRY_STAGE_CHOICES else stage

    batch_cycle = _opt_str(data.get("batch_cycle"))
    custom_attrs = _normalize_custom_attrs(data.get("custom_attrs"))
    custom_attrs_json = json.dumps(custom_attrs, ensure_ascii=False) if custom_attrs else None

    # Attributs optionnels (programme ovin / avicole : lot, poids croissance, lait, filiation, couleur, type/stade)
    ext = {
        "lot": _opt_str(data.get("lot")) or batch_cycle,
        "bw_kg": _opt_num(data.get("bw_kg"), "Poids naissance"),
        "w30_kg": _opt_num(data.get("w30_kg"), "Poids 30 j"),
        "w90_kg": _opt_num(data.get("w90_kg"), "Poids 90 j"),
        "milk_yield": _opt_num(data.get("milk_yield"), "Lait de la mère (kg/j)"),
        "sire_ref": _opt_str(data.get("sire_ref")),
        "dam_ref": _opt_str(data.get("dam_ref")),
        "color": _opt_str(data.get("color")),
        "group_name": _opt_str(data.get("group_name")),
        "dam_id": int(data["dam_id"]) if data.get("dam_id") not in (None, "", 0, "0") else None,
        "sire_id": int(data["sire_id"]) if data.get("sire_id") not in (None, "", 0, "0") else None,
        "production_purpose": purpose,
        "age_stage": stage,
        "batch_cycle": batch_cycle,
        "custom_attrs_json": custom_attrs_json,
    }
    row_id = data.get("id")
    candidate = {
        "id": int(row_id) if row_id not in (None, "", 0, "0") else None,
        "animal_type_code": code,
        "tag_or_batch": tag,
        "sex": data.get("sex") or "",
        "dam_id": ext["dam_id"],
        "sire_id": ext["sire_id"],
        "dam_ref": ext["dam_ref"],
        "sire_ref": ext["sire_ref"],
    }
    if any(candidate[k] not in (None, "") for k in ("dam_id", "sire_id", "dam_ref", "sire_ref")) or candidate["id"] is not None:
        existing_rows = [
            dict(r)
            for r in db.con.execute(
                "SELECT id, animal_type_code, tag_or_batch, sex, dam_id, sire_id, dam_ref, sire_ref FROM species_animals"
            ).fetchall()
        ]
        validate_parent_links(
            existing_rows,
            candidate,
            female_check=is_female_sex,
            male_check=is_male_sex,
        )
    if row_id not in (None, "", 0, "0"):
        db.con.execute(
            """UPDATE species_animals SET tag_or_batch=?, name=?, breed=?, pen_id=?, sex=?,
               birth_or_stock_date=?, count=?, avg_weight_kg=?, status=?, notes=?,
               lot=?, bw_kg=?, w30_kg=?, w90_kg=?, milk_yield=?, sire_ref=?, dam_ref=?, color=?,
               group_name=?, dam_id=?, sire_id=?, production_purpose=?, age_stage=?,
               batch_cycle=?, custom_attrs_json=?
               WHERE id=?""",
            (
                tag, data.get("name") or "", data.get("breed") or "", pen_id, data.get("sex") or "",
                data.get("birth_or_stock_date") or None, count, avg_w, status, data.get("notes") or "",
                ext["lot"], ext["bw_kg"], ext["w30_kg"], ext["w90_kg"], ext["milk_yield"],
                ext["sire_ref"], ext["dam_ref"], ext["color"],
                ext["group_name"], ext["dam_id"], ext["sire_id"],
                ext["production_purpose"], ext["age_stage"],
                ext["batch_cycle"], ext["custom_attrs_json"], int(row_id),
            ),
        )
        new_id = int(row_id)
    else:
        cur = db.con.execute(
            """INSERT INTO species_animals(
                animal_type_code, tag_or_batch, name, breed, pen_id, sex,
                birth_or_stock_date, count, avg_weight_kg, status, notes,
                lot, bw_kg, w30_kg, w90_kg, milk_yield, sire_ref, dam_ref, color,
                group_name, dam_id, sire_id, production_purpose, age_stage,
                batch_cycle, custom_attrs_json
            ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                code, tag, data.get("name") or "", data.get("breed") or "", pen_id, data.get("sex") or "",
                data.get("birth_or_stock_date") or None, count, avg_w, status, data.get("notes") or "",
                ext["lot"], ext["bw_kg"], ext["w30_kg"], ext["w90_kg"], ext["milk_yield"],
                ext["sire_ref"], ext["dam_ref"], ext["color"],
                ext["group_name"], ext["dam_id"], ext["sire_id"],
                ext["production_purpose"], ext["age_stage"],
                ext["batch_cycle"], ext["custom_attrs_json"],
            ),
        )
        new_id = int(cur.lastrowid)
    db.con.commit()
    return _hydrate_species_animal(
        dict(db.con.execute("SELECT * FROM species_animals WHERE id=?", (new_id,)).fetchone())
    )


def set_species_headcount(
    db,
    code: str,
    target_count: int | float | None = None,
    delta: int | float | None = None,
) -> dict:
    """Update active headcount for a species without deleting existing batches/rows."""
    code = str(code or "").strip()
    if not code or not db.con.execute("SELECT 1 FROM animal_types WHERE code=?", (code,)).fetchone():
        raise ValueError(f"Espèce introuvable : {code}")
    if code == "cows":
        raise ValueError("Pour les vaches, utilisez l'écran Troupeau.")

    rows = [
        dict(r)
        for r in db.con.execute(
            "SELECT * FROM species_animals WHERE animal_type_code=? ORDER BY id ASC",
            (code,),
        ).fetchall()
    ]
    plan = plan_headcount_update(
        rows,
        target_count=target_count,
        delta=delta,
        aggregate_tag=AGGREGATE_HEADCOUNT_ROW["tag_or_batch"],
        aggregate_name=AGGREGATE_HEADCOUNT_ROW["name"],
        aggregate_sex=AGGREGATE_HEADCOUNT_ROW["sex"],
        active_status=AGGREGATE_HEADCOUNT_ROW["status"],
    )
    for upd in plan["updates"]:
        if "status" in upd:
            db.con.execute(
                "UPDATE species_animals SET status=?, count=? WHERE id=?",
                (upd["status"], int(upd["count"]), int(upd["id"])),
            )
        else:
            db.con.execute(
                "UPDATE species_animals SET count=? WHERE id=?",
                (int(upd["count"]), int(upd["id"])),
            )
    if plan["insert"] is not None:
        ins = plan["insert"]
        db.con.execute(
            """INSERT INTO species_animals(
                animal_type_code, tag_or_batch, name, sex, count, status
            ) VALUES(?,?,?,?,?,?)""",
            (code, ins["tag_or_batch"], ins["name"], ins["sex"], int(ins["count"]), ins["status"]),
        )
    if plan["updates"] or plan["insert"] is not None:
        db.con.commit()

    active_after = db.con.execute(
        "SELECT COUNT(*) AS cnt, COALESCE(SUM(count), 0) AS total FROM species_animals WHERE animal_type_code=? AND status='active'",
        (code,),
    ).fetchone()
    return {
        "animal_type_code": code,
        "previous_count": plan["previous_count"],
        "total_count": int(active_after["total"] or 0),
        "batches_count": int(active_after["cnt"] or 0),
    }


def set_species_animal_status(db, row_id: int, status: str) -> dict:
    """Update the status (e.g., active / closed / sold / sick / dead / deceased) of a species batch or animal."""
    rid = int(row_id)
    row = db.con.execute("SELECT * FROM species_animals WHERE id=?", (rid,)).fetchone()
    if not row:
        raise ValueError("Sujet ou lot introuvable.")
    st = normalize_species_status(status, "active")
    db.con.execute("UPDATE species_animals SET status=? WHERE id=?", (st, rid))
    db.con.commit()
    return dict(db.con.execute("SELECT * FROM species_animals WHERE id=?", (rid,)).fetchone())


def delete_species_animal(db, row_id: int) -> bool:
    """Delete a species animal/batch and clean up genealogy pointers and child logs."""
    rid = int(row_id)
    row = db.con.execute("SELECT * FROM species_animals WHERE id=?", (rid,)).fetchone()
    if not row:
        raise ValueError("Sujet ou lot introuvable.")
    code = str(row["animal_type_code"] or "").strip()
    db.con.execute("UPDATE species_animals SET dam_id=NULL WHERE dam_id=?", (rid,))
    db.con.execute("UPDATE species_animals SET sire_id=NULL WHERE sire_id=?", (rid,))
    db.con.execute(
        "DELETE FROM species_inseminations WHERE animal_id=? AND animal_type_code=?",
        (rid, code),
    )
    db.con.execute(
        "DELETE FROM weights WHERE animal_type=? AND animal_id=?",
        (code, rid),
    )
    db.con.execute(
        "DELETE FROM care_tasks WHERE animal_type=? AND animal_id=?",
        (code, rid),
    )
    db.con.execute(
        "DELETE FROM species_health_logs WHERE animal_type_code=? AND animal_ref_id=?",
        (code, rid),
    )
    db.delete("species_animals", rid)
    return True


def save_species_nutrition(db, data: dict) -> dict:
    code = str(data.get("animal_type_code") or "").strip()
    if not code:
        raise ValueError("Espèce obligatoire.")
    log_date = str(data.get("log_date") or date.today().isoformat()).strip()
    qty = _pos(data.get("quantity"), "Quantité", 0.0)
    if qty <= 0:
        raise ValueError("La quantité distribuée doit être supérieure à 0.")
    pen_id = int(data["pen_id"]) if data.get("pen_id") not in (None, "", 0, "0") else None
    wh_id = int(data["warehouse_item_id"]) if data.get("warehouse_item_id") not in (None, "", 0, "0") else None
    deduct = 1 if data.get("deduct_stock") and wh_id else 0

    feed_name = str(data.get("feed_name") or "").strip()
    unit = str(data.get("unit") or "kg").strip() or "kg"
    cost = _pos(data.get("cost"), "Coût", 0.0)

    if wh_id:
        item = db.con.execute("SELECT * FROM warehouse_items WHERE id=?", (wh_id,)).fetchone()
        if not item:
            raise ValueError("Article d'entrepôt introuvable.")
        if not feed_name:
            feed_name = item["name"]
        if not data.get("unit"):
            unit = item["unit"] or unit
        if cost == 0 and float(item["unit_cost"] or 0) > 0:
            cost = round(qty * float(item["unit_cost"]), 2)
    if not feed_name:
        raise ValueError("Le nom de l'aliment est obligatoire.")

    cur = db.con.execute(
        """INSERT INTO species_nutrition_logs(
            animal_type_code, pen_id, log_date, feed_name, warehouse_item_id,
            quantity, unit, cost, deduct_stock, notes
        ) VALUES(?,?,?,?,?,?,?,?,?,?)""",
        (code, pen_id, log_date, feed_name, wh_id, qty, unit, cost, deduct, data.get("notes") or ""),
    )
    new_id = int(cur.lastrowid)
    if deduct and wh_id:
        adjust_warehouse_item(
            db, wh_id, -qty, "feeding",
            reason=f"Distribution alimentation ({code})",
            ref_type="species_nutrition_logs", ref_id=new_id, movement_date=log_date,
        )
    if cost > 0:
        tx_cur = db.con.execute(
            """INSERT INTO transactions(day, category, animal_type, animal_id, description, amount, tx_type, scope, animal_type_code)
               VALUES(?,?,?,?,?,?, 'expense', 'species', ?)""",
            (log_date, "Aliment", "herd", 0, f"Nutrition {code} — {feed_name}", cost, code),
        )
        db.con.execute(
            "UPDATE species_nutrition_logs SET transaction_id=? WHERE id=?",
            (int(tx_cur.lastrowid), new_id),
        )
    db.con.commit()
    return dict(db.con.execute("SELECT * FROM species_nutrition_logs WHERE id=?", (new_id,)).fetchone())


def delete_species_nutrition(db, row_id: int) -> bool:
    """Delete a nutrition log, reversing any warehouse stock deduction and linked transaction."""
    rid = int(row_id)
    row = db.con.execute("SELECT * FROM species_nutrition_logs WHERE id=?", (rid,)).fetchone()
    if not row:
        raise ValueError("Entrée alimentaire introuvable.")
    wh_id = row["warehouse_item_id"]
    qty = float(row["quantity"] or 0.0)
    if row["deduct_stock"] and wh_id and qty > 0:
        if db.con.execute("SELECT 1 FROM warehouse_items WHERE id=?", (int(wh_id),)).fetchone():
            adjust_warehouse_item(
                db, int(wh_id), qty, "reversal",
                reason=f"Annulation distribution alimentation #{rid}",
                ref_type="species_nutrition_logs", ref_id=rid,
                movement_date=str(row["log_date"] or date.today().isoformat()),
            )
    tx_id = row["transaction_id"] if "transaction_id" in row.keys() else None
    if tx_id:
        db.con.execute("DELETE FROM transactions WHERE id=?", (int(tx_id),))
    db.delete("species_nutrition_logs", rid)
    return True


def save_species_health(db, data: dict) -> dict:
    code = str(data.get("animal_type_code") or "").strip()
    if not code:
        raise ValueError("Espèce obligatoire.")
    title = str(data.get("title") or "").strip()
    if not title:
        raise ValueError("Le libellé du soin / événement sanitaire est obligatoire.")
    event_date = str(data.get("event_date") or date.today().isoformat()).strip()
    event_type = str(data.get("event_type") or "treatment").strip()
    pen_id = int(data["pen_id"]) if data.get("pen_id") not in (None, "", 0, "0") else None
    animal_ref_id = int(data["animal_ref_id"]) if data.get("animal_ref_id") not in (None, "", 0, "0") else None
    wh_id = int(data["warehouse_item_id"]) if data.get("warehouse_item_id") not in (None, "", 0, "0") else None
    dosage = _pos(data.get("dosage_qty"), "Quantité / dose", 0.0)
    unit = str(data.get("unit") or "dose").strip() or "dose"
    cost = _pos(data.get("cost"), "Coût", 0.0)
    deduct = 1 if data.get("deduct_stock") and wh_id and dosage > 0 else 0
    treatment = str(data.get("treatment") or "").strip()
    withdrawal = str(data.get("withdrawal_until") or "").strip() or None
    vet_name = str(data.get("vet_name") or "").strip() or None
    notes = str(data.get("notes") or "").strip() or None

    if wh_id:
        item = db.con.execute("SELECT * FROM warehouse_items WHERE id=?", (wh_id,)).fetchone()
        if not item:
            raise ValueError("Produit / médicament introuvable dans l'entrepôt.")
        if not treatment:
            treatment = item["name"]
        if cost == 0 and dosage > 0 and float(item["unit_cost"] or 0) > 0:
            cost = round(dosage * float(item["unit_cost"]), 2)

    cur = db.con.execute(
        """INSERT INTO species_health_logs(
            animal_type_code, animal_ref_id, pen_id, event_type, event_date, title, treatment,
            warehouse_item_id, dosage_qty, unit, cost, deduct_stock, withdrawal_until, vet_name, notes
        ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (
            code, animal_ref_id, pen_id, event_type, event_date, title, treatment,
            wh_id, dosage, unit, cost, deduct, withdrawal, vet_name, notes,
        ),
    )
    new_id = int(cur.lastrowid)
    if deduct and wh_id and dosage > 0:
        adjust_warehouse_item(
            db, wh_id, -dosage, "treatment",
            reason=f"Soin vétérinaire ({code}) : {title}",
            ref_type="species_health_logs", ref_id=new_id, movement_date=event_date,
        )
    if cost > 0:
        tx_cur = db.con.execute(
            """INSERT INTO transactions(day, category, animal_type, animal_id, description, amount, tx_type, scope, animal_type_code)
               VALUES(?,?,?,?,?,?, 'expense', 'species', ?)""",
            (event_date, "Vétérinaire", "herd", 0, f"Santé {code} — {title}", cost, code),
        )
        db.con.execute(
            "UPDATE species_health_logs SET transaction_id=? WHERE id=?",
            (int(tx_cur.lastrowid), new_id),
        )
    db.con.commit()
    return dict(db.con.execute("SELECT * FROM species_health_logs WHERE id=?", (new_id,)).fetchone())


def delete_species_health(db, row_id: int) -> bool:
    """Delete a health log, reversing any warehouse stock deduction and linked transaction."""
    rid = int(row_id)
    row = db.con.execute("SELECT * FROM species_health_logs WHERE id=?", (rid,)).fetchone()
    if not row:
        raise ValueError("Intervention sanitaire introuvable.")
    wh_id = row["warehouse_item_id"]
    dosage = float(row["dosage_qty"] or 0.0)
    if row["deduct_stock"] and wh_id and dosage > 0:
        if db.con.execute("SELECT 1 FROM warehouse_items WHERE id=?", (int(wh_id),)).fetchone():
            adjust_warehouse_item(
                db, int(wh_id), dosage, "reversal",
                reason=f"Annulation soin sanitaire #{rid}",
                ref_type="species_health_logs", ref_id=rid,
                movement_date=str(row["event_date"] or date.today().isoformat()),
            )
    tx_id = row["transaction_id"] if "transaction_id" in row.keys() else None
    if tx_id:
        db.con.execute("DELETE FROM transactions WHERE id=?", (int(tx_id),))
    db.delete("species_health_logs", rid)
    return True
