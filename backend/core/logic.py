"""Logique métier portée depuis les formules du classeur Excel (aucune dépendance UI)."""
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

# ---------------------------------------------------------------- paramètres
DEFAULT_SETTINGS = {**COW_SETTINGS_DEFAULTS, **GLOBAL_APP_DEFAULTS}


# ---------------------------------------------------------------- dates
def parse_date(value) -> date | None:
    if value in (None, ""):
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    s = str(value).strip()
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y", "%d/%m/%y"):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            pass
    raise ValueError(f"Date invalide : « {s} » (format attendu JJ/MM/AAAA)")


def fmt_date(d) -> str:
    d = parse_date(d) if not isinstance(d, date) else d
    return d.strftime("%d/%m/%Y") if d else ""


def pregnancy_result_positive(value: str | None) -> bool:
    normalized = unicodedata.normalize("NFKD", value or "")
    normalized = "".join(char for char in normalized if not unicodedata.combining(char)).lower()
    if "negat" in normalized or "non gestante" in normalized or "avort" in normalized:
        return False
    return "positive" in normalized or "pregnant" in normalized or "gestante" in normalized


def _d(row, key):
    try:
        return parse_date(row.get(key))
    except ValueError:
        return None


def _cow_last_ia(cow):
    dates = list(cow.get("_cycle_ia_dates") or [])
    if not dates:
        dates = [_d(cow, key) for key in IA_KEYS]
    iaf = _d(cow, "iaf")
    if iaf:
        dates.append(iaf)
    return max((d for d in dates if d), default=None)


def _fmt(n, nd=0):
    if n is None:
        return ""
    return f"{n:.{nd}f}" if nd else str(int(round(n)))


# ---------------------------------------------------------------- vaches (feuilles Repro + Diagnostic)
def cow_status(cow: dict, today: date, cfg: dict) -> dict:
    last_calv = _d(cow, "last_calving")
    prev_calv = _d(cow, "prev_calving")
    heat1 = _d(cow, "heat1")
    ias = list(cow.get("_cycle_ia_dates") or [])
    if not ias:
        ias = [_d(cow, k) for k in IA_KEYS]
        ias = [x for x in ias if x]
    iaf = _d(cow, "iaf")
    pregnant = bool(iaf or cow.get("_pregnant_confirmed"))

    race = (cow.get("race") or "").strip()
    gest = int(cfg.get(f"gest_{race}", cfg["default_gestation"])) if race else int(cfg["default_gestation"])

    exp_calving = iaf + timedelta(days=gest) if iaf else None
    exp_dry = exp_calving - timedelta(days=int(cfg["dry_before_calving"])) if exp_calving else None
    d_dry = (exp_dry - today).days if exp_dry else None
    d_calv = (exp_calving - today).days if exp_calving else None
    since_calv = (today - last_calv).days if last_calv else None
    last_ia = _cow_last_ia(cow)

    alerts = []
    if d_dry is not None and 0 <= d_dry <= cfg["dry_alert_days"]:
        alerts.append("TARISSEMENT")
    if d_calv is not None and -cfg["calving_alert_after"] <= d_calv <= cfg["calving_alert_before"]:
        alerts.append("VÊLAGE PROCHE")
    if since_calv is not None and not heat1 and not ias and not iaf and since_calv > cfg["ia_alert_days"]:
        alerts.append("ALERTE INSÉMINATION")
    if last_ia and (today - last_ia).days > cfg["dg_days"]:
        alerts.append("À DIAGNOSTIQUER")
    if len(ias) >= 4 and not pregnant:
        alerts.append("ALERTE 4 INSÉMINATIONS")

    lact_months = round((today - last_calv).days / 30.5, 1) if last_calv else None
    # Excel : AO = mois de lactation si vêlage connu et (pas de vêlage prévu ou vêlage prévu dans > 60 j)
    lact_avg = lact_months if (last_calv and (d_calv is None or d_calv > 60)) else None

    return {
        "gestation": gest,
        "exp_calving": exp_calving, "exp_dry": exp_dry,
        "days_to_dry": d_dry, "days_to_calving": d_calv, "days_since_calving": since_calv,
        "ivc1": (heat1 - last_calv).days if heat1 and last_calv else None,
        "vi1": (ias[0] - last_calv).days if ias and last_calv else None,
        "vif": (iaf - last_calv).days if iaf and last_calv else None,
        "ivv": (last_calv - prev_calv).days if last_calv and prev_calv else None,
        "lact_months": lact_months, "lact_avg": lact_avg,
        "n_ia": len(ias), "alerts": alerts,
    }


def cow_display(cow, st):
    return {
        "exp_dry": fmt_date(st["exp_dry"]), "exp_calving": fmt_date(st["exp_calving"]),
        "since_calving": _fmt(st["days_since_calving"]), "n_ia": str(st["n_ia"] or ""),
        "vif": _fmt(st["vif"]), "alerts": " · ".join(st["alerts"]),
    }


def herd_stats(cows, calves, heifers, today, cfg) -> dict:
    sts = [cow_status(c, today, cfg) for c in cows]

    def avg(key, nd=1):
        vals = [s[key] for s in sts if s[key] is not None]
        return round(mean(vals), nd) if vals else None

    def with_alert(name):
        return [c["number"] for c, s in zip(cows, sts) if name in s["alerts"]]

    weaning = [c["number"] for c in calves if "SEVRAGE PROCHE" in calf_status(c, today, cfg)["alerts"]]
    heif_sts = [heifer_status(h, today, cfg) for h in heifers]
    heif_dg = [h["number"] for h, s in zip(heifers, heif_sts) if "À DIAGNOSTIQUER" in s["alerts"]]
    heif_ia_repeat = [h["number"] for h, s in zip(heifers, heif_sts) if "ALERTE 4 INSÉMINATIONS" in s["alerts"]]
    return {
        "n_cows": len(cows), "n_heifers": len(heifers), "n_calves": len(calves),
        "n_calves_f": sum(1 for c in calves if (c.get("sex") or "").lower().startswith("f")),
        "n_calves_m": sum(1 for c in calves if (c.get("sex") or "").lower().startswith("m")),
        "alert_ia": with_alert("ALERTE INSÉMINATION"), "alert_dry": with_alert("TARISSEMENT"),
        "alert_calving": with_alert("VÊLAGE PROCHE"), "alert_dg": with_alert("À DIAGNOSTIQUER"),
        "alert_ia_repeat": with_alert("ALERTE 4 INSÉMINATIONS"),
        "alert_weaning": weaning, "alert_heifer_dg": heif_dg,
        "alert_heifer_ia_repeat": heif_ia_repeat,
        "avg_ivc1": avg("ivc1"), "avg_vi1": avg("vi1"), "avg_vif": avg("vif"), "avg_ivv": avg("ivv"),
        "avg_lact_months": avg("lact_avg"), "avg_days_since_calving": avg("days_since_calving"),
    }


# ---------------------------------------------------------------- génisses
def heifer_status(h: dict, today: date, cfg: dict) -> dict:
    ias = list(h.get("_cycle_ia_dates") or [])
    if not ias:
        ias = [d for d in (_d(h, f"ia{i}") for i in range(1, 6)) if d]
    iaf = _d(h, "iaf")
    pregnant = bool(iaf or h.get("_pregnant_confirmed"))
    exp = iaf + timedelta(days=int(cfg["default_gestation"])) if iaf else None
    alerts = []
    if ias and not iaf and (today - max(ias)).days > cfg["dg_days"]:
        alerts.append("À DIAGNOSTIQUER")
    if len(ias) >= 4 and not pregnant:
        alerts.append("ALERTE 4 INSÉMINATIONS")
    if exp and -cfg["calving_alert_after"] <= (exp - today).days <= cfg["calving_alert_before"]:
        alerts.append("VÊLAGE PROCHE")
    return {"n_ia": len(ias), "exp_calving": exp, "alerts": alerts}


def heifer_display(h, st):
    return {"n_ia": str(st["n_ia"] or ""), "exp_calving": fmt_date(st["exp_calving"]), "alerts": " · ".join(st["alerts"])}


# ---------------------------------------------------------------- veaux
def calf_status(c: dict, today: date, cfg: dict) -> dict:
    birth = _d(c, "birth")
    if not birth:
        return {"age_months": None, "weaning_date": None, "days_to_weaning": None, "alerts": []}
    wean = birth + timedelta(days=int(cfg["weaning_age"]))
    dtw = (wean - today).days
    alerts = ["SEVRAGE PROCHE"] if 0 <= dtw <= cfg["weaning_alert_days"] else []
    return {"age_months": round((today - birth).days / 30, 1), "weaning_date": wean, "days_to_weaning": dtw, "alerts": alerts}


def calf_display(c, st):
    return {"age": _fmt(st["age_months"], 1), "weaning_date": fmt_date(st["weaning_date"]),
            "days_to_weaning": _fmt(st["days_to_weaning"]), "alerts": " · ".join(st["alerts"])}


# ---------------------------------------------------------------- lait
def milk_per_animal(r: dict):
    """Excel : =IF(C<>"", (F+E+C)/B, "")"""
    if r.get("delivered") in (None, "") or not r.get("lactating"):
        return None
    return (float(r.get("self_milk") or 0) + float(r.get("calves_milk") or 0) + float(r["delivered"])) / float(r["lactating"])


def milk_display(r, _st=None):
    v = milk_per_animal(r)
    return {"per_animal": _fmt(v, 2)}


MONTHS = ["Janvier", "Février", "Mars", "Avril", "Mai", "Juin", "Juillet", "Août", "Septembre", "Octobre", "Novembre", "Décembre"]


def milk_monthly(rows: list[dict], year: int, cfg: dict) -> dict:
    """Équivalent de la feuille PL : moyenne L/vache/jour par mois, puis L et kg par vache et par an."""
    out = []
    for m in range(1, 13):
        sel = [r for r in rows if (d := _d(r, "day")) and d.year == year and d.month == m and r.get("delivered") not in (None, "")]
        dim = calendar.monthrange(year, m)[1]
        if not sel:
            out.append({"month": MONTHS[m - 1], "days": 0, "lactating": None, "delivered": None,
                        "calves": None, "self": None, "avg": None})
            continue
        lact = round(mean(float(r["lactating"]) for r in sel if r.get("lactating")) or 0)
        dl = sum(float(r["delivered"]) for r in sel)
        cv = sum(float(r.get("calves_milk") or 0) for r in sel)
        sf = sum(float(r.get("self_milk") or 0) for r in sel)
        avg = round((dl + cv + sf) / lact / dim, 2) if lact else None
        out.append({"month": MONTHS[m - 1], "days": len(sel), "lactating": lact, "delivered": dl,
                    "calves": cv, "self": sf, "avg": avg})
    avgs = [x["avg"] for x in out if x["avg"] is not None]
    yearly = round(mean(avgs), 2) if avgs else None
    return {"months": out, "avg_day": yearly,
            "l_per_cow_year": round(yearly * cfg["lactation_days"], 0) if yearly else None,
            "kg_per_cow_year": round(yearly * cfg["lactation_days"] * cfg["kg_per_litre"], 0) if yearly else None,
            "total_delivered": sum(x["delivered"] or 0 for x in out)}


def latest_month_avg(rows, cfg):
    years = sorted({d.year for r in rows if (d := _d(r, "day"))})
    for y in reversed(years):
        res = milk_monthly(rows, y, cfg)
        for m in reversed(res["months"]):
            if m["avg"] is not None:
                return m["month"], y, m["avg"]
    return None


# ---------------------------------------------------------------- ration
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


