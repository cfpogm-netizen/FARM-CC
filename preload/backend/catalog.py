"""Generic catalog, preferences, custom sections, menu & characteristics normalizers (neutral defaults)."""
from __future__ import annotations

import copy
from datetime import date
from typing import Any, Iterable

from .utils import deep_merge, opt_float, slugify, unique_key

_DEFAULT_SEASONALITY_DEFS = (
    ("activity_seasonal", "activity_season_months", "Activité saisonnière", "نشاط موسمي"),
    ("breeding_seasonal", "breeding_season_months", "Reproduction saisonnière", "تكاثر موسمي"),
    ("production_seasonal", "production_season_months", "Production saisonnière", "إنتاج موسمي"),
)


def normalize_item_prefs(
    raw_prefs: Any,
    catalog: Iterable[dict] = (),
    allowed_methods: Iterable[str] = (),
    fallback_method: str = "manual",
) -> dict[str, dict]:
    raw_map = raw_prefs if isinstance(raw_prefs, dict) else {}
    method_set = {str(m) for m in (allowed_methods or ())}
    out: dict[str, dict] = {}
    for item in catalog or ():
        key = str(item.get("key") or "").strip()
        if not key:
            continue
        pref = raw_map.get(key) if isinstance(raw_map.get(key), dict) else {}
        calc = str(pref.get("calculation_method") or item.get("default_method") or fallback_method).strip()
        if method_set and calc not in method_set:
            calc = str(item.get("default_method") or fallback_method)
        unit_weight = pref.get("unit_weight")
        out[key] = {
            "icon": str(pref.get("icon") or item.get("icon") or "other").strip() or "other",
            "label_fr": str(pref.get("label_fr") or "").strip() or str(item.get("name_fr") or key),
            "label_ar": str(pref.get("label_ar") or "").strip() or str(item.get("name_ar") or key),
            "show_in_menu": bool(pref.get("show_in_menu", True)),
            "default_price": opt_float(pref.get("default_price")),
            "daily_target": opt_float(pref.get("daily_target")),
            "quality_standard": str(pref.get("quality_standard") or "").strip(),
            "calculation_method": calc,
            "unit": str(pref.get("unit") or item.get("default_unit") or "kg").strip() or "kg",
            "unit_weight": opt_float(unit_weight),
        }
    return out


def normalize_custom_types(
    raw_custom_types: Any,
    allowed_methods: Iterable[str] = (),
    fallback_key: str = "custom",
    default_method: str = "manual",
    round_values: bool = False,
) -> list[dict]:
    method_set = {str(m) for m in (allowed_methods or ())}
    out: list[dict] = []
    seen: set[str] = set()
    for ct in raw_custom_types or ():
        if not isinstance(ct, dict):
            continue
        lbl_fr = str(ct.get("label_fr") or ct.get("label_ar") or ct.get("label") or "").strip()
        if not lbl_fr:
            continue
        lbl_ar = str(ct.get("label_ar") or lbl_fr).strip()
        ckey = unique_key(slugify(ct.get("key") or lbl_fr, fallback_key), lbl_fr, seen)
        seen.add(ckey)
        calc = str(ct.get("calculation_method") or default_method).strip()
        if method_set and calc not in method_set:
            calc = default_method
        dp = opt_float(ct.get("default_price"))
        dt = opt_float(ct.get("daily_target"))
        uw = opt_float(ct.get("unit_weight"))
        if round_values:
            dp = round(dp, 2) if dp is not None else None
            dt = round(dt, 3) if dt is not None else None
            uw = round(uw, 3) if uw is not None else None
        out.append({
            "key": ckey,
            "label_fr": lbl_fr,
            "label_ar": lbl_ar,
            "unit": str(ct.get("unit") or "kg").strip() or "kg",
            "icon": str(ct.get("icon") or "other").strip() or "other",
            "show_in_menu": bool(ct.get("show_in_menu", True)),
            "default_price": dp,
            "daily_target": dt,
            "quality_standard": str(ct.get("quality_standard") or "").strip(),
            "calculation_method": calc,
            "unit_weight": uw,
        })
    return out


