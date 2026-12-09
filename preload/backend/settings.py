"""Generic parameterized entity settings builder & template patcher (neutral defaults)."""
from __future__ import annotations

from typing import Any, Iterable

from .catalog import (
    default_characteristics,
    normalize_item_prefs,
    normalize_menu_config,
)
from .groups import normalize_groups_config
from .utils import deep_merge, to_float, to_pos_float


def normalize_list_config(
    raw_cfg: Any,
    default_cfg: dict | None = None,
    *,
    allowed_modes: Iterable[str] = ("number", "table", "groups"),
    mode_aliases: dict[str, str] | None = None,
    default_mode: str = "table",
    org_key: str = "organization_enabled",
    org_aliases: Iterable[str] = ("organization_enabled",),
    default_org: bool = False,
) -> dict:
    """Normalize generic entity list display settings (number, table, or groups + optional grouping flag)."""
    modes = {str(m).strip().lower() for m in (allowed_modes or ("number", "table", "groups")) if str(m).strip()}
    if not modes:
        modes = {"number", "table", "groups"}
    aliases = dict(
        {"count": "number", "list": "table", "group": "groups", "grouped": "groups", "flock": "groups"}
        if mode_aliases is None else mode_aliases
    )

    def _clean_mode(val: Any, fallback: str) -> str:
        m = str(val or fallback).strip().lower()
        m = str(aliases.get(m, m)).strip().lower()
        return m if m in modes else fallback

    dflt = default_cfg if isinstance(default_cfg, dict) else {}
    fb_mode = default_mode if default_mode in modes else sorted(modes)[0]
    base_mode = _clean_mode(dflt.get("display_mode"), fb_mode)

    raw = raw_cfg if isinstance(raw_cfg, dict) else {}
    mode_val = raw.get("display_mode") if "display_mode" in raw else base_mode
    mode_clean = _clean_mode(mode_val, base_mode)

    key_name = str(org_key or "organization_enabled").strip() or "organization_enabled"
    alias_keys = [key_name] + [str(k).strip() for k in (org_aliases or ()) if str(k).strip() and str(k).strip() != key_name]

    def _pick_bool(src: dict, fb: bool) -> bool:
        for k in alias_keys:
            if k in src:
                return bool(src.get(k))
        return fb

    base_org = _pick_bool(dflt, bool(default_org))
    org_val = _pick_bool(raw, base_org)
    return {
        "display_mode": mode_clean,
        key_name: org_val,
    }


