"""Generic parameterized entity settings builder & template patcher (neutral defaults)."""
from __future__ import annotations

from typing import Iterable

from .catalog import (
    default_characteristics,
    normalize_item_prefs,
    normalize_menu_config,
)
from .utils import deep_merge


def build_neutral_settings(
    entity_code: str = "",
    *,
    biology: dict | None = None,
    alert_thresholds: dict | None = None,
    feed_rations: dict | None = None,
    health_stages: list[dict] | None = None,
    enabled_production: Iterable[str] = (),
    production_catalog: Iterable[dict] = (),
    menu_items: Iterable[dict] = (),
    menu_overrides: dict | None = None,
    module_defaults: dict | None = None,
    characteristics: dict | None = None,
    cycle_program: dict | None = None,
) -> dict:
    """Assemble a standardized entity settings document from neutral or supplied defaults."""
    code = str(entity_code or "").strip()
    bio = dict(biology or {})
    alerts = dict(alert_thresholds or {})
    rations = dict(feed_rations or {})
    stages = [dict(st) for st in (health_stages or ())]
    base_menu_items = [dict(it) for it in (menu_items or ())]
    if menu_overrides:
        for item in base_menu_items:
            ov = menu_overrides.get(item.get("key"))
            if isinstance(ov, dict):
                item.update(ov)
    base_menu_items.sort(key=lambda x: (x.get("order", 50), str(x.get("key") or "")))

    type_prefs = normalize_item_prefs({}, production_catalog)
    return {
        "animal_type_code": code,
        "characteristics": dict(characteristics or default_characteristics()),
        "modules": dict(module_defaults or {}),
        "general_breeding": {
            "gestation_or_incubation_days": bio.get("gestation_days", 0),
            "breeding_min_age_days": bio.get("breeding_min_age_days", 0),
            "breeding_interval_days": bio.get("breeding_interval_days", 0),
            "weaning_or_brooding_days": bio.get("weaning_days", 0),
            "avg_offspring_or_clutch": bio.get("avg_offspring", 0.0),
            "productive_cycle_days": bio.get("cycle_days", 0),
            "notes": "",
        },
        "alert_thresholds": {
            "temp_alert_min": alerts.get("temp_alert_min"),
            "temp_alert_max": alerts.get("temp_alert_max"),
            "mortality_alert_pct": alerts.get("mortality_alert_pct", 0.0),
            "low_feed_alert_days": alerts.get("low_feed_alert_days", 0),
            "withdrawal_alert_days": alerts.get("withdrawal_alert_days", 0),
            "stocking_density_alert_pct": alerts.get("stocking_density_alert_pct", 0.0),
            "water_ph_min": alerts.get("water_ph_min"),
            "water_ph_max": alerts.get("water_ph_max"),
            "min_dissolved_oxygen": alerts.get("min_dissolved_oxygen"),
        },
        "production": {
            "enabled_types": list(enabled_production or ()),
            "custom_types": [],
            "type_prefs": type_prefs,
            "default_price_per_unit": 0.0,
            "daily_target_qty": 0.0,
            "quality_standard": "",
        },
        "feed_rations": {
            "daily_ration_per_head_kg": rations.get("daily_ration_per_head_kg", 0.0),
            "feeding_frequency_per_day": rations.get("feeding_frequency_per_day", 1),
            "protein_target_pct": rations.get("protein_target_pct", 0.0),
            "energy_target": rations.get("energy_target", 0.0),
            "dry_matter_pct": rations.get("dry_matter_pct", 0.0),
            "water_liters_per_day": rations.get("water_liters_per_day", 0.0),
            "notes": rations.get("notes", ""),
        },
        "health_rules": {"stages": stages},
        "sheep_program": dict(cycle_program or {}),
        "menu_config": normalize_menu_config({"base_items": base_menu_items, "custom_sections": []}),
    }