def normalize_traits(raw_traits: Any) -> list[dict]:
    traits: list[dict] = []
    for tr in raw_traits or ():
        if not isinstance(tr, dict):
            continue
        lbl = str(tr.get("label_fr") or tr.get("label_ar") or "").strip()
        if not lbl:
            continue
        traits.append({
            "key": slugify(tr.get("key") or lbl, "trait"),
            "label_fr": lbl,
            "label_ar": str(tr.get("label_ar") or lbl).strip(),
            "value": str(tr.get("value") or "").strip(),
        })
    return traits


def default_characteristics() -> dict:
    return {
        "activity_seasonal": False,
        "activity_season_months": [],
        "breeding_seasonal": False,
        "breeding_season_months": [],
        "production_seasonal": False,
        "production_season_months": [],
        "traits": [],
        "notes": "",
    }


def normalize_characteristics(raw_chars: Any, defaults: dict | None = None) -> dict:
    chars = raw_chars if isinstance(raw_chars, dict) else {}
    base = dict(defaults or default_characteristics())
    out = dict(base)
    for key in ("activity_seasonal", "breeding_seasonal", "production_seasonal"):
        out[key] = bool(chars.get(key, base.get(key, False)))
    for key in ("activity_season_months", "breeding_season_months", "production_season_months"):
        months = chars.get(key)
        out[key] = (
            [int(m) for m in months if str(m).isdigit() and 1 <= int(m) <= 12]
            if isinstance(months, list)
            else []
        )
    out["traits"] = normalize_traits(chars.get("traits"))
    out["notes"] = str(chars.get("notes") or "").strip()
    return out


def summarize_characteristics(
    chars_or_settings: dict | None,
    today: date | None = None,
    defs: tuple[tuple[str, str, str, str], ...] = _DEFAULT_SEASONALITY_DEFS,
) -> dict:
    raw = chars_or_settings if isinstance(chars_or_settings, dict) else {}
    chars = (
        raw.get("characteristics")
        if "characteristics" in raw and isinstance(raw.get("characteristics"), dict)
        else raw
    )
    ref = today or date.today()
    cur_month = int(ref.month)

    badges: list[dict] = []
    for flag_key, months_key, lbl_fr, lbl_ar in defs:
        if not chars.get(flag_key):
            continue
        months = sorted({
            int(m) for m in (chars.get(months_key) or [])
            if str(m).isdigit() and 1 <= int(m) <= 12
        })
        active_now = (cur_month in months) if months else True
        badges.append({
            "key": flag_key,
            "label_fr": lbl_fr,
            "label_ar": lbl_ar,
            "months": months,
            "active_now": active_now,
        })
    traits = [dict(tr) for tr in (chars.get("traits") or []) if isinstance(tr, dict)]
    return {
        "current_month": cur_month,
        "badges": badges,
        "active_flags": [b["key"] for b in badges if b["active_now"]],
        "traits": traits,
        "notes": str(chars.get("notes") or "").strip(),
    }


def normalize_custom_sections(raw_sections: Any, reserved_keys: Iterable[str] = ()) -> list[dict]:
    out: list[dict] = []
    seen: set[str] = {str(k) for k in (reserved_keys or ())}
    for sec in raw_sections or ():
        if not isinstance(sec, dict):
            continue
        lbl_fr = str(sec.get("label_fr") or sec.get("label_ar") or sec.get("label") or "").strip()
        if not lbl_fr:
            continue
        lbl_ar = str(sec.get("label_ar") or lbl_fr).strip()
        key = unique_key(slugify(sec.get("key") or lbl_fr, "section"), lbl_fr, seen)
        seen.add(key)
        out.append({
            "key": key,
            "label_fr": lbl_fr,
            "label_ar": lbl_ar,
            "icon": str(sec.get("icon") or "tag").strip() or "tag",
            "template": "notes" if str(sec.get("template") or "log").strip() == "notes" else "log",
            "unit": str(sec.get("unit") or "").strip(),
            "show_in_menu": bool(sec.get("show_in_menu", True)),
        })
    return out


