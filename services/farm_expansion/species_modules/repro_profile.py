"""Tâches par stade, inséminations par espèce et profil détaillé d’un sujet."""
from __future__ import annotations

import json
from typing import Any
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
from .habitats import habitats_for_species
from .records import _hydrate_species_animal, _opt_num, _opt_str
from .groups_growth import _parse_iso_date, evaluate_animal_groups, species_genealogy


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