def _build_phase_support(candidates: list[dict], phase_rules: dict | None,
                         category_by_fodder_idx: dict | None):
    """Build linear phase-rule constraints and evaluators for a candidate list."""
    if not phase_rules:
        return [], [], [], {}, lambda _x: None, lambda _x: ([], None), lambda _x: []

    conc_pct = float(phase_rules.get("concentrate_pct") or 0.0)
    hay_pct = float(phase_rules.get("hay_pct") or 0.0)
    r_lo, r_hi = (float(v) for v in (phase_rules.get("pdin_ufl") or [0.0, 0.0]))
    ufl_t = float(phase_rules.get("ufl_per_kg_dm") or 0.0)
    ufl_tol = float(phase_rules.get("ufl_per_kg_dm_tolerance") or 0.05)
    phase_cats = []
    for f in candidates:
        cat = str(f.get("category") or (category_by_fodder_idx or {}).get(f.get("fodder_idx")) or "").lower()
        phase_cats.append("concentrate" if cat == "concentrate" else "hay" if cat == "hay" else "")

    phase_rows = []
    phase_specs = []

    def add_share(kind, target_pct):
        lo = max(0.0, target_pct - PHASE_SHARE_TOLERANCE_PCT)
        hi = min(100.0, target_pct + PHASE_SHARE_TOLERANCE_PCT)
        vec = [1.0 if c == kind else 0.0 for c in phase_cats]
        phase_rows.append(([lo / 100.0 - v for v in vec], 0.0))
        phase_rows.append(([v - hi / 100.0 for v in vec], 0.0))
        phase_specs.append((kind + "_pct", "Concentré" if kind == "concentrate" else "Foin", "% de la MS", lo, hi))

    add_share("concentrate", conc_pct)
    add_share("hay", hay_pct)
    phase_rows.append(([float(f.get("pdin") or 0.0) - r_hi * float(f.get("ufl") or 0.0) for f in candidates], 0.0))
    phase_rows.append(([r_lo * float(f.get("ufl") or 0.0) - float(f.get("pdin") or 0.0) for f in candidates], 0.0))
    phase_specs.append(("pdin_ufl", "PDIN/UFL", "ratio", r_lo, r_hi))
    ufl_lo, ufl_hi = max(0.0, ufl_t - ufl_tol), ufl_t + ufl_tol
    phase_rows.append(([float(f.get("ufl") or 0.0) - ufl_hi for f in candidates], 0.0))
    phase_rows.append(([ufl_lo - float(f.get("ufl") or 0.0) for f in candidates], 0.0))
    phase_specs.append(("ufl_per_kg_dm", "UFL/kg MS", "UFL/kg MS", ufl_lo, ufl_hi))
    phase_bounds = {
        "concentrate_pct": [max(0.0, conc_pct - PHASE_SHARE_TOLERANCE_PCT), min(100.0, conc_pct + PHASE_SHARE_TOLERANCE_PCT)],
        "hay_pct": [max(0.0, hay_pct - PHASE_SHARE_TOLERANCE_PCT), min(100.0, hay_pct + PHASE_SHARE_TOLERANCE_PCT)],
        "pdin_ufl": [r_lo, r_hi],
        "ufl_per_kg_dm": [ufl_lo, ufl_hi],
    }

    def phase_achieved(x_values):
        total = sum(max(float(v), 0.0) for v in x_values)
        if total <= 0:
            return None
        conc = sum(max(float(x_values[i]), 0.0) for i in range(len(x_values)) if phase_cats[i] == "concentrate")
        hay = sum(max(float(x_values[i]), 0.0) for i in range(len(x_values)) if phase_cats[i] == "hay")
        ufl = sum(float(candidates[i].get("ufl") or 0.0) * max(float(x_values[i]), 0.0) for i in range(len(x_values)))
        pdin = sum(float(candidates[i].get("pdin") or 0.0) * max(float(x_values[i]), 0.0) for i in range(len(x_values)))
        return {
            "concentrate_pct": round(100.0 * conc / total, 1),
            "hay_pct": round(100.0 * hay / total, 1),
            "remainder_pct": round(100.0 * (total - conc - hay) / total, 1),
            "pdin_ufl": round(pdin / ufl, 1) if ufl > 0 else None,
            "ufl_per_kg_dm": round(ufl / total, 3),
        }

    def build_phase_conflicts(x_values):
        ach = phase_achieved(x_values)
        if ach is None:
            return [], None
        conflicts = []
        for key, label, unit, lo, hi in phase_specs:
            val = ach.get(key)
            if val is not None and (val < lo - 1e-6 or val > hi + 1e-6):
                conflicts.append({
                    "key": key, "label": label, "unit": unit,
                    "required": {"min": round(lo, 3), "max": round(hi, 3)},
                    "achieved": val,
                    "reason": ("meilleure valeur atteignable avec les aliments en stock "
                               "(les contraintes de base restent satisfaites)"),
                })
        if not conflicts:
            return [], None
        proposal = {
            "concentrate_pct": ach["concentrate_pct"],
            "hay_pct": ach["hay_pct"],
            "remainder_pct": round(max(0.0, 100.0 - ach["concentrate_pct"] - ach["hay_pct"]), 1),
            "pdin_ufl": ([ach["pdin_ufl"], ach["pdin_ufl"]] if ach["pdin_ufl"]
                          else list(phase_bounds["pdin_ufl"])),
            "ufl_per_kg_dm": ach["ufl_per_kg_dm"],
            "ufl_per_kg_dm_tolerance": round(abs(ach["ufl_per_kg_dm"] - ufl_t) + ufl_tol, 3),
        }
        return conflicts, proposal

    def build_phase_checks(x_values):
        ach = phase_achieved(x_values)
        checks = []
        for key, label, unit, lo, hi in phase_specs:
            val = ach.get(key) if ach else None
            checks.append({
                "key": key, "label": label, "unit": unit,
                "required": {"min": round(lo, 3), "max": round(hi, 3)},
                "achieved": val,
                "ok": val is not None and lo - 1e-6 <= val <= hi + 1e-6,
            })
        return checks

    return phase_rows, phase_specs, phase_cats, phase_bounds, phase_achieved, build_phase_conflicts, build_phase_checks


def _resolve_ration_context(feeds: list[dict], cfg: dict, group: dict | None,
                            phase_rules: dict | None = None,
                            category_by_fodder_idx: dict | None = None) -> dict:
    """Compute normalized needs, intake bounds, candidate feeds, feed bounds, and mandatory VL14 status."""
    if not group:
        raise ValueError("Aucun groupe n'est sélectionné.")
    eff_cfg = dict(DEFAULT_SETTINGS)
    if cfg:
        eff_cfg.update(cfg)
    is_ar = str(eff_cfg.get("language") or "fr").lower() == "ar"
    candidates = [f for f in (feeds or []) if _is_ration_candidate(f)]
    needs = group_nutrient_needs(eff_cfg, group)

    weight = float(group.get("weight") or 600)
    target_milk = float(group.get("milk_target") or 0)
    intake_min = float(group.get("intake_min") or 0)
    intake_max = float(group.get("intake_max") or 0)
    if intake_max <= 0:
        intake_max = round(max(10.0, weight * 0.022 + target_milk * 0.35), 1)
    if intake_min <= 0 or intake_min >= intake_max:
        intake_min = round(min(intake_max * 0.85, max(5.0, weight * 0.014 + target_milk * 0.15)), 1)
    cb_min = float(eff_cfg.get("ration_cb_min", 17) or 17)

    dry_mandatory = is_precalving_dry_group(group, phase_rules) and bool(
        int(eff_cfg.get("dry_mandatory_vl14", 1) if eff_cfg.get("dry_mandatory_vl14") is not None else 1)
    )
    vl14_min_dm = max(0.01, float(eff_cfg.get("vl14_min_inclusion_dm", 0.05) or 0.05))
    vl14_indices = [i for i, f in enumerate(candidates) if is_vl14_feed(f)]

    feed_bounds: list[tuple[float, float | None]] = []
    mandatory_conflict = None
    for i, f in enumerate(candidates):
        lb = feed_min_kg_dm(f)
        ub = feed_max_kg_dm(f)
        if dry_mandatory and i in vl14_indices and i == vl14_indices[0]:
            if ub is not None and ub <= 1e-9:
                mandatory_conflict = {
                    "code": "vl14_capped_zero",
                    "feed": _feed_display_name(f, is_ar),
                    "message": (
                        "العلف VL14 إجباري في حصة الأبقار الجافة (−60 يوماً قبل الولادة)، لكن الحد الأقصى المسموح به مضبوط على 0 كغ."
                        if is_ar else
                        "L'aliment VL14 est obligatoire pour les vaches taries (−60 j), mais son plafond maximal est fixé à 0 kg."
                    ),
                }
            else:
                effective_lb = min(vl14_min_dm, ub) if ub is not None else vl14_min_dm
                lb = max(lb, effective_lb)
        if ub is not None and lb > ub + 1e-6:
            mandatory_conflict = {
                "code": "bounds_conflict",
                "feed": _feed_display_name(f, is_ar),
                "message": (
                    f"الحد الأدنى للعلف {_feed_display_name(f, True)} يتجاوز الحد الأقصى المسموح به."
                    if is_ar else
                    f"Le minimum requis pour {_feed_display_name(f, False)} dépasse son plafond maximal."
                ),
            }
        feed_bounds.append((lb, ub))

    if dry_mandatory and not vl14_indices:
        mandatory_conflict = {
            "code": "vl14_unavailable",
            "feed": "VL14",
            "message": (
                "العلف VL14 إجباري في حصة الأبقار الجافة (−60 يوماً قبل الولادة)، لكنه غير متوفر حالياً في المخزون (المخزون = 0)."
                if is_ar else
                "L'aliment VL14 est obligatoire pour les vaches taries (−60 j avant vêlage), mais il est absent ou en rupture de stock."
            ),
        }

    return {
        "cfg": eff_cfg,
        "is_ar": is_ar,
        "candidates": candidates,
        "needs": needs,
        "weight": weight,
        "target_milk": target_milk,
        "intake_min": intake_min,
        "intake_max": intake_max,
        "cb_min": cb_min,
        "dry_mandatory": dry_mandatory,
        "vl14_min_dm": vl14_min_dm,
        "vl14_indices": vl14_indices,
        "feed_bounds": feed_bounds,
        "mandatory_conflict": mandatory_conflict,
    }


def _mix_from_dm(x_values: list[float], candidates: list[dict], is_ar: bool) -> dict:
    totals = {nutrient: 0.0 for nutrient in NUTRIENT_NAMES}
    total_ms = 0.0
    total_brut = 0.0
    total_cost = 0.0
    per_feed = []
    for idx, feed in enumerate(candidates):
        kg_ms = max(float(x_values[idx]), 0.0)
        ms_pct = float(feed.get("ms") if feed.get("ms") is not None else feed.get("dm_pct") or 0.0)
        kg_brut = kg_ms / (ms_pct / 100.0) if ms_pct > 0 else 0.0
        cost = float(feed.get("price") or 0.0) * kg_brut
        max_brut = feed_max_kg_brut(feed)
        max_dm = feed_max_kg_dm(feed)
        total_cost += cost
        total_ms += kg_ms
        total_brut += kg_brut
        for nutrient in NUTRIENT_NAMES:
            totals[nutrient] += float(feed.get(nutrient) or 0.0) * kg_ms
        per_feed.append({
            "name": _feed_display_name(feed, is_ar),
            "id": feed.get("id"),
            "fodder_idx": feed.get("fodder_idx"),
            "stock_units": feed.get("stock_units"),
            "unit": feed.get("unit"),
            "kg_ms": kg_ms,
            "kg_brut": kg_brut,
            "max_qty": max_brut,
            "max_kg_dm": max_dm,
            "at_cap": bool(max_dm is not None and kg_ms >= max_dm - 1e-4),
            "is_vl14": is_vl14_feed(feed),
            "cost": cost,
            "%_ms": 0.0,
        })
    if total_ms > 0:
        for item in per_feed:
            item["%_ms"] = (item["kg_ms"] / total_ms) * 100.0
    return {
        "totals": totals,
        "total_ms": total_ms,
        "total_brut": total_brut,
        "cost": total_cost,
        "per_feed": per_feed,
    }