def apply_template_patch(
    base_settings: dict,
    current_settings: dict,
    patch: dict,
    *,
    mode: str = "replace",
    module_defaults: dict | None = None,
    default_menu: dict | None = None,
) -> dict:
    """Combine a preset/clone patch with either a clean baseline (replace) or current config (merge)."""
    mode_clean = str(mode or "replace").strip().lower()
    if mode_clean not in ("replace", "merge"):
        mode_clean = "replace"
    p = dict(patch or {})

    if mode_clean == "replace":
        base = dict(base_settings or {})
        base_prod = dict(base.get("production") or {})
        base_prod["enabled_types"] = []
        base_prod["custom_types"] = []
        base["production"] = base_prod
        base["modules"] = dict(module_defaults or {})
        base["characteristics"] = default_characteristics()
        if default_menu is not None:
            base["menu_config"] = dict(default_menu)
        merged = deep_merge(base, p)
        if "production" in p:
            if "enabled_types" in p["production"]:
                merged["production"]["enabled_types"] = list(p["production"]["enabled_types"])
            if "custom_types" in p["production"]:
                merged["production"]["custom_types"] = list(p["production"]["custom_types"])
        if "characteristics" in p and "traits" in p["characteristics"]:
            merged["characteristics"]["traits"] = list(p["characteristics"]["traits"])
        if "menu_config" in p and "custom_sections" in p["menu_config"]:
            merged["menu_config"]["custom_sections"] = list(p["menu_config"]["custom_sections"])
        if "health_rules" in p and "stages" in p["health_rules"]:
            merged["health_rules"]["stages"] = list(p["health_rules"]["stages"])
        return merged

    cur = dict(current_settings or {})
    cur_mods = dict(cur.get("modules") or {})
    for k, v in (p.get("modules") or {}).items():
        if v:
            cur_mods[k] = True

    cur_prod = dict(cur.get("production") or {})
    p_prod = p.get("production") or {}
    enabled_union = list(cur_prod.get("enabled_types") or [])
    for k in p_prod.get("enabled_types") or []:
        if k not in enabled_union:
            enabled_union.append(k)
    cur_prod["enabled_types"] = enabled_union
    if isinstance(p_prod.get("type_prefs"), dict):
        cur_prod["type_prefs"] = deep_merge(cur_prod.get("type_prefs") or {}, p_prod["type_prefs"])
    existing_custom = list(cur_prod.get("custom_types") or [])
    existing_ckeys = {ct.get("key") for ct in existing_custom if isinstance(ct, dict)}
    for ct in p_prod.get("custom_types") or []:
        if isinstance(ct, dict) and ct.get("key") not in existing_ckeys:
            existing_custom.append(ct)
            existing_ckeys.add(ct.get("key"))
    cur_prod["custom_types"] = existing_custom

    cur_chars = dict(cur.get("characteristics") or {})
    p_chars = p.get("characteristics") or {}
    for flag in ("activity_seasonal", "breeding_seasonal", "production_seasonal"):
        if p_chars.get(flag):
            cur_chars[flag] = True
    for mkey in ("activity_season_months", "breeding_season_months", "production_season_months"):
        if p_chars.get(mkey):
            cur_chars[mkey] = sorted({*(cur_chars.get(mkey) or []), *(p_chars.get(mkey) or [])})
    cur_traits = list(cur_chars.get("traits") or [])
    trait_keys = {tr.get("key") for tr in cur_traits if isinstance(tr, dict)}
    for tr in p_chars.get("traits") or []:
        if isinstance(tr, dict) and tr.get("key") not in trait_keys:
            cur_traits.append(tr)
            trait_keys.add(tr.get("key"))
    cur_chars["traits"] = cur_traits
    if p_chars.get("notes") and not cur_chars.get("notes"):
        cur_chars["notes"] = p_chars["notes"]

    cur_menu = dict(cur.get("menu_config") or default_menu or {"base_items": [], "custom_sections": []})
    cur_secs = list(cur_menu.get("custom_sections") or [])
    sec_keys = {s.get("key") for s in cur_secs if isinstance(s, dict)}
    for s in (p.get("menu_config") or {}).get("custom_sections") or []:
        if isinstance(s, dict) and s.get("key") not in sec_keys:
            cur_secs.append(s)
            sec_keys.add(s.get("key"))
    cur_menu["custom_sections"] = cur_secs

    cur_hr = dict(cur.get("health_rules") or {})
    cur_stages = list(cur_hr.get("stages") or [])
    stage_names = {st.get("stage") for st in cur_stages if isinstance(st, dict)}
    for st in (p.get("health_rules") or {}).get("stages") or []:
        if isinstance(st, dict) and st.get("stage") not in stage_names:
            cur_stages.append(st)
            stage_names.add(st.get("stage"))
    cur_hr["stages"] = cur_stages

    return {
        "modules": cur_mods,
        "production": cur_prod,
        "characteristics": cur_chars,
        "general_breeding": deep_merge(cur.get("general_breeding") or {}, p.get("general_breeding") or {}),
        "alert_thresholds": deep_merge(cur.get("alert_thresholds") or {}, p.get("alert_thresholds") or {}),
        "feed_rations": deep_merge(cur.get("feed_rations") or {}, p.get("feed_rations") or {}),
        "health_rules": cur_hr,
        "sheep_program": deep_merge(cur.get("sheep_program") or {}, p.get("sheep_program") or {}),
        "menu_config": cur_menu,
    }
