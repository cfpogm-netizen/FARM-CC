"""Generic conditional & manual group partitioning engine."""
from __future__ import annotations

import copy
from datetime import date
from typing import Any, Callable, Iterable

from .utils import parse_iso_date, slugify, to_pos_float, unique_key

_SEX_NORM_MAP = {
    "f": "femelle", "femelle": "femelle", "female": "femelle",
    "m": "mâle", "male": "mâle", "mâle": "mâle",
    "mixte": "mixte", "mixed": "mixte",
}

DEFAULT_GROUPING_MODES = ("none", "unconditional", "conditional")
_GROUPING_MODE_ALIASES = {
    "off": "none",
    "flat": "none",
    "simple": "unconditional",
    "manual": "unconditional",
    "auto": "conditional",
    "rules": "conditional",
    "criteria": "conditional",
}
DEFAULT_GROUP_DIMENSIONS = ("purpose", "age_stage", "sex", "housing", "batch_cycle", "custom")


def _clean_option_list(raw_opts: Any, fallback_prefix: str = "opt") -> list[dict]:
    if not isinstance(raw_opts, list):
        return []
    out: list[dict] = []
    seen: set[str] = set()
    for item in raw_opts:
        if isinstance(item, str):
            lbl = item.strip()
            if not lbl:
                continue
            k = unique_key(slugify(lbl, fallback_prefix), lbl, seen)
            seen.add(k)
            out.append({"key": k, "label_fr": lbl, "label_ar": lbl})
        elif isinstance(item, dict):
            lbl_fr = str(item.get("label_fr") or item.get("label") or item.get("key") or "").strip()
            lbl_ar = str(item.get("label_ar") or lbl_fr).strip()
            raw_key = str(item.get("key") or "").strip()
            if not lbl_fr and not raw_key:
                continue
            k = raw_key if raw_key and raw_key not in seen else unique_key(slugify(raw_key or lbl_fr, fallback_prefix), lbl_fr or raw_key, seen)
            seen.add(k)
            out.append({
                "key": k,
                "label_fr": lbl_fr or k,
                "label_ar": lbl_ar or lbl_fr or k,
            })
    return out


def normalize_custom_dimensions(raw_dims: Any) -> list[dict]:
    if not isinstance(raw_dims, list):
        return []
    out: list[dict] = []
    seen: set[str] = set()
    for item in raw_dims:
        if not isinstance(item, dict):
            continue
        lbl_fr = str(item.get("label_fr") or item.get("label") or item.get("key") or "").strip()
        lbl_ar = str(item.get("label_ar") or lbl_fr).strip()
        raw_key = str(item.get("key") or "").strip()
        if not lbl_fr and not raw_key:
            continue
        k = raw_key if (raw_key and raw_key not in seen) else unique_key(slugify(raw_key or lbl_fr, "attr"), lbl_fr or raw_key, seen)
        seen.add(k)
        out.append({
            "key": k,
            "label_fr": lbl_fr or k,
            "label_ar": lbl_ar or lbl_fr or k,
            "options": _clean_option_list(item.get("options"), "val"),
        })
    return out