def _collect_capped_feeds(candidates: list[dict], x_values: list[float],
                          feed_bounds: list[tuple[float, float | None]],
                          total_ms: float, intake_max: float, is_ar: bool) -> tuple[list[dict], bool]:
    capped = []
    for i, f in enumerate(candidates):
        _lb, ub = feed_bounds[i]
        if ub is None:
            continue
        used_dm = max(float(x_values[i]), 0.0) if i < len(x_values) else 0.0
        if used_dm >= ub - 1e-4 or ub <= 1e-9:
            ms_pct = float(f.get("ms") if f.get("ms") is not None else f.get("dm_pct") or 0.0)
            max_brut = feed_max_kg_brut(f)
            used_brut = (used_dm * 100.0 / ms_pct) if ms_pct > 0 else 0.0
            capped.append({
                "id": f.get("id"),
                "name": _feed_display_name(f, is_ar),
                "used_kg": round(used_brut, 2),
                "max_kg": round(max_brut if max_brut is not None else 0.0, 2),
                "used_kg_dm": round(used_dm, 3),
                "max_kg_dm": round(ub, 3),
            })
    ration_cap_hit = total_ms >= intake_max - 1e-4
    return capped, ration_cap_hit


def _build_adjustment_workflow(svn: dict, deviations: list[dict], unmet: list[str],
                               phase_checks: list[dict] | None, phase_conflicts: list[dict] | None,
                               capped_feeds: list[dict], ration_cap_hit: bool,
                               status: str, is_ar: bool) -> dict:
    phase_issues = [c for c in (phase_checks or []) if not c.get("ok")] + list(phase_conflicts or [])
    triggered = bool(deviations or phase_issues or status == "infeasible")
    has_under = bool(unmet)
    has_over = any(d["status"] == "over" for d in deviations)
    summary = ""
    if triggered:
        if has_under and (capped_feeds or ration_cap_hit):
            summary = (
                "تعذر تغطية بعض الاحتياجات الغذائية بالكامل دون تجاوز الحدود القصوى المسموح بها للحصة/الأعلاف؛ تم الإبقاء على جميع الحدود دون زيادة. يمكنك التعديل يدوياً أو طلب اقتراح تعديل تلقائي مع الشرح."
                if is_ar else
                "Certains besoins nutritionnels restent déficitaires sans dépasser les plafonds autorisés ; toutes les limites ont été respectées. Choisissez l'ajustement manuel ou demandez une alternative expliquée."
            )
        elif has_under and has_over:
            summary = (
                "توجد عناصر غذائية دون المطلوب وأخرى تتجاوز الهدف المحدد؛ يمكنك تعديل الكميات يدوياً مع التحديث الفوري أو طلب اقتراح تعديل تلقائي."
                if is_ar else
                "Certains nutriments sont en déficit et d'autres en sur-couverture ; vous pouvez ajuster manuellement en direct ou générer une proposition expliquée."
            )
        elif has_under:
            summary = (
                "تغطية بعض الاحتياجات الغذائية أقل من المطلوب؛ يمكنك تعديل الكميات يدوياً أو طلب اقتراح تعديل تلقائي."
                if is_ar else
                "La couverture nutritionnelle est insuffisante sur certains éléments ; ajustez manuellement ou demandez une proposition automatique."
            )
        elif has_over:
            summary = (
                "بعض العناصر الغذائية تتجاوز الحد المستهدف (فائض في التغطية)؛ يمكنك خفض الكميات يدوياً أو طلب اقتراح تعديل تلقائي."
                if is_ar else
                "Certains nutriments dépassent les besoins cibles (sur-couverture) ; vous pouvez ajuster manuellement ou générer une alternative expliquée."
            )
        elif phase_issues:
            summary = (
                "توجد قيود مرحلة غير مستوفاة؛ يمكنك التعديل يدوياً أو طلب اقتراح تعديل تلقائي."
                if is_ar else
                "Des contraintes de phase ne sont pas respectées ; utilisez l'ajustement manuel ou la proposition automatique."
            )
    return {
        "needed": triggered,
        "triggered": triggered,
        "has_under": has_under,
        "has_over": has_over,
        "options": ["manual", "automated"],
        "deviations": deviations,
        "unmet_nutrients": unmet,
        "capped_feeds": capped_feeds,
        "ration_cap_hit": ration_cap_hit,
        "summary": summary,
    }


def _solve_goal_lp(candidates: list[dict], needs: dict[str, float], cfg: dict,
                   intake_min: float, intake_max: float, cb_min: float,
                   feed_bounds: list[tuple[float, float | None]],
                   phase_rows: list[tuple[list[float], float]] | None = None,
                   strict_caps_only: bool = True):
    """Solve bounded goal-programming LP minimizing nutrient under/over-coverage within hard limits."""
    n = len(candidates)
    k_nut = len(NUTRIENT_NAMES)
    p_cnt = len(phase_rows or [])
    # Variables: [x_0..x_{n-1}, under_0..under_{k-1}, over_0..over_{k-1}, phase_slack_0..phase_slack_{p-1}]
    total_vars = n + 2 * k_nut + p_cnt
    over_factor = max(1.0, float(cfg.get("over_coverage_pct") or 105.0) / 100.0)

    c = [0.0] * total_vars
    for i, f in enumerate(candidates):
        ms_val = float(f.get("ms") if f.get("ms") is not None else f.get("dm_pct") or 1.0)
        cost_dm = float(f.get("price") or 0.0) * 100.0 / (ms_val if ms_val > 0 else 1.0)
        c[i] = 0.01 * cost_dm
    for idx, nut in enumerate(NUTRIENT_NAMES):
        need = max(float(needs.get(nut) or 0.0), 1e-6)
        c[n + idx] = 1000.0 / need          # heavy penalty for under-coverage
        c[n + k_nut + idx] = 100.0 / need   # moderate penalty for over-coverage beyond threshold
    for p_idx in range(p_cnt):
        c[n + 2 * k_nut + p_idx] = 25.0

    A_ub: list[list[float]] = []
    b_ub: list[float] = []
    pad_tail = [0.0] * (2 * k_nut + p_cnt)

    # Hard ration DM caps
    A_ub.append([-1.0] * n + pad_tail)
    b_ub.append(-intake_min)
    A_ub.append([1.0] * n + pad_tail)
    b_ub.append(intake_max)

    # Hard fiber minimum
    fiber = [-(float(f.get("cb") or 0.0) - cb_min) for f in candidates] + pad_tail
    A_ub.append(fiber)
    b_ub.append(0.0)

    # Soft nutrient target deviations (hard caps remain inviolable!)
    for idx, nut in enumerate(NUTRIENT_NAMES):
        need = float(needs.get(nut) or 0.0)
        row_u = [-float(f.get(nut) or 0.0) for f in candidates] + pad_tail
        row_u[n + idx] = -1.0
        A_ub.append(row_u)
        b_ub.append(-need)

        row_o = [float(f.get(nut) or 0.0) for f in candidates] + pad_tail
        row_o[n + k_nut + idx] = -1.0
        A_ub.append(row_o)
        b_ub.append(need * over_factor)

    # Soft phase constraints (allow compromise if hard phase rules conflict with caps)
    for p_idx, (coeffs, bound) in enumerate(phase_rows or []):
        row_p = list(coeffs) + pad_tail
        row_p[n + 2 * k_nut + p_idx] = -1.0
        A_ub.append(row_p)
        b_ub.append(float(bound))

    bounds = list(feed_bounds) + [(0.0, None)] * (2 * k_nut + p_cnt)
    return linprog_solve(c, A_ub, b_ub, bounds=bounds)


