"""Solveur LP simplexe pur Python, besoins nutritionnels et contraintes aliments."""
from __future__ import annotations

import calendar
import math
import re
import unicodedata
from datetime import date, datetime, timedelta
from statistics import mean

from backend.code_preload.default_values import (
    COW_SETTINGS_DEFAULTS,
    GLOBAL_APP_DEFAULTS,
    IA_KEYS,
    PHASE_SHARE_TOLERANCE_PCT,
    RACES,
)

from .herd import _d, herd_stats


NUTRIENTS = ["uel", "ufl", "pdin", "pdie", "p", "ca"]


def feed_row_calc(f: dict) -> dict:
    ms_kg = float(f.get("ms") or 0) * float(f.get("qty") or 0) / 100
    return {"ms_kg": ms_kg, "cost": float(f.get("price") or 0) * float(f.get("qty") or 0)}


def group_nutrient_needs(cfg: dict, group: dict | None) -> dict:
    if not group:
        return {n: cfg[f"maint_{n}"] for n in ["ufl", "pdin", "pdie", "p", "ca"]}
    weight = float(group.get("weight") or 600)
    target = float(group.get("milk_target") or 0)
    needs = {}
    for n in ["ufl", "pdin", "pdie"]:
        maintenance = float(cfg[f"maint_{n}"]) * (weight / 600.0) ** 0.75
        needs[n] = maintenance + float(cfg[f"litre_{n}"]) * target
    for n in ["p", "ca"]:
        maintenance = float(cfg[f"maint_{n}"]) * (weight / 600.0)
        needs[n] = maintenance + float(cfg[f"litre_{n}"]) * target
    return needs


def _ration_group_summary(feeds: list[dict], cfg: dict, group: dict | None = None) -> dict:
    if group is None:
        return ration_totals(feeds, cfg)
    tot = {n: 0.0 for n in NUTRIENTS + ["cb"]}
    ms_total = brut = cost = 0.0
    for f in feeds:
        c = feed_row_calc(f)
        ms_total += c["ms_kg"]; brut += float(f.get("qty") or 0); cost += c["cost"]
        for n in tot:
            tot[n] += float(f.get(n) or 0) * c["ms_kg"]
    need = group_nutrient_needs(cfg, group)
    allowed, rest = {}, {}
    for n in ["ufl", "pdin", "pdie", "p", "ca"]:
        rest[n] = tot[n] - need[n]
        allowed[n] = rest[n] / cfg[f"litre_{n}"] if cfg[f"litre_{n}"] else None
    res = {"brut": brut, "ms": ms_total, "cost": cost, "totals": tot,
           "per_kg_ms": {n: (tot[n] / ms_total if ms_total else None) for n in tot},
           "pdin_ufl": (tot["pdin"] / tot["ufl"]) if tot["ufl"] else None,
           "pdie_ufl": (tot["pdie"] / tot["ufl"]) if tot["ufl"] else None,
           "group": group, "group_need": need, "group_remaining": rest, "group_milk_allowed": allowed,
           "group_milk_limit": min((v for v in allowed.values() if v is not None), default=None),
           "group_limiting": min((n for n in allowed if allowed[n] is not None), key=lambda n: allowed[n], default=None)}
    res["remaining"], res["milk_allowed"] = rest, allowed
    res["milk_limit"] = min((v for v in allowed.values() if v is not None), default=None)
    res["limiting"] = min((n for n in allowed if allowed[n] is not None), key=lambda n: allowed[n], default=None)
    res["cost_per_litre"] = (cost / res["milk_limit"]) if res["milk_limit"] and res["milk_limit"] > 0 else None
    return res