def normalize_groups_config(
    raw_cfg: Any,
    default_cfg: dict | None = None,
    *,
    allowed_modes: Iterable[str] = DEFAULT_GROUPING_MODES,
    allowed_dimensions: Iterable[str] = DEFAULT_GROUP_DIMENSIONS,
) -> dict:
    """Normalize customizable group partitioning config with neutral empty defaults."""
    modes = {str(m).strip().lower() for m in (allowed_modes or DEFAULT_GROUPING_MODES) if str(m).strip()}
    if not modes:
        modes = set(DEFAULT_GROUPING_MODES)
    dims_allowed = [str(d).strip() for d in (allowed_dimensions or DEFAULT_GROUP_DIMENSIONS) if str(d).strip()]
    dims_set = set(dims_allowed)

    dflt = default_cfg if isinstance(default_cfg, dict) else {}
    raw = raw_cfg if isinstance(raw_cfg, dict) else {}

    def _clean_mode(val: Any, fb: str) -> str:
        m = str(val or fb).strip().lower()
        m = _GROUPING_MODE_ALIASES.get(m, m)
        return m if m in modes else fb

    base_mode = _clean_mode(dflt.get("grouping_mode"), "none")
    mode = _clean_mode(raw.get("grouping_mode") if "grouping_mode" in raw else base_mode, base_mode)

    raw_dims = raw.get("enabled_dimensions") if "enabled_dimensions" in raw else dflt.get("enabled_dimensions", [])
    enabled_dims: list[str] = []
    if isinstance(raw_dims, (list, tuple)):
        for d in raw_dims:
            ds = str(d or "").strip()
            if ds and (not dims_set or ds in dims_set) and ds not in enabled_dims:
                enabled_dims.append(ds)

    if "custom_dimensions" in raw:
        custom_dims = normalize_custom_dimensions(raw.get("custom_dimensions"))
    else:
        custom_dims = normalize_custom_dimensions(dflt.get("custom_dimensions"))

    base_dim_opts = dflt.get("dimension_options") if isinstance(dflt.get("dimension_options"), dict) else {}
    raw_dim_opts = raw.get("dimension_options") if isinstance(raw.get("dimension_options"), dict) else {}
    dim_opts: dict[str, list[dict]] = {}
    for k, v in base_dim_opts.items():
        ks = str(k or "").strip()
        if ks:
            dim_opts[ks] = _clean_option_list(v, ks)
    for k, v in raw_dim_opts.items():
        ks = str(k or "").strip()
        if ks and isinstance(v, list):
            dim_opts[ks] = _clean_option_list(v, ks)

    scale_preset = str(
        raw.get("scale_preset") if "scale_preset" in raw else (dflt.get("scale_preset") or "")
    ).strip()

    return {
        "grouping_mode": mode,
        "enabled_dimensions": enabled_dims,
        "custom_dimensions": custom_dims,
        "dimension_options": dim_opts,
        "scale_preset": scale_preset,
    }


def normalize_group_criteria(raw: Any) -> dict:
    crit = raw if isinstance(raw, dict) else {}
    out: dict = {}
    for skey in ("sex", "breed", "lot", "status", "production_purpose", "age_stage", "batch_cycle"):
        val = str(crit.get(skey) or "").strip()
        if val:
            out[skey] = val
    for ikey in ("min_age_days", "max_age_days", "pen_id"):
        if crit.get(ikey) not in (None, ""):
            out[ikey] = int(to_pos_float(crit[ikey], ikey, 0))
    for fkey in ("min_weight_kg", "max_weight_kg"):
        if crit.get(fkey) not in (None, ""):
            out[fkey] = round(to_pos_float(crit[fkey], fkey, 0.0), 3)
    raw_custom = crit.get("custom_criteria")
    if isinstance(raw_custom, dict):
        clean_custom: dict[str, str] = {}
        for ck, cv in raw_custom.items():
            cks = str(ck or "").strip()
            cvs = str(cv or "").strip()
            if cks and cvs:
                clean_custom[cks] = cvs
        if clean_custom:
            out["custom_criteria"] = clean_custom
    return out


def _entity_custom_attrs(entity: dict) -> dict[str, Any]:
    ca = entity.get("custom_attrs")
    if isinstance(ca, dict):
        return ca
    return {}


