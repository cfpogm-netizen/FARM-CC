"""Habitats/enclos, vue d’ensemble multi-espèces et liens aliments."""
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

from .settings_menu import get_species_settings, resolve_species_menu, species_characteristics_summary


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
    from .records import _hydrate_species_animal
    from .groups_growth import evaluate_animal_groups
    from .repro_profile import _insemination_max_attempts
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