def optimize_ration(feeds: list[dict], cfg: dict, group: dict | None,
                    phase_rules: dict | None = None,
                    category_by_fodder_idx: dict | None = None) -> dict:
    """Optimise la ration d'un groupe en kg de matière sèche par vache/jour.

    Respecte strictement les plafonds par aliment (`max_qty`/`max_kg_dm`), la capacité
    d'ingestion maximale (`intake_max`), et impose `VL14` (> 0, dimensionné dynamiquement)
    pour le groupe des vaches taries pré-vêlage (-60 jours).
    """
    ctx = _resolve_ration_context(feeds, cfg, group, phase_rules, category_by_fodder_idx)
    eff_cfg = ctx["cfg"]
    is_ar = ctx["is_ar"]
    candidates = ctx["candidates"]
    needs = ctx["needs"]
    weight = ctx["weight"]
    target_milk = ctx["target_milk"]
    intake_min = ctx["intake_min"]
    intake_max = ctx["intake_max"]
    cb_min = ctx["cb_min"]
    feed_bounds = ctx["feed_bounds"]

    if ctx["mandatory_conflict"]:
        msg = ctx["mandatory_conflict"]["message"]
        return {
            "status": "infeasible",
            "message": msg,
            "feeds": candidates,
            "cost": 0.0,
            "cost_per_litre": None,
            "milk_target": target_milk,
            "milk_achieved": 0.0,
            "limiting": None,
            "totals": {n: 0.0 for n in NUTRIENT_NAMES},
            "supply_vs_need": {},
            "per_feed": [],
            "mandatory_conflicts": [ctx["mandatory_conflict"]],
            "dry_mandatory_vl14": ctx["dry_mandatory"],
            "adjustment_workflow": _build_adjustment_workflow({}, [], [], [], [], [], False, "infeasible", is_ar),
        }

    if len(candidates) < 2:
        return {
            "status": "infeasible",
            "message": (
                "يجب أن يتوفر في مخزون الأعلاف علفان على الأقل (المخزون > 0) لحساب الخلطة المثلى."
                if is_ar else
                "Il faut au moins deux aliments disponibles en stock (Stock > 0) pour optimiser la ration."
            ),
            "feeds": [],
            "cost": 0.0,
            "cost_per_litre": None,
            "milk_target": target_milk,
            "milk_achieved": 0.0,
            "limiting": None,
            "totals": {n: 0.0 for n in NUTRIENT_NAMES},
            "supply_vs_need": {},
            "per_feed": [],
            "dry_mandatory_vl14": ctx["dry_mandatory"],
        }

    (phase_rows, _phase_specs, _phase_cats, phase_bounds,
     _phase_achieved, build_phase_conflicts, build_phase_checks) = _build_phase_support(
        candidates, phase_rules, category_by_fodder_idx
    )

    def limiting_nutrient(supply_vs_need):
        nutrients = [n for n in NUTRIENT_NAMES if float(eff_cfg[f"litre_{n}"]) > 0]
        return min(
            nutrients,
            key=lambda n: supply_vs_need[n]["margin"] / float(eff_cfg[f"litre_{n}"]),
            default=None,
        )

    def maintenance_for(n):
        base = float(eff_cfg[f"maint_{n}"])
        if n in ["ufl", "pdin", "pdie"]:
            return base * (weight / 600.0) ** 0.75
        return base * (weight / 600.0)

    def base_rows():
        A_ub, b_ub = [], []
        for nutrient in NUTRIENT_NAMES:
            A_ub.append([-float(f.get(nutrient) or 0.0) for f in candidates])
            b_ub.append(-needs[nutrient])
        A_ub.append([-1.0] * len(candidates))
        b_ub.append(-intake_min)
        A_ub.append([1.0] * len(candidates))
        b_ub.append(intake_max)
        fiber = [-(float(f.get("cb") or 0.0) - cb_min) for f in candidates]
        A_ub.append(fiber)
        b_ub.append(0.0)
        return A_ub, b_ub

    def solve_min_cost(with_phase=True):
        cost_coeff = [float(f.get("price") or 0.0) * 100.0 / float(f.get("ms") or 1.0) for f in candidates]
        A_ub, b_ub = base_rows()
        if with_phase:
            for row, bound in phase_rows:
                A_ub.append(row)
                b_ub.append(bound)
        return linprog_solve(cost_coeff, A_ub, b_ub, bounds=feed_bounds)

    def solve_max_milk(with_phase=True):
        n = len(candidates)
        c = [0.0] * n + [-1.0]
        A_ub, b_ub = [], []
        for nutrient in NUTRIENT_NAMES:
            coeff = [-(float(f.get(nutrient) or 0.0)) for f in candidates]
            coeff += [float(eff_cfg[f"litre_{nutrient}"])]
            A_ub.append(coeff)
            b_ub.append(-maintenance_for(nutrient))
        A_ub.append([1.0] * n + [0.0])
        b_ub.append(intake_max)
        A_ub.append([-1.0] * n + [0.0])
        b_ub.append(-intake_min)
        fiber = [-(float(f.get("cb") or 0.0) - cb_min) for f in candidates]
        A_ub.append(fiber + [0.0])
        b_ub.append(0.0)
        if with_phase:
            for row, bound in phase_rows:
                A_ub.append(row + [0.0])
                b_ub.append(bound)
        return linprog_solve(c, A_ub, b_ub, bounds=list(feed_bounds) + [(0.0, None)])

    with_phase = bool(phase_rules)
    min_cost = solve_min_cost(with_phase)
    if min_cost.success and min_cost.x is not None:
        x = list(min_cost.x)
        mix = _mix_from_dm(x, candidates, is_ar)
        totals, total_ms, total_cost, per_feed = mix["totals"], mix["total_ms"], mix["cost"], mix["per_feed"]
        supply_vs_need, deviations, unmet = _classify_supply_vs_need(totals, needs, eff_cfg)
        limiting = limiting_nutrient(supply_vs_need)
        capped_feeds, ration_cap_hit = _collect_capped_feeds(candidates, x, feed_bounds, total_ms, intake_max, is_ar)
        p_checks = build_phase_checks(x) if with_phase else []
        workflow = _build_adjustment_workflow(
            supply_vs_need, deviations, unmet, p_checks, [], capped_feeds, ration_cap_hit, "optimal", is_ar
        )
        result = {
            "status": "optimal",
            "message": "تم حساب الخلطة المثلى من الأعلاف المتوفرة في المخزون." if is_ar else "Ration optimale calculée à partir des aliments en stock.",
            "feeds": candidates,
            "per_feed": per_feed,
            "milk_target": target_milk,
            "milk_achieved": target_milk,
            "cost": total_cost,
            "cost_per_litre": (total_cost / target_milk) if target_milk > 0 else None,
            "totals": totals,
            "total_ms": total_ms,
            "total_brut": mix["total_brut"],
            "cb_percent": (sum((float(f.get("cb") or 0.0) * max(float(x[i]), 0.0)) for i, f in enumerate(candidates)) / total_ms) if total_ms else 0.0,
            "pdin_ufl": (totals["pdin"] / totals["ufl"]) if totals["ufl"] else None,
            "supply_vs_need": supply_vs_need,
            "coverage_deviations": deviations,
            "unmet_nutrients": unmet,
            "capped_feeds": capped_feeds,
            "ration_cap_hit": ration_cap_hit,
            "dry_mandatory_vl14": ctx["dry_mandatory"],
            "adjustment_workflow": workflow,
            "limiting": limiting,
        }
        if with_phase:
            result["phase_targets"] = phase_bounds
            result["phase_checks"] = p_checks
        return result

    if with_phase:
        base = solve_min_cost(False)
        if base.success and base.x is not None:
            x0 = list(base.x)
            conflicts, proposal = build_phase_conflicts(x0)
            if conflicts:
                mix0 = _mix_from_dm(x0, candidates, is_ar)
                totals0, total_ms0 = mix0["totals"], mix0["total_ms"]
                svn0, dev0, unmet0 = _classify_supply_vs_need(totals0, needs, eff_cfg)
                capped0, rcap0 = _collect_capped_feeds(candidates, x0, feed_bounds, total_ms0, intake_max, is_ar)
                workflow0 = _build_adjustment_workflow(svn0, dev0, unmet0, [], conflicts, capped0, rcap0, "infeasible", is_ar)
                return {
                    "status": "infeasible",
                    "message": (
                        "القواعد المراحل المطبقة غير متوافقة مع الأعلاف المخزّنة: يُعرض لكل قيد قيمة مطلوبة وأقصى قيمة قابلة للتحقيق مع اقتراح تعديل. لا تُطبَّق التعديلات إلا بعد التأكيد."
                        if is_ar else
                        "Les règles de phase appliquées ne sont pas compatibles avec les aliments en stock : les écarts et une proposition d'ajustement sont présentés ci-dessous. L'ajustement n'est appliqué qu'après confirmation."
                    ),
                    "feeds": candidates,
                    "per_feed": mix0["per_feed"],
                    "cost": mix0["cost"],
                    "cost_per_litre": (mix0["cost"] / target_milk) if target_milk > 0 else None,
                    "milk_target": target_milk,
                    "milk_achieved": 0.0,
                    "limiting": None,
                    "totals": totals0,
                    "total_ms": total_ms0,
                    "total_brut": mix0["total_brut"],
                    "cb_percent": (sum((float(f.get("cb") or 0.0) * max(float(x0[i]), 0.0)) for i, f in enumerate(candidates)) / total_ms0) if total_ms0 else 0.0,
                    "pdin_ufl": (totals0["pdin"] / totals0["ufl"]) if totals0["ufl"] else None,
                    "supply_vs_need": svn0,
                    "coverage_deviations": dev0,
                    "unmet_nutrients": unmet0,
                    "capped_feeds": capped0,
                    "ration_cap_hit": rcap0,
                    "dry_mandatory_vl14": ctx["dry_mandatory"],
                    "adjustment_workflow": workflow0,
                    "phase_targets": phase_bounds,
                    "phase_conflicts": conflicts,
                    "phase_proposal": proposal,
                }

    max_milk = solve_max_milk(with_phase)
    if not max_milk.success or max_milk.x is None:
        # Try bounded goal LP (strictly respects feed caps, intake_max, and mandatory VL14)
        fallback = _solve_goal_lp(candidates, needs, eff_cfg, intake_min, intake_max, cb_min, feed_bounds, phase_rows)
        if fallback.success and fallback.x is not None:
            xf = list(fallback.x[:len(candidates)])
            mixf = _mix_from_dm(xf, candidates, is_ar)
            totalsf, total_msf = mixf["totals"], mixf["total_ms"]
            svnf, devf, unmetf = _classify_supply_vs_need(totalsf, needs, eff_cfg)
            cappedf, rcapf = _collect_capped_feeds(candidates, xf, feed_bounds, total_msf, intake_max, is_ar)
            p_checks_f = build_phase_checks(xf) if with_phase else []
            workflowf = _build_adjustment_workflow(svnf, devf, unmetf, p_checks_f, [], cappedf, rcapf, "infeasible", is_ar)
            limf = limiting_nutrient(svnf) if unmetf else None
            msgf = workflowf["summary"] or (
                "تعذر تلبية جميع الاحتياجات ضمن الحدود القصوى المسموح بها للحصة/الأعلاف."
                if is_ar else
                "Impossible de couvrir tous les besoins sans dépasser les plafonds autorisés de la ration."
            )
            res = {
                "status": "infeasible",
                "message": msgf,
                "feeds": candidates,
                "per_feed": mixf["per_feed"],
                "cost": mixf["cost"],
                "cost_per_litre": None,
                "milk_target": target_milk,
                "milk_achieved": 0.0,
                "limiting": limf,
                "totals": totalsf,
                "total_ms": total_msf,
                "total_brut": mixf["total_brut"],
                "cb_percent": (sum((float(f.get("cb") or 0.0) * max(float(xf[i]), 0.0)) for i, f in enumerate(candidates)) / total_msf) if total_msf else 0.0,
                "pdin_ufl": (totalsf["pdin"] / totalsf["ufl"]) if totalsf["ufl"] else None,
                "supply_vs_need": svnf,
                "coverage_deviations": devf,
                "unmet_nutrients": unmetf,
                "capped_feeds": cappedf,
                "ration_cap_hit": rcapf,
                "dry_mandatory_vl14": ctx["dry_mandatory"],
                "adjustment_workflow": workflowf,
            }
            if with_phase:
                res["phase_targets"] = phase_bounds
                conflicts_f, _ = build_phase_conflicts(xf)
                if conflicts_f:
                    res["phase_conflicts"] = conflicts_f
            return res

        return {
            "status": "infeasible",
            "message": (
                "الهدف غير قابل للتحقيق: الأعلاف المتوفرة في المخزون أو القيود الإلزامية لا تسمح بتغطية الاحتياجات ضمن الحدود المسموح بها."
                if is_ar else
                "Objectif impossible : les aliments en stock ou les limites/contraintes obligatoires ne permettent pas de couvrir les besoins."
            ),
            "feeds": candidates,
            "cost": 0.0,
            "cost_per_litre": None,
            "milk_target": target_milk,
            "milk_achieved": 0.0,
            "limiting": None,
            "totals": {n: 0.0 for n in NUTRIENT_NAMES},
            "supply_vs_need": {},
            "per_feed": [],
            "capped_feeds": [],
            "unmet_nutrients": list(NUTRIENT_NAMES),
            "dry_mandatory_vl14": ctx["dry_mandatory"],
            "adjustment_workflow": _build_adjustment_workflow({}, [], list(NUTRIENT_NAMES), [], [], [], False, "infeasible", is_ar),
        }

    x = list(max_milk.x[:-1])
    mix = _mix_from_dm(x, candidates, is_ar)
    totals, total_ms, total_cost, per_feed = mix["totals"], mix["total_ms"], mix["cost"], mix["per_feed"]
    achieved_milk = max(float(max_milk.x[-1]), 0.0)
    supply_vs_need, deviations, unmet = _classify_supply_vs_need(
        totals, needs, eff_cfg, achieved_milk=achieved_milk, maintenance_for=maintenance_for
    )
    limiting = limiting_nutrient(supply_vs_need)
    capped_feeds, ration_cap_hit = _collect_capped_feeds(candidates, x, feed_bounds, total_ms, intake_max, is_ar)
    lim_upper = str(limiting or "").upper()
    if capped_feeds or ration_cap_hit:
        cap_names = ", ".join(cf["name"] for cf in capped_feeds) or (
            f"سعة الاستيعاب ({intake_max:.1f} كغ MS)" if is_ar else f"capacité d'ingestion ({intake_max:.1f} kg MS)"
        )
        msg = (
            f"أقصى إنتاج يمكن تحقيقه دون تجاوز الحدود القصوى ({cap_names}) هو {achieved_milk:.1f} ل/بقرة/يوم (الهدف {target_milk:.1f} ل)؛ العنصر المحدِّد: {lim_upper}."
            if is_ar else
            f"Objectif impossible sans dépasser les plafonds ({cap_names}) : maximum atteignable {achieved_milk:.1f} L/vache/jour (cible {target_milk:.1f} L), nutriment limitant : {lim_upper}."
        )
    else:
        msg = (
            f"أقصى إنتاج يمكن تحقيقه من المخزون الحالي هو {achieved_milk:.1f} ل/بقرة/يوم (الهدف {target_milk:.1f} ل)؛ العنصر المحدِّد: {lim_upper}. أضف علفًا غنيًا بـ {lim_upper} في مخزون الأعلاف."
            if is_ar else
            f"Objectif impossible : maximum atteignable {achieved_milk:.1f} L/vache/jour (cible {target_milk:.1f} L), nutriment limitant : {lim_upper}. Ajoutez un aliment riche en {lim_upper}."
        )
    p_checks_m = build_phase_checks(x) if with_phase else []
    conflicts_m, _ = build_phase_conflicts(x) if with_phase else ([], None)
    workflow_m = _build_adjustment_workflow(
        supply_vs_need, deviations, unmet, p_checks_m, conflicts_m, capped_feeds, ration_cap_hit, "infeasible", is_ar
    )
    result = {
        "status": "infeasible",
        "message": msg,
        "feeds": candidates,
        "per_feed": per_feed,
        "milk_target": target_milk,
        "milk_achieved": achieved_milk,
        "cost": total_cost,
        "cost_per_litre": (total_cost / achieved_milk) if achieved_milk > 0 else None,
        "totals": totals,
        "total_ms": total_ms,
        "total_brut": mix["total_brut"],
        "cb_percent": (sum((float(f.get("cb") or 0.0) * max(float(x[i]), 0.0)) for i, f in enumerate(candidates)) / total_ms) if total_ms else 0.0,
        "pdin_ufl": (totals["pdin"] / totals["ufl"]) if totals["ufl"] else None,
        "supply_vs_need": supply_vs_need,
        "coverage_deviations": deviations,
        "unmet_nutrients": unmet,
        "capped_feeds": capped_feeds,
        "ration_cap_hit": ration_cap_hit,
        "dry_mandatory_vl14": ctx["dry_mandatory"],
        "adjustment_workflow": workflow_m,
        "limiting": limiting,
    }
    if with_phase:
        result["phase_targets"] = phase_bounds
        if conflicts_m:
            result["phase_conflicts"] = conflicts_m
    return result


