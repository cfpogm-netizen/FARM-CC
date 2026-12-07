"""Generic staggered cycle scheduling, reproduction KPIs, and milestone tasks engine."""
from __future__ import annotations

from datetime import date, timedelta
from typing import Callable, Iterable

from .utils import opt_finite_float


def generate_staggered_cycles(
    program: dict | None = None,
    today: date | None = None,
    *,
    default_lots_count: int = 1,
    default_stagger_days: int = 0,
    default_cycle_days: int = 0,
    default_flushing_days: int = 0,
    default_event_offset_days: int = 0,
    default_weaning_offset_days: int = 0,
    cycles_per_lot: int = 3,
    lot_codes: str = "ABC",
) -> list[dict]:
    """Generate staggered lot schedules with neutral defaults unless preset values are passed."""
    p = dict(program or {})
    lots_n = max(1, int(opt_finite_float(p.get("lots_count")) or default_lots_count))
    stagger = int(opt_finite_float(p.get("stagger_days")) or default_stagger_days)
    cycle = int(opt_finite_float(p.get("cycle_days")) or default_cycle_days)
    flush = int(opt_finite_float(p.get("flushing_days")) or default_flushing_days)
    lam_off = int(opt_finite_float(p.get("lambing_offset_days")) or default_event_offset_days)
    wean_off = int(opt_finite_float(p.get("weaning_offset_days")) or default_weaning_offset_days)

    start = str(p.get("mating_start") or "").strip() or (today or date.today()).isoformat()
    base = date.fromisoformat(start) if start else date.today()
    out = []
    for i in range(lots_n):
        lot = lot_codes[i] if i < len(lot_codes) else f"L{i + 1}"
        for k in range(max(1, int(cycles_per_lot))):
            m = base + timedelta(days=i * stagger + k * cycle)
            out.append({
                "lot": lot,
                "cycle": k + 1,
                "flush": (m - timedelta(days=flush)).isoformat(),
                "mating": m.isoformat(),
                "lambing": (m + timedelta(days=lam_off)).isoformat(),
                "weaning": (m + timedelta(days=wean_off)).isoformat(),
                "next_mating": (m + timedelta(days=cycle)).isoformat(),
            })
    out.sort(key=lambda c: (c["lambing"], c["lot"], c["cycle"]))
    return out


def compute_cycle_kpis(program: dict | None = None, *, default_interval_days: float = 0.0) -> dict:
    p = dict(program or {})
    k = p.get("kpis") or {}
    exp = opt_finite_float(k.get("exp")) or 0.0
    lam = opt_finite_float(k.get("lam")) or 0.0
    born = opt_finite_float(k.get("born")) or 0.0
    wean = opt_finite_float(k.get("wean")) or 0.0
    inter = opt_finite_float(k.get("interval_days")) or opt_finite_float(p.get("cycle_days")) or default_interval_days
    fert = lam / exp * 100.0 if exp else None
    pro = born / lam * 100.0 if lam else None
    via = wean / born * 100.0 if born else None
    prod = (fert * pro * via / 10000.0) * (365.0 / inter) if (fert and pro and via and inter) else None
    return {
        "inputs": {"exp": exp, "lam": lam, "born": born, "wean": wean, "inter": inter},
        "fertility_pct": round(fert, 1) if fert is not None else None,
        "prolificacy_pct": round(pro, 1) if pro is not None else None,
        "viability_pct": round(via, 1) if via is not None else None,
        "weaned_per_ewe_year": round(prod, 2) if prod is not None else None,
        "interval_days": inter,
        "refs": dict(p.get("refs") or {}),
    }


def generate_milestone_tasks(
    entities: Iterable[dict] = (),
    cycles: Iterable[dict] = (),
    *,
    entity_milestones: Iterable[tuple[int, str]] = (),
    cycle_tasks: Iterable[tuple[int, str]] = (),
    done_map: dict | None = None,
    today: date | None = None,
    lot_filter: Iterable[str] | None = None,
    cycle_label_fn: Callable[[Any, Any, str], str] | None = None,
) -> list[dict]:
    """Generate sorted entity + cycle milestone tasks using parameterized milestone lists."""
    ref_today = today or date.today()
    done = done_map or {}
    lots_allowed = {str(x) for x in lot_filter} if lot_filter is not None else None
    ent_milestones = list(entity_milestones or ())
    cyc_tasks = list(cycle_tasks or ())
    out = []

    for a in entities or ():
        tag = str(a.get("tag_or_batch") or "").strip()
        birth = str(a.get("birth_or_stock_date") or "").strip()
        if not (tag and birth):
            continue
        try:
            bd = date.fromisoformat(birth)
        except ValueError:
            continue
        if lots_allowed is not None and str(a.get("lot")) not in lots_allowed:
            continue
        for day_off, label in ent_milestones:
            d = bd + timedelta(days=int(day_off))
            key = f"{tag}{day_off}"
            out.append({
                "key": key,
                "date": d.isoformat(),
                "label": f"{label} — {tag}",
                "done": bool(done.get(key)),
                "days_left": (d - ref_today).days,
            })

    for c in cycles or ():
        for off, label in cyc_tasks:
            d = date.fromisoformat(c["mating"]) + timedelta(days=int(off))
            key = f"{c['lot']}{c['cycle']}{off}"
            lbl = cycle_label_fn(c["lot"], c["cycle"], label) if cycle_label_fn else f"lot {c['lot']} (cycle {c['cycle']}): {label}"
            out.append({
                "key": key,
                "date": d.isoformat(),
                "label": lbl,
                "done": bool(done.get(key)),
                "days_left": (d - ref_today).days,
            })

    out.sort(key=lambda x: x["date"])
    return out
