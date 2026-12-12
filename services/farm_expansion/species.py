"""Habitats, vue d'ensemble, liens alimentaires, réglages & production — extrait de services/farm_expansion.py (comportement inchangé).
"""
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

from ._base import (
    HABITAT_TYPES, HABITAT_SHAPES, PRODUCTION_TYPES_CATALOG,
    PRODUCTION_TYPE_KEYS, PRODUCTION_CALCULATION_METHODS,
    PRODUCTION_CALCULATION_KEYS, ANIMAL_MODULE_CATALOG, ANIMAL_MODULE_KEYS,
    ANIMAL_MODULE_DEFAULT, SPECIES_TEMPLATES, SPECIES_TEMPLATE_KEYS,
    _slugify, _f, _pos
)

from .warehouse import adjust_warehouse_item


# ------------------------------------------------------------ habitats & species
def habitats_for_species(db, code: str) -> list[dict]:
    code = str(code or "cows").strip()
    pens = [
        dict(r)
        for r in db.con.execute(
            "SELECT * FROM pens WHERE COALESCE(animal_type_code,'cows')=? ORDER BY code, id",
            (code,),
        ).fetchall()
    ]
    for p in pens:
        if code == "cows":
            occ = db.con.execute(
                "SELECT COUNT(*) FROM animals WHERE current_pen_id=?", (p["id"],)
            ).fetchone()[0]
        else:
            occ = db.con.execute(
                "SELECT COALESCE(SUM(count), 0) FROM species_animals WHERE pen_id=? AND status='active'",
                (p["id"],),
            ).fetchone()[0]
        p["occupied"] = int(occ or 0)
        cap = int(p.get("capacity") or 0)
        p["occupancy_pct"] = round(min(100.0, (p["occupied"] / cap) * 100.0), 1) if cap > 0 else 0.0
        # Compute volume automatically if rectangle/square/pond dimensions present and volume unset
        if p.get("volume_m3") in (None, ""):
            vol = compute_habitat_volume(
                p.get("length_m"), p.get("width_m"), p.get("depth_m"),
                str(p.get("shape") or "rectangle"),
            )
            if vol is not None:
                p["volume_m3"] = vol
    return pens


