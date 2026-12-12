"""Lots dynamiques, généalogie et suivi de croissance / GMQ par espèce."""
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
from .records import _hydrate_species_animal, _opt_num, _opt_str


_normalize_group_criteria = normalize_group_criteria


def list_animal_groups(db, code: str) -> list[dict]:
    code = str(code or "").strip()
    if not code or not db.con.execute("SELECT 1 FROM animal_types WHERE code=?", (code,)).fetchone():
        raise ValueError(f"Espèce introuvable : {code}")
    rows = db.con.execute(
        "SELECT * FROM animal_groups WHERE animal_type_code=? ORDER BY COALESCE(priority, 100) ASC, id ASC",
        (code,),
    ).fetchall()
    out: list[dict] = []
    for r in rows:
        item = dict(r)
        try:
            item["criteria"] = json.loads(item.get("criteria_json") or "{}")
        except Exception:  # noqa: BLE001
            item["criteria"] = {}
        item["is_manual"] = bool(int(item.get("is_manual") or 0))
        try:
            item["priority"] = int(item.get("priority")) if item.get("priority") not in (None, "") else 100
        except (TypeError, ValueError):
            item["priority"] = 100
        out.append(item)
    return out


def save_animal_group(db, code: str, data: dict) -> dict:
    code = str(code or "").strip()
    if not code or not db.con.execute("SELECT 1 FROM animal_types WHERE code=?", (code,)).fetchone():
        raise ValueError(f"Espèce introuvable : {code}")
    d = dict(data or {})
    name = str(d.get("name") or "").strip()
    if not name:
        raise ValueError("Le nom du groupe est obligatoire.")
    desc = str(d.get("description") or "").strip()
    is_manual = 1 if d.get("is_manual") in (True, 1, "1", "true", "True") else 0
    raw_prio = d.get("priority")
    try:
        priority = int(raw_prio) if raw_prio not in (None, "") else 100
    except (TypeError, ValueError):
        raise ValueError("La priorité du groupe doit être un entier.") from None
    criteria = {} if is_manual else _normalize_group_criteria(d.get("criteria"))
    crit_json = json.dumps(criteria, ensure_ascii=False)

    row_id = d.get("id")
    if row_id not in (None, "", 0, "0"):
        rid = int(row_id)
        existing = db.con.execute(
            "SELECT * FROM animal_groups WHERE id=? AND animal_type_code=?", (rid, code)
        ).fetchone()
        if not existing:
            raise ValueError("Groupe introuvable.")
        dup = db.con.execute(
            "SELECT id FROM animal_groups WHERE animal_type_code=? AND name=? AND id!=?",
            (code, name, rid),
        ).fetchone()
        if dup:
            raise ValueError(f"Un groupe nommé « {name} » existe déjà.")
        old_name = str(existing["name"] or "")
        db.con.execute(
            "UPDATE animal_groups SET name=?, description=?, criteria_json=?, is_manual=?, priority=? WHERE id=?",
            (name, desc, crit_json, is_manual, priority, rid),
        )
        if old_name and old_name != name:
            db.con.execute(
                "UPDATE species_animals SET group_name=? WHERE animal_type_code=? AND group_name=?",
                (name, code, old_name),
            )
        new_id = rid
    else:
        dup = db.con.execute(
            "SELECT id FROM animal_groups WHERE animal_type_code=? AND name=?", (code, name)
        ).fetchone()
        if dup:
            raise ValueError(f"Un groupe nommé « {name} » existe déjà.")
        cur = db.con.execute(
            "INSERT INTO animal_groups(animal_type_code, name, description, criteria_json, is_manual, priority) VALUES(?,?,?,?,?,?)",
            (code, name, desc, crit_json, is_manual, priority),
        )
        new_id = int(cur.lastrowid)
    db.con.commit()
    row = dict(db.con.execute("SELECT * FROM animal_groups WHERE id=?", (new_id,)).fetchone())
    row["criteria"] = criteria
    row["is_manual"] = bool(row["is_manual"])
    row["priority"] = int(row.get("priority") if row.get("priority") is not None else 100)
    return row


def delete_animal_group(db, code: str, group_id: int) -> bool:
    code = str(code or "").strip()
    gid = int(group_id)
    row = db.con.execute(
        "SELECT * FROM animal_groups WHERE id=? AND animal_type_code=?", (gid, code)
    ).fetchone()
    if not row:
        raise ValueError("Groupe introuvable.")
    db.con.execute(
        "UPDATE species_animals SET group_name=NULL WHERE animal_type_code=? AND group_name=?",
        (code, row["name"]),
    )
    db.con.execute("DELETE FROM animal_groups WHERE id=?", (gid,))
    db.con.commit()
    return True


_parse_iso_date = parse_iso_date


_animal_matches_criteria = entity_matches_criteria