def ration_totals(feeds: list[dict], cfg: dict, group: dict | None = None) -> dict:
    if group is not None:
        return _ration_group_summary(feeds, cfg, group)
    tot = {n: 0.0 for n in NUTRIENTS + ["cb"]}
    ms_total = brut = cost = 0.0
    for f in feeds:
        c = feed_row_calc(f)
        ms_total += c["ms_kg"]; brut += float(f.get("qty") or 0); cost += c["cost"]
        for n in tot:
            tot[n] += float(f.get(n) or 0) * c["ms_kg"]
    per_kg_ms = {n: (tot[n] / ms_total if ms_total else None) for n in tot}
    res = {"brut": brut, "ms": ms_total, "cost": cost, "totals": tot, "per_kg_ms": per_kg_ms,
           "pdin_ufl": (tot["pdin"] / tot["ufl"]) if tot["ufl"] else None,
           "pdie_ufl": (tot["pdie"] / tot["ufl"]) if tot["ufl"] else None}
    allowed, rest = {}, {}
    for n in ["ufl", "pdin", "pdie", "p", "ca"]:
        rest[n] = tot[n] - cfg[f"maint_{n}"]
        allowed[n] = rest[n] / cfg[f"litre_{n}"] if cfg[f"litre_{n}"] else None
    res["remaining"], res["milk_allowed"] = rest, allowed
    res["milk_limit"] = min((v for v in allowed.values() if v is not None), default=None)
    res["limiting"] = min((n for n in allowed if allowed[n] is not None), key=lambda n: allowed[n], default=None)
    res["cost_per_litre"] = (cost / res["milk_limit"]) if res["milk_limit"] and res["milk_limit"] > 0 else None
    return res


def _is_ration_candidate(f: dict) -> bool:
    if float(f.get("ms") or 0) <= 0:
        return False
    # Exclude calf-only feeds (milk idx=16, calf CMV idx=22) from adult cow ration optimization
    if f.get("fodder_idx") in (16, 22):
        return False
    if "stock_units" in f:
        if float(f.get("stock_units") or 0) <= 0:
            return False
    else:
        if float(f.get("qty") or 0) <= 0:
            return False
    if all(float(f.get(k) or 0) == 0 for k in ("ufl", "pdin", "pdie", "p", "ca", "cb")):
        return False
    return True


class _LPResult:
    def __init__(self, success: bool, x: list[float] | None = None):
        self.success = success
        self.x = x


def _apply_bounds_to_ub(c: list[float], A_ub: list[list[float]], b_ub: list[float],
                        bounds: list[tuple[float, float | None]] | None) -> tuple[list[list[float]], list[float]]:
    rows = [list(r) for r in A_ub]
    rhs = [float(v) for v in b_ub]
    if not bounds:
        return rows, rhs
    n = len(c)
    for j, (lb, ub) in enumerate(bounds):
        if lb is not None and float(lb) > 0.0:
            row = [0.0] * n
            row[j] = -1.0
            rows.append(row)
            rhs.append(-float(lb))
        if ub is not None:
            row = [0.0] * n
            row[j] = 1.0
            rows.append(row)
            rhs.append(float(ub))
    return rows, rhs