def evaluate_manual_ration(feeds: list[dict], quantities: dict | None, cfg: dict, group: dict | None,
                           phase_rules: dict | None = None,
                           category_by_fodder_idx: dict | None = None) -> dict:
    """Recalculate nutrient coverage, balances, cap violations, and status for manually edited feed quantities."""
    ctx = _resolve_ration_context(feeds, cfg, group, phase_rules, category_by_fodder_idx)
    eff_cfg = ctx["cfg"]
    is_ar = ctx["is_ar"]
    needs = ctx["needs"]
    intake_max = ctx["intake_max"]
    intake_min = ctx["intake_min"]
    q_map = {str(k): v for k, v in (quantities or {}).items()}

    # Allow evaluating across all provided cow-eligible feeds whose quantity > 0 or in candidates
    eval_feeds = [f for f in (feeds or []) if f.get("fodder_idx") not in (16, 22)]
    x_dm: list[float] = []
    cap_violations: list[dict] = []
    mandatory_violations: list[dict] = []
    vl14_total_brut = 0.0

    for f in eval_feeds:
        fid = str(f.get("id"))
        raw_q = q_map.get(fid, 0.0)
        try:
            qty_brut = float(raw_q if raw_q not in (None, "") else 0.0)
        except (TypeError, ValueError):
            raise ValueError(
                f"كمية غير صالحة للعلف {_feed_display_name(f, True)}."
                if is_ar else
                f"Quantité invalide pour {_feed_display_name(f, False)}."
            )
        if not math.isfinite(qty_brut) or qty_brut < 0:
            raise ValueError(
                f"الكمية السلبية غير مسموحة للعلف {_feed_display_name(f, True)}."
                if is_ar else
                f"La quantité ne peut pas être négative pour {_feed_display_name(f, False)}."
            )
        ms_pct = float(f.get("ms") if f.get("ms") is not None else f.get("dm_pct") or 0.0)
        kg_dm = qty_brut * ms_pct / 100.0
        x_dm.append(kg_dm)
        max_brut = feed_max_kg_brut(f)
        if max_brut is not None and qty_brut > max_brut + 1e-6:
            cap_violations.append({
                "id": f.get("id"),
                "name": _feed_display_name(f, is_ar),
                "entered_kg": round(qty_brut, 2),
                "max_kg": round(max_brut, 2),
                "message": (
                    f"{_feed_display_name(f, True)}: الكمية المدخلة ({qty_brut:.2f} كغ) تتجاوز الحد الأقصى ({max_brut:.2f} كغ)."
                    if is_ar else
                    f"{_feed_display_name(f, False)} : {qty_brut:.2f} kg dépasse le plafond maximal ({max_brut:.2f} kg)."
                ),
            })
        if is_vl14_feed(f):
            vl14_total_brut += qty_brut

    mix = _mix_from_dm(x_dm, eval_feeds, is_ar)
    totals = mix["totals"]
    total_ms = mix["total_ms"]
    if total_ms > intake_max + 1e-6:
        cap_violations.append({
            "id": None,
            "name": "سعة الاستيعاب القصوى" if is_ar else "Ingestion maximale",
            "entered_kg": round(total_ms, 2),
            "max_kg": round(intake_max, 2),
            "message": (
                f"إجمالي المادة الجافة ({total_ms:.2f} كغ) يتجاوز الحد الأقصى للمجموعة ({intake_max:.2f} كغ)."
                if is_ar else
                f"La matière sèche totale ({total_ms:.2f} kg) dépasse le maximum du groupe ({intake_max:.2f} kg)."
            ),
        })
    if ctx["dry_mandatory"] and vl14_total_brut <= 1e-6:
        mandatory_violations.append({
            "code": "vl14_zero",
            "feed": "VL14",
            "message": (
                "العلف VL14 إجباري في حصة الأبقار الجافة (−60 يوماً قبل الولادة) ويجب أن تكون كميته > 0."
                if is_ar else
                "L'aliment VL14 est obligatoire pour les vaches taries (−60 j) : sa quantité doit être > 0."
            ),
        })

    svn, deviations, unmet = _classify_supply_vs_need(totals, needs, eff_cfg)
    allowed_milk = [
        (totals[n] - (float(eff_cfg[f"maint_{n}"]) * ((ctx["weight"] / 600.0) ** 0.75 if n in ("ufl", "pdin", "pdie") else (ctx["weight"] / 600.0))))
        / float(eff_cfg[f"litre_{n}"])
        for n in NUTRIENT_NAMES if float(eff_cfg[f"litre_{n}"]) > 0
    ]
    milk_achieved = round(max(0.0, min(allowed_milk)) if allowed_milk else 0.0, 1)
    limiting = min(
        [n for n in NUTRIENT_NAMES if float(eff_cfg[f"litre_{n}"]) > 0],
        key=lambda n: svn[n]["margin"] / float(eff_cfg[f"litre_{n}"]),
        default=None,
    )
    (_pr, _ps, _pc, phase_bounds, _pa, _bpc, build_phase_checks) = _build_phase_support(
        eval_feeds, phase_rules, category_by_fodder_idx
    )
    p_checks = build_phase_checks(x_dm) if phase_rules else []
    eval_bounds = [(feed_min_kg_dm(f), feed_max_kg_dm(f)) for f in eval_feeds]
    capped_feeds, ration_cap_hit = _collect_capped_feeds(eval_feeds, x_dm, eval_bounds, total_ms, intake_max, is_ar)
    is_valid = not cap_violations and not mandatory_violations and not unmet
    status = "optimal" if is_valid else "infeasible"
    workflow = _build_adjustment_workflow(svn, deviations, unmet, p_checks, [], capped_feeds, ration_cap_hit, status, is_ar)
    active_per_feed = [item for item in mix["per_feed"] if item["kg_brut"] > 1e-6]

    if cap_violations:
        msg = cap_violations[0]["message"]
    elif mandatory_violations:
        msg = mandatory_violations[0]["message"]
    elif unmet:
        msg = (
            "التعديل اليدوي غير كافٍ لتغطية جميع الاحتياجات الغذائية."
            if is_ar else
            "La ration saisie manuellement présente un déficit nutritionnel."
        )
    elif deviations:
        msg = (
            "تم تحديث التغطية يدوياً مع وجود فائض في بعض العناصر الغذائية."
            if is_ar else
            "Ration recalculée en direct : sur-couverture détectée sur certains nutriments."
        )
    else:
        msg = (
            "التغطية الغذائية متوازنة ضمن الحدود المسموح بها."
            if is_ar else
            "Couverture nutritionnelle équilibrée et conforme aux limites."
        )

    out = {
        "status": status,
        "manual": True,
        "message": msg,
        "feeds": eval_feeds,
        "per_feed": active_per_feed,
        "milk_target": ctx["target_milk"],
        "milk_achieved": milk_achieved,
        "cost": mix["cost"],
        "cost_per_litre": (mix["cost"] / ctx["target_milk"]) if ctx["target_milk"] > 0 else None,
        "totals": totals,
        "total_ms": total_ms,
        "total_brut": mix["total_brut"],
        "intake_min": intake_min,
        "intake_max": intake_max,
        "cb_percent": (sum((float(f.get("cb") or 0.0) * max(x_dm[i], 0.0)) for i, f in enumerate(eval_feeds)) / total_ms) if total_ms else 0.0,
        "pdin_ufl": (totals["pdin"] / totals["ufl"]) if totals["ufl"] else None,
        "supply_vs_need": svn,
        "coverage_deviations": deviations,
        "unmet_nutrients": unmet,
        "capped_feeds": capped_feeds,
        "cap_violations": cap_violations,
        "mandatory_violations": mandatory_violations,
        "ration_cap_hit": ration_cap_hit,
        "dry_mandatory_vl14": ctx["dry_mandatory"],
        "adjustment_workflow": workflow,
        "limiting": limiting,
    }
    if phase_rules:
        out["phase_targets"] = phase_bounds
        out["phase_checks"] = p_checks
    return out


