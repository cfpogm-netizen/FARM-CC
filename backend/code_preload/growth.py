"""Generic growth rate, summary, ranking, and progeny statistics functions."""
from __future__ import annotations

import math
from typing import Any, Callable, Iterable

from .utils import opt_finite_float


def mean_or_none(values: Iterable[float | None]) -> float | None:
    xs = [x for x in values if x is not None and not math.isnan(x)]
    return sum(xs) / len(xs) if xs else None


def period_gain_rate(start_w: Any, end_w: Any, days: float, scale: float = 1000.0) -> float | None:
    """Compute average gain per day (default g/day via scale=1000 from kg)."""
    sw = opt_finite_float(start_w)
    ew = opt_finite_float(end_w)
    if sw is None or ew is None or not days or days <= 0:
        return None
    return ((ew - sw) / float(days)) * float(scale)


def summarize_growth(
    entities: list[dict] | None = None,
    weights_by_entity: dict[int, list[dict]] | None = None,
    *,
    period_a_days: float = 30.0,
    period_b_days: float = 60.0,
    weights_count: int = 0,
) -> dict:
    ent_list = list(entities or ())
    w_map = weights_by_entity or {}
    g030_vals: list[float] = []
    g3090_vals: list[float] = []
    out_entities: list[dict] = []
    weighed_count = 0

    for a in ent_list:
        aid = int(a["id"])
        bw = a.get("bw_kg")
        w30 = a.get("w30_kg")
        w90 = a.get("w90_kg")
        r1 = period_gain_rate(bw, w30, period_a_days)
        r2 = period_gain_rate(w30, w90, period_b_days)
        g030 = round(r1, 1) if r1 is not None else None
        g3090 = round(r2, 1) if r2 is not None else None
        a_weights = w_map.get(aid) or []
        latest_w = float(a_weights[0]["weight"]) if a_weights else a.get("avg_weight_kg")
        if latest_w is not None or bw is not None or w30 is not None or w90 is not None:
            weighed_count += 1
        if g030 is not None:
            g030_vals.append(g030)
        if g3090 is not None:
            g3090_vals.append(g3090)
        out_entities.append({
            **a,
            "avg_weight_kg": latest_w,
            "gmq_0_30_g": g030,
            "gmq_30_90_g": g3090,
        })

    return {
        "entities": out_entities,
        "summary": {
            "weighed_count": weighed_count,
            "avg_gmq_0_30_g": round(sum(g030_vals) / len(g030_vals), 1) if g030_vals else None,
            "avg_gmq_30_90_g": round(sum(g3090_vals) / len(g3090_vals), 1) if g3090_vals else None,
            "weights_logged": int(weights_count),
        },
    }


def rank_entities_by_index(
    entities: list[dict] | None = None,
    primary_fn: Callable[[dict], float | None] | None = None,
    secondary_fn: Callable[[dict, dict], float | None] | None = None,
    *,
    weight_primary: float = 0.6,
    weight_secondary: float = 0.4,
) -> list[dict]:
    """Centered-standardized multi-metric selection index for any entity list."""
    items = list(entities or ())
    if primary_fn is None:
        return []
    by_tag = {str(a.get("tag_or_batch") or "").strip(): a for a in items if a.get("tag_or_batch")}
    cands = [a for a in items if primary_fn(a) is not None]
    if not cands:
        return []
    g = [float(primary_fn(a)) for a in cands]
    mu = mean_or_none(g) or 0.0
    n = len(g)
    sd = math.sqrt(sum((x - mu) ** 2 for x in g) / n) or 1.0
    dm = [secondary_fn(by_tag, a) if secondary_fn else None for a in cands]
    mm = mean_or_none(dm) or 0.0
    ms = math.sqrt(sum((x - mm) ** 2 for x in dm if x is not None) / n) or 1.0

    out = []
    for a, gv, dv in zip(cands, g, dm):
        idx = float(weight_primary) * (gv - mu) / sd
        if dv is not None:
            idx += float(weight_secondary) * (dv - mm) / ms
        out.append({
            "tag": str(a.get("tag_or_batch")),
            "sex": a.get("sex"),
            "sire": a.get("sire_ref"),
            "dam": a.get("dam_ref"),
            "gmq_30_90": round(gv),
            "dam_milk": round(dv, 2) if dv is not None else None,
            "index": round(idx, 3),
        })
    out.sort(key=lambda x: x["index"], reverse=True)
    return out


def summarize_progeny_groups(
    entities: list[dict] | None = None,
    gain_fn: Callable[[dict], float | None] | None = None,
    female_sex_prefixes: tuple[str, ...] = ("F",),
) -> list[dict]:
    """Evaluate parents from offspring average performance."""
    items = list(entities or ())
    by_tag = {str(a.get("tag_or_batch") or "").strip(): a for a in items if a.get("tag_or_batch")}
    out = []
    parent_ids = sorted({
        str(p).strip()
        for a in items
        for p in (a.get("sire_ref"), a.get("dam_ref"))
        if p
    })
    for pid in parent_ids:
        kids = [
            a for a in items
            if str(a.get("sire_ref") or "").strip() == pid
            or str(a.get("dam_ref") or "").strip() == pid
        ]
        p = by_tag.get(pid, {})
        avg_gain = mean_or_none([gain_fn(k) for k in kids]) if gain_fn else None
        female_milk = mean_or_none([
            opt_finite_float(k.get("milk_yield"))
            for k in kids
            if str(k.get("sex") or "").strip().upper().startswith(female_sex_prefixes)
        ])
        out.append({
            "id": pid,
            "sex": p.get("sex"),
            "n": len(kids),
            "avg_gmq_30_90": round(avg_gain or 0.0),
            "avg_daughter_milk": round(female_milk or 0.0),
            "own_milk": opt_finite_float(p.get("milk_yield")),
        })
    out.sort(key=lambda x: x["avg_gmq_30_90"] or 0.0, reverse=True)
    return out