def entity_matches_criteria(
    entity: dict,
    criteria: dict,
    today: date | None = None,
    sex_aliases: dict[str, str] | None = None,
) -> bool:
    if not isinstance(criteria, dict):
        return False
    ref_today = today or date.today()
    smap = sex_aliases or _SEX_NORM_MAP

    status_want = str(criteria.get("status") or "").strip().lower()
    cur_status = str(entity.get("status") or "active").strip().lower()
    norm_status = lambda s: "deceased" if s == "dead" else s
    if status_want:
        if norm_status(cur_status) != norm_status(status_want):
            return False
    elif cur_status != "active":
        return False

    sex_want = str(criteria.get("sex") or "").strip().lower()
    if sex_want:
        e_sex = str(entity.get("sex") or "").strip().lower()
        if smap.get(e_sex, e_sex) != smap.get(sex_want, sex_want):
            return False

    breed_want = str(criteria.get("breed") or "").strip().lower()
    if breed_want and breed_want not in str(entity.get("breed") or "").lower():
        return False

    lot_want = str(criteria.get("lot") or "").strip().lower()
    if lot_want and str(entity.get("lot") or "").strip().lower() != lot_want:
        return False

    purpose_want = str(criteria.get("production_purpose") or "").strip().lower()
    if purpose_want and str(entity.get("production_purpose") or "").strip().lower() != purpose_want:
        return False

    stage_want = str(criteria.get("age_stage") or "").strip().lower()
    if stage_want and str(entity.get("age_stage") or "").strip().lower() != stage_want:
        return False

    batch_want = str(criteria.get("batch_cycle") or "").strip().lower()
    if batch_want:
        e_batch = str(entity.get("batch_cycle") or entity.get("lot") or "").strip().lower()
        if e_batch != batch_want:
            return False

    if criteria.get("pen_id") not in (None, ""):
        if entity.get("pen_id") is None or int(entity["pen_id"]) != int(criteria["pen_id"]):
            return False

    min_age = criteria.get("min_age_days")
    max_age = criteria.get("max_age_days")
    if min_age is not None or max_age is not None:
        bd = parse_iso_date(entity.get("birth_or_stock_date"))
        if bd is None:
            return False
        age_days = (ref_today - bd).days
        if min_age is not None and age_days < int(min_age):
            return False
        if max_age is not None and age_days > int(max_age):
            return False

    min_w = criteria.get("min_weight_kg")
    max_w = criteria.get("max_weight_kg")
    if min_w is not None or max_w is not None:
        w = entity.get("avg_weight_kg")
        if w is None:
            return False
        wf = float(w)
        if min_w is not None and wf < float(min_w):
            return False
        if max_w is not None and wf > float(max_w):
            return False

    custom_want = criteria.get("custom_criteria")
    if isinstance(custom_want, dict) and custom_want:
        attrs = _entity_custom_attrs(entity)
        for ck, cv in custom_want.items():
            want_val = str(cv or "").strip().lower()
            if not want_val:
                continue
            actual_val = str(attrs.get(ck) if ck in attrs else (entity.get(ck) or "")).strip().lower()
            if actual_val != want_val:
                return False

    return True


def _group_sort_key(g: dict) -> tuple[int, int]:
    raw_p = g.get("priority")
    try:
        p = int(raw_p) if raw_p not in (None, "") else 100
    except (TypeError, ValueError):
        p = 100
    try:
        gid = int(g.get("id") or 0)
    except (TypeError, ValueError):
        gid = 0
    return (p, gid)


def evaluate_entity_groups(
    groups: list[dict] | None = None,
    entities: list[dict] | None = None,
    *,
    today: date | None = None,
    apply_assignments: bool = False,
    apply_cb: Callable[[int, str | None], None] | None = None,
    readonly_key: str = "",
) -> dict:
    """Partition entities into manual and rule-based groups without entity/species assumptions."""
    ref_today = today or date.today()
    grp_list = sorted(list(groups or ()), key=_group_sort_key)
    ent_list = list(entities or ())
    cond_groups = [g for g in grp_list if not g.get("is_manual")]
    manual_group_names = {
        str(g.get("name") or "").strip()
        for g in grp_list
        if g.get("is_manual") and str(g.get("name") or "").strip()
    }
    cond_group_names = {
        str(g.get("name") or "").strip()
        for g in cond_groups
        if str(g.get("name") or "").strip()
    }

    def _is_readonly(entity: dict) -> bool:
        return bool((readonly_key and entity.get(readonly_key)) or entity.get("is_legacy_cattle"))

    def _is_manual_assigned(entity: dict) -> bool:
        cur_g = str(entity.get("group_name") or "").strip()
        if not cur_g:
            return False
        if cur_g in manual_group_names:
            return True
        if _is_readonly(entity):
            return False
        return cur_g not in cond_group_names

    winner_by_idx: dict[int, str | None] = {}
    for idx, e in enumerate(ent_list):
        if _is_manual_assigned(e):
            continue
        matched_name = None
        for cg in cond_groups:
            if entity_matches_criteria(e, cg.get("criteria") or {}, ref_today):
                matched_name = cg["name"]
                break
        winner_by_idx[idx] = matched_name
        if apply_assignments and not _is_readonly(e):
            if apply_cb is not None:
                apply_cb(int(e["id"]), matched_name)
            e["group_name"] = matched_name

    out_groups: list[dict] = []
    assigned_ids: set[int] = set()
    for g in grp_list:
        g_name = str(g.get("name") or "").strip()
        if g.get("is_manual"):
            members = [e for e in ent_list if str(e.get("group_name") or "").strip() == g_name]
        else:
            members = [
                ent_list[idx]
                for idx in range(len(ent_list))
                if winner_by_idx.get(idx) == g_name
            ]
        for m in members:
            assigned_ids.add(int(m["id"]))
        raw_p = g.get("priority")
        try:
            prio = int(raw_p) if raw_p not in (None, "") else 100
        except (TypeError, ValueError):
            prio = 100
        out_groups.append({
            **g,
            "priority": prio,
            "members": members,
            "members_count": len(members),
            "headcount": sum(int(m.get("count") or 1) for m in members),
        })

    ungrouped = [
        e for e in ent_list
        if e.get("status") == "active"
        and int(e["id"]) not in assigned_ids
        and not _is_manual_assigned(e)
    ]
    return {
        "groups": out_groups,
        "ungrouped_entities": ungrouped,
    }