def suggest_ration_adjustment(feeds: list[dict], cfg: dict, group: dict | None,
                              current_quantities: dict | None = None,
                              phase_rules: dict | None = None,
                              category_by_fodder_idx: dict | None = None) -> dict:
    """Propose an automated, strictly limit-respecting ration adjustment with per-change explanations.

    Never mutates inputs or overwrites the user's ration: the caller/UI must obtain explicit user confirmation.
    """
    ctx = _resolve_ration_context(feeds, cfg, group, phase_rules, category_by_fodder_idx)
    eff_cfg = ctx["cfg"]
    is_ar = ctx["is_ar"]
    candidates = ctx["candidates"]
    needs = ctx["needs"]
    intake_min = ctx["intake_min"]
    intake_max = ctx["intake_max"]
    cb_min = ctx["cb_min"]
    feed_bounds = ctx["feed_bounds"]

    if ctx["mandatory_conflict"]:
        return {
            "status": "infeasible",
            "requires_confirmation": True,
            "applied": False,
            "message": ctx["mandatory_conflict"]["message"],
            "per_feed": [],
            "changes": [],
            "explanations": [ctx["mandatory_conflict"]["message"]],
            "capped_feeds": [],
            "unmet_nutrients": list(NUTRIENT_NAMES),
            "supply_vs_need": {},
        }

    if not candidates:
        return {
            "status": "infeasible",
            "requires_confirmation": True,
            "applied": False,
            "message": "لا توجد أعلاف متوفرة في المخزون." if is_ar else "Aucun aliment disponible en stock.",
            "per_feed": [],
            "changes": [],
            "explanations": [],
            "capped_feeds": [],
            "unmet_nutrients": list(NUTRIENT_NAMES),
            "supply_vs_need": {},
        }

    # Baseline quantities for comparison & explanation
    if current_quantities is not None:
        base_eval = evaluate_manual_ration(feeds, current_quantities, eff_cfg, group, phase_rules, category_by_fodder_idx)
        base_by_id = {str(item["id"]): float(item["kg_brut"]) for item in base_eval.get("per_feed", [])}
        base_svn = base_eval.get("supply_vs_need") or {}
    else:
        base_opt = optimize_ration(feeds, eff_cfg, group, phase_rules, category_by_fodder_idx)
        base_by_id = {str(item["id"]): float(item["kg_brut"]) for item in base_opt.get("per_feed", [])}
        base_svn = base_opt.get("supply_vs_need") or {}

    (phase_rows, _ps, _pc, phase_bounds, _pa, _bpc, build_phase_checks) = _build_phase_support(
        candidates, phase_rules, category_by_fodder_idx
    )
    sol = _solve_goal_lp(candidates, needs, eff_cfg, intake_min, intake_max, cb_min, feed_bounds, phase_rows)
    if not sol.success or sol.x is None:
        return {
            "status": "infeasible",
            "requires_confirmation": True,
            "applied": False,
            "message": (
                "لم يتمكن المحرك من إيجاد توليفة بديلة تحترم جميع الحدود القصوى والقيود الإلزامية في آنٍ واحد."
                if is_ar else
                "Aucune alternative réalisable dans le strict respect des plafonds et contraintes obligatoires."
            ),
            "per_feed": [],
            "changes": [],
            "explanations": [],
            "capped_feeds": [],
            "unmet_nutrients": list(NUTRIENT_NAMES),
            "supply_vs_need": base_svn,
        }

    x = list(sol.x[:len(candidates)])
    mix = _mix_from_dm(x, candidates, is_ar)
    totals = mix["totals"]
    total_ms = mix["total_ms"]
    svn, deviations, unmet = _classify_supply_vs_need(totals, needs, eff_cfg)
    capped_feeds, ration_cap_hit = _collect_capped_feeds(candidates, x, feed_bounds, total_ms, intake_max, is_ar)
    p_checks = build_phase_checks(x) if phase_rules else []

    under_before = [n for n, v in base_svn.items() if v.get("status") == "under"]
    over_before = [n for n, v in base_svn.items() if v.get("status") == "over"]
    nut_labels = _NUTRIENT_LABELS_AR if is_ar else _NUTRIENT_LABELS_FR

    changes: list[dict] = []
    explanations: list[str] = []
    for i, f in enumerate(candidates):
        fid = str(f.get("id"))
        before_kg = round(base_by_id.get(fid, 0.0), 2)
        ms_pct = float(f.get("ms") if f.get("ms") is not None else f.get("dm_pct") or 0.0)
        after_kg = round((max(float(x[i]), 0.0) * 100.0 / ms_pct) if ms_pct > 0 else 0.0, 2)
        delta_kg = round(after_kg - before_kg, 2)
        max_brut = feed_max_kg_brut(f)
        at_cap = bool(max_brut is not None and after_kg >= max_brut - 0.02)
        if abs(delta_kg) < 0.01 and not at_cap:
            continue
        name = _feed_display_name(f, is_ar)
        reasons = []
        if delta_kg > 0.01:
            helped = [nut_labels[n] for n in under_before if float(f.get(n) or 0.0) > 0]
            if helped:
                reasons.append(
                    f"زيادة لتغطية عجز {', '.join(helped)}"
                    if is_ar else
                    f"augmenté pour combler le déficit en {', '.join(helped)}"
                )
            elif is_vl14_feed(f) and ctx["dry_mandatory"]:
                reasons.append(
                    "إدراج إجباري لعلف VL14 للأبقار الجافة (−60 يوماً)"
                    if is_ar else
                    "inclusion obligatoire de VL14 pour vaches taries (−60 j)"
                )
            else:
                reasons.append(
                    "زيادة لموازنة المادة الجافة والطاقة/البروتين"
                    if is_ar else
                    "augmenté pour équilibrer la MS et les apports"
                )
        elif delta_kg < -0.01:
            trimmed = [nut_labels[n] for n in over_before if float(f.get(n) or 0.0) > 0]
            if trimmed:
                reasons.append(
                    f"خفض لتقليص فائض {', '.join(trimmed)}"
                    if is_ar else
                    f"réduit pour limiter la sur-couverture en {', '.join(trimmed)}"
                )
            else:
                reasons.append(
                    "خفض لتحسين التوازن وتقليل التكلفة"
                    if is_ar else
                    "réduit pour rééquilibrer la ration et le coût"
                )
        if at_cap and max_brut is not None:
            reasons.append(
                f"توقف عند الحد الأقصى المسموح ({max_brut:.2f} كغ)"
                if is_ar else
                f"plafonné à la limite maximale autorisée ({max_brut:.2f} kg)"
            )
        reason_text = (" — ".join(reasons)) if reasons else (
            "تعديل توازني" if is_ar else "ajustement d'équilibre"
        )
        changes.append({
            "id": f.get("id"),
            "name": name,
            "before_kg": before_kg,
            "after_kg": after_kg,
            "delta_kg": delta_kg,
            "at_cap": at_cap,
            "max_kg": round(max_brut, 2) if max_brut is not None else None,
            "reason": reason_text,
        })
        if abs(delta_kg) >= 0.01:
            sign = "+" if delta_kg > 0 else ""
            explanations.append(f"{name}: {before_kg:.2f} → {after_kg:.2f} kg ({sign}{delta_kg:.2f}) — {reason_text}")
        elif at_cap:
            explanations.append(f"{name}: {after_kg:.2f} kg — {reason_text}")

    if unmet and (capped_feeds or ration_cap_hit):
        unmet_lbls = ", ".join(nut_labels[n] for n in unmet)
        explanations.append(
            f"تنبيه الحدود القصوى: بقي عجز في ({unmet_lbls}) لأن الأعلاف المعنية أو سعة الاستيعاب بلغت حدها الأقصى ولن يتم تجاوزها."
            if is_ar else
            f"Limites respectées : un déficit subsiste sur ({unmet_lbls}) car les aliments/la capacité d'ingestion ont atteint leur plafond maximal."
        )

    prop_status = "optimal" if not unmet else "infeasible"
    msg = (
        "تم إعداد مقترح تعديل تلقائي مع احترام جميع الحدود القصوى. يرجى المراجعة والتأكيد قبل التطبيق."
        if is_ar else
        "Proposition d'ajustement calculée dans le strict respect des limites maximales. Confirmez pour appliquer."
    )
    out = {
        "status": prop_status,
        "requires_confirmation": True,
        "applied": False,
        "message": msg,
        "per_feed": [item for item in mix["per_feed"] if item["kg_brut"] > 1e-6],
        "quantities": {str(item["id"]): round(item["kg_brut"], 2) for item in mix["per_feed"] if item["kg_brut"] > 1e-6},
        "totals": totals,
        "total_ms": total_ms,
        "total_brut": mix["total_brut"],
        "cost": mix["cost"],
        "supply_vs_need": svn,
        "coverage_deviations": deviations,
        "unmet_nutrients": unmet,
        "capped_feeds": capped_feeds,
        "ration_cap_hit": ration_cap_hit,
        "changes": changes,
        "explanations": explanations,
        "dry_mandatory_vl14": ctx["dry_mandatory"],
    }
    if phase_rules:
        out["phase_targets"] = phase_bounds
        out["phase_checks"] = p_checks
    return out


# ================================================================ ALERTES (tableau de bord + notifications)
# id, titre, type d'animal, libellé d'alerte interne, gravité, couleur
ALERT_CATEGORIES = [
    {"id": "ia", "title": "Alerte insémination", "kind": "cow", "alert": "ALERTE INSÉMINATION", "severity": "danger", "color": "#d64545"},
    {"id": "ia_repeat", "title": "4+ inséminations sans gestation", "kind": "cow", "alert": "ALERTE 4 INSÉMINATIONS", "severity": "danger", "color": "#d64545"},
    {"id": "dg", "title": "À diagnostiquer (vaches)", "kind": "cow", "alert": "À DIAGNOSTIQUER", "severity": "warning", "color": "#e08a1e"},
    {"id": "dry", "title": "Tarissement proche", "kind": "cow", "alert": "TARISSEMENT", "severity": "warning", "color": "#e08a1e"},
    {"id": "calving", "title": "Vêlage proche", "kind": "cow", "alert": "VÊLAGE PROCHE", "severity": "danger", "color": "#d64545"},
    {"id": "heifer_ia_repeat", "title": "Génisses : 4+ inséminations sans gestation", "kind": "heifer", "alert": "ALERTE 4 INSÉMINATIONS", "severity": "danger", "color": "#d64545"},
    {"id": "heifer_dg", "title": "Génisses à diagnostiquer", "kind": "heifer", "alert": "À DIAGNOSTIQUER", "severity": "warning", "color": "#e08a1e"},
    {"id": "heifer_calving", "title": "Génisses : vêlage proche", "kind": "heifer", "alert": "VÊLAGE PROCHE", "severity": "danger", "color": "#d64545"},
    {"id": "weaning", "title": "Sevrage proche (veaux)", "kind": "calf", "alert": "SEVRAGE PROCHE", "severity": "info", "color": "#2f7fc1"},
    {"id": "withdrawal", "title": "Lait à écarter", "kind": "health", "alert": "RETRAIT LAIT", "severity": "danger", "color": "#d64545"},
    {"id": "campaign", "title": "Campagnes sanitaires à venir", "kind": "campaign", "alert": "CAMPAGNE SANITAIRE", "severity": "info", "color": "#2f7fc1"},
    {"id": "return_heat", "title": "Retour en chaleur à vérifier", "kind": "reproduction", "alert": "RETOUR EN CHALEUR", "severity": "warning", "color": "#e08a1e"},
    {"id": "abortion", "title": "Avortement suspecté", "kind": "reproduction", "alert": "AVORTEMENT SUSPECTÉ", "severity": "danger", "color": "#d64545"},
    {"id": "milk_drop", "title": "Baisse soudaine de lait", "kind": "milk", "alert": "BAISSE DE LAIT", "severity": "warning", "color": "#e08a1e"},
    {"id": "tasks_due", "title": "Tâches à faire aujourd'hui", "kind": "task", "alert": "TÂCHE À FAIRE", "severity": "info", "color": "#2f7fc1"},
]
CAT_BY_ID = {c["id"]: c for c in ALERT_CATEGORIES}
_CAT_LOOKUP = {(c["kind"], c["alert"]): c for c in ALERT_CATEGORIES}


def _ia_dates(row, n):
    return [d for d in (_d(row, f"ia{i}") for i in range(1, n + 1)) if d]


def _when(days, verb="dans"):
    if days is None:
        return ""
    return f"{verb} {days} j" if days >= 0 else f"en retard de {-days} j"


