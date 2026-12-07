"""Generic conditional & manual group partitioning engine."""
from __future__ import annotations

from datetime import date
from typing import Any, Callable

from .utils import parse_iso_date, to_pos_float

_SEX_NORM_MAP = {
    "f": "femelle", "femelle": "femelle", "female": "femelle",
    "m": "mâle", "male": "mâle", "mâle": "mâle",
}


def normalize_group_criteria(raw: Any) -> dict:
    crit = raw if isinstance(raw, dict) else {}
    out: dict = {}
    for skey in ("sex", "breed", "lot", "status"):
        val = str(crit.get(skey) or "").strip()
        if val:
            out[skey] = val
    for ikey in ("min_age_days", "max_age_days", "pen_id"):
        if crit.get(ikey) not in (None, ""):
            out[ikey] = int(to_pos_float(crit[ikey], ikey, 0))
    for fkey in ("min_weight_kg", "max_weight_kg"):
        if crit.get(fkey) not in (None, ""):
            out[fkey] = round(to_pos_float(crit[fkey], fkey, 0.0), 3)
    return out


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
    if status_want:
        if cur_status != status_want:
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

    return True


def evaluate_entity_groups(
    groups: list[dict] | None = None,
    entities: list[dict] | None = None,
    *,
    today: date | None = None,
    apply_assignments: bool = False,
    apply_cb: Callable[[int, str | None], None] | None = None,
) -> dict:
    """Partition entities into manual and rule-based groups without entity/species assumptions."""
    ref_today = today or date.today()
    grp_list = list(groups or ())
    ent_list = list(entities or ())
    manual_group_names = {g["name"] for g in grp_list if g.get("is_manual")}

    if apply_assignments:
        cond_groups = [g for g in grp_list if not g.get("is_manual")]
        for e in ent_list:
            if e.get("is_legacy_cattle"):
                continue
            cur_g = str(e.get("group_name") or "").strip()
            if cur_g and cur_g in manual_group_names:
                continue
            matched_name = None
            for cg in cond_groups:
                if entity_matches_criteria(e, cg.get("criteria") or {}, ref_today):
                    matched_name = cg["name"]
                    break
            if apply_cb is not None:
                apply_cb(int(e["id"]), matched_name)
            e["group_name"] = matched_name

    out_groups: list[dict] = []
    assigned_ids: set[int] = set()
    for g in grp_list:
        if g.get("is_manual"):
            members = [e for e in ent_list if str(e.get("group_name") or "").strip() == g["name"]]
        else:
            members = [
                e for e in ent_list
                if (str(e.get("group_name") or "").strip() == g["name"])
                or (
                    str(e.get("group_name") or "").strip() not in manual_group_names
                    and entity_matches_criteria(e, g.get("criteria") or {}, ref_today)
                )
            ]
        for m in members:
            assigned_ids.add(int(m["id"]))
        out_groups.append({
            **g,
            "members": members,
            "members_count": len(members),
            "headcount": sum(int(m.get("count") or 1) for m in members),
        })

    ungrouped = [e for e in ent_list if e.get("status") == "active" and int(e["id"]) not in assigned_ids]
    return {
        "groups": out_groups,
        "ungrouped_entities": ungrouped,
    }