def plan_headcount_update(
    rows: Iterable[dict],
    target_count: Any = None,
    delta: Any = None,
    *,
    aggregate_tag: str = "TOTAL",
    aggregate_name: str = "Global total",
    aggregate_sex: str = "",
    active_status: str = "active",
) -> dict:
    """Compute non-destructive row updates/inserts to achieve a target or delta active count."""
    row_list = [dict(r) for r in (rows or ()) if isinstance(r, dict)]
    act_status = str(active_status or "active").strip() or "active"
    agg_tag = str(aggregate_tag or "TOTAL").strip() or "TOTAL"
    agg_tag_upper = agg_tag.upper()

    active_rows = [r for r in row_list if str(r.get("status") or "").strip() == act_status]
    current_total = sum(int(r.get("count") or 0) for r in active_rows)

    if target_count is not None:
        new_total = int(round(to_pos_float(target_count, "count", 0.0)))
    elif delta is not None:
        new_total = max(0, current_total + int(round(to_float(delta, 0.0))))
    else:
        raise ValueError("Target count or delta is required.")

    diff = new_total - current_total
    updates: list[dict] = []
    insert: dict | None = None

    if diff != 0:
        if len(active_rows) == 0:
            agg_inactive = next(
                (r for r in row_list if str(r.get("tag_or_batch") or "").strip().upper() == agg_tag_upper),
                None,
            )
            if agg_inactive is not None:
                updates.append({"id": int(agg_inactive["id"]), "status": act_status, "count": new_total})
            elif new_total > 0:
                insert = {
                    "tag_or_batch": agg_tag,
                    "name": str(aggregate_name or agg_tag),
                    "sex": str(aggregate_sex or ""),
                    "count": new_total,
                    "status": act_status,
                }
        elif len(active_rows) == 1:
            updates.append({"id": int(active_rows[0]["id"]), "count": new_total})
        else:
            agg_active = next(
                (r for r in active_rows if str(r.get("tag_or_batch") or "").strip().upper() == agg_tag_upper),
                None,
            )
            if diff > 0:
                if agg_active is not None:
                    updates.append({
                        "id": int(agg_active["id"]),
                        "count": int(agg_active.get("count") or 0) + diff,
                    })
                else:
                    agg_inactive = next(
                        (r for r in row_list if str(r.get("tag_or_batch") or "").strip().upper() == agg_tag_upper),
                        None,
                    )
                    if agg_inactive is not None:
                        updates.append({
                            "id": int(agg_inactive["id"]),
                            "status": act_status,
                            "count": diff,
                        })
                    else:
                        insert = {
                            "tag_or_batch": agg_tag,
                            "name": str(aggregate_name or agg_tag),
                            "sex": str(aggregate_sex or ""),
                            "count": diff,
                            "status": act_status,
                        }
            else:
                rem = -diff
                ordered = []
                if agg_active is not None:
                    ordered.append(agg_active)
                for r in sorted(active_rows, key=lambda x: int(x["id"]), reverse=True):
                    if agg_active is None or int(r["id"]) != int(agg_active["id"]):
                        ordered.append(r)
                for r in ordered:
                    if rem <= 0:
                        break
                    cur_c = int(r.get("count") or 0)
                    take = min(cur_c, rem)
                    if take > 0:
                        updates.append({"id": int(r["id"]), "count": cur_c - take})
                        rem -= take

    return {
        "previous_count": current_total,
        "new_total": new_total,
        "diff": diff,
        "updates": updates,
        "insert": insert,
    }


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
    list_config: dict | None = None,
    groups_config: dict | None = None,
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
    default_lc = {"display_mode": "table", "organization_enabled": False}
    if isinstance(list_config, dict):
        default_lc.update(list_config)
    return {
        "animal_type_code": code,
        "characteristics": dict(characteristics or default_characteristics()),
        "modules": dict(module_defaults or {}),
        "list_config": default_lc,
        "groups_config": normalize_groups_config(groups_config),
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
            "insemination_max_attempts": alerts.get("insemination_max_attempts", 4),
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
        base["groups_config"] = normalize_groups_config(None)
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
        if "groups_config" in p and isinstance(p["groups_config"], dict):
            merged["groups_config"] = normalize_groups_config(p["groups_config"], base["groups_config"])
        else:
            merged["groups_config"] = normalize_groups_config(merged.get("groups_config"))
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

    cur_gc = normalize_groups_config(cur.get("groups_config"))
    p_gc = p.get("groups_config") if isinstance(p.get("groups_config"), dict) else {}
    if p_gc:
        merged_dims = list(cur_gc.get("enabled_dimensions") or [])
        for d in p_gc.get("enabled_dimensions") or []:
            if d not in merged_dims:
                merged_dims.append(d)
        merged_cdims = list(cur_gc.get("custom_dimensions") or [])
        cdim_keys = {c.get("key") for c in merged_cdims if isinstance(c, dict)}
        for c in p_gc.get("custom_dimensions") or []:
            if isinstance(c, dict) and c.get("key") not in cdim_keys:
                merged_cdims.append(c)
                cdim_keys.add(c.get("key"))
        merged_dim_opts = dict(cur_gc.get("dimension_options") or {})
        for dk, dv in (p_gc.get("dimension_options") or {}).items():
            if isinstance(dv, list) and dv:
                merged_dim_opts[dk] = dv
        next_mode = cur_gc["grouping_mode"]
        if next_mode == "none" and p_gc.get("grouping_mode"):
            next_mode = p_gc["grouping_mode"]
        cur_gc = normalize_groups_config(
            {
                "grouping_mode": next_mode,
                "enabled_dimensions": merged_dims,
                "custom_dimensions": merged_cdims,
                "dimension_options": merged_dim_opts,
                "scale_preset": cur_gc.get("scale_preset") or p_gc.get("scale_preset") or "",
            },
            cur_gc,
        )

    return {
        "modules": cur_mods,
        "list_config": deep_merge(cur.get("list_config") or {}, p.get("list_config") or {}),
        "groups_config": cur_gc,
        "production": cur_prod,
        "characteristics": cur_chars,
        "general_breeding": deep_merge(cur.get("general_breeding") or {}, p.get("general_breeding") or {}),
        "alert_thresholds": deep_merge(cur.get("alert_thresholds") or {}, p.get("alert_thresholds") or {}),
        "feed_rations": deep_merge(cur.get("feed_rations") or {}, p.get("feed_rations") or {}),
        "health_rules": cur_hr,
        "sheep_program": deep_merge(cur.get("sheep_program") or {}, p.get("sheep_program") or {}),
        "menu_config": cur_menu,
    }