def alert_entries(cows, heifers, calves, today, cfg, health_events=None, campaigns=None,
                  reproduction_events=None, cow_milk=None, tasks=None) -> list[dict]:
    """Toutes les alertes actives : une entrée par (animal, alerte), avec une clé stable.

    La clé contient la date « ancre » de l'alerte (vêlage, dernière IA, date prévue...) : une même alerte
    n'est notifiée qu'une seule fois, mais elle est renotifiée si la situation change (nouvelle IA, nouveau vêlage).
    """
    out = []

    def push(cat, number, anchor, message):
        out.append({"key": f"{cat['id']}:{number}:{anchor.isoformat() if anchor else 'x'}", "category": cat["id"],
                    "severity": cat["severity"], "number": number,
                    "title": f"{cat['title']} — {number}", "message": message})

    for c in cows:
        st = cow_status(c, today, cfg)
        n = c["number"]
        for a in st["alerts"]:
            cat = _CAT_LOOKUP[("cow", a)]
            if a == "ALERTE INSÉMINATION":
                push(cat, n, _d(c, "last_calving"), f"Vache {n} : {st['days_since_calving']} jours après vêlage, sans chaleur ni insémination.")
            elif a == "À DIAGNOSTIQUER":
                last = _cow_last_ia(c)
                push(cat, n, last, f"Vache {n} : dernière IA le {fmt_date(last)} ({(today - last).days} j) — diagnostic de gestation à faire.")
            elif a == "TARISSEMENT":
                push(cat, n, st["exp_dry"], f"Vache {n} : tarissement prévu le {fmt_date(st['exp_dry'])} ({_when(st['days_to_dry'])}).")
            elif a == "VÊLAGE PROCHE":
                push(cat, n, st["exp_calving"], f"Vache {n} : vêlage prévu le {fmt_date(st['exp_calving'])} ({_when(st['days_to_calving'])}).")
            elif a == "ALERTE 4 INSÉMINATIONS":
                last = _cow_last_ia(c)
                push(cat, n, last, f"Vache {n} : {st['n_ia']} inséminations sans gestation — consulter le vétérinaire ou changer la paillette.")
    for h in heifers:
        st = heifer_status(h, today, cfg)
        n = h["number"]
        h_ias = list(h.get("_cycle_ia_dates") or []) or _ia_dates(h, 5)
        for a in st["alerts"]:
            cat = _CAT_LOOKUP[("heifer", a)]
            if a == "À DIAGNOSTIQUER":
                last = max(h_ias)
                push(cat, n, last, f"Génisse {n} : dernière IA le {fmt_date(last)} ({(today - last).days} j) — diagnostic à faire.")
            elif a == "ALERTE 4 INSÉMINATIONS":
                last = max(h_ias, default=None)
                push(cat, n, last, f"Génisse {n} : {st['n_ia']} inséminations sans gestation — consulter le vétérinaire ou changer la paillette.")
            else:
                push(cat, n, st["exp_calving"], f"Génisse {n} : vêlage prévu le {fmt_date(st['exp_calving'])} ({_when((st['exp_calving'] - today).days)}).")
    for v in calves:
        st = calf_status(v, today, cfg)
        for a in st["alerts"]:
            push(_CAT_LOOKUP[("calf", a)], v["number"], st["weaning_date"],
                 f"Veau {v['number']} : sevrage prévu le {fmt_date(st['weaning_date'])} ({_when(st['days_to_weaning'])}).")
    for event in health_events or []:
        start, end = _d(event, "event_date"), _d(event, "withdrawal_until")
        if not start or not end or not (start <= today <= end):
            continue
        cat = CAT_BY_ID["withdrawal"]
        number = event.get("animal_number") or f"{event['animal_type']} #{event['animal_id']}"
        push(cat, number, end,
             f"Lait de {number} à écarter jusqu'au {fmt_date(end)} (événement du {fmt_date(start)}).")
        out[-1]["key"] = f"withdrawal:{event['id']}:{end.isoformat()}"
    for campaign in campaigns or []:
        day = _d(campaign, "campaign_date")
        if not day or not (today <= day <= today + timedelta(days=30)):
            continue
        cat = CAT_BY_ID["campaign"]
        push(cat, campaign["title"], day,
             f"{campaign.get('campaign_type', 'Campagne')} : {campaign['title']} le {fmt_date(day)} ({_when((day - today).days)}).")
        out[-1]["key"] = f"campaign:{campaign['id']}:{day.isoformat()}"
    animal_numbers = {
        (kind, animal["id"]): animal["number"]
        for kind, animals in (("cow", cows), ("heifer", heifers))
        for animal in animals if animal.get("id") is not None
    }
    breeding = [event for event in reproduction_events or [] if event.get("event_type") == "insemination"]
    heat_dates = [event for event in reproduction_events or [] if event.get("event_type") == "heat"]
    for ia in breeding:
        ia_day = _d(ia, "event_date")
        if not ia_day:
            continue
        pending = [heat for heat in heat_dates if heat.get("animal_type") == ia.get("animal_type")
                   and heat.get("animal_id") == ia.get("animal_id")
                   and (heat_day := _d(heat, "event_date")) is not None
                   and ia_day < heat_day <= today]
        confirmed = any(event.get("animal_type") == ia.get("animal_type")
                        and event.get("animal_id") == ia.get("animal_id")
                        and event.get("event_type") == "pregnancy_check"
                        and (check_day := _d(event, "event_date")) is not None
                        and check_day >= ia_day
                        and pregnancy_result_positive(event.get("result"))
                        for event in reproduction_events or [])
        abortion = any(event.get("animal_type") == ia.get("animal_type")
                       and event.get("animal_id") == ia.get("animal_id")
                       and event.get("event_type") == "abortion"
                       and (abortion_day := _d(event, "event_date")) is not None
                       and abortion_day >= ia_day
                       for event in reproduction_events or [])
        if pending or confirmed or abortion or not (18 <= (today - ia_day).days <= 24):
            continue
        number = animal_numbers.get((ia.get("animal_type"), ia.get("animal_id")), str(ia["animal_id"]))
        cat = CAT_BY_ID["return_heat"]
        push(cat, number, ia_day, f"Vache {number} : surveiller un retour en chaleur environ 21 jours après l'IA.")
        out[-1]["key"] = f"return_heat:{ia['animal_type']}:{ia['animal_id']}:{ia_day.isoformat()}"
    grouped_milk = {}
    for point in cow_milk or []:
        grouped_milk.setdefault(point["cow_number"], []).append(point)
    for number, readings in grouped_milk.items():
        readings.sort(key=lambda row: row["day"])
        if len(readings) < 2:
            continue
        previous, latest = readings[-2:]
        previous_day, latest_day = _d(previous, "day"), _d(latest, "day")
        old, new = float(previous["liters"]), float(latest["liters"])
        if not previous_day or not latest_day or not 1 <= (latest_day - previous_day).days <= 3 or old <= 0:
            continue
        drop = (old - new) / old
        if new >= old or drop < 0.25 or not 0 <= (today - latest_day).days <= 2:
            continue
        cat = CAT_BY_ID["milk_drop"]
        push(cat, number, latest_day,
             f"Vache {number} : production passée de {old:g} à {new:g} L ({drop:.0%} de baisse).")
        out[-1]["key"] = f"milk_drop:{number}:{latest_day.isoformat()}"
    for event in reproduction_events or []:
        if event.get("event_type") != "abortion":
            continue
        cat = CAT_BY_ID["abortion"]
        event_day = _d(event, "event_date")
        if not event_day:
            continue
        number = animal_numbers.get((event.get("animal_type"), event.get("animal_id")),
                                    str(event.get("animal_id", "")))
        push(cat, number, event_day, f"{number} : avortement suspecté le {fmt_date(event_day)}.")
        out[-1]["key"] = f"abortion:{event.get('animal_type')}:{event.get('animal_id')}:{event.get('id', event_day)}"
    for task in tasks or []:
        if task.get("completed") or not _d(task, "due_date") or _d(task, "due_date") > today:
            continue
        cat = CAT_BY_ID["tasks_due"]
        push(cat, task.get("title", "Tâche"), _d(task, "due_date"),
             f"Tâche en retard ou à faire aujourd'hui : {task['title']} ({fmt_date(_d(task, 'due_date'))}).")
        out[-1]["key"] = f"task:{task['id']}:{task['due_date']}"
    return out


def alert_table(cat_id, cows, heifers, calves, today, cfg, health_events=None, campaigns=None,
                reproduction_events=None, cow_milk=None, tasks=None):
    """(en-têtes, lignes) des animaux concernés par une catégorie d'alerte, triés par urgence."""
    cat = CAT_BY_ID[cat_id]
    rows = []                                  # (tri, [colonnes])
    if cat["kind"] == "health":
        heads = ["Animal", "Type d'événement", "Début", "Fin du retrait lait"]
        for event in health_events or []:
            start, end = _d(event, "event_date"), _d(event, "withdrawal_until")
            if start and end and start <= today <= end:
                number = event.get("animal_number") or f"{event['animal_type']} #{event['animal_id']}"
                rows.append(((end - today).days, [number, event["event_type"], fmt_date(start), fmt_date(end)]))
    elif cat["kind"] == "campaign":
        heads = ["Campagne", "Type", "Date", "Détails"]
        for campaign in campaigns or []:
            day = _d(campaign, "campaign_date")
            if day and today <= day <= today + timedelta(days=30):
                rows.append(((day - today).days, [campaign["title"], campaign["campaign_type"],
                                                  fmt_date(day), campaign.get("details") or ""]))
    elif cat["kind"] in {"reproduction", "milk", "task"}:
        heads = ["Animal / tâche", "Alerte"]
        for entry in alert_entries(cows, heifers, calves, today, cfg, health_events, campaigns,
                                   reproduction_events, cow_milk, tasks):
            if entry["category"] == cat_id:
                rows.append((entry["key"], [entry["number"], entry["message"]]))
    elif cat["kind"] == "cow":
        heads = {"ia": ["N° vache", "Race", "Dernier vêlage", "Jours depuis vêlage"],
                 "ia_repeat": ["N° vache", "Race", "Dernière IA", "Nb IA", "Action recommandée"],
                 "dg": ["N° vache", "Race", "Dernière IA", "Jours depuis l'IA", "Nb IA"],
                 "dry": ["N° vache", "Race", "IA fécondante", "Vêlage prévu", "Tarissement prévu", "Échéance"],
                 "calving": ["N° vache", "Race", "IA fécondante", "Vêlage prévu", "Échéance"]}[cat_id]
        for c in cows:
            st = cow_status(c, today, cfg)
            if cat["alert"] not in st["alerts"]:
                continue
            n, race = c["number"], c.get("race") or ""
            if cat_id == "ia":
                rows.append((-st["days_since_calving"], [n, race, fmt_date(c.get("last_calving")), str(st["days_since_calving"])]))
            elif cat_id == "ia_repeat":
                last = _cow_last_ia(c)
                rows.append((-st["n_ia"], [n, race, fmt_date(last), str(st["n_ia"]), "Consulter le vétérinaire ou changer la paillette"]))
            elif cat_id == "dg":
                last = _cow_last_ia(c)
                rows.append((-(today - last).days, [n, race, fmt_date(last), str((today - last).days), str(st["n_ia"])]))
            elif cat_id == "dry":
                rows.append((st["days_to_dry"], [n, race, fmt_date(c.get("iaf")), fmt_date(st["exp_calving"]), fmt_date(st["exp_dry"]), _when(st["days_to_dry"])]))
            else:
                rows.append((st["days_to_calving"], [n, race, fmt_date(c.get("iaf")), fmt_date(st["exp_calving"]), _when(st["days_to_calving"])]))
    elif cat["kind"] == "heifer":
        heads = (["N° génisse", "Dernière IA", "Jours depuis l'IA", "Nb IA"] if cat_id == "heifer_dg"
                 else ["N° génisse", "Dernière IA", "Nb IA", "Action recommandée"] if cat_id == "heifer_ia_repeat"
                 else ["N° génisse", "IA fécondante", "Vêlage prévu", "Échéance"])
        for h in heifers:
            st = heifer_status(h, today, cfg)
            if cat["alert"] not in st["alerts"]:
                continue
            h_ias = list(h.get("_cycle_ia_dates") or []) or _ia_dates(h, 5)
            if cat_id == "heifer_dg":
                last = max(h_ias)
                rows.append((-(today - last).days, [h["number"], fmt_date(last), str((today - last).days), str(st["n_ia"])]))
            elif cat_id == "heifer_ia_repeat":
                last = max(h_ias, default=None)
                rows.append((-st["n_ia"], [h["number"], fmt_date(last), str(st["n_ia"]), "Consulter le vétérinaire ou changer la paillette"]))
            else:
                d = (st["exp_calving"] - today).days
                rows.append((d, [h["number"], fmt_date(h.get("iaf")), fmt_date(st["exp_calving"]), _when(d)]))
    else:
        heads = ["N° veau", "Sexe", "N° mère", "Naissance", "Sevrage prévu", "Échéance"]
        for v in calves:
            st = calf_status(v, today, cfg)
            if cat["alert"] in st["alerts"]:
                rows.append((st["days_to_weaning"], [v["number"], v.get("sex") or "", v.get("mother") or "",
                                                     fmt_date(v.get("birth")), fmt_date(st["weaning_date"]), _when(st["days_to_weaning"])]))
    rows.sort(key=lambda t: t[0])
    return heads, [r for _, r in rows]