def _pure_linprog(c: list[float], A_ub: list[list[float]], b_ub: list[float],
                  bounds: list[tuple[float, float | None]] | None = None) -> _LPResult:
    """Pure-Python Two-Phase Simplex for min c^T x s.t. A_ub x <= b_ub, lb <= x <= ub."""
    A_ub, b_ub = _apply_bounds_to_ub(c, A_ub, b_ub, bounds)
    m = len(A_ub)
    n = len(c)
    eps = 1e-9

    rows: list[list[float]] = []
    rhs: list[float] = []
    slack_idx: list[tuple[int, float]] = []
    art_rows: list[int] = []
    for i in range(m):
        bi = float(b_ub[i])
        ai = [float(v) for v in A_ub[i]]
        if bi >= -eps:
            rows.append(ai)
            rhs.append(max(bi, 0.0))
            slack_idx.append((i, 1.0))
        else:
            rows.append([-v for v in ai])
            rhs.append(-bi)
            slack_idx.append((i, -1.0))
            art_rows.append(i)

    n_slack = m
    n_art = len(art_rows)
    total_vars = n + n_slack + n_art
    art_col_for_row = {r: n + n_slack + k for k, r in enumerate(art_rows)}

    tab = [[0.0] * (total_vars + 1) for _ in range(m + 1)]
    basis = [-1] * m
    for i in range(m):
        for j in range(n):
            tab[i][j] = rows[i][j]
        _, sign = slack_idx[i]
        tab[i][n + i] = sign
        if i in art_col_for_row:
            acol = art_col_for_row[i]
            tab[i][acol] = 1.0
            basis[i] = acol
        else:
            basis[i] = n + i
        tab[i][-1] = rhs[i]

    def pivot(pr: int, pc: int) -> None:
        piv = tab[pr][pc]
        inv = 1.0 / piv
        prow = tab[pr]
        for j in range(len(prow)):
            prow[j] *= inv
        for r in range(len(tab)):
            if r == pr:
                continue
            factor = tab[r][pc]
            if abs(factor) > 1e-15:
                trow = tab[r]
                for j in range(len(prow)):
                    trow[j] -= factor * prow[j]
        basis[pr] = pc

    def run_simplex(active_cols: int, max_steps: int = 5000) -> bool:
        for _ in range(max_steps):
            obj = tab[-1]
            pc = -1
            for j in range(active_cols):
                if obj[j] < -eps:
                    pc = j
                    break
            if pc == -1:
                return True
            best_ratio = float("inf")
            pr = -1
            for i in range(m):
                a = tab[i][pc]
                if a > eps:
                    ratio = tab[i][-1] / a
                    if ratio < best_ratio - 1e-12 or (
                        abs(ratio - best_ratio) <= 1e-12 and (pr == -1 or basis[i] < basis[pr])
                    ):
                        best_ratio = ratio
                        pr = i
            if pr == -1:
                return False
            pivot(pr, pc)
        return False

    if n_art > 0:
        for acol in art_col_for_row.values():
            tab[-1][acol] = 1.0
        for i in range(m):
            if basis[i] >= n + n_slack:
                for j in range(total_vars + 1):
                    tab[-1][j] -= tab[i][j]
        if not run_simplex(total_vars):
            return _LPResult(False)
        if abs(tab[-1][-1]) > 1e-5:
            return _LPResult(False)
        for i in range(m):
            if basis[i] >= n + n_slack:
                for j in range(n + n_slack):
                    if abs(tab[i][j]) > eps:
                        pivot(i, j)
                        break

    n_p2 = n + n_slack
    tab = [row[:n_p2] + [row[-1]] for row in tab]
    tab[-1] = [float(c[j]) if j < n else 0.0 for j in range(n_p2)] + [0.0]
    for i in range(m):
        bcol = basis[i]
        if 0 <= bcol < n_p2 and abs(tab[-1][bcol]) > 1e-15:
            coef = tab[-1][bcol]
            for j in range(n_p2 + 1):
                tab[-1][j] -= coef * tab[i][j]
    if not run_simplex(n_p2):
        return _LPResult(False)

    x = [0.0] * n
    for i in range(m):
        if 0 <= basis[i] < n:
            x[basis[i]] = max(0.0, tab[i][-1])
    return _LPResult(True, x)


def linprog_solve(c: list[float], A_ub: list[list[float]], b_ub: list[float],
                  bounds: list[tuple[float, float | None]] | None = None):
    """Solve linear program min c^T x s.t. A_ub x <= b_ub, lb <= x <= ub (scipy or pure-Python fallback)."""
    eff_bounds = bounds if bounds is not None else [(0.0, None)] * len(c)
    try:
        from scipy.optimize import linprog
        return linprog(c, A_ub=A_ub, b_ub=b_ub, bounds=eff_bounds, method="highs")
    except ImportError:
        return _pure_linprog(c, A_ub, b_ub, bounds=eff_bounds)


NUTRIENT_NAMES = ["ufl", "pdin", "pdie", "p", "ca"]


_NUTRIENT_LABELS_AR = {
    "ufl": "الطاقة (UFL)",
    "pdin": "البروتين (PDIN)",
    "pdie": "البروتين (PDIE)",
    "p": "الفوسفور (P)",
    "ca": "الكالسيوم (Ca)",
}


_NUTRIENT_LABELS_FR = {
    "ufl": "Énergie (UFL)",
    "pdin": "Protéines (PDIN)",
    "pdie": "Protéines (PDIE)",
    "p": "Phosphore (P)",
    "ca": "Calcium (Ca)",
}


def is_vl14_feed(feed: dict | None) -> bool:
    """Return True if *feed* represents VL14 concentrate."""
    if not feed:
        return False
    if feed.get("fodder_idx") == 14:
        return True
    for key in ("name", "name_ar", "name_fr", "display_name"):
        raw = str(feed.get(key) or "")
        if "VL14" in re.sub(r"\s+", "", raw).upper():
            return True
    return False


def is_precalving_dry_group(group: dict | None, phase_rules: dict | None = None) -> bool:
    """Return True for the pre-calving dry cow stage (-60 days / phase 4)."""
    if not group:
        return False
    state = str(group.get("physio_state") or "").strip().lower()
    if state == "dry_period":
        return True
    override = str(group.get("phase_override") or "").strip()
    if override == "4":
        return True
    if str(group.get("phase") or "").strip() == "4":
        return True
    if phase_rules and str(phase_rules.get("phase") or "").strip() == "4":
        return True
    return False