def save_habitat(db, data: dict) -> dict:
    animal_type_code = str(data.get("animal_type_code") or "cows").strip()
    atype = db.con.execute("SELECT * FROM animal_types WHERE code=?", (animal_type_code,)).fetchone()
    if not atype:
        raise ValueError(f"Type d'animal inconnu : {animal_type_code}")

    code_val = str(data.get("code") or "").strip()
    name = str(data.get("name") or "").strip()
    if not code_val:
        raise ValueError("Le code de l'enclos / bassin est obligatoire.")

    habitat_type = str(data.get("habitat_type") or atype["habitat_type"] or "pen").strip().lower()
    if animal_type_code == "fish":
        habitat_type = "pond"
    elif habitat_type not in HABITAT_TYPES:
        habitat_type = "pen"

    shape = str(data.get("shape") or atype["default_shape"] or "rectangle").strip().lower()
    if shape not in HABITAT_SHAPES:
        shape = "rectangle"

    capacity = int(_pos(data.get("capacity"), "Capacité", 0))
    status = str(data.get("status") or "available").strip()
    if status not in ("available", "maintenance", "closed"):
        status = "available"
    category_code = str(data.get("category_code") or "").strip()

    length_m = _pos(data.get("length_m"), "Longueur", 0.0) if data.get("length_m") not in (None, "") else None
    width_m = _pos(data.get("width_m"), "Largeur", 0.0) if data.get("width_m") not in (None, "") else None
    depth_m = _pos(data.get("depth_m"), "Profondeur", 0.0) if data.get("depth_m") not in (None, "") else None
    volume_m3 = _pos(data.get("volume_m3"), "Volume m³", 0.0) if data.get("volume_m3") not in (None, "") else None
    if volume_m3 is None:
        volume_m3 = compute_habitat_volume(length_m, width_m, depth_m, shape)

    water_temp = _f(data.get("water_temp_c")) if data.get("water_temp_c") not in (None, "") else None
    water_ph = _f(data.get("water_ph")) if data.get("water_ph") not in (None, "") else None
    oxygen = _f(data.get("dissolved_oxygen")) if data.get("dissolved_oxygen") not in (None, "") else None
    notes = str(data.get("notes") or "").strip() or None

    row_id = data.get("id")
    if row_id not in (None, "", 0, "0"):
        dup = db.con.execute("SELECT id FROM pens WHERE code=? AND id!=?", (code_val, int(row_id))).fetchone()
        if dup:
            raise ValueError(f"Un enclos avec le code « {code_val} » existe déjà.")
        db.con.execute(
            """UPDATE pens SET code=?, name=?, category_code=?, capacity=?, status=?,
               animal_type_code=?, habitat_type=?, shape=?, length_m=?, width_m=?, depth_m=?,
               volume_m3=?, water_temp_c=?, water_ph=?, dissolved_oxygen=?, notes=? WHERE id=?""",
            (
                code_val, name, category_code, capacity, status,
                animal_type_code, habitat_type, shape, length_m, width_m, depth_m,
                volume_m3, water_temp, water_ph, oxygen, notes, int(row_id),
            ),
        )
        new_id = int(row_id)
    else:
        dup = db.con.execute("SELECT id FROM pens WHERE code=?", (code_val,)).fetchone()
        if dup:
            raise ValueError(f"Un enclos avec le code « {code_val} » existe déjà.")
        cur = db.con.execute(
            """INSERT INTO pens(
                code, name, category_code, capacity, status,
                animal_type_code, habitat_type, shape, length_m, width_m, depth_m,
                volume_m3, water_temp_c, water_ph, dissolved_oxygen, notes
            ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                code_val, name, category_code, capacity, status,
                animal_type_code, habitat_type, shape, length_m, width_m, depth_m,
                volume_m3, water_temp, water_ph, oxygen, notes,
            ),
        )
        new_id = int(cur.lastrowid)
    db.con.commit()
    return dict(db.con.execute("SELECT * FROM pens WHERE id=?", (new_id,)).fetchone())


def delete_habitat(db, pen_id: int) -> bool:
    """Delete a pen/pond after verifying zero active/sick occupancy and cleaning stale pen references."""
    pid = int(pen_id)
    pen = db.con.execute("SELECT id, code FROM pens WHERE id=?", (pid,)).fetchone()
    if pen is None:
        raise ValueError("Enclos / bassin introuvable.")
    if str(pen["code"] or "").strip().upper() == "NURSRIE":
        raise ValueError("Le parc intégré NURSRIE ne peut pas être supprimé.")
    cow_occ = int(
        db.con.execute("SELECT COUNT(*) FROM animals WHERE current_pen_id=?", (pid,)).fetchone()[0] or 0
    )
    sp_occ = int(
        db.con.execute(
            "SELECT COALESCE(SUM(count), 0) FROM species_animals "
            "WHERE pen_id=? AND LOWER(COALESCE(status,'active')) IN ('active', 'sick')",
            (pid,),
        ).fetchone()[0]
        or 0
    )
    if cow_occ or sp_occ:
        raise ValueError("Cet habitat contient encore des animaux ; déplacez-les d'abord.")

    db.con.execute("UPDATE species_animals SET pen_id=NULL WHERE pen_id=?", (pid,))
    db.con.execute("UPDATE species_nutrition_logs SET pen_id=NULL WHERE pen_id=?", (pid,))
    db.con.execute("UPDATE species_health_logs SET pen_id=NULL WHERE pen_id=?", (pid,))
    db.con.execute("UPDATE species_production_logs SET pen_id=NULL WHERE pen_id=?", (pid,))
    for grp in db.con.execute("SELECT id, criteria_json FROM animal_groups WHERE criteria_json IS NOT NULL").fetchall():
        raw_c = grp["criteria_json"]
        if not raw_c:
            continue
        try:
            crit = json.loads(raw_c)
        except Exception:  # noqa: BLE001
            continue
        if isinstance(crit, dict) and crit.get("pen_id") not in (None, ""):
            try:
                if int(crit["pen_id"]) == pid:
                    crit.pop("pen_id", None)
                    db.con.execute(
                        "UPDATE animal_groups SET criteria_json=? WHERE id=?",
                        (json.dumps(crit, ensure_ascii=False), int(grp["id"])),
                    )
            except (TypeError, ValueError):
                pass
    db.delete("pens", pid)
    return True


def _legacy_cattle_projection(db, hab_map: dict | None = None) -> list[dict]:
    """Read-only projection of cows/heifers/calves for unified modular views (overview, groups, resting_place, genealogy, growth)."""
    animals_by_num: dict[str, dict] = {}
    try:
        for r in db.con.execute("SELECT * FROM animals").fetchall():
            num = str(r["number"] or "").strip()
            if num:
                animals_by_num[num] = dict(r)
    except Exception:  # noqa: BLE001
        animals_by_num = {}

    group_names: dict[int, str] = {}
    try:
        for r in db.con.execute("SELECT id, name FROM cow_groups").fetchall():
            group_names[int(r["id"])] = str(r["name"] or "")
    except Exception:  # noqa: BLE001
        group_names = {}

    latest_weights: dict[tuple[str, int], float] = {}
    try:
        for r in db.con.execute(
            "SELECT animal_type, animal_id, weight FROM weights WHERE animal_type IN ('cow','heifer','calf') ORDER BY day DESC, id DESC"
        ).fetchall():
            key = (str(r["animal_type"]), int(r["animal_id"]))
            if key not in latest_weights and r["weight"] is not None:
                latest_weights[key] = float(r["weight"])
    except Exception:  # noqa: BLE001
        latest_weights = {}

    out: list[dict] = []
    # 1. Cows
    for r in db.con.execute("SELECT * FROM cows ORDER BY id DESC").fetchall():
        c = dict(r)
        num = str(c.get("number") or "").strip()
        a_row = animals_by_num.get(num) or {}
        pen_id = a_row.get("current_pen_id")
        gid = c.get("group_id")
        syn_id = -100000 - int(c["id"])
        out.append({
            "id": syn_id,
            "is_legacy_cattle": True,
            "legacy_kind": "cow",
            "legacy_id": int(c["id"]),
            "animals_row_id": a_row.get("id"),
            "dam_animals_id": a_row.get("dam_id"),
            "sire_animals_id": a_row.get("sire_id"),
            "animal_type_code": "cows",
            "tag_or_batch": num or f"COW-{c['id']}",
            "name": c.get("race") or "",
            "breed": c.get("race") or "",
            "sex": "Femelle",
            "count": 1,
            "avg_weight_kg": latest_weights.get(("cow", int(c["id"]))),
            "pen_id": pen_id,
            "habitat_label": (hab_map or {}).get(pen_id, "—") if pen_id is not None else "—",
            "status": "active",
            "birth_or_stock_date": a_row.get("birth_date") or c.get("last_calving") or None,
            "group_name": group_names.get(int(gid), "") if gid is not None else "",
            "sire_ref": a_row.get("sire_or_semen") or "",
            "dam_ref": "",
            "notes": c.get("notes") or "",
        })
    # 2. Heifers
    for r in db.con.execute("SELECT * FROM heifers ORDER BY id DESC").fetchall():
        h = dict(r)
        num = str(h.get("number") or "").strip()
        a_row = animals_by_num.get(num) or {}
        pen_id = a_row.get("current_pen_id")
        syn_id = -200000 - int(h["id"])
        out.append({
            "id": syn_id,
            "is_legacy_cattle": True,
            "legacy_kind": "heifer",
            "legacy_id": int(h["id"]),
            "animals_row_id": a_row.get("id"),
            "dam_animals_id": a_row.get("dam_id"),
            "sire_animals_id": a_row.get("sire_id"),
            "animal_type_code": "cows",
            "tag_or_batch": num or f"GEN-{h['id']}",
            "name": "Génisse",
            "breed": "",
            "sex": "Femelle",
            "count": 1,
            "avg_weight_kg": latest_weights.get(("heifer", int(h["id"]))),
            "pen_id": pen_id,
            "habitat_label": (hab_map or {}).get(pen_id, "—") if pen_id is not None else "—",
            "status": "active",
            "birth_or_stock_date": h.get("birth") or a_row.get("birth_date") or None,
            "group_name": "Génisses",
            "sire_ref": a_row.get("sire_or_semen") or "",
            "dam_ref": "",
            "notes": h.get("notes") or "",
        })
    # 3. Calves
    for r in db.con.execute("SELECT * FROM calves ORDER BY id DESC").fetchall():
        v = dict(r)
        num = str(v.get("number") or "").strip()
        a_row = animals_by_num.get(num) or {}
        pen_id = a_row.get("current_pen_id")
        syn_id = -300000 - int(v["id"])
        raw_sex = str(v.get("sex") or "").strip()
        sex_lbl = "Femelle" if raw_sex.upper().startswith("F") else ("Mâle" if raw_sex.upper().startswith("M") else raw_sex)
        out.append({
            "id": syn_id,
            "is_legacy_cattle": True,
            "legacy_kind": "calf",
            "legacy_id": int(v["id"]),
            "animals_row_id": a_row.get("id"),
            "dam_animals_id": a_row.get("dam_id"),
            "sire_animals_id": a_row.get("sire_id"),
            "animal_type_code": "cows",
            "tag_or_batch": num or f"VEAU-{v['id']}",
            "name": "Veau",
            "breed": "",
            "sex": sex_lbl,
            "count": 1,
            "avg_weight_kg": latest_weights.get(("calf", int(v["id"]))),
            "pen_id": pen_id,
            "habitat_label": (hab_map or {}).get(pen_id, "—") if pen_id is not None else "—",
            "status": "active",
            "birth_or_stock_date": v.get("birth") or a_row.get("birth_date") or None,
            "group_name": "NURSRIE",
            "sire_ref": a_row.get("sire_or_semen") or "",
            "dam_ref": str(v.get("mother") or "").strip(),
            "notes": v.get("notes") or "",
        })
    return out


def species_overview(db, code: str) -> dict:
    atype_row = db.con.execute("SELECT * FROM animal_types WHERE code=?", (code,)).fetchone()
    if not atype_row:
        raise ValueError(f"Espèce introuvable : {code}")
    atype = dict(atype_row)

    habitats = habitats_for_species(db, code)
    hab_map = {h["id"]: h["code"] + (f" — {h['name']}" if h.get("name") else "") for h in habitats}

    animals = [
        dict(r)
        for r in db.con.execute(
            "SELECT * FROM species_animals WHERE animal_type_code=? ORDER BY status='active' DESC, id DESC",
            (code,),
        ).fetchall()
    ]
    insem_by_animal: dict[int, list[dict]] = {}
    for ir in db.con.execute(
        "SELECT * FROM species_inseminations WHERE animal_type_code=? ORDER BY event_date, id",
        (code,),
    ).fetchall():
        insem_by_animal.setdefault(int(ir["animal_id"]), []).append(dict(ir))

    sp_settings = get_species_settings(db, code)
    ia_threshold = _insemination_max_attempts(db, code, sp_settings)
    ia_repeat_alerts_count = 0
    for a in animals:
        a["habitat_label"] = hab_map.get(a.get("pen_id"), "—")
        _hydrate_species_animal(a)
        a["is_female"] = is_female_sex(a.get("sex"))
        recs = insem_by_animal.get(int(a["id"]), [])
        ia_sum = summarize_insemination_attempts(recs, threshold=ia_threshold)
        a["ia_count"] = ia_sum["attempt_count"]
        a["ia_pregnant"] = ia_sum["pregnant"]
        a["ia_alert_repeat"] = bool(ia_sum["alert_triggered"] and (a.get("status") or "active") == "active")
        if a["ia_alert_repeat"]:
            ia_repeat_alerts_count += 1
    if code == "cows":
        cattle_proj = _legacy_cattle_projection(db, hab_map)
        if cattle_proj:
            animals = animals + cattle_proj

    nutrition_logs = [
        dict(r)
        for r in db.con.execute(
            """SELECT n.*, w.name AS warehouse_item_name
               FROM species_nutrition_logs n
               LEFT JOIN warehouse_items w ON w.id = n.warehouse_item_id
               WHERE n.animal_type_code=? ORDER BY n.log_date DESC, n.id DESC LIMIT 120""",
            (code,),
        ).fetchall()
    ]
    health_logs = [
        dict(r)
        for r in db.con.execute(
            """SELECT h.*, w.name AS warehouse_item_name
               FROM species_health_logs h
               LEFT JOIN warehouse_items w ON w.id = h.warehouse_item_id
               WHERE h.animal_type_code=? ORDER BY h.event_date DESC, h.id DESC LIMIT 120""",
            (code,),
        ).fetchall()
    ]
    production_logs = [
        dict(r)
        for r in db.con.execute(
            "SELECT * FROM species_production_logs WHERE animal_type_code=? ORDER BY log_date DESC, id DESC LIMIT 120",
            (code,),
        ).fetchall()
    ]
    if code == "cows":
        tasks = [
            dict(r)
            for r in db.con.execute(
                "SELECT * FROM care_tasks WHERE animal_type IN ('cows','cow','heifer','calf','herd') ORDER BY completed, due_date, id"
            ).fetchall()
        ]
    else:
        tasks = [
            dict(r)
            for r in db.con.execute(
                "SELECT * FROM care_tasks WHERE animal_type=? ORDER BY completed, due_date, id",
                (code,),
            ).fetchall()
        ]

    total_head = sum(int(a.get("count") or 0) for a in animals if a.get("status") == "active")
    total_capacity = sum(int(h.get("capacity") or 0) for h in habitats)
    total_occ = sum(int(h.get("occupied") or 0) for h in habitats)
    occ_rate = round(min(100.0, (total_occ / total_capacity) * 100.0), 1) if total_capacity > 0 else 0.0

    wh_feeds = [
        dict(r)
        for r in db.con.execute(
            "SELECT id, batch_id, name, category, quantity, unit, min_stock_threshold, unit_cost, location, expiry_date FROM warehouse_items WHERE category IN ('harvested_crop', 'feed', 'supplement') AND quantity > 0 ORDER BY name"
        ).fetchall()
    ]
    wh_meds = [
        dict(r)
        for r in db.con.execute(
            "SELECT id, batch_id, name, category, quantity, unit, unit_cost FROM warehouse_items WHERE category IN ('medicine', 'supplement') AND quantity > 0 ORDER BY name"
        ).fetchall()
    ]
    feed_links = list_species_feeds(db, code)
    char_summary = species_characteristics_summary(sp_settings)
    try:
        groups_summary = evaluate_animal_groups(db, code, apply_assignments=False)
    except Exception:  # noqa: BLE001
        groups_summary = {"groups": [], "ungrouped_animals": [], "legacy_cow_groups": []}

    return {
        "species": atype,
        "habitats": habitats,
        "animals": animals,
        "nutrition_logs": nutrition_logs,
        "health_logs": health_logs,
        "production_logs": production_logs,
        "tasks": tasks,
        "warehouse_feeds": wh_feeds,
        "linked_feeds": feed_links["linked_feeds"],
        "available_warehouse_feeds": feed_links["available_warehouse_feeds"],
        "species_settings": sp_settings,
        "characteristics_summary": char_summary,
        "groups_summary": groups_summary,
        "production_catalog": PRODUCTION_TYPES_CATALOG,
        "production_calculation_methods": PRODUCTION_CALCULATION_METHODS,
        "module_catalog": ANIMAL_MODULE_CATALOG,
        "warehouse_meds": wh_meds,
        "kpis": {
            "total_count": total_head,
            "batches_count": len([a for a in animals if a.get("status") == "active"]),
            "habitats_count": len(habitats),
            "occupancy_rate": occ_rate,
            "total_capacity": total_capacity,
            "total_revenue": round(sum(float(p.get("revenue_amount") or 0) for p in production_logs), 2),
            "feed_cost": round(sum(float(n.get("cost") or 0) for n in nutrition_logs), 2),
            "health_cost": round(sum(float(h.get("cost") or 0) for h in health_logs), 2),
            "linked_feeds_count": len(feed_links["linked_feeds"]),
            "ia_repeat_alerts_count": ia_repeat_alerts_count,
            "ia_threshold": ia_threshold,
        },
    }


# ------------------------------------------------------------ per-animal feed links
def list_species_feeds(db, code: str) -> dict:
    code = str(code or "cows").strip()
    if not db.con.execute("SELECT 1 FROM animal_types WHERE code=?", (code,)).fetchone():
        raise ValueError(f"Espèce introuvable : {code}")
    linked_rows = db.con.execute(
        """SELECT l.id AS link_id, l.animal_type_code, l.warehouse_item_id, l.custom_name,
                  l.ration_share_note, l.is_active, l.created_at AS linked_at,
                  w.batch_id, w.name, w.category, w.quantity, w.unit, w.min_stock_threshold,
                  w.unit_cost, w.harvest_date, w.expiry_date, w.location, w.notes
           FROM species_feed_links l
           JOIN warehouse_items w ON w.id = l.warehouse_item_id
           WHERE l.animal_type_code=? AND l.is_active=1
           ORDER BY w.name, l.id""",
        (code,),
    ).fetchall()
    linked_feeds: list[dict] = []
    linked_wh_ids: set[int] = set()
    for r in linked_rows:
        item = dict(r)
        q = float(item.get("quantity") or 0)
        th = float(item.get("min_stock_threshold") or 0)
        item["is_low"] = bool(th > 0 and q <= th)
        item["display_name"] = item.get("custom_name") or item["name"]
        linked_wh_ids.add(int(item["warehouse_item_id"]))
        linked_feeds.append(item)

    all_wh_feeds = [
        dict(r)
        for r in db.con.execute(
            """SELECT id, batch_id, name, category, quantity, unit, min_stock_threshold,
                      unit_cost, harvest_date, expiry_date, location
               FROM warehouse_items
               WHERE category IN ('feed', 'supplement', 'harvested_crop') AND quantity > 0
               ORDER BY name, id DESC"""
        ).fetchall()
    ]
    available = [w for w in all_wh_feeds if int(w["id"]) not in linked_wh_ids]
    return {
        "animal_type_code": code,
        "linked_feeds": linked_feeds,
        "available_warehouse_feeds": available,
    }


def link_species_feed(
    db,
    code: str,
    warehouse_item_id: int,
    custom_name: str = "",
    ration_share_note: str = "",
) -> dict:
    code = str(code or "").strip()
    if not code or not db.con.execute("SELECT 1 FROM animal_types WHERE code=?", (code,)).fetchone():
        raise ValueError(f"Espèce introuvable : {code}")
    wh_id = int(warehouse_item_id)
    wh = db.con.execute("SELECT * FROM warehouse_items WHERE id=?", (wh_id,)).fetchone()
    if not wh:
        raise ValueError("Article d'entrepôt introuvable.")
    if str(wh["category"] or "") not in ("feed", "supplement", "harvested_crop", "other"):
        raise ValueError("Seuls les aliments, suppléments ou récoltes de l'entrepôt peuvent être liés à la nutrition.")
    cname = str(custom_name or "").strip() or None
    note = str(ration_share_note or "").strip() or None
    db.con.execute(
        """INSERT INTO species_feed_links(animal_type_code, warehouse_item_id, custom_name, ration_share_note, is_active)
           VALUES(?,?,?,?,1)
           ON CONFLICT(animal_type_code, warehouse_item_id)
           DO UPDATE SET custom_name=COALESCE(excluded.custom_name, species_feed_links.custom_name),
                         ration_share_note=COALESCE(excluded.ration_share_note, species_feed_links.ration_share_note),
                         is_active=1""",
        (code, wh_id, cname, note),
    )
    db.con.commit()
    return list_species_feeds(db, code)


def unlink_species_feed(db, code: str, link_or_wh_id: int) -> dict:
    code = str(code or "").strip()
    target = int(link_or_wh_id)
    db.con.execute(
        "DELETE FROM species_feed_links WHERE animal_type_code=? AND (id=? OR warehouse_item_id=?)",
        (code, target, target),
    )
    db.con.commit()
    return list_species_feeds(db, code)


# ------------------------------------------------------------ per-animal settings & 8 production types
_DEFAULT_PRODUCTION_BY_SPECIES = DEFAULT_PRODUCTION_BY_SPECIES
_DEFAULT_BIOLOGY_BY_SPECIES = DEFAULT_BIOLOGY_BY_SPECIES
_HIDDEN_BASE_MENU_KEYS_BY_SPECIES = {
    "cows": {"tasks"},
}


def _default_menu_config(code: str, animal_type: dict | None = None) -> dict:
    """Menu par défaut : entrées de base adaptées à l'espèce."""
    c = str(code or "cows").strip()
    profile = get_animal_default_profile(c, animal_type)
    hidden_keys = _HIDDEN_BASE_MENU_KEYS_BY_SPECIES.get(c, set())
    items = [dict(item) for item in BASE_MENU_ITEMS if item.get("key") not in hidden_keys]
    menu_overrides = profile.get("menu_overrides") or {}
    for item in items:
        ov = menu_overrides.get(item.get("key"))
        if isinstance(ov, dict):
            item.update(ov)
    items.sort(key=lambda x: (x.get("order", 50), x["key"]))
    return {"base_items": items, "custom_sections": []}


_slug_hash = slug_hash
_unique_key = unique_key


def _normalize_custom_sections(raw_sections) -> list[dict]:
    return normalize_custom_sections(raw_sections, BASE_MENU_KEYS)


def _normalize_menu_config(default_cfg: dict, raw_cfg) -> dict:
    return normalize_menu_config(default_cfg, raw_cfg, BASE_MENU_KEYS)


def _default_sheep_program() -> dict:
    """Programme ovin par défaut : 3 agnelages en 2 ans (cycle 243 j, lots décalés de 81 j)."""
    return _preload_default_sheep_program()


def _default_modules(code: str) -> dict:
    """Modules optionnels : tous désactivés par défaut, aucun silo codé en dur."""
    return dict(ANIMAL_MODULE_DEFAULT)


def _default_characteristics(code: str) -> dict:
    """Caractéristiques biologiques / saisonnalité, toutes facultatives."""
    return default_characteristics()


def _normalize_list_config(raw_cfg, default_cfg: dict | None = None) -> dict:
    """Delegate list display config normalization to backend.code_preload.normalize_list_config."""
    return normalize_list_config(
        raw_cfg,
        default_cfg,
        allowed_modes=LIST_DISPLAY_MODES,
        mode_aliases=LIST_DISPLAY_MODE_ALIASES,
        default_mode="table",
        org_key=LIST_ORG_FLAG_KEY,
        org_aliases=("poultry_organization", "organization_enabled"),
        default_org=False,
    )


def default_species_settings(code: str, animal_type: dict | None = None) -> dict:
    c = str(code or "cows").strip()
    profile = get_animal_default_profile(c, animal_type)
    return build_neutral_settings(
        c,
        biology=profile["biology"],
        alert_thresholds=profile["alert_thresholds"],
        feed_rations=profile["feed_rations"],
        health_stages=profile["health_stages"],
        enabled_production=profile["enabled_production_types"],
        production_catalog=PRODUCTION_TYPES_CATALOG,
        menu_items=BASE_MENU_ITEMS,
        menu_overrides=profile.get("menu_overrides"),
        module_defaults=_default_modules(c),
        characteristics=_default_characteristics(c),
        cycle_program=profile.get("cycle_program"),
        list_config=profile.get("list_config"),
        groups_config=profile.get("groups_config"),
    )


_deep_merge = deep_merge


def get_species_settings(db, code: str) -> dict:
    code = str(code or "cows").strip()
    row_sp = db.con.execute("SELECT * FROM animal_types WHERE code=?", (code,)).fetchone()
    if not row_sp:
        raise ValueError(f"Espèce introuvable : {code}")
    sp = dict(row_sp)
    defaults = default_species_settings(code, sp)

    saved_raw = db.con.execute(
        "SELECT settings_json FROM species_settings WHERE animal_type_code=?", (code,)
    ).fetchone()
    stored: dict = {}
    if saved_raw and saved_raw["settings_json"]:
        try:
            stored = json.loads(saved_raw["settings_json"])
        except Exception:  # noqa: BLE001
            stored = {}

    merged = _deep_merge(defaults, stored)

    # For cows, synchronize with authoritative `settings` and `inra_requirements`
    if code == "cows":
        cfg = db.settings()
        merged["cow_settings"] = {
            "gest_H": cfg.get("gest_H", 282),
            "gest_M": cfg.get("gest_M", 288),
            "gest_F": cfg.get("gest_F", 290),
            "gest_B A": cfg.get("gest_B A", 289),
            "default_gestation": cfg.get("default_gestation", 282),
            "dry_before_calving": cfg.get("dry_before_calving", 60),
            "weaning_age": cfg.get("weaning_age", 90),
            "nursrie_max_age_days": cfg.get("nursrie_max_age_days", 90),
            "dry_alert_days": cfg.get("dry_alert_days", 15),
            "calving_alert_before": cfg.get("calving_alert_before", 21),
            "calving_alert_after": cfg.get("calving_alert_after", 10),
            "ia_alert_days": cfg.get("ia_alert_days", 50),
            "dg_days": cfg.get("dg_days", 44),
            "weaning_alert_days": cfg.get("weaning_alert_days", 15),
            "temp_alert_threshold": cfg.get("temp_alert_threshold", 39.2),
            "lactation_days": cfg.get("lactation_days", 305),
            "kg_per_litre": cfg.get("kg_per_litre", 1.03),
            "milk_price": cfg.get("milk_price", 0.0),
            "maint_ufl": cfg.get("maint_ufl", 5.2),
            "maint_pdin": cfg.get("maint_pdin", 375),
            "maint_pdie": cfg.get("maint_pdie", 375),
            "maint_p": cfg.get("maint_p", 30),
            "maint_ca": cfg.get("maint_ca", 40),
            "litre_ufl": cfg.get("litre_ufl", 0.44),
            "litre_pdin": cfg.get("litre_pdin", 48),
            "litre_pdie": cfg.get("litre_pdie", 48),
            "litre_p": cfg.get("litre_p", 1.7),
            "litre_ca": cfg.get("litre_ca", 3.5),
            "ration_cb_min": cfg.get("ration_cb_min", 17),
            "vl14_min_inclusion_dm": cfg.get("vl14_min_inclusion_dm", 0.05),
            "over_coverage_pct": cfg.get("over_coverage_pct", 105.0),
            "dry_mandatory_vl14": bool(int(cfg.get("dry_mandatory_vl14", 1) or 0)),
        }
        try:
            from services.ration_rules import DEFAULT_PHASE_RULES, normalize_rules
            merged["cow_phase_rules"] = normalize_rules(db.inra_requirements(), cfg)
            merged["cow_phase_defaults"] = DEFAULT_PHASE_RULES
        except Exception:  # noqa: BLE001
            pass

    # Normalize enabled production types + type preferences + custom types
    prod = merged.setdefault("production", {})
    enabled_keys = [k for k in (prod.get("enabled_types") or []) if k in PRODUCTION_TYPE_KEYS]
    # Never re-inject species defaults here: an empty list is a deliberate
    # choice (a freshly added animal starts with no production in its menu).
    prod["enabled_types"] = enabled_keys
    prod["type_prefs"] = normalize_item_prefs(
        prod.get("type_prefs"),
        PRODUCTION_TYPES_CATALOG,
        PRODUCTION_CALCULATION_KEYS,
        "manual",
    )
    prod["custom_types"] = normalize_custom_types(
        prod.get("custom_types"),
        PRODUCTION_CALCULATION_KEYS,
        fallback_key="custom",
        default_method="manual",
        round_values=False,
    )

    # Caractéristiques (saisonnalité + traits libres) — champs facultatifs.
    merged["characteristics"] = normalize_characteristics(
        merged.get("characteristics"), _default_characteristics(code)
    )

    # Modules optionnels : booléens, avec repli sur les valeurs par défaut.
    raw_mods = merged.get("modules") if isinstance(merged.get("modules"), dict) else {}
    default_mods = _default_modules(code)
    mods_out = {
        key: bool(raw_mods.get(key, default_mods.get(key, False)))
        for key in ANIMAL_MODULE_KEYS
    }
    if raw_mods.get("resting_place") or raw_mods.get("habitats"):
        mods_out["groups"] = True
    merged["modules"] = mods_out

    stored_lc = stored.get("list_config") if isinstance(stored.get("list_config"), dict) else {}
    merged["list_config"] = _normalize_list_config(
        stored_lc, defaults.get("list_config")
    )
    merged["groups_config"] = normalize_groups_config(
        merged.get("groups_config"), defaults.get("groups_config")
    )
    merged["list_meta"] = get_animal_list_profile(
        code, sp, merged["list_config"], groups_config=merged["groups_config"]
    )
    merged["groups_meta"] = get_animal_groups_profile(
        code, sp, merged["groups_config"], merged["list_config"]
    )

    merged["menu_config"] = _normalize_menu_config(
        _default_menu_config(code, sp), merged.get("menu_config")
    )
    merged["production_catalog"] = PRODUCTION_TYPES_CATALOG
    merged["production_calculation_methods"] = PRODUCTION_CALCULATION_METHODS
    merged["module_catalog"] = ANIMAL_MODULE_CATALOG
    merged["species"] = sp
    return merged


#: Routage par espèce : les vaches conservent leurs pages spécialisées
#: (effectif, enclos, ration, santé, tâches) au lieu des vues génériques.
_COW_ROUTE_BY_KEY = {
    "overview": "species/cows/overview",
    "habitats": "herd",
    "nutrition": "fodder",
    "health": "health",
    "tasks": "species/cows/production",
    "settings": "species/cows/settings",
}


def _species_route(code: str, key: str) -> str:
    """Route d'une entrée de base : les 6 onglets standard.

    Les clés historiques (overview, habitats, nutrition, health, tasks) sont
    conservées pour la compatibilité des réglages et des tests, mais elles
    pointent désormais vers les onglets normalisés : tableau de bord, liste,
    santé, alimentation, revenus/consommation et paramètres.
    """
    if code == "cows":
        return _COW_ROUTE_BY_KEY.get(key, f"species/cows/{key}")
    if key == "sheep_program":
        return "sheep_program"
    tab_key = {
        "overview": "overview",
        "habitats": "list",
        "nutrition": "nutrition",
        "health": "health",
        "tasks": "production",
        "settings": "settings",
    }.get(key, key)
    return f"species/{code}/{tab_key}"


def _species_tab_route(code: str, tab: str) -> str:
    """Route de l'onglet standard (dashboard/list/health/food/incomes/settings).

    Les vaches conservent leurs écrans riches (herd, fodder, health…) pour les
    onglets équivalents ; les autres animaux utilisent la vue unifiée.
    """
    if code == "cows":
        return {
            "dashboard": "species/cows/overview",
            "list": "herd",
            "health": "health",
            "food": "fodder",
            "incomes_consumption": "species/cows/production",
            "settings": "species/cows/settings",
        }.get(tab, f"species/cows/{tab}")
    return {
        "dashboard": f"species/{code}/overview",
        "list": f"species/{code}/list",
        "health": f"species/{code}/health",
        "food": f"species/{code}/nutrition",
        "incomes_consumption": f"species/{code}/production",
        "settings": f"species/{code}/settings",
    }.get(tab, f"species/{code}/{tab}")


def _production_route(code: str, prod_key: str) -> str:
    """Route d'un type de production : le lait vache garde son écran dédié ``#/milk``."""
    if code == "cows" and str(prod_key) == "milk":
        return "milk"
    return f"species/{code}/production/{prod_key}"


def _module_route(code: str, module_key: str) -> str:
    """Route d'un module optionnel activé pour un animal."""
    if module_key == "sheep_program":
        return "sheep_program"
    if code == "cows":
        return {
            "resting_place": "species/cows/groups",
            "habitats": "pens",
            "groups": "species/cows/groups",
            "genealogy": "herd/genealogy",
            "growth": "milk/growth",
            "rations": "ration",
            "tasks": "herd/tasks",
            "phase_rules": "species/cows/settings",
        }.get(module_key, f"species/cows/{module_key}")
    return {
        "resting_place": f"species/{code}/groups",
        "habitats": f"species/{code}/groups",
        "groups": f"species/{code}/groups",
        "genealogy": f"species/{code}/genealogy",
        "growth": f"species/{code}/growth",
        "rations": f"species/{code}/nutrition",
        "tasks": f"species/{code}/tasks",
        "phase_rules": f"species/{code}/health",
    }.get(module_key, f"species/{code}/{module_key}")


def resolve_species_menu(db, species_row, settings_doc: dict | None = None) -> list[dict]:
    """Menu latéral effectif d'une espèce (base personnalisée + productions + sections).

    Chaque entrée porte ``key``, ``kind``, ``label_fr``/``label_ar``, ``icon`` et
    ``route``. C'est ce que ``list_animal_types()`` attache à ``menu_items`` pour
    que le menu latéral (nav.js) reste toujours synchronisé avec les réglages.
    """
    row = dict(species_row or {})
    code = str(row.get("code") or "").strip()
    if not code:
        return []
    if isinstance(settings_doc, dict):
        settings = settings_doc
    else:
        try:
            settings = get_species_settings(db, code)
        except Exception:  # noqa: BLE001 - menu de secours si la config est illisible
            settings = default_species_settings(code, row)
    prod = settings.get("production") or {}
    type_prefs = prod.get("type_prefs") or {}
    enabled = list(prod.get("enabled_types") or [])
    custom_types = [ct for ct in (prod.get("custom_types") or []) if isinstance(ct, dict)]
    menu_cfg = settings.get("menu_config") or _default_menu_config(code, row)

    tab_order = {"dashboard": 10, "list": 20, "health": 30, "food": 40,
                 "incomes_consumption": 50, "settings": 900}
    items: list[dict] = []
    seen_routes: set[str] = set()
    settings_base = None
    for base in sorted(menu_cfg.get("base_items") or [],
                       key=lambda x: (x.get("order", 50), str(x.get("key")))):
        key = str(base.get("key") or "").strip()
        if key in _HIDDEN_BASE_MENU_KEYS_BY_SPECIES.get(code, set()):
            continue
        if key == "settings":
            settings_base = base
            continue
        if key not in BASE_MENU_KEYS or not base.get("visible", True):
            continue
        tab = str(base.get("tab") or {
            "overview": "dashboard", "habitats": "list", "nutrition": "food",
            "health": "health", "tasks": "incomes_consumption",
        }.get(key, key))
        lbl_fr = base.get("label_fr") or key
        lbl_ar = base.get("label_ar") or lbl_fr
        default_base = next((b for b in BASE_MENU_ITEMS if b.get("key") == key), {})
        is_custom_label = (
            str(lbl_fr) != str(default_base.get("label_fr") or "")
            or str(lbl_ar) != str(default_base.get("label_ar") or "")
        )
        if tab == "dashboard" and not is_custom_label:
            lbl_fr, lbl_ar = "Tableau de bord", "لوحة القيادة"
        elif tab == "list" and not is_custom_label:
            lbl_fr, lbl_ar = "Liste", "القائمة"
        route = _species_route(code, key)
        if route in seen_routes:
            continue
        seen_routes.add(route)
        items.append({
            "key": key, "kind": "base", "tab": tab,
            "tab_order": int(base.get("tab_order", tab_order.get(tab, 50))),
            "label_fr": lbl_fr,
            "label_ar": lbl_ar,
            "icon": base.get("icon") or "paw",
            # ``route`` reste la route historique ; ``tab_route`` est la route
            # normalisée utilisée par la navigation unifiée.
            "route": route,
            "tab_route": _species_tab_route(code, tab),
        })
    # Production types enabled for this species, each with its own name/icon.
    for p in PRODUCTION_TYPES_CATALOG:
        key = p["key"]
        if key == "other" or key not in enabled:
            continue
        pref = type_prefs.get(key) or {}
        if not pref.get("show_in_menu", True):
            continue
        lbl_fr = pref.get("label_fr") or p["name_fr"]
        lbl_ar = pref.get("label_ar") or p["name_ar"]
        icon = pref.get("icon") or p.get("icon") or "other"
        if code == "cows" and key == "milk":
            # Le lait vache garde son libellé et son icône emblématiques tant
            # que l'utilisateur ne les a pas personnalisés.
            lbl_fr = pref.get("label_fr") or "Lait"
            lbl_ar = pref.get("label_ar") or "الحليب"
            icon = pref.get("icon") or "milk"
        route = _production_route(code, key)
        if route in seen_routes:
            continue
        seen_routes.add(route)
        items.append({
            "key": f"prod_{key}", "kind": "production", "prod_key": key,
            "tab": "incomes_consumption", "tab_order": 60,
            "label_fr": lbl_fr,
            "label_ar": lbl_ar,
            "icon": icon,
            "route": route,
            "tab_route": route,
        })
    for ct in custom_types:
        if not ct.get("show_in_menu", True):
            continue
        ckey = str(ct.get("key") or "").strip()
        if not ckey:
            continue
        lbl_fr = ct.get("label_fr") or ct.get("label_ar") or ckey
        route = _production_route(code, ckey)
        if route in seen_routes:
            continue
        seen_routes.add(route)
        items.append({
            "key": f"cprod_{ckey}", "kind": "production", "prod_key": ckey,
            "tab": "incomes_consumption", "tab_order": 61,
            "metric_label": lbl_fr,
            "label_fr": lbl_fr,
            "label_ar": ct.get("label_ar") or lbl_fr,
            "icon": ct.get("icon") or "other",
            "route": route,
            "tab_route": route,
        })
    # User-defined custom tracking sections (فحص الخلايا, جودة المياه, الجز…).
    for sec in menu_cfg.get("custom_sections") or []:
        if not sec.get("show_in_menu", True):
            continue
        skey = str(sec.get("key") or "").strip()
        if not skey:
            continue
        lbl_fr = sec.get("label_fr") or sec.get("label_ar") or skey
        route = f"species/{code}/custom/{skey}"
        if route in seen_routes:
            continue
        seen_routes.add(route)
        items.append({
            "key": f"sec_{skey}", "kind": "custom_section", "section_key": skey,
            "tab": "custom", "tab_order": 200,
            "label_fr": lbl_fr,
            "label_ar": sec.get("label_ar") or lbl_fr,
            "icon": sec.get("icon") or "tag",
            "unit": sec.get("unit") or "",
            "route": route,
            "tab_route": route,
        })
    # Optional Lego modules enabled for this species (only dedicated view modules).
    mods = settings.get("modules") or {}
    module_menu_defs = (
        ("groups", "Groupes & lieux de repos", "المجموعات وأماكن الراحة", "pens"),
        ("genealogy", "Généalogie", "النسب", "tag"),
        ("growth", "Croissance & GMQ", "النمو", "scale"),
        ("tasks", "Tâches", "المهام", "tasks"),
        ("sheep_program", "Programme reproduction", "برنامج التكاثر", "calendar"),
    )
    for m_idx, (mkey, mlbl_fr, mlbl_ar, mic) in enumerate(module_menu_defs):
        if mkey == "groups":
            if not (mods.get("groups") or mods.get("resting_place") or mods.get("habitats")):
                continue
        elif not mods.get(mkey):
            continue
        route = _module_route(code, mkey)
        if route in seen_routes:
            continue
        seen_routes.add(route)
        items.append({
            "key": f"mod_{mkey}", "kind": "module", "module_key": mkey,
            "tab": mkey, "tab_order": 120 + m_idx,
            "label_fr": mlbl_fr,
            "label_ar": mlbl_ar,
            "icon": mic,
            "route": route,
            "tab_route": route,
        })
    # Routes historiques des vaches : conservées dans le menu pour les liens
    # profonds / favoris si aucun module visible ne porte déjà la route.
    if code == "cows":
        for key, route, lbl_fr, lbl_ar, ic in (
            ("legacy_pens", "pens", "Enclos", "الحظائر", "pens"),
            ("legacy_tasks", "herd/tasks", "Tâches", "المهام", "tasks"),
        ):
            if route in seen_routes:
                continue
            items.append({
                "key": key, "kind": "legacy", "route": route,
                "label_fr": lbl_fr, "label_ar": lbl_ar, "icon": ic,
            })
    settings_base = settings_base or {"label_fr": "Paramètres de l’animal",
                                      "label_ar": "إعدادات الحيوان", "icon": "settings"}
    items.append({
        "key": "settings", "kind": "base", "tab": "settings", "tab_order": 900,
        "label_fr": settings_base.get("label_fr") or "Paramètres de l’animal",
        "label_ar": settings_base.get("label_ar") or "إعدادات الحيوان",
        "icon": settings_base.get("icon") or "settings",
        "route": _species_route(code, "settings"),
        "tab_route": _species_tab_route(code, "settings"),
    })
    return items


# ------------------------------------------------------------ custom sections logs
def list_species_custom_logs(db, code: str, section_key: str = "") -> list[dict]:
    code = str(code or "").strip()
    if not code:
        raise ValueError("Espèce obligatoire.")
    sql = "SELECT * FROM species_custom_logs WHERE animal_type_code=?"
    params: list = [code]
    if str(section_key or "").strip():
        sql += " AND section_key=?"
        params.append(_slugify(section_key, "section"))
    sql += " ORDER BY log_date DESC, id DESC LIMIT 300"
    return [dict(r) for r in db.con.execute(sql, params).fetchall()]


def save_species_custom_log(db, data: dict) -> dict:
    code = str(data.get("animal_type_code") or "").strip()
    if not code or not db.con.execute("SELECT 1 FROM animal_types WHERE code=?", (code,)).fetchone():
        raise ValueError("Espèce invalide.")
    section_key = _slugify(data.get("section_key") or "section", "section")
    log_date = str(data.get("log_date") or date.today().isoformat()).strip()
    values = {
        "animal_type_code": code,
        "section_key": section_key,
        "log_date": log_date,
        "title": str(data.get("title") or "").strip() or None,
        "value_num": round(_pos(data.get("value_num"), "Valeur", 0.0), 3),
        "unit": str(data.get("unit") or "").strip(),
        "status": str(data.get("status") or "").strip(),
        "cost": round(_pos(data.get("cost"), "Coût", 0.0), 2),
        "revenue": round(_pos(data.get("revenue"), "Recette", 0.0), 2),
        "notes": str(data.get("notes") or "").strip() or None,
    }
    row_id = data.get("id")
    if row_id not in (None, "", 0, "0"):
        rid = int(row_id)
        if not db.con.execute("SELECT 1 FROM species_custom_logs WHERE id=?", (rid,)).fetchone():
            raise ValueError("Fiche de suivi introuvable.")
        db.update("species_custom_logs", rid, values)
        new_id = rid
    else:
        new_id = db.insert("species_custom_logs", values)
    return dict(db.con.execute("SELECT * FROM species_custom_logs WHERE id=?", (new_id,)).fetchone())


def delete_species_custom_log(db, row_id: int) -> bool:
    rid = int(row_id)
    if not db.con.execute("SELECT 1 FROM species_custom_logs WHERE id=?", (rid,)).fetchone():
        raise ValueError("Fiche de suivi introuvable.")
    db.delete("species_custom_logs", rid)
    return True


def save_species_settings(db, code: str, data: dict) -> dict:
    code = str(code or "").strip()
    row_sp = db.con.execute("SELECT * FROM animal_types WHERE code=?", (code,)).fetchone()
    if not row_sp:
        raise ValueError(f"Espèce introuvable : {code}")
    data = dict(data or {})
    current = get_species_settings(db, code)

    # Validate & normalize general_breeding
    gb = dict(current.get("general_breeding") or {})
    if isinstance(data.get("general_breeding"), dict):
        in_gb = data["general_breeding"]
        for k in ("gestation_or_incubation_days", "breeding_min_age_days", "breeding_interval_days", "weaning_or_brooding_days", "productive_cycle_days"):
            if k in in_gb and in_gb[k] not in (None, ""):
                gb[k] = int(_pos(in_gb[k], k, gb.get(k, 0)))
        if "avg_offspring_or_clutch" in in_gb and in_gb["avg_offspring_or_clutch"] not in (None, ""):
            gb["avg_offspring_or_clutch"] = round(_pos(in_gb["avg_offspring_or_clutch"], "avg_offspring_or_clutch", 1.0), 2)
        if "notes" in in_gb:
            gb["notes"] = str(in_gb.get("notes") or "").strip()

    # Validate & normalize alert_thresholds
    at = dict(current.get("alert_thresholds") or {})
    if isinstance(data.get("alert_thresholds"), dict):
        in_at = data["alert_thresholds"]
        for k in ("temp_alert_min", "temp_alert_max", "mortality_alert_pct", "stocking_density_alert_pct", "water_ph_min", "water_ph_max", "min_dissolved_oxygen"):
            if k in in_at:
                at[k] = None if in_at[k] in (None, "") else _f(in_at[k])
        for k in ("low_feed_alert_days", "withdrawal_alert_days"):
            if k in in_at and in_at[k] not in (None, ""):
                at[k] = int(_pos(in_at[k], k, 0))
        if "insemination_max_attempts" in in_at:
            raw_ia = in_at.get("insemination_max_attempts")
            at["insemination_max_attempts"] = (
                INSEMINATION_MAX_ATTEMPTS
                if raw_ia in (None, "")
                else max(1, int(_pos(raw_ia, "Seuil alerte IA", INSEMINATION_MAX_ATTEMPTS)))
            )

    # Validate & normalize production + 8 production types + custom "other"
    pr = dict(current.get("production") or {})
    if isinstance(data.get("production"), dict):
        in_pr = data["production"]
        if "enabled_types" in in_pr:
            raw_types = in_pr.get("enabled_types") or []
            pr["enabled_types"] = [str(x).strip() for x in raw_types if str(x).strip() in PRODUCTION_TYPE_KEYS]
        if "custom_types" in in_pr:
            cleaned_custom = normalize_custom_types(
                in_pr.get("custom_types"),
                PRODUCTION_CALCULATION_KEYS,
                fallback_key="custom",
                default_method="manual",
                round_values=True,
            )
            pr["custom_types"] = cleaned_custom
            if cleaned_custom and "other" not in pr.get("enabled_types", []):
                pr["enabled_types"] = list(pr.get("enabled_types") or []) + ["other"]
        if isinstance(in_pr.get("type_prefs"), dict):
            prefs = dict(pr.get("type_prefs") or {})
            for key, pref in in_pr["type_prefs"].items():
                if key not in PRODUCTION_TYPE_KEYS or not isinstance(pref, dict):
                    continue
                cur_pref = dict(prefs.get(key) or {})
                if str(pref.get("icon") or "").strip():
                    cur_pref["icon"] = str(pref["icon"]).strip()
                if "label_fr" in pref:
                    cur_pref["label_fr"] = str(pref.get("label_fr") or "").strip()
                if "label_ar" in pref:
                    cur_pref["label_ar"] = str(pref.get("label_ar") or "").strip()
                if "show_in_menu" in pref:
                    cur_pref["show_in_menu"] = bool(pref.get("show_in_menu"))
                for k in ("default_price", "daily_target"):
                    if k in pref:
                        # Une valeur vide efface le champ (None) au lieu de
                        # retomber sur un faux 0.
                        cur_pref[k] = None if pref.get(k) in (None, "") else round(_f(pref.get(k), 0.0), 3)
                if "quality_standard" in pref:
                    cur_pref["quality_standard"] = str(pref.get("quality_standard") or "").strip()
                # Règle de calcul + unité/poids. Une valeur vide efface
                # proprement le champ (None) sans retomber sur un ancien 0.
                if "calculation_method" in pref:
                    calc = str(pref.get("calculation_method") or "manual").strip()
                    cur_pref["calculation_method"] = calc if calc in PRODUCTION_CALCULATION_KEYS else "manual"
                if "unit" in pref:
                    cur_pref["unit"] = str(pref.get("unit") or "kg").strip() or "kg"
                if "unit_weight" in pref:
                    cur_pref["unit_weight"] = None if pref.get("unit_weight") in (None, "") else round(_f(pref.get("unit_weight"), 0.0), 3)
                prefs[key] = cur_pref
            pr["type_prefs"] = prefs
        for k in ("default_price_per_unit", "daily_target_qty"):
            if k in in_pr:
                # Champs numériques facultatifs : une valeur vide les efface.
                pr[k] = None if in_pr[k] in (None, "") else round(_pos(in_pr[k], k, 0.0), 2)
        if "quality_standard" in in_pr:
            pr["quality_standard"] = str(in_pr.get("quality_standard") or "").strip()

    # Validate & normalize feed_rations
    fr = dict(current.get("feed_rations") or {})
    if isinstance(data.get("feed_rations"), dict):
        in_fr = data["feed_rations"]
        for k in ("daily_ration_per_head_kg", "protein_target_pct", "energy_target", "dry_matter_pct", "water_liters_per_day"):
            if k in in_fr and in_fr[k] not in (None, ""):
                fr[k] = round(_pos(in_fr[k], k, 0.0), 3)
        if "feeding_frequency_per_day" in in_fr and in_fr["feeding_frequency_per_day"] not in (None, ""):
            fr["feeding_frequency_per_day"] = max(1, int(_pos(in_fr["feeding_frequency_per_day"], "feeding_frequency_per_day", 2)))
        if "notes" in in_fr:
            fr["notes"] = str(in_fr.get("notes") or "").strip()

    # Validate & normalize health_rules (stage-based)
    hr = dict(current.get("health_rules") or {})
    if isinstance(data.get("health_rules"), dict) and "stages" in data["health_rules"]:
        stages = []
        seen_stage_keys: set[str] = set()
        for st in data["health_rules"].get("stages") or []:
            if not isinstance(st, dict):
                continue
            st_name = str(st.get("stage") or "").strip()
            if not st_name:
                continue
            raw_key = str(st.get("stage_key") or "").strip()
            skey = unique_key(_slugify(raw_key or st_name, "stage"), st_name, seen_stage_keys)
            stages.append({
                "stage_key": skey,
                "stage": st_name,
                "age_range_days": str(st.get("age_range_days") or "").strip(),
                "vaccine_or_protocol": str(st.get("vaccine_or_protocol") or "").strip(),
                "isolation_days": int(_pos(st.get("isolation_days"), "Jours d'isolement", 0)),
                "withdrawal_days": int(_pos(st.get("withdrawal_days"), "Délai d'attente", 0)),
                "repeat_days": int(_pos(st.get("repeat_days"), "Rappel (jours)", 0)),
                "notes": str(st.get("notes") or "").strip(),
            })
        hr["stages"] = stages

    # Validate & normalize sheep program (3 agnelages en 2 ans, GMQ/sélection, tâches sanitaires)
    spg = dict(current.get("sheep_program") or {})
    if isinstance(data.get("sheep_program"), dict):
        in_spg = data["sheep_program"]
        for k in ("cycle_days", "lots_count", "stagger_days", "flushing_days", "lambing_offset_days", "weaning_offset_days", "ewe_count"):
            if k in in_spg and in_spg[k] not in (None, ""):
                spg[k] = int(_pos(in_spg[k], k, spg.get(k, 0)))
        if "mating_start" in in_spg:
            spg["mating_start"] = str(in_spg.get("mating_start") or "").strip()
        for sub in ("kpis", "refs"):
            if isinstance(in_spg.get(sub), dict):
                cur_sub = dict(spg.get(sub) or {})
                for k, v in in_spg[sub].items():
                    if v not in (None, ""):
                        cur_sub[k] = int(_pos(v, f"{sub}.{k}", cur_sub.get(k, 0))) if sub == "kpis" else round(_pos(v, f"{sub}.{k}", cur_sub.get(k, 0.0)), 2)
                spg[sub] = cur_sub
        if isinstance(in_spg.get("done_tasks"), dict):
            spg["done_tasks"] = {str(k): bool(v) for k, v in in_spg["done_tasks"].items()}

    # Validate & normalize characteristics (saisonnalité + traits libres)
    chars = dict(current.get("characteristics") or {})
    if isinstance(data.get("characteristics"), dict):
        in_ch = data["characteristics"]
        for key in ("activity_seasonal", "breeding_seasonal", "production_seasonal"):
            if key in in_ch:
                chars[key] = bool(in_ch.get(key))
        for key in ("activity_season_months", "breeding_season_months", "production_season_months"):
            if key in in_ch:
                months = in_ch.get(key) if isinstance(in_ch.get(key), list) else []
                chars[key] = sorted({int(m) for m in months if str(m).isdigit() and 1 <= int(m) <= 12})
        if "traits" in in_ch:
            chars["traits"] = normalize_traits(in_ch.get("traits"))
        if "notes" in in_ch:
            chars["notes"] = str(in_ch.get("notes") or "").strip()

    # Validate & normalize optional modules (booleans only).
    mods = dict(current.get("modules") or _default_modules(code))
    if isinstance(data.get("modules"), dict):
        in_mods = data["modules"]
        for key in ANIMAL_MODULE_KEYS:
            if key in in_mods:
                mods[key] = bool(in_mods.get(key))
        if in_mods.get("resting_place") and "groups" not in in_mods:
            mods["groups"] = True
        if in_mods.get("habitats") and "groups" not in in_mods:
            mods["groups"] = True
        elif "groups" in in_mods and "habitats" not in in_mods:
            mods["habitats"] = bool(in_mods.get("groups"))

    # Validate & normalize menu personalisation (base items + custom sections)
    menu_cfg = _normalize_menu_config(
        _default_menu_config(code, dict(row_sp)),
        data.get("menu_config") if isinstance(data.get("menu_config"), dict)
        else current.get("menu_config"),
    )

    # Validate & normalize optional list display config & customizable group partitioning.
    raw_lc = data.get("list_config") if isinstance(data.get("list_config"), dict) else {}
    lc = _normalize_list_config(raw_lc, current.get("list_config"))

    raw_gc = dict(current.get("groups_config") or {})
    if isinstance(data.get("groups_config"), dict):
        in_gc = data["groups_config"]
        for k, v in in_gc.items():
            if k == "dimension_options" and isinstance(v, dict):
                merged_do = dict(raw_gc.get("dimension_options") or {})
                merged_do.update(v)
                raw_gc["dimension_options"] = merged_do
            else:
                raw_gc[k] = v
    gc = normalize_groups_config(raw_gc, current.get("groups_config"))

    doc = {
        "characteristics": chars,
        "modules": mods,
        "list_config": lc,
        "groups_config": gc,
        "general_breeding": gb,
        "alert_thresholds": at,
        "production": pr,
        "feed_rations": fr,
        "health_rules": hr,
        "sheep_program": spg,
        "menu_config": menu_cfg,
    }
    db.con.execute(
        """INSERT INTO species_settings(animal_type_code, settings_json, updated_at)
           VALUES(?,?,CURRENT_TIMESTAMP)
           ON CONFLICT(animal_type_code) DO UPDATE SET settings_json=excluded.settings_json, updated_at=CURRENT_TIMESTAMP""",
        (code, json.dumps(doc, ensure_ascii=False)),
    )
    db.con.commit()
    return get_species_settings(db, code)


def reset_species_settings(db, code: str) -> dict:
    code = str(code or "").strip()
    if not db.con.execute("SELECT 1 FROM animal_types WHERE code=?", (code,)).fetchone():
        raise ValueError(f"Espèce introuvable : {code}")
    db.con.execute("DELETE FROM species_settings WHERE animal_type_code=?", (code,))
    db.con.commit()
    return get_species_settings(db, code)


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


def _production_resolution_map(db, code: str) -> tuple[dict[str, str], dict[str, set[str]], list[str]]:
    """Build lookup maps from allowed labels/keys -> canonical metric_key for enabled & custom production types."""
    prod = get_species_settings(db, code)["production"]
    enabled = set(prod.get("enabled_types") or [])
    prefs = prod.get("type_prefs") or {}
    label_to_key: dict[str, str] = {}
    aliases_by_key: dict[str, set[str]] = {}

    for p in PRODUCTION_TYPES_CATALOG:
        pk = p["key"]
        if pk in enabled:
            pref = prefs.get(pk) or {}
            names = [
                pk,
                p["name_fr"],
                p["name_ar"],
                pref.get("label_fr"),
                pref.get("label_ar"),
            ]
            pset = aliases_by_key.setdefault(pk, set())
            for lbl in names:
                s = str(lbl or "").strip()
                if s:
                    pset.add(s)
                    label_to_key.setdefault(s, pk)

    for ct in prod.get("custom_types") or []:
        ck = str(ct.get("key") or "").strip()
        if not ck:
            continue
        names = [ck, ct.get("label_fr"), ct.get("label_ar")]
        cset = aliases_by_key.setdefault(ck, set())
        for lbl in names:
            s = str(lbl or "").strip()
            if s:
                cset.add(s)
                label_to_key[s] = ck

    return label_to_key, aliases_by_key, sorted(label_to_key.keys())


def _allowed_production_labels(db, code: str) -> set[str]:
    """Valeurs de metric_type acceptées = clés du catalogue activées, leurs libellés FR/AR, et libellés des types personnalisés."""
    label_to_key, _, _ = _production_resolution_map(db, code)
    return set(label_to_key.keys())


def _resolve_production_metric(
    db,
    code: str,
    raw_type: Any,
    raw_key: Any = None,
) -> tuple[str, str]:
    """Resolve and validate ``(metric_key, metric_type)`` against enabled catalog + custom types."""
    label_to_key, aliases_by_key, actives_sorted = _production_resolution_map(db, code)
    mt = str(raw_type or "").strip()
    mk = str(raw_key or "").strip()
    actives = " / ".join(actives_sorted) or "aucun"

    if mk:
        valid_keys = set(aliases_by_key.keys())
        if mk not in valid_keys:
            raise ValueError(f"Type de production « {mk} » non activé pour {code}. Types actifs : {actives}.")
        if mt and mt not in aliases_by_key.get(mk, set()):
            if mt not in label_to_key or label_to_key[mt] != mk:
                raise ValueError(f"Type de production « {mt} » non activé pour {code}. Types actifs : {actives}.")
        return mk, mt or mk

    if mt not in label_to_key:
        raise ValueError(f"Type de production « {mt or 'production'} » non activé pour {code}. Types actifs : {actives}.")
    return label_to_key[mt], mt


PRODUCTION_DISPOSITIONS = ("sold", "stored", "used")


def _disposition(value) -> str:
    """Destination d'un relevé : ``sold`` (défaut), ``stored`` ou ``used``."""
    d = str(value or "sold").strip().lower()
    if d not in PRODUCTION_DISPOSITIONS:
        raise ValueError(
            "Destination invalide : " + d + " (attendu : " + ", ".join(PRODUCTION_DISPOSITIONS) + ")."
        )
    return d


def _production_label(db, code: str, metric_type: str, metric_key: str = "") -> str:
    """Libellé FR d'un type de production (catalogue, préférences, types perso)."""
    prod = get_species_settings(db, code).get("production") or {}
    prefs = prod.get("type_prefs") or {}
    target_key = str(metric_key or "").strip()
    target_type = str(metric_type or "").strip()
    for p in PRODUCTION_TYPES_CATALOG:
        pref = prefs.get(p["key"]) or {}
        if p["key"] == target_key or target_type in (
            p["key"], p["name_fr"], p["name_ar"], pref.get("label_fr"), pref.get("label_ar")
        ):
            return str(pref.get("label_fr") or p["name_fr"])
    for ct in prod.get("custom_types") or []:
        if target_key and target_key == ct.get("key"):
            return str(ct.get("label_fr") or ct.get("label_ar") or target_type or target_key)
        if target_type in (ct.get("key"), ct.get("label_fr"), ct.get("label_ar")):
            return str(ct.get("label_fr") or ct.get("label_ar") or target_type)
    return target_type or target_key


def _sync_production_transaction(db, log: dict, code: str, qty: float, unit: str, rev: float) -> None:
    """Crée / met à jour / supprime la transaction liée à un relevé de production.

    Le lien est stocké dans ``species_production_logs.transaction_id`` : une
    seule source de vérité, jamais de transaction orpheline.
    """
    con = db.con
    old_id = log.get("transaction_id")
    label = _production_label(db, code, str(log.get("metric_type") or ""), str(log.get("metric_key") or ""))
    desc = f"Production {code} ({label} : {qty:g} {unit})"
    if rev > 0:
        if old_id:
            con.execute(
                """UPDATE transactions SET day=?, category='Autre', animal_type='herd', animal_id=0,
                       description=?, amount=?, animal_type_code=? WHERE id=?""",
                (log.get("log_date"), desc, rev, code, int(old_id)),
            )
            return
        cur = con.execute(
            """INSERT INTO transactions(day, category, animal_type, animal_id, description, amount, tx_type, scope, animal_type_code)
               VALUES(?,?,?,?,?,?, 'income', 'species', ?)""",
            (log.get("log_date"), "Autre", "herd", 0, desc, rev, code),
        )
        con.execute(
            "UPDATE species_production_logs SET transaction_id=? WHERE id=?",
            (int(cur.lastrowid), int(log["id"])),
        )
        return
    if old_id:
        con.execute("DELETE FROM transactions WHERE id=?", (int(old_id),))
        con.execute(
            "UPDATE species_production_logs SET transaction_id=NULL WHERE id=?", (int(log["id"]),)
        )


def save_species_production(db, data: dict) -> dict:
    data = dict(data or {})
    code = str(data.get("animal_type_code") or "").strip()
    if not code:
        raise ValueError("Espèce obligatoire.")
    log_date = str(data.get("log_date") or date.today().isoformat()).strip()
    raw_metric_type = str(data.get("metric_type") or "production").strip()
    raw_metric_key = data.get("metric_key")
    metric_key, metric_type = _resolve_production_metric(db, code, raw_metric_type, raw_metric_key)
    qty = _pos(data.get("quantity"), "Quantité", 0.0)
    unit = str(data.get("unit") or "kg").strip() or "kg"
    pen_id = int(data["pen_id"]) if data.get("pen_id") not in (None, "", 0, "0") else None
    disposition = _disposition(data.get("disposition"))
    lot_or_batch = str(data.get("lot_or_batch") or "").strip() or None
    quality = str(data.get("quality_notes") or "").strip() or None
    notes = str(data.get("notes") or "").strip() or None
    wh_id = int(data["warehouse_item_id"]) if data.get("warehouse_item_id") not in (None, "", 0, "0") else None

    row_id = data.get("id")
    existing = None
    if row_id not in (None, "", 0, "0"):
        existing = db.con.execute(
            "SELECT * FROM species_production_logs WHERE id=?", (int(row_id),)
        ).fetchone()
        if not existing:
            raise ValueError("Relevé de production introuvable.")

    rev_pinned_arg = data.get("revenue_pinned") if "revenue_pinned" in data else None
    rev_amount_arg = data.get("revenue_amount")
    if existing is not None and rev_pinned_arg is None:
        was_pinned = bool(existing["revenue_pinned"]) if "revenue_pinned" in existing.keys() else False
        old_rev = round(float(existing["revenue_amount"] or 0.0), 2)
        if not was_pinned:
            # Si l'édition modifie les paramètres de calcul sans changer manuellement revenue_amount,
            # ne pas laisser l'ancienne recette figée écraser le nouveau calcul.
            inputs_changed = (
                abs(float(data.get("quantity") or 0) - float(existing["quantity"] or 0)) > 1e-6
                or (
                    data.get("unit_price") not in (None, "")
                    and abs(_f(data.get("unit_price"), 0.0) - float(existing["unit_price"] or 0.0)) > 1e-6
                )
                or str(data.get("calculation_method") or "") != str(existing["calculation_method"] or "")
                or disposition != str(existing["disposition"] or "sold")
                or (
                    (_f(data.get("unit_weight"), 0.0) if data.get("unit_weight") not in (None, "") else None)
                    != existing["unit_weight"]
                )
                or (
                    (int(_pos(data.get("head_count"), "Nombre d'unités", 0)) if data.get("head_count") not in (None, "", 0, "0") else None)
                    != existing["head_count"]
                )
            )
            if rev_amount_arg in (None, ""):
                rev_pinned_arg = False
            elif inputs_changed and abs(round(_pos(rev_amount_arg, "Revenu", 0.0), 2) - old_rev) <= 0.01:
                rev_pinned_arg = False
        else:
            if rev_amount_arg in (None, ""):
                rev_pinned_arg = False
            elif abs(round(_pos(rev_amount_arg, "Revenu", 0.0), 2) - old_rev) <= 0.01:
                rev_pinned_arg = True

    # Règle de calcul + poids/unité : déléguée à backend.code_preload.calculate_production_metrics.
    calc = calculate_production_metrics(
        data.get("quantity"),
        method=data.get("calculation_method"),
        unit_weight=data.get("unit_weight"),
        head_count=data.get("head_count"),
        unit_price=data.get("unit_price"),
        revenue_amount=rev_amount_arg,
        revenue_pinned=rev_pinned_arg,
        disposition=disposition,
        allowed_methods=PRODUCTION_CALCULATION_KEYS,
    )
    qty = calc["quantity"]
    head_count = calc["head_count"]
    unit_price = calc["unit_price"]
    calc_method = calc["calculation_method"]
    unit_weight = calc["unit_weight"]
    computed_value = calc["computed_value"]
    rev = calc["revenue_amount"]
    rev_pinned_int = 1 if calc["revenue_pinned"] else 0

    if existing is not None:
        if "warehouse_item_id" not in data:
            wh_id = existing["warehouse_item_id"]
        db.con.execute(
            """UPDATE species_production_logs SET animal_type_code=?, pen_id=?, log_date=?, metric_type=?,
                   metric_key=?, quantity=?, unit=?, quality_notes=?, revenue_amount=?, revenue_pinned=?,
                   notes=?, head_count=?, unit_price=?, disposition=?, lot_or_batch=?, warehouse_item_id=?,
                   calculation_method=?, unit_weight=?, computed_value=?
               WHERE id=?""",
            (code, pen_id, log_date, metric_type, metric_key, qty, unit, quality, rev, rev_pinned_int,
             notes, head_count, unit_price, disposition, lot_or_batch, wh_id,
             calc_method, unit_weight, computed_value, int(row_id)),
        )
        log = dict(db.con.execute(
            "SELECT * FROM species_production_logs WHERE id=?", (int(row_id),)
        ).fetchone())
    else:
        cur = db.con.execute(
            """INSERT INTO species_production_logs(
                animal_type_code, pen_id, log_date, metric_type, metric_key, quantity, unit, quality_notes,
                revenue_amount, revenue_pinned, notes, head_count, unit_price, disposition, lot_or_batch, warehouse_item_id,
                calculation_method, unit_weight, computed_value
            ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (code, pen_id, log_date, metric_type, metric_key, qty, unit, quality, rev, rev_pinned_int,
             notes, head_count, unit_price, disposition, lot_or_batch, wh_id,
             calc_method, unit_weight, computed_value),
        )
        new_id = int(cur.lastrowid)
        log = dict(db.con.execute(
            "SELECT * FROM species_production_logs WHERE id=?", (new_id,)
        ).fetchone())

    _sync_production_transaction(db, log, code, qty, unit, rev)
    db.con.commit()
    return dict(db.con.execute("SELECT * FROM species_production_logs WHERE id=?", (int(log["id"]),)).fetchone())


def delete_species_production(db, row_id: int) -> bool:
    """Supprime un relevé, sa transaction liée et inverse l'éventuel stock exporté à l'entrepôt."""
    rid = int(row_id)
    row = db.con.execute("SELECT * FROM species_production_logs WHERE id=?", (rid,)).fetchone()
    if not row:
        raise ValueError("Relevé de production introuvable.")
    wh_id = row["warehouse_item_id"] if "warehouse_item_id" in row.keys() else None
    qty = float(row["quantity"] or 0.0)
    if wh_id and qty > 0:
        wh_item = db.con.execute("SELECT id, quantity FROM warehouse_items WHERE id=?", (int(wh_id),)).fetchone()
        if wh_item:
            avail = float(wh_item["quantity"] or 0.0)
            rev_qty = min(avail, qty) if avail > 0 else 0.0
            if rev_qty > 0:
                adjust_warehouse_item(
                    db, int(wh_id), -rev_qty, "reversal",
                    reason=f"Annulation relevé production #{rid}",
                    ref_type="species_production_logs", ref_id=rid,
                    movement_date=str(row["log_date"] or date.today().isoformat()),
                )
    tx_id = row["transaction_id"] if "transaction_id" in row.keys() else None
    if tx_id:
        db.con.execute("DELETE FROM transactions WHERE id=?", (int(tx_id),))
    db.delete("species_production_logs", rid)
    return True


def export_species_production_to_warehouse(db, log_id: int, location: str = "",
                                           min_stock_threshold: float = 0.0) -> dict:
    """Envoie un lot « stocké » vers ``warehouse_items`` et marque le relevé.

    Une seule exportation par relevé (``warehouse_item_id``) : un second appel
    échoue au lieu de dupliquer le stock.
    """
    rid = int(log_id)
    row = db.con.execute("SELECT * FROM species_production_logs WHERE id=?", (rid,)).fetchone()
    if not row:
        raise ValueError("Relevé de production introuvable.")
    if row["warehouse_item_id"]:
        raise ValueError("Ce relevé a déjà été envoyé à l'entrepôt.")
    qty = _f(row["quantity"], 0.0)
    if qty <= 0:
        raise ValueError("Quantité nulle : rien à envoyer à l'entrepôt.")
    code = str(row["animal_type_code"] or "").strip()
    label = _production_label(
        db,
        code,
        str(row["metric_type"] or ""),
        str(row["metric_key"] or "") if "metric_key" in row.keys() else "",
    )
    name = f"{label} — {row['log_date']}"
    if row["lot_or_batch"]:
        name = f"{label} — {row['lot_or_batch']}"
    cur = db.con.execute(
        """INSERT INTO warehouse_items(name, category, animal_type_code, quantity, unit,
               min_stock_threshold, location, notes)
           VALUES(?,?,?,?,?,?,?,?)""",
        (name, "other", code, qty, str(row["unit"] or "kg"),
         _f(min_stock_threshold, 0.0), str(location or "").strip() or None,
         f"Export depuis le relevé de production #{rid}"),
    )
    wh_id = int(cur.lastrowid)
    db.con.execute(
        "UPDATE species_production_logs SET warehouse_item_id=?, disposition='stored' WHERE id=?",
        (wh_id, rid),
    )
    db.con.commit()
    return dict(db.con.execute("SELECT * FROM warehouse_items WHERE id=?", (wh_id,)).fetchone())


# ------------------------------------------------------------ characteristics, templates & Lego modules
def species_characteristics_summary(ss_or_chars: dict | None, today: date | None = None) -> dict:
    """Summarize seasonality badges (active vs current month) and custom traits."""
    return summarize_characteristics(ss_or_chars, today=today)


def list_species_templates() -> list[dict]:
    """Return metadata for built-in Lego species configuration templates."""
    return build_template_metadata(SPECIES_TEMPLATES)


def apply_species_template(
    db,
    code: str,
    template_key: str | None = None,
    mode: str = "replace",
    source_code: str | None = None,
) -> dict:
    """Apply a built-in template or clone another species' configuration onto ``code``."""
    code = str(code or "").strip()
    row_sp = db.con.execute("SELECT * FROM animal_types WHERE code=?", (code,)).fetchone()
    if not row_sp:
        raise ValueError(f"Espèce introuvable : {code}")
    sp = dict(row_sp)

    patch: dict = {}
    if source_code:
        src = str(source_code).strip()
        src_settings = get_species_settings(db, src)
        patch = {
            "characteristics": src_settings.get("characteristics") or {},
            "modules": src_settings.get("modules") or {},
            "list_config": src_settings.get("list_config") or {},
            "groups_config": src_settings.get("groups_config") or {},
            "general_breeding": src_settings.get("general_breeding") or {},
            "alert_thresholds": src_settings.get("alert_thresholds") or {},
            "production": src_settings.get("production") or {},
            "feed_rations": src_settings.get("feed_rations") or {},
            "health_rules": src_settings.get("health_rules") or {},
            "sheep_program": src_settings.get("sheep_program") or {},
            "menu_config": {
                "custom_sections": (src_settings.get("menu_config") or {}).get("custom_sections") or [],
            },
        }
    else:
        tkey = str(template_key or "").strip()
        if tkey not in SPECIES_TEMPLATE_KEYS:
            raise ValueError(f"Modèle inconnu : {tkey or '(vide)'}")
        tp = next(x for x in SPECIES_TEMPLATES if x["key"] == tkey)
        patch = json.loads(json.dumps(tp.get("patch") or {}))

    mode_clean = str(mode or "replace").strip().lower()
    base = default_species_settings(code, sp)
    current = get_species_settings(db, code) if mode_clean == "merge" else base
    patched = apply_template_patch(
        base,
        current,
        patch,
        mode=mode_clean,
        module_defaults=ANIMAL_MODULE_DEFAULT,
        default_menu=_default_menu_config(code, sp),
    )
    return save_species_settings(db, code, patched)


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


_parse_age_range_days = parse_age_range_days


def _insemination_max_attempts(db, code: str, sp_settings: dict | None = None) -> int:
    """Return configured repeat-insemination alert threshold for a species (default 4)."""
    try:
        settings_doc = sp_settings if isinstance(sp_settings, dict) else get_species_settings(db, code)
    except Exception:  # noqa: BLE001
        settings_doc = {}
    raw = (settings_doc.get("alert_thresholds") or {}).get("insemination_max_attempts")
    try:
        val = int(raw) if raw not in (None, "") else INSEMINATION_MAX_ATTEMPTS
    except (TypeError, ValueError):
        val = INSEMINATION_MAX_ATTEMPTS
    return max(1, val)


def _format_ia_alert_label(threshold: int) -> str:
    thr = max(1, int(threshold or INSEMINATION_MAX_ATTEMPTS))
    return "ALERTE 4 INSÉMINATIONS" if thr == 4 else f"ALERTE {thr} INSÉMINATIONS"


def sync_stage_health_tasks(db, code: str, today: date | None = None) -> dict:
    """Sync care_tasks from health_rules.stages (create, update, repeat boosters, clean stale auto tasks)."""
    code = str(code or "").strip()
    sp_settings = get_species_settings(db, code)
    raw_stages = (sp_settings.get("health_rules") or {}).get("stages") or []
    seen_stage_keys: set[str] = set()
    stages: list[dict] = []
    for st in raw_stages:
        if not isinstance(st, dict):
            continue
        st_name = str(st.get("stage") or "").strip()
        if not st_name:
            continue
        raw_key = str(st.get("stage_key") or "").strip()
        skey = unique_key(_slugify(raw_key or st_name, "stage"), st_name, seen_stage_keys)
        try:
            repeat_days = max(0, int(st.get("repeat_days") or 0))
        except (TypeError, ValueError):
            repeat_days = 0
        stages.append({
            **st,
            "stage_key": skey,
            "stage": st_name,
            "repeat_days": repeat_days,
        })

    ref_today = today or date.today()
    due_iso = ref_today.isoformat()
    animals = [
        dict(r)
        for r in db.con.execute(
            "SELECT * FROM species_animals WHERE animal_type_code=? AND status='active'",
            (code,),
        ).fetchall()
    ]
    existing_tasks = [
        dict(r)
        for r in db.con.execute(
            "SELECT * FROM care_tasks WHERE animal_type=? ORDER BY id ASC",
            (code,),
        ).fetchall()
    ]
    manual_titles: set[tuple[int, str]] = set()
    auto_tasks_by_animal: dict[int, list[dict]] = {}
    for row in existing_tasks:
        aid_row = int(row.get("animal_id") or 0)
        src = str(row.get("source") or "").strip()
        if src == "health_stage":
            auto_tasks_by_animal.setdefault(aid_row, []).append(row)
        else:
            manual_titles.add((aid_row, str(row.get("title") or "").strip()))

    created = 0
    updated = 0
    cleaned = 0
    skipped = 0
    needs_commit = False
    keep_task_ids: set[int] = set()

    for a in animals:
        aid = int(a["id"])
        bd = _parse_iso_date(a.get("birth_or_stock_date"))
        if bd is None:
            continue
        age_days = (ref_today - bd).days
        if age_days < 0:
            continue
        animal_auto = auto_tasks_by_animal.get(aid, [])
        for st in stages:
            rng = _parse_age_range_days(st.get("age_range_days") or "")
            if rng is None:
                continue
            min_d, max_d = rng
            if age_days < min_d or (max_d is not None and age_days > max_d):
                continue
            st_name = st["stage"]
            skey = st["stage_key"]
            proto = str(st.get("vaccine_or_protocol") or "").strip()
            task_title = f"{st_name} : {proto}" if proto else st_name
            if not task_title:
                continue
            st_notes = str(st.get("notes") or "").strip() or None
            repeat_days = int(st.get("repeat_days") or 0)

            matched_auto = [
                t for t in animal_auto
                if str(t.get("stage_key") or "").strip() == skey
                or (not str(t.get("stage_key") or "").strip() and str(t.get("title") or "").strip() == task_title)
            ]
            open_auto = [t for t in matched_auto if not int(t.get("completed") or 0)]
            if open_auto:
                target = open_auto[-1]
                tid = int(target["id"])
                keep_task_ids.add(tid)
                cur_title = str(target.get("title") or "").strip()
                cur_notes = str(target.get("details") or "").strip() or None
                cur_skey = str(target.get("stage_key") or "").strip()
                text_changed = (cur_title != task_title) or (cur_notes != st_notes)
                if text_changed or cur_skey != skey:
                    db.con.execute(
                        "UPDATE care_tasks SET title=?, details=?, stage_key=?, source='health_stage' WHERE id=?",
                        (task_title, st_notes, skey, tid),
                    )
                    needs_commit = True
                    if text_changed:
                        updated += 1
                    else:
                        skipped += 1
                else:
                    skipped += 1
                continue

            done_auto = [t for t in matched_auto if int(t.get("completed") or 0)]
            if done_auto:
                latest_done = max(
                    done_auto,
                    key=lambda t: (str(t.get("due_date") or ""), int(t.get("id") or 0)),
                )
                last_d = _parse_iso_date(latest_done.get("due_date"))
                if repeat_days > 0 and last_d is not None and ref_today >= last_d + timedelta(days=repeat_days):
                    new_id = db.add_care_task(
                        code, aid, task_title, due_iso, st_notes,
                        source="health_stage", stage_key=skey,
                    )
                    keep_task_ids.add(int(new_id))
                    created += 1
                else:
                    skipped += 1
                continue

            if (aid, task_title) in manual_titles:
                skipped += 1
                continue

            new_id = db.add_care_task(
                code, aid, task_title, due_iso, st_notes,
                source="health_stage", stage_key=skey,
            )
            keep_task_ids.add(int(new_id))
            created += 1

    # Clean up stale uncompleted auto-generated health_stage tasks (removed stage, aged out, inactive animal)
    for row in existing_tasks:
        if str(row.get("source") or "").strip() != "health_stage":
            continue
        if int(row.get("completed") or 0) != 0:
            continue
        rid = int(row["id"])
        if rid not in keep_task_ids:
            db.con.execute("DELETE FROM care_tasks WHERE id=?", (rid,))
            cleaned += 1
            needs_commit = True

    if needs_commit:
        db.con.commit()
    return {
        "animal_type_code": code,
        "created": created,
        "updated": updated,
        "cleaned": cleaned,
        "skipped": skipped,
    }


def _get_species_animal_checked(db, code: str, animal_id: int) -> dict:
    c = str(code or "").strip()
    row = db.con.execute(
        "SELECT * FROM species_animals WHERE id=? AND animal_type_code=?",
        (int(animal_id), c),
    ).fetchone()
    if not row:
        raise ValueError(f"Animal introuvable : {c} #{animal_id}")
    return dict(row)


def list_species_inseminations(db, code: str, animal_id: int) -> dict:
    animal = _get_species_animal_checked(db, code, animal_id)
    if is_male_sex(animal.get("sex")):
        raise ValueError("Les inséminations concernent uniquement les femelles.")
    rows = [
        dict(r)
        for r in db.con.execute(
            "SELECT * FROM species_inseminations WHERE animal_type_code=? AND animal_id=? ORDER BY event_date, id",
            (str(code), int(animal_id)),
        ).fetchall()
    ]
    items = []
    for idx, r in enumerate(rows, start=1):
        items.append({
            "id": int(r["id"]),
            "index": idx,
            "event_date": r["event_date"],
            "straw_serial": r.get("straw_serial") or "",
            "straw_type": normalize_straw_type(r.get("straw_type"), allowed=STRAW_TYPE_KEYS, default="standard"),
            "sire": r.get("sire") or "",
            "inseminator": r.get("inseminator") or "",
            "is_fertile": bool(r.get("is_fertile")),
            "details": r.get("details") or "",
        })
    threshold = _insemination_max_attempts(db, str(code))
    summary = summarize_insemination_attempts(items, threshold=threshold)
    return {
        "kind": str(code),
        "animal_type_code": str(code),
        "animal_id": int(animal_id),
        "number": animal.get("tag_or_batch") or f"#{animal_id}",
        "name": animal.get("name") or "",
        "sex": animal.get("sex") or "",
        "pregnant": bool(summary["pregnant"]),
        "n_ia": int(summary["attempt_count"]),
        "threshold": threshold,
        "alerts": [_format_ia_alert_label(threshold)] if summary["alert_triggered"] else [],
        "alert_repeat": bool(summary["alert_triggered"]),
        "items": items,
    }


def save_species_insemination(db, code: str, animal_id: int, data: dict) -> dict:
    animal = _get_species_animal_checked(db, code, animal_id)
    if is_male_sex(animal.get("sex")):
        raise ValueError("Les inséminations concernent uniquement les femelles.")
    payload = dict(data or {})
    cleaned = validate_insemination_entry(
        payload,
        require_straw_serial=True,
        allowed_straw_types=STRAW_TYPE_KEYS,
        default_straw_type="standard",
    )
    insem_id = payload.get("id")
    if insem_id not in (None, "", 0, "0"):
        eid = int(insem_id)
        existing = db.con.execute(
            "SELECT * FROM species_inseminations WHERE id=? AND animal_type_code=? AND animal_id=?",
            (eid, str(code), int(animal_id)),
        ).fetchone()
        if not existing:
            raise ValueError("Insémination introuvable.")
        db.con.execute(
            """UPDATE species_inseminations
               SET event_date=?, straw_serial=?, straw_type=?, sire=?, inseminator=?, is_fertile=?, details=?
               WHERE id=?""",
            (
                cleaned["event_date"],
                cleaned["straw_serial"],
                cleaned["straw_type"],
                cleaned["sire"],
                cleaned["inseminator"],
                1 if cleaned["is_fertile"] else 0,
                cleaned["details"],
                eid,
            ),
        )
    else:
        cur = db.con.execute(
            """INSERT INTO species_inseminations(
                animal_type_code, animal_id, event_date, straw_serial, straw_type,
                sire, inseminator, is_fertile, details
            ) VALUES(?,?,?,?,?,?,?,?,?)""",
            (
                str(code),
                int(animal_id),
                cleaned["event_date"],
                cleaned["straw_serial"],
                cleaned["straw_type"],
                cleaned["sire"],
                cleaned["inseminator"],
                1 if cleaned["is_fertile"] else 0,
                cleaned["details"],
            ),
        )
        eid = int(cur.lastrowid)
    db.con.commit()
    res = list_species_inseminations(db, code, int(animal_id))
    saved = next((it for it in res["items"] if it["id"] == eid), None)
    return saved or {"id": eid}


def delete_species_insemination(db, code: str, animal_id: int, insem_id: int) -> bool:
    existing = db.con.execute(
        "SELECT id FROM species_inseminations WHERE id=? AND animal_type_code=? AND animal_id=?",
        (int(insem_id), str(code), int(animal_id)),
    ).fetchone()
    if not existing:
        raise ValueError("Insémination introuvable.")
    db.con.execute("DELETE FROM species_inseminations WHERE id=?", (int(insem_id),))
    db.con.commit()
    return True


def species_insemination_alerts(db, code: str | None = None) -> list[dict]:
    params: list[Any] = []
    where = "WHERE at.enabled=1 AND sa.status='active'"
    if code:
        where += " AND sa.animal_type_code=?"
        params.append(str(code))
    animals = db.con.execute(
        f"""SELECT sa.id, sa.animal_type_code, sa.tag_or_batch, sa.name, sa.sex,
                   at.name_fr AS species_fr, at.name_ar AS species_ar
            FROM species_animals sa
            JOIN animal_types at ON at.code = sa.animal_type_code
            {where}
            ORDER BY sa.animal_type_code, sa.tag_or_batch""",
        tuple(params),
    ).fetchall()
    if not animals:
        return []
    recs_by_key: dict[tuple[str, int], list[dict]] = {}
    q = "SELECT * FROM species_inseminations" + (" WHERE animal_type_code=?" if code else "") + " ORDER BY event_date, id"
    for r in db.con.execute(q, (str(code),) if code else ()).fetchall():
        recs_by_key.setdefault((r["animal_type_code"], int(r["animal_id"])), []).append(dict(r))

    threshold_cache: dict[str, int] = {}
    alerts: list[dict] = []
    for a in animals:
        if is_male_sex(a["sex"]):
            continue
        sp_code = a["animal_type_code"]
        if sp_code not in threshold_cache:
            threshold_cache[sp_code] = _insemination_max_attempts(db, sp_code)
        threshold = threshold_cache[sp_code]
        key = (sp_code, int(a["id"]))
        recs = recs_by_key.get(key, [])
        if not recs:
            continue
        summary = summarize_insemination_attempts(recs, threshold=threshold)
        if summary["alert_triggered"]:
            alerts.append({
                "id": int(a["id"]),
                "kind": sp_code,
                "species_code": sp_code,
                "species_name_fr": a["species_fr"] or sp_code,
                "species_name_ar": a["species_ar"] or a["species_fr"] or sp_code,
                "number": a["tag_or_batch"],
                "name": a["name"] or "",
                "n_ia": int(summary["attempt_count"]),
                "threshold": threshold,
                "last_ia_date": recs[-1]["event_date"],
            })
    return alerts


def get_species_animal_profile(
    db,
    code: str,
    animal_id: int,
    today: date | None = None,
) -> dict:
    """Return full profile payload for a multi-species animal (#/animal/<code>/<id>)."""
    c = str(code or "").strip()
    atype_row = db.con.execute("SELECT * FROM animal_types WHERE code=?", (c,)).fetchone()
    if not atype_row:
        raise ValueError(f"Espèce introuvable : {c}")
    atype = dict(atype_row)

    aid = int(animal_id)
    row = db.con.execute(
        "SELECT * FROM species_animals WHERE id=? AND animal_type_code=?",
        (aid, c),
    ).fetchone()
    if not row:
        raise ValueError("Animal introuvable.")

    animal = _hydrate_species_animal(dict(row))
    habitats = habitats_for_species(db, c)
    hab_map = {h["id"]: h["code"] + (f" — {h['name']}" if h.get("name") else "") for h in habitats}
    habitat_label = hab_map.get(animal.get("pen_id"), "—")
    animal["habitat_label"] = habitat_label

    ref_today = today or date.today()
    bd = _parse_iso_date(animal.get("birth_or_stock_date"))
    age_days = max(0, (ref_today - bd).days) if bd is not None else None
    age_months = round(age_days / 30.4375, 1) if age_days is not None else None

    is_male = is_male_sex(animal.get("sex"))
    is_female = is_female_sex(animal.get("sex"))

    insem_rows = [
        dict(r)
        for r in db.con.execute(
            "SELECT * FROM species_inseminations WHERE animal_type_code=? AND animal_id=? ORDER BY event_date, id",
            (c, aid),
        ).fetchall()
    ]
    insem_items: list[dict] = []
    for idx, ir in enumerate(insem_rows, start=1):
        insem_items.append({
            "id": int(ir["id"]),
            "index": idx,
            "event_date": ir["event_date"],
            "straw_serial": ir.get("straw_serial") or "",
            "straw_type": normalize_straw_type(ir.get("straw_type"), allowed=STRAW_TYPE_KEYS, default="standard"),
            "sire": ir.get("sire") or "",
            "inseminator": ir.get("inseminator") or "",
            "is_fertile": bool(ir.get("is_fertile")),
            "details": ir.get("details") or "",
        })
    sp_settings = get_species_settings(db, c)
    ia_threshold = _insemination_max_attempts(db, c, sp_settings)
    ia_summary = summarize_insemination_attempts(insem_items, threshold=ia_threshold)
    status_clean = str(animal.get("status") or "active").strip().lower()
    ia_alert_repeat = bool(not is_male and ia_summary["alert_triggered"] and status_clean == "active")

    if ia_summary["pregnant"]:
        phase = "pregnant"
    elif int(ia_summary["attempt_count"] or 0) > 0:
        phase = "inseminated"
    elif status_clean != "active":
        phase = "dry"
    else:
        phase = "open"

    alerts = [_format_ia_alert_label(ia_threshold)] if ia_alert_repeat else []

    weights = [
        {"id": int(wd["id"]), "day": wd["day"], "weight": wd["weight"], "details": wd.get("details")}
        for wd in (
            dict(w)
            for w in db.con.execute(
                "SELECT * FROM weights WHERE animal_type=? AND animal_id=? ORDER BY day ASC, id ASC",
                (c, aid),
            ).fetchall()
        )
    ]
    latest_weight = weights[-1]["weight"] if weights else animal.get("avg_weight_kg")

    tasks = [
        dict(t)
        for t in db.con.execute(
            "SELECT * FROM care_tasks WHERE animal_type=? AND animal_id=? ORDER BY completed ASC, due_date ASC, id ASC",
            (c, aid),
        ).fetchall()
    ]

    health_logs = [
        dict(h)
        for h in db.con.execute(
            """SELECT h.*, w.name AS warehouse_item_name
               FROM species_health_logs h
               LEFT JOIN warehouse_items w ON w.id = h.warehouse_item_id
               WHERE h.animal_type_code=? AND h.animal_ref_id=?
               ORDER BY h.event_date DESC, h.id DESC""",
            (c, aid),
        ).fetchall()
    ]

    # Parents & offspring within the same species
    all_sp_rows = [
        dict(r)
        for r in db.con.execute(
            "SELECT id, tag_or_batch, name, sex, status, dam_id, sire_id, dam_ref, sire_ref FROM species_animals WHERE animal_type_code=?",
            (c,),
        ).fetchall()
    ]
    by_id = {int(r["id"]): r for r in all_sp_rows}
    dam_row = by_id.get(int(animal["dam_id"])) if animal.get("dam_id") is not None else None
    sire_row = by_id.get(int(animal["sire_id"])) if animal.get("sire_id") is not None else None

    def _mini_ref(r: dict | None, fallback_ref: str | None) -> dict | None:
        if r:
            return {
                "id": int(r["id"]),
                "kind": c,
                "number": r.get("tag_or_batch") or f"#{r['id']}",
                "name": r.get("name") or "",
                "sex": r.get("sex") or "",
                "phase": "open" if str(r.get("status") or "active") == "active" else "dry",
                "alerts": [],
            }
        ref = str(fallback_ref or "").strip()
        return {"id": None, "kind": c, "number": ref, "name": "", "sex": "", "phase": "open", "alerts": []} if ref else None

    offspring = []
    tag_upper = str(animal.get("tag_or_batch") or "").strip().lower()
    for r in all_sp_rows:
        if int(r["id"]) == aid:
            continue
        linked_by_id = r.get("dam_id") == aid or r.get("sire_id") == aid
        linked_by_ref = bool(tag_upper) and (
            str(r.get("dam_ref") or "").strip().lower() == tag_upper
            or str(r.get("sire_ref") or "").strip().lower() == tag_upper
        )
        if linked_by_id or linked_by_ref:
            offspring.append({
                "id": int(r["id"]),
                "kind": c,
                "number": r.get("tag_or_batch") or f"#{r['id']}",
                "name": r.get("name") or "",
                "sex": r.get("sex") or "",
                "phase": "open" if str(r.get("status") or "active") == "active" else "dry",
                "alerts": [],
            })

    # Unified timeline & events list
    history: list[dict] = []
    if animal.get("birth_or_stock_date"):
        history.append({
            "date": str(animal["birth_or_stock_date"])[:10],
            "label": "Naissance / Entrée",
            "kind": "birth",
            "forecast": False,
        })
    for w in weights:
        history.append({
            "date": str(w["day"])[:10],
            "label": f"Pesée — {w['weight']} kg" + (f" ({w['details']})" if w.get("details") else ""),
            "kind": "weight",
            "forecast": False,
        })

    events_list: list[dict] = []
    for hl in health_logs:
        ev_date = str(hl.get("event_date") or "")[:10]
        detail_parts = [hl.get("title") or "", hl.get("treatment") or "", hl.get("notes") or ""]
        detail_str = " · ".join(p for p in detail_parts if str(p).strip())
        events_list.append({
            "id": int(hl["id"]),
            "source": "species_health",
            "event_date": ev_date,
            "event_type": hl.get("event_type") or "treatment",
            "details": detail_str,
            "withdrawal_until": hl.get("withdrawal_until"),
        })
        history.append({
            "date": ev_date,
            "label": detail_str or (hl.get("event_type") or "Soin"),
            "kind": "health",
            "forecast": False,
        })

    for ia in insem_items:
        ev_date = str(ia.get("event_date") or "")[:10]
        parts = [f"Insémination #{ia['index']}"]
        if ia.get("straw_serial"):
            parts.append(ia["straw_serial"])
        if ia.get("is_fertile"):
            parts.append("fécondante (gestation)")
        events_list.append({
            "id": int(ia["id"]),
            "source": "species_insemination",
            "event_date": ev_date,
            "event_type": "insemination",
            "straw_serial": ia.get("straw_serial") or "",
            "straw_type": ia.get("straw_type") or "standard",
            "sire": ia.get("sire") or "",
            "inseminator": ia.get("inseminator") or "",
            "details": ia.get("details") or "",
            "result": "Positive / gestante" if ia.get("is_fertile") else "",
            "withdrawal_until": None,
        })
        history.append({
            "date": ev_date,
            "label": " — ".join(parts),
            "kind": "insemination",
            "forecast": False,
        })

    record = {
        **animal,
        "number": animal.get("tag_or_batch") or f"#{aid}",
        "race": animal.get("breed") or "",
        "birth": animal.get("birth_or_stock_date") or "",
        "weight": latest_weight,
        "mother": dam_row.get("tag_or_batch") if dam_row else (animal.get("dam_ref") or ""),
        "father": sire_row.get("tag_or_batch") if sire_row else (animal.get("sire_ref") or ""),
    }

    return {
        "kind": c,
        "is_species": True,
        "species": atype,
        "species_settings": sp_settings,
        "habitats": habitats,
        "record": record,
        "summary": {
            "phase": phase,
            "alerts": alerts,
            "weight": latest_weight,
            "age_days": age_days,
            "age_months": age_months,
            "n_ia": int(ia_summary["attempt_count"]),
            "ia_threshold": ia_threshold,
            "pregnant": bool(ia_summary["pregnant"]),
            "ia_alert_repeat": ia_alert_repeat,
            "is_female": is_female,
            "is_male": is_male,
            "habitat_label": habitat_label,
            "status": animal.get("status") or "active",
            "count": int(animal.get("count") or 1),
        },
        "history": history,
        "inseminations": insem_items,
        "weights": weights,
        "tasks": tasks,
        "health": health_logs,
        "events": events_list,
        "parents": {
            "dam": _mini_ref(dam_row, animal.get("dam_ref")),
            "sire": _mini_ref(sire_row, animal.get("sire_ref")),
        },
        "offspring": offspring,
        "all_animals": [
            {"id": int(r["id"]), "tag_or_batch": r.get("tag_or_batch") or "", "name": r.get("name") or "", "sex": r.get("sex") or ""}
            for r in all_sp_rows
            if int(r["id"]) != aid
        ],
    }