def evaluate_animal_groups(
    db,
    code: str,
    apply_assignments: bool = False,
    today: date | None = None,
) -> dict:
    ref_today = today or date.today()
    groups = list_animal_groups(db, code)
    animals = [
        _hydrate_species_animal(dict(r))
        for r in db.con.execute(
            "SELECT * FROM species_animals WHERE animal_type_code=? ORDER BY status='active' DESC, id ASC",
            (code,),
        ).fetchall()
    ]
    if code == "cows":
        animals = animals + _legacy_cattle_projection(db)

    grp_res = evaluate_entity_groups(
        groups,
        animals,
        today=ref_today,
        apply_assignments=apply_assignments,
        apply_cb=(
            lambda aid, matched: db.con.execute(
                "UPDATE species_animals SET group_name=? WHERE id=?", (matched, aid)
            )
        ) if apply_assignments else None,
        readonly_key="is_legacy_cattle",
    )
    if apply_assignments:
        db.con.commit()

    legacy_cow_groups: list[dict] = []
    if code == "cows":
        try:
            legacy_cow_groups = [dict(r) for r in db.con.execute("SELECT * FROM cow_groups ORDER BY id").fetchall()]
        except Exception:  # noqa: BLE001
            legacy_cow_groups = []

    return {
        "animal_type_code": code,
        "groups": grp_res["groups"],
        "ungrouped_animals": grp_res["ungrouped_entities"],
        "legacy_cow_groups": legacy_cow_groups,
    }


def species_genealogy(db, code: str, animal_id: int | str | None = None) -> dict:
    code = str(code or "").strip()
    if not code or not db.con.execute("SELECT 1 FROM animal_types WHERE code=?", (code,)).fetchone():
        raise ValueError(f"Espèce introuvable : {code}")
    animals = [
        dict(r)
        for r in db.con.execute(
            "SELECT * FROM species_animals WHERE animal_type_code=? ORDER BY id ASC",
            (code,),
        ).fetchall()
    ]
    if code == "cows" and not animals:
        animals = _legacy_cattle_projection(db)
        by_animals_row_id = {
            int(a["animals_row_id"]): a
            for a in animals
            if a.get("animals_row_id") is not None
        }
        for a in animals:
            if a.get("dam_animals_id") is not None and int(a["dam_animals_id"]) in by_animals_row_id:
                a["dam_id"] = by_animals_row_id[int(a["dam_animals_id"])]["id"]
            if a.get("sire_animals_id") is not None and int(a["sire_animals_id"]) in by_animals_row_id:
                a["sire_id"] = by_animals_row_id[int(a["sire_animals_id"])]["id"]

    tree = build_pedigree_tree(animals, selected_id=animal_id, max_depth=2)
    return {
        "animal_type_code": code,
        "animals": animals,
        "selected": tree["selected"],
        "pedigree": tree["pedigree"],
        "inbreeding": tree["inbreeding"],
        "offspring": tree["offspring"],
    }


def save_species_weight(db, code: str, data: dict) -> dict:
    code = str(code or "").strip()
    if not code or not db.con.execute("SELECT 1 FROM animal_types WHERE code=?", (code,)).fetchone():
        raise ValueError(f"Espèce introuvable : {code}")
    d = dict(data or {})
    try:
        animal_id = int(d.get("animal_id") or 0)
    except (TypeError, ValueError):
        raise ValueError("Sujet invalide.") from None
    animal = db.con.execute(
        "SELECT * FROM species_animals WHERE id=? AND animal_type_code=?", (animal_id, code)
    ).fetchone()
    if not animal:
        raise ValueError("Sujet introuvable pour cette espèce.")
    day_str = str(d.get("day") or date.today().isoformat()).strip()[:10]
    if _parse_iso_date(day_str) is None:
        raise ValueError("Date de pesée invalide.")
    weight = round(_pos(d.get("weight"), "Poids (kg)", 0.0), 3)
    if weight <= 0:
        raise ValueError("Le poids doit être supérieur à 0.")
    raw_notes = d.get("notes") if d.get("notes") is not None else d.get("details")
    notes = str(raw_notes or "").strip() or None

    weight_id = d.get("id")
    prev_animal_id = None
    if weight_id not in (None, "", 0, "0"):
        wid = int(weight_id)
        existing = db.con.execute(
            "SELECT * FROM weights WHERE id=? AND animal_type=?",
            (wid, code),
        ).fetchone()
        if not existing:
            raise ValueError("Pesée introuvable.")
        prev_animal_id = int(existing["animal_id"])
        db.con.execute(
            "UPDATE weights SET animal_id=?, day=?, weight=?, details=? WHERE id=? AND animal_type=?",
            (animal_id, day_str, weight, notes, wid, code),
        )
    else:
        same_day = db.con.execute(
            "SELECT id FROM weights WHERE animal_type=? AND animal_id=? AND day=? ORDER BY id DESC LIMIT 1",
            (code, animal_id, day_str),
        ).fetchone()
        if same_day:
            wid = int(same_day["id"])
            db.con.execute(
                "UPDATE weights SET weight=?, details=? WHERE id=?",
                (weight, notes, wid),
            )
        else:
            cur = db.con.execute(
                "INSERT INTO weights(animal_type, animal_id, day, weight, details) VALUES(?,?,?,?,?)",
                (code, animal_id, day_str, weight, notes),
            )
            wid = int(cur.lastrowid)

    affected_ids = [animal_id]
    if prev_animal_id is not None and prev_animal_id != animal_id:
        affected_ids.append(prev_animal_id)
    for aid_upd in affected_ids:
        latest = db.con.execute(
            "SELECT weight FROM weights WHERE animal_type=? AND animal_id=? ORDER BY day DESC, id DESC LIMIT 1",
            (code, aid_upd),
        ).fetchone()
        db.con.execute(
            "UPDATE species_animals SET avg_weight_kg=? WHERE id=? AND animal_type_code=?",
            (float(latest["weight"]) if latest else None, aid_upd, code),
        )
    db.con.commit()
    return {
        "weight_id": wid,
        "animal": dict(db.con.execute("SELECT * FROM species_animals WHERE id=?", (animal_id,)).fetchone()),
    }