def partition_entities_by_groups(
    entities: list[dict] | None = None,
    groups: list[dict] | None = None,
    groups_config: dict | None = None,
    *,
    habitats: list[dict] | None = None,
    today: date | None = None,
    dimension_labels: dict[str, dict[str, str]] | None = None,
) -> dict:
    """Compute neutral unconditional + conditional group partitions for any entity collection."""
    cfg = normalize_groups_config(groups_config)
    mode = cfg["grouping_mode"]
    ent_list = [dict(e) for e in (entities or ()) if isinstance(e, dict)]
    active_ents = [e for e in ent_list if str(e.get("status") or "active").strip().lower() == "active"]
    hab_map = {
        str(h["id"]): (str(h.get("code") or "") + (f" — {h['name']}" if h.get("name") else ""))
        for h in (habitats or ())
        if isinstance(h, dict) and h.get("id") is not None
    }
    labels_by_dim: dict[str, dict[str, str]] = copy.deepcopy(dimension_labels or {})
    for dim_k, opts in cfg["dimension_options"].items():
        dmap = labels_by_dim.setdefault(dim_k, {})
        for opt in opts:
            dmap.setdefault(opt["key"], opt.get("label_fr") or opt["key"])

    eval_res = evaluate_entity_groups(groups or (), ent_list, today=today, apply_assignments=False)
    eval_groups = eval_res["groups"]

    # 1. Unconditional buckets: manual saved groups + any ad-hoc entity group_name values
    unconditional_buckets: list[dict] = []
    seen_manual_names: set[str] = set()
    cond_group_names = {str(g["name"]) for g in eval_groups if not g.get("is_manual")}
    for g in eval_groups:
        if g.get("is_manual"):
            seen_manual_names.add(str(g["name"]))
            unconditional_buckets.append({
                "id": f"manual:{g.get('id') or g['name']}",
                "name": g["name"],
                "kind": "unconditional",
                "dimension": "group",
                "value": g["name"],
                "headcount": int(g.get("headcount") or 0),
                "batch_count": int(g.get("members_count") or 0),
                "criteria": {},
                "members": g.get("members") or [],
            })
    extra_group_members: dict[str, list[dict]] = {}
    for e in active_ents:
        gn = str(e.get("group_name") or "").strip()
        if gn and gn not in seen_manual_names and gn not in cond_group_names:
            extra_group_members.setdefault(gn, []).append(e)
    for gn in sorted(extra_group_members.keys()):
        mems = extra_group_members[gn]
        unconditional_buckets.append({
            "id": f"group:{gn}",
            "name": gn,
            "kind": "unconditional",
            "dimension": "group",
            "value": gn,
            "headcount": sum(int(m.get("count") or 0) for m in mems),
            "batch_count": len(mems),
            "criteria": {},
            "members": mems,
        })

    # 2. Conditional buckets: saved rule-based groups + live dimension buckets
    conditional_buckets: list[dict] = []
    for g in eval_groups:
        if not g.get("is_manual"):
            conditional_buckets.append({
                "id": f"rule:{g.get('id') or g['name']}",
                "name": g["name"],
                "kind": "conditional",
                "dimension": "group",
                "value": g["name"],
                "priority": int(g.get("priority") or 100),
                "headcount": int(g.get("headcount") or 0),
                "batch_count": int(g.get("members_count") or 0),
                "criteria": g.get("criteria") or {},
                "members": g.get("members") or [],
            })

    dim_summaries: dict[str, list[dict]] = {}
    enabled_dims = list(cfg["enabled_dimensions"])

    def _collect_dim(dim_key: str, extractor: Callable[[dict], str], label_fn: Callable[[str], str]) -> None:
        grouped: dict[str, list[dict]] = {}
        for e in active_ents:
            val = str(extractor(e) or "").strip()
            if val:
                grouped.setdefault(val, []).append(e)
        items: list[dict] = []
        for val, mems in grouped.items():
            lbl = label_fn(val)
            hc = sum(int(m.get("count") or 0) for m in mems)
            items.append({
                "key": val,
                "label": lbl,
                "headcount": hc,
                "batch_count": len(mems),
            })
            if dim_key in enabled_dims:
                conditional_buckets.append({
                    "id": f"{dim_key}:{val}",
                    "name": lbl,
                    "kind": "dimension",
                    "dimension": dim_key,
                    "value": val,
                    "headcount": hc,
                    "batch_count": len(mems),
                    "criteria": {dim_key: val},
                    "members": mems,
                })
        items.sort(key=lambda x: (-x["headcount"], x["label"]))
        dim_summaries[dim_key] = items

    _collect_dim(
        "purpose",
        lambda e: str(e.get("production_purpose") or ""),
        lambda v: labels_by_dim.get("purpose", {}).get(v, v),
    )
    _collect_dim(
        "age_stage",
        lambda e: str(e.get("age_stage") or ""),
        lambda v: labels_by_dim.get("age_stage", {}).get(v, v),
    )
    _collect_dim(
        "sex",
        lambda e: str(e.get("sex") or ""),
        lambda v: labels_by_dim.get("sex", {}).get(v, v),
    )
    _collect_dim(
        "housing",
        lambda e: "" if e.get("pen_id") is None else str(e.get("pen_id")),
        lambda v: hab_map.get(v, f"#{v}"),
    )
    _collect_dim(
        "batch_cycle",
        lambda e: str(e.get("batch_cycle") or e.get("lot") or ""),
        lambda v: v,
    )

    if "custom" in enabled_dims:
        for cdim in cfg["custom_dimensions"]:
            ck = cdim["key"]
            opt_map = {o["key"]: (o.get("label_fr") or o["key"]) for o in (cdim.get("options") or [])}
            grouped_c: dict[str, list[dict]] = {}
            for e in active_ents:
                attrs = _entity_custom_attrs(e)
                val = str(attrs.get(ck) if ck in attrs else (e.get(ck) or "")).strip()
                if val:
                    grouped_c.setdefault(val, []).append(e)
            c_items: list[dict] = []
            for val, mems in grouped_c.items():
                lbl = opt_map.get(val, val)
                hc = sum(int(m.get("count") or 0) for m in mems)
                c_items.append({"key": val, "label": lbl, "headcount": hc, "batch_count": len(mems)})
                conditional_buckets.append({
                    "id": f"custom:{ck}:{val}",
                    "name": f"{cdim.get('label_fr') or ck}: {lbl}",
                    "kind": "custom_dimension",
                    "dimension": f"custom:{ck}",
                    "custom_key": ck,
                    "value": val,
                    "headcount": hc,
                    "batch_count": len(mems),
                    "criteria": {"custom_criteria": {ck: val}},
                    "members": mems,
                })
            dim_summaries[f"custom:{ck}"] = c_items

    if mode == "none":
        active_buckets: list[dict] = []
    elif mode == "unconditional":
        active_buckets = unconditional_buckets
    else:
        active_buckets = conditional_buckets

    ungrouped = eval_res["ungrouped_entities"]
    return {
        "grouping_mode": mode,
        "enabled_dimensions": enabled_dims,
        "active_buckets": active_buckets,
        "unconditional_buckets": unconditional_buckets,
        "conditional_buckets": conditional_buckets,
        "dimension_summaries": dim_summaries,
        "ungrouped_count": len(ungrouped),
        "ungrouped_headcount": sum(int(u.get("count") or 0) for u in ungrouped),
        "total_active_headcount": sum(int(e.get("count") or 0) for e in active_ents),
    }