# ================================================================ fiche vache : historique + lait
def cow_history(cow: dict, today: date, cfg: dict, events: list[dict] | None = None) -> list[dict]:
    """Chronologie des événements d'une vache (réels + prévisions), du plus ancien au plus récent."""
    ev = []

    def add(d, label, kind, forecast=False):
        if d:
            ev.append({"date": d, "label": label, "kind": kind, "forecast": forecast})

    if events is None:
        iaf = _d(cow, "iaf")
        add(_d(cow, "prev_calving"), "Vêlage précédent", "calving")
        add(_d(cow, "last_calving"), "Dernier vêlage", "calving")
        add(_d(cow, "heat1"), "1re chaleur", "heat")
        iaf_used = False
        for i, k in enumerate(IA_KEYS, 1):
            d = _d(cow, k)
            if d and iaf and d == iaf and not iaf_used:
                add(d, f"IA / SN n°{i} — fécondante (gestation)", "pregnant")
                iaf_used = True
            else:
                add(d, f"IA / SN n°{i}", "ia")
        if iaf and not iaf_used:
            add(iaf, "IA fécondante (gestation)", "pregnant")
        dry = _d(cow, "dry_date")
        add(dry, "Tarissement", "dry")
    else:
        fertile_dates = {
            _d(event, "event_date") for event in events
            if event.get("event_type") == "insemination" and event.get("legacy_field") == "iaf"
        }
        displayed_fertile_date = None
        event_labels = {
            "calving": ("Vêlage", "calving"),
            "heat": ("Chaleur", "heat"),
            "insemination": ("Insémination", "ia"),
            "pregnancy_check": ("Diagnostic de gestation", "pregnant"),
            "disease": ("Maladie", "health"),
            "treatment": ("Traitement", "health"),
            "vet_visit": ("Visite vétérinaire", "health"),
            "vaccination": ("Vaccination", "health"),
            "mastitis": ("Mammite", "health"),
            "somatic_cell_count": ("Cellules somatiques", "health"),
            "dry_off": ("Tarissement", "dry"),
            "weighing": ("Pesée", "weighing"),
            "culling": ("Réforme", "culling"),
            "birth": ("Naissance", "calving"),
        }
        for event in events:
            d = _d(event, "event_date")
            event_type = event.get("event_type")
            field = event.get("legacy_field")
            label, kind = event_labels.get(event_type, (event_type or "Événement", "event"))
            if field == "prev_calving":
                label = "Vêlage précédent"
            elif field == "last_calving":
                label = "Dernier vêlage"
            elif field == "heat1":
                label = "1re chaleur"
            elif field and field.startswith("ia") and field[2:].isdigit():
                label = f"IA / SN n°{field[2:]}"
                if d in fertile_dates and displayed_fertile_date != d:
                    label += " — fécondante (gestation)"
                    kind = "pregnant"
                    displayed_fertile_date = d
            elif field == "iaf":
                if d in fertile_dates and any(
                    other.get("event_type") == "insemination"
                    and other.get("legacy_field") != "iaf"
                    and _d(other, "event_date") == d for other in events
                ):
                    continue
                label, kind = "IA fécondante (gestation)", "pregnant"
            elif field == "dry_date":
                label = "Tarissement"
            details = event.get("details")
            if details:
                label = f"{label} — {details}"
            cell_count = event.get("somatic_cell_count")
            if cell_count is not None:
                label = f"{label} — {cell_count:g} cellules/ml"
            add(d, label, kind)
    st = cow_status(cow, today, cfg)
    has_dry_event = (_d(cow, "dry_date") if events is None else
                     any(event.get("event_type") == "dry_off" for event in events))
    if not has_dry_event:
        add(st["exp_dry"], "Tarissement prévu", "dry", True)
    add(st["exp_calving"], "Vêlage prévu", "calving", True)
    ev.sort(key=lambda e: e["date"])
    return ev


def cow_milk_stats(records: list[dict], today: date) -> dict:
    """Statistiques du lait individuel à partir des relevés (table cow_milk)."""
    pts = sorted(((_d(r, "day"), float(r["liters"])) for r in records if _d(r, "day")), key=lambda t: t[0])
    if not pts:
        return {"n": 0, "avg": None, "avg7": None, "avg30": None, "best": None, "last": None, "series": []}

    def window(days):
        v = [l for d, l in pts if 0 <= (today - d).days < days]
        return round(mean(v), 1) if v else None
    return {"n": len(pts), "avg": round(mean(l for _, l in pts), 1), "avg7": window(7), "avg30": window(30),
            "best": max(l for _, l in pts), "last": pts[-1], "series": pts}


def cow_lactation_projection(records: list[dict], calving_date, today: date) -> dict:
    calving = parse_date(calving_date)
    if not calving:
        return {"days_in_milk": None, "peak": None, "projected_305": None, "curve": []}
    points = sorted(
        ((_d(row, "day"), float(row["liters"])) for row in records if _d(row, "day")
         and calving <= _d(row, "day") <= today),
        key=lambda point: point[0])
    if not points:
        return {"days_in_milk": (today - calving).days + 1, "peak": None, "projected_305": None, "curve": []}
    days_in_milk = (today - calving).days + 1
    observed_days = min(days_in_milk, 305)
    total = sum(liters for _, liters in points)
    projected = round(total / len(points) * min(305, max(observed_days, 1)), 1)
    curve = [((day - calving).days + 1, liters) for day, liters in points]
    return {"days_in_milk": days_in_milk, "peak": max(liters for _, liters in points),
            "projected_305": projected, "curve": curve}


def herd_recent_avg(rows: list[dict], today: date, days: int = 30):
    """Moyenne L/vache/jour du troupeau sur les derniers jours saisis (feuille lait)."""
    vals = []
    for r in rows:
        d = _d(r, "day")
        v = milk_per_animal(r)
        if d and v is not None and 0 <= (today - d).days < days:
            vals.append(v)
    return round(mean(vals), 1) if vals else None


# ================================================================ données des graphiques
def milk_series(rows: list[dict], n: int = 30) -> list[tuple]:
    """Les n derniers jours de lait livré : [(date, litres)]"""
    pts = sorted(((d, float(r["delivered"])) for r in rows if (d := _d(r, "day")) and r.get("delivered") not in (None, "")),
                 key=lambda t: t[0])
    return pts[-n:]


def milk_trends(rows: list[dict]) -> dict:
    """Agrège la production laitière du troupeau par jour, semaine ISO et mois."""
    by_day: dict[date, dict] = {}
    for r in rows:
        d = _d(r, "day")
        if d is None:
            continue
        if not any(r.get(k) not in (None, "") for k in ("delivered", "calves_milk", "self_milk")):
            continue
        dl = float(r.get("delivered") or 0.0)
        cv = float(r.get("calves_milk") or 0.0)
        sf = float(r.get("self_milk") or 0.0)
        lact = float(r.get("lactating") or 0.0)
        b = by_day.setdefault(d, {"delivered": 0.0, "calves_milk": 0.0, "self_milk": 0.0, "lact_vals": []})
        b["delivered"] += dl
        b["calves_milk"] += cv
        b["self_milk"] += sf
        if lact > 0:
            b["lact_vals"].append(lact)

    daily = []
    weekly_map: dict[tuple[int, int], dict] = {}
    monthly_map: dict[tuple[int, int], dict] = {}

    for d in sorted(by_day):
        b = by_day[d]
        dl = round(b["delivered"], 1)
        cv = round(b["calves_milk"], 1)
        sf = round(b["self_milk"], 1)
        tot = round(b["delivered"] + b["calves_milk"] + b["self_milk"], 1)
        lact = round(mean(b["lact_vals"]), 1) if b["lact_vals"] else None
        per_cow = round((b["delivered"] + b["calves_milk"] + b["self_milk"]) / lact, 2) if lact and lact > 0 else None
        iso_d = d.isoformat()
        daily.append({
            "key": iso_d,
            "start": iso_d,
            "end": iso_d,
            "days": 1,
            "delivered": dl,
            "calves_milk": cv,
            "self_milk": sf,
            "total": tot,
            "avg_daily_total": tot,
            "lactating": lact,
            "per_cow": per_cow,
        })

        iso = d.isocalendar()
        wk_key = (iso[0], iso[1])
        wb = weekly_map.setdefault(wk_key, {
            "days": 0, "delivered": 0.0, "calves_milk": 0.0, "self_milk": 0.0,
            "total_with_lact": 0.0, "lact_sum": 0.0, "lact_vals": [],
        })
        wb["days"] += 1
        wb["delivered"] += b["delivered"]
        wb["calves_milk"] += b["calves_milk"]
        wb["self_milk"] += b["self_milk"]
        if lact and lact > 0:
            wb["total_with_lact"] += (b["delivered"] + b["calves_milk"] + b["self_milk"])
            wb["lact_sum"] += lact
            wb["lact_vals"].append(lact)

        mo_key = (d.year, d.month)
        mb = monthly_map.setdefault(mo_key, {
            "days": 0, "delivered": 0.0, "calves_milk": 0.0, "self_milk": 0.0,
            "total_with_lact": 0.0, "lact_sum": 0.0, "lact_vals": [],
        })
        mb["days"] += 1
        mb["delivered"] += b["delivered"]
        mb["calves_milk"] += b["calves_milk"]
        mb["self_milk"] += b["self_milk"]
        if lact and lact > 0:
            mb["total_with_lact"] += (b["delivered"] + b["calves_milk"] + b["self_milk"])
            mb["lact_sum"] += lact
            mb["lact_vals"].append(lact)

    weekly = []
    for (yr, wk) in sorted(weekly_map):
        wb = weekly_map[(yr, wk)]
        dl = round(wb["delivered"], 1)
        cv = round(wb["calves_milk"], 1)
        sf = round(wb["self_milk"], 1)
        tot = round(wb["delivered"] + wb["calves_milk"] + wb["self_milk"], 1)
        w_start = date.fromisocalendar(yr, wk, 1)
        w_end = w_start + timedelta(days=6)
        lact = round(mean(wb["lact_vals"]), 1) if wb["lact_vals"] else None
        per_cow = round(wb["total_with_lact"] / wb["lact_sum"], 2) if wb["lact_sum"] > 0 else None
        weekly.append({
            "key": f"{yr}-W{wk:02d}",
            "year": yr,
            "week": wk,
            "start": w_start.isoformat(),
            "end": w_end.isoformat(),
            "days": wb["days"],
            "delivered": dl,
            "calves_milk": cv,
            "self_milk": sf,
            "total": tot,
            "avg_daily_total": round(tot / wb["days"], 1) if wb["days"] else 0.0,
            "lactating": lact,
            "per_cow": per_cow,
        })

    monthly = []
    for (yr, mo) in sorted(monthly_map):
        mb = monthly_map[(yr, mo)]
        dl = round(mb["delivered"], 1)
        cv = round(mb["calves_milk"], 1)
        sf = round(mb["self_milk"], 1)
        tot = round(mb["delivered"] + mb["calves_milk"] + mb["self_milk"], 1)
        m_start = date(yr, mo, 1)
        m_end = date(yr, mo, calendar.monthrange(yr, mo)[1])
        lact = round(mean(mb["lact_vals"]), 1) if mb["lact_vals"] else None
        per_cow = round(mb["total_with_lact"] / mb["lact_sum"], 2) if mb["lact_sum"] > 0 else None
        monthly.append({
            "key": f"{yr}-{mo:02d}",
            "year": yr,
            "month": mo,
            "start": m_start.isoformat(),
            "end": m_end.isoformat(),
            "days": mb["days"],
            "delivered": dl,
            "calves_milk": cv,
            "self_milk": sf,
            "total": tot,
            "avg_daily_total": round(tot / mb["days"], 1) if mb["days"] else 0.0,
            "lactating": lact,
            "per_cow": per_cow,
        })

    return {"daily": daily, "weekly": weekly, "monthly": monthly}


def upcoming_calvings(cows, heifers, today, cfg, months: int = 6) -> list[dict]:
    """Vêlages prévus par mois (vaches / génisses) sur les prochains mois ; les retards comptent dans le mois courant."""
    buckets = []
    y, m = today.year, today.month
    for _ in range(months):
        buckets.append({"y": y, "m": m, "label": f"{MONTHS[m - 1][:3]} {str(y)[2:]}", "cows": 0, "heifers": 0})
        m += 1
        if m == 13:
            y, m = y + 1, 1

    def put(d, key):
        if d is None:
            return
        for b in buckets:
            if (b["y"], b["m"]) == (d.year, d.month) or (d < today and (b["y"], b["m"]) == (today.year, today.month)):
                b[key] += 1
                return
    for c in cows:
        put(cow_status(c, today, cfg)["exp_calving"], "cows")
    for h in heifers:
        put(heifer_status(h, today, cfg)["exp_calving"], "heifers")
    return buckets