def delete_species_weight(db, code: str, weight_id: int) -> dict:
    code = str(code or "").strip()
    if not code or not db.con.execute("SELECT 1 FROM animal_types WHERE code=?", (code,)).fetchone():
        raise ValueError(f"Espèce introuvable : {code}")
    wid = int(weight_id)
    existing = db.con.execute(
        "SELECT * FROM weights WHERE id=? AND animal_type=?",
        (wid, code),
    ).fetchone()
    if not existing:
        raise ValueError("Pesée introuvable.")
    animal_id = int(existing["animal_id"])
    db.con.execute("DELETE FROM weights WHERE id=? AND animal_type=?", (wid, code))
    latest = db.con.execute(
        "SELECT weight FROM weights WHERE animal_type=? AND animal_id=? ORDER BY day DESC, id DESC LIMIT 1",
        (code, animal_id),
    ).fetchone()
    animal_row = db.con.execute(
        "SELECT id FROM species_animals WHERE id=? AND animal_type_code=?",
        (animal_id, code),
    ).fetchone()
    if animal_row:
        db.con.execute(
            "UPDATE species_animals SET avg_weight_kg=? WHERE id=?",
            (float(latest["weight"]) if latest else None, animal_id),
        )
    db.con.commit()
    updated_animal = db.con.execute("SELECT * FROM species_animals WHERE id=?", (animal_id,)).fetchone()
    return {
        "deleted": True,
        "weight_id": wid,
        "animal": dict(updated_animal) if updated_animal else None,
    }


def species_growth_summary(db, code: str) -> dict:
    code = str(code or "").strip()
    if not code or not db.con.execute("SELECT 1 FROM animal_types WHERE code=?", (code,)).fetchone():
        raise ValueError(f"Espèce introuvable : {code}")
    animals = [
        dict(r)
        for r in db.con.execute(
            "SELECT * FROM species_animals WHERE animal_type_code=? ORDER BY status='active' DESC, id DESC",
            (code,),
        ).fetchall()
    ]
    if code == "cows" and not animals:
        animals = _legacy_cattle_projection(db)
        by_id = {int(a["id"]): a for a in animals}
        by_legacy = {(a["legacy_kind"], int(a["legacy_id"])): a for a in animals if a.get("is_legacy_cattle")}
        w_rows = [
            dict(r)
            for r in db.con.execute(
                "SELECT * FROM weights WHERE animal_type IN ('cow','heifer','calf') ORDER BY day DESC, id DESC LIMIT 300"
            ).fetchall()
        ]
        weights_by_animal: dict[int, list[dict]] = {}
        out_weights: list[dict] = []
        for w in w_rows:
            a_ref = by_legacy.get((str(w.get("animal_type") or ""), int(w.get("animal_id") or 0))) or {}
            aid = int(a_ref.get("id") or 0)
            if aid:
                weights_by_animal.setdefault(aid, []).append(w)
            out_weights.append({
                **w,
                "tag_or_batch": a_ref.get("tag_or_batch") or f"#{w.get('animal_id')}",
                "notes": w.get("details") or "",
            })
    else:
        by_id = {int(a["id"]): a for a in animals}
        w_rows = [
            dict(r)
            for r in db.con.execute(
                "SELECT * FROM weights WHERE animal_type=? ORDER BY day DESC, id DESC LIMIT 300",
                (code,),
            ).fetchall()
        ]
        weights_by_animal = {}
        out_weights = []
        for w in w_rows:
            aid = int(w.get("animal_id") or 0)
            weights_by_animal.setdefault(aid, []).append(w)
            a_ref = by_id.get(aid) or {}
            out_weights.append({
                **w,
                "tag_or_batch": a_ref.get("tag_or_batch") or f"#{aid}",
                "notes": w.get("details") or "",
            })

    growth_res = summarize_growth(animals, weights_by_animal, weights_count=len(out_weights))
    return {
        "animal_type_code": code,
        "animals": growth_res["entities"],
        "weights": out_weights,
        "summary": growth_res["summary"],
    }
