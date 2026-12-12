"""Paramètres par espèce, menus dynamiques, caractéristiques et modèles d’espèces."""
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