def normalize_menu_config(
    default_cfg: dict | None,
    raw_cfg: Any = None,
    reserved_keys: Iterable[str] = (),
) -> dict:
    dcfg = default_cfg if isinstance(default_cfg, dict) else {"base_items": [], "custom_sections": []}
    rcfg = raw_cfg if isinstance(raw_cfg, dict) else {}
    default_items = dcfg.get("base_items") or []
    default_keys = {str(item.get("key")) for item in default_items}
    raw_map: dict[str, dict] = {}
    raw_items = rcfg.get("base_items")
    if isinstance(raw_items, list):
        for it in raw_items:
            if isinstance(it, dict) and str(it.get("key") or "") in default_keys:
                raw_map[str(it["key"])] = it
    items: list[dict] = []
    for base in default_items:
        item = dict(base)
        upd = raw_map.get(str(item["key"])) or {}
        if item.get("locked"):
            item["visible"] = True
        else:
            item["visible"] = bool(upd.get("visible", item.get("visible", True)))
        if str(upd.get("label_fr") or "").strip():
            item["label_fr"] = str(upd["label_fr"]).strip()
        if str(upd.get("label_ar") or "").strip():
            item["label_ar"] = str(upd["label_ar"]).strip()
        if str(upd.get("icon") or "").strip():
            item["icon"] = str(upd["icon"]).strip()
        try:
            item["order"] = int(upd.get("order", item.get("order", 50)))
        except (TypeError, ValueError):
            pass
        items.append(item)
    items.sort(key=lambda x: (x.get("order", 50), str(x.get("key"))))
    res_keys = set(reserved_keys or ()) | default_keys
    return {
        "base_items": items,
        "custom_sections": normalize_custom_sections(rcfg.get("custom_sections"), res_keys),
    }


def build_template_metadata(templates: Iterable[dict] = ()) -> list[dict]:
    out: list[dict] = []
    for tp in templates or ():
        patch = tp.get("patch") or {}
        mods = patch.get("modules") or {}
        prod = patch.get("production") or {}
        out.append({
            "key": tp.get("key", ""),
            "label_fr": tp.get("label_fr", ""),
            "label_ar": tp.get("label_ar", ""),
            "description_fr": tp.get("description_fr", ""),
            "description_ar": tp.get("description_ar", ""),
            "habitat_type": tp.get("habitat_type", "pen"),
            "default_shape": tp.get("default_shape", "rectangle"),
            "unit_label": tp.get("unit_label", "units"),
            "tracking_mode": tp.get("tracking_mode", "batch"),
            "enabled_types": list(prod.get("enabled_types") or []),
            "enabled_modules": [k for k, v in mods.items() if v],
        })
    return out