def feed_max_kg_brut(feed: dict | None) -> float | None:
    """Return the hard upper allowance in kg as-fed/cow/day, or None if uncapped."""
    if not feed:
        return None
    for key in ("max_qty", "max_kg", "max_kg_as_fed", "max_allowance"):
        val = feed.get(key)
        if val not in (None, ""):
            num = float(val)
            if not math.isfinite(num) or num < 0:
                raise ValueError(f"Plafond invalide pour {feed.get('name') or 'aliment'}: {val}")
            return num
    max_dm = feed.get("max_kg_dm")
    if max_dm not in (None, ""):
        num_dm = float(max_dm)
        if not math.isfinite(num_dm) or num_dm < 0:
            raise ValueError(f"Plafond MS invalide pour {feed.get('name') or 'aliment'}: {max_dm}")
        ms_pct = float(feed.get("ms") if feed.get("ms") is not None else feed.get("dm_pct") or 0.0)
        return (num_dm * 100.0 / ms_pct) if ms_pct > 0 else 0.0
    return None


def feed_max_kg_dm(feed: dict | None) -> float | None:
    """Return the hard upper allowance in kg DM/cow/day, or None if uncapped."""
    if not feed:
        return None
    max_dm = feed.get("max_kg_dm")
    if max_dm not in (None, ""):
        num_dm = float(max_dm)
        if not math.isfinite(num_dm) or num_dm < 0:
            raise ValueError(f"Plafond MS invalide pour {feed.get('name') or 'aliment'}: {max_dm}")
        return num_dm
    max_brut = feed_max_kg_brut(feed)
    if max_brut is None:
        return None
    ms_pct = float(feed.get("ms") if feed.get("ms") is not None else feed.get("dm_pct") or 0.0)
    return max_brut * ms_pct / 100.0


def feed_min_kg_dm(feed: dict | None) -> float:
    """Return any explicit minimum DM floor on *feed*, defaulting to 0.0."""
    if not feed:
        return 0.0
    min_dm = feed.get("min_kg_dm")
    if min_dm not in (None, ""):
        return max(0.0, float(min_dm))
    min_brut = feed.get("min_qty")
    if min_brut not in (None, ""):
        ms_pct = float(feed.get("ms") if feed.get("ms") is not None else feed.get("dm_pct") or 0.0)
        return max(0.0, float(min_brut) * ms_pct / 100.0)
    return 0.0


def _feed_display_name(feed: dict, is_ar: bool) -> str:
    if is_ar:
        return feed.get("display_name") or feed.get("name_ar") or feed.get("name") or "علف"
    return feed.get("display_name") or feed.get("name_fr") or feed.get("name") or "Aliment"


def _classify_supply_vs_need(totals: dict[str, float], needs: dict[str, float], cfg: dict,
                              achieved_milk: float | None = None,
                              maintenance_for=None) -> tuple[dict, list[dict], list[str]]:
    """Build supply_vs_need with under/ok/over status and extract coverage deviations."""
    over_pct = float((cfg or {}).get("over_coverage_pct") or 105.0)
    svn: dict[str, dict] = {}
    deviations: list[dict] = []
    unmet: list[str] = []
    for nutrient in NUTRIENT_NAMES:
        supply = float(totals.get(nutrient) or 0.0)
        target_demand = float(needs.get(nutrient) or 0.0)
        coverage_pct = round((supply / target_demand * 100.0), 1) if target_demand > 0 else 100.0
        is_under = supply < target_demand - 1e-6
        is_over = (not is_under) and target_demand > 0 and coverage_pct > over_pct + 1e-6
        cov_status = "under" if is_under else ("over" if is_over else "ok")
        entry = {
            "supply": supply,
            "needed": target_demand,
            "target_needed": target_demand,
            "margin": supply - target_demand,
            "coverage_pct": coverage_pct,
            "ok": not is_under,
            "balanced": cov_status == "ok",
            "status": cov_status,
        }
        if achieved_milk is not None and maintenance_for is not None:
            entry["achieved_needed"] = maintenance_for(nutrient) + float(cfg[f"litre_{nutrient}"]) * achieved_milk
        svn[nutrient] = entry
        if cov_status != "ok":
            deviations.append({
                "nutrient": nutrient,
                "status": cov_status,
                "coverage_pct": coverage_pct,
                "supply": round(supply, 3),
                "needed": round(target_demand, 3),
                "margin": round(supply - target_demand, 3),
            })
        if is_under:
            unmet.append(nutrient)
    return svn, deviations, unmet
