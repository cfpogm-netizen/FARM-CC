"""Optimisation de ration, évaluation manuelle et suggestions d’ajustement."""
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

from .herd import DEFAULT_SETTINGS
from .ration_lp import (
    NUTRIENTS, NUTRIENT_NAMES, _NUTRIENT_LABELS_AR, _NUTRIENT_LABELS_FR,
    feed_row_calc, group_nutrient_needs, ration_totals, _is_ration_candidate,
    linprog_solve, is_vl14_feed, is_precalving_dry_group,
    feed_max_kg_brut, feed_max_kg_dm, feed_min_kg_dm,
    _feed_display_name, _classify_supply_vs_need,
)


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