def resolve_list_profile(
    entity_code: str = "",
    entity_meta: dict | None = None,
    list_config: dict | None = None,
    *,
    profiles_by_code: dict[str, dict] | None = None,
    profiles_by_habitat: dict[str, dict] | None = None,
    default_profile: dict | None = None,
    org_flag_key: str = "organization_enabled",
    groups_config: dict | None = None,
) -> dict:
    """Resolve neutral UI & division metadata for any entity list without hardcoding domains."""
    code = str(entity_code or "").strip()
    meta = dict(entity_meta or {})
    habitat = str(meta.get("habitat_type") or "").strip().lower()

    profile = copy.deepcopy(dict(default_profile or {
        "default_display_mode": "table",
        "use_tag_icon": True,
        "batch_unit": False,
        "show_organization_option": False,
        "suppress_individual_growth": False,
        "default_sex": "",
        "habitat_title": "",
        "habitat_singular": "",
        "add_habitat_label": "",
        "organization_toggle": {"label_fr": "", "description_fr": ""},
        "divisions": {},
        "labels": {},
    }))

    if habitat and isinstance(profiles_by_habitat, dict) and isinstance(profiles_by_habitat.get(habitat), dict):
        profile = deep_merge(profile, copy.deepcopy(profiles_by_habitat[habitat]))

    if code and isinstance(profiles_by_code, dict) and isinstance(profiles_by_code.get(code), dict):
        profile = deep_merge(profile, copy.deepcopy(profiles_by_code[code]))

    lc = dict(list_config or {})
    if "display_mode" in lc:
        profile["display_mode"] = str(lc.get("display_mode") or profile.get("default_display_mode") or "table")
    else:
        profile["display_mode"] = str(profile.get("default_display_mode") or "table")
    if "use_tag_icon" in lc and lc.get("use_tag_icon") is not None:
        profile["use_tag_icon"] = bool(lc.get("use_tag_icon"))

    org_enabled = bool(lc.get(org_flag_key, lc.get("organization_enabled", False)))
    profile["organization_enabled"] = org_enabled
    if org_enabled:
        profile["show_organization_option"] = True

    gc = groups_config if isinstance(groups_config, dict) else {}
    dim_opts = gc.get("dimension_options") if isinstance(gc.get("dimension_options"), dict) else {}
    divs = dict(profile.get("divisions") or {})
    if isinstance(dim_opts.get("purpose"), list):
        divs["purpose"] = copy.deepcopy(dim_opts["purpose"])
    if isinstance(dim_opts.get("age_stage"), list):
        divs["stage"] = copy.deepcopy(dim_opts["age_stage"])
    if isinstance(dim_opts.get("sex"), list):
        divs["sex"] = copy.deepcopy(dim_opts["sex"])
    if isinstance(gc.get("custom_dimensions"), list):
        divs["custom_dimensions"] = copy.deepcopy(gc["custom_dimensions"])
    profile["divisions"] = divs
    return profile


def resolve_groups_profile(
    entity_code: str = "",
    entity_meta: dict | None = None,
    groups_config: dict | None = None,
    *,
    profiles_by_code: dict[str, dict] | None = None,
    profiles_by_habitat: dict[str, dict] | None = None,
    default_profile: dict | None = None,
) -> dict:
    """Resolve neutral group dimensions, scale presets, and editable options for any entity."""
    code = str(entity_code or "").strip()
    meta = dict(entity_meta or {})
    habitat = str(meta.get("habitat_type") or "").strip().lower()

    profile = copy.deepcopy(dict(default_profile or {
        "default_groups_config": {
            "grouping_mode": "none",
            "enabled_dimensions": [],
            "custom_dimensions": [],
            "dimension_options": {},
            "scale_preset": "",
        },
        "dimension_catalog": [],
        "scale_presets": [],
        "labels": {},
    }))

    if habitat and isinstance(profiles_by_habitat, dict) and isinstance(profiles_by_habitat.get(habitat), dict):
        profile = deep_merge(profile, copy.deepcopy(profiles_by_habitat[habitat]))
    if code and isinstance(profiles_by_code, dict) and isinstance(profiles_by_code.get(code), dict):
        profile = deep_merge(profile, copy.deepcopy(profiles_by_code[code]))

    base_cfg = dict(profile.get("default_groups_config") or {})
    gc = groups_config if isinstance(groups_config, dict) else {}
    merged_dim_opts = copy.deepcopy(base_cfg.get("dimension_options") or {})
    if isinstance(gc.get("dimension_options"), dict):
        for dk, dv in gc["dimension_options"].items():
            if isinstance(dv, list):
                merged_dim_opts[str(dk)] = copy.deepcopy(dv)

    profile["resolved_dimension_options"] = merged_dim_opts
    profile["grouping_mode"] = str(gc.get("grouping_mode") or base_cfg.get("grouping_mode") or "none")
    profile["enabled_dimensions"] = list(
        gc["enabled_dimensions"] if "enabled_dimensions" in gc else (base_cfg.get("enabled_dimensions") or [])
    )
    profile["custom_dimensions"] = copy.deepcopy(
        gc["custom_dimensions"] if "custom_dimensions" in gc else (base_cfg.get("custom_dimensions") or [])
    )
    profile["scale_preset"] = str(
        gc.get("scale_preset") if "scale_preset" in gc else (base_cfg.get("scale_preset") or "")
    )
    return profile


