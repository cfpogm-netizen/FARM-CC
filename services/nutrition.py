"""Nutrition requirement helpers for the herd model."""
from __future__ import annotations

from math import pow

from backend.core.logic import (
    DEFAULT_SETTINGS,
    evaluate_manual_ration as _legacy_evaluate_manual_ration,
    feed_max_kg_dm as _feed_max_kg_dm,
    group_nutrient_needs as _legacy_group_needs,
    linprog_solve as _linprog_solve,
    optimize_ration as _legacy_optimize_ration,
    ration_totals as _legacy_ration_totals,
    suggest_ration_adjustment as _legacy_suggest_ration_adjustment,
)

PHYSIOLOGICAL_STATES = {
    "early_lactation": {
        "body_weight_kg": 650,
        "milk_kg": 30,
        "fat_pct": 4.0,
        "protein_pct": 3.2,
        "gestation_days": 0,
    },
    "mid_lactation": {
        "body_weight_kg": 650,
        "milk_kg": 20,
        "fat_pct": 3.8,
        "protein_pct": 3.1,
        "gestation_days": 60,
    },
    "late_lactation": {
        "body_weight_kg": 650,
        "milk_kg": 10,
        "fat_pct": 3.8,
        "protein_pct": 3.2,
        "gestation_days": 150,
    },
    "dry_period": {
        "body_weight_kg": 650,
        "milk_kg": 0,
        "fat_pct": 0,
        "protein_pct": 0,
        "gestation_days": 210,
    },
}


def _apply_state_defaults(physio_state, bw, milk_kg, fat_pct, protein_pct, gestation_days):
    state = str(physio_state or "early_lactation").lower().replace(" ", "_")
    defaults = PHYSIOLOGICAL_STATES.get(state, PHYSIOLOGICAL_STATES["early_lactation"])
    weight = float(bw if bw is not None else defaults["body_weight_kg"])
    milk = float(milk_kg if milk_kg is not None else defaults["milk_kg"])
    fat = float(fat_pct if fat_pct is not None else defaults["fat_pct"])
    protein = float(protein_pct if protein_pct is not None else defaults["protein_pct"])
    gestation = int(gestation_days if gestation_days is not None else defaults["gestation_days"])
    return weight, milk, fat, protein, gestation


NUTRIENT_KEYS = ("ufl", "pdin", "pdie", "ca", "p", "mg")

#: Catégories d'aliments pour le calcul de ration par phase.
#: Ce ne sont PAS de nouvelles tables ni de nouveaux aliments : elles classent les
#: aliments existants de ``feeds`` (colonne ``category``). Les valeurs par défaut
#: ci-dessous ne servent qu'à classer la liste des fourrages déjà livrée avec l'app.
FEED_CATEGORIES = ("concentrate", "hay", "forage")
FEED_CATEGORY_BY_FODDER_IDX = {
    4: "concentrate",   # Aliment VL 22%
    5: "concentrate",   # Drêche
    6: "concentrate",   # Maïs floconné
    7: "concentrate",   # Soja
    8: "concentrate",   # Mélasse
    11: "concentrate",  # Son de blé
    12: "concentrate",  # Aliment VL 18%
    13: "concentrate",  # Aliment VL 16%
    14: "concentrate",  # Aliment VL 14%
    10: "hay",          # Luzerne foin
    0: "forage",        # Ensilage Méteil
    1: "forage",        # Luzerne enrubannée
    2: "forage",        # Paille
    3: "forage",        # Ensilage maïs
    15: "forage",       # Autres
}

#: Default reference parameters. Override any subset with ``reference=`` so values loaded
#: from the ``inra_requirements`` table can be used without changing the formulas.
DEFAULT_REFERENCE = {
    "maintenance": {"ufl": 5.2, "pdin": 375.0, "pdie": 375.0, "ca": 40.0, "p": 30.0, "mg": 10.0},
    "per_litre": {"ufl": 0.44, "pdin": 48.0, "pdie": 48.0, "ca": 3.5, "p": 1.7, "mg": 0.20},
    "gestation": {"ufl": 1.5, "pdin": 75.0, "pdie": 60.0, "ca": 8.0, "p": 5.0, "mg": 2.0},
    "intake_per_100kg_bw": {
        "early_lactation": 2.3, "mid_lactation": 2.1, "late_lactation": 2.0, "dry_period": 2.2,
    },
    "intake_per_litre": {
        "early_lactation": 0.45, "mid_lactation": 0.35, "late_lactation": 0.25, "dry_period": 0.0,
    },
}

#: Reference keys whose maintenance part scales with metabolic weight (BW/600 kg)^0.75.
_METABOLIC_MAINTENANCE = ("ufl", "pdin", "pdie")

#: Paramètres de croissance (valeur indicative INRA, à valider avec l'agronome).
#: Coefficient par kg de gain quotidien + minimum de fibres (CB) de la ration.
DEFAULT_GROWTH = {
    "ufl_per_kg_gain": 2.8,
    "pdin_per_kg_gain": 45.0,
    "pdie_per_kg_gain": 40.0,
    "p_per_kg_gain": 1.0,
    "ca_per_kg_gain": 8.0,
    "mg_per_kg_gain": 0.8,
}


def growth_requirement(category, weight_kg, gmq_g_day, reference=None):
    """Besoins journaliers d'un veau/génisse (C1-C6) : entretien + coût du gain.

    Le gain quotidien est ``gmq_g_day`` (g/j). Les coefficients de croissance sont
    pris dans ``reference["growth"]`` (table ``inra_requirements``) ; l'entretien
    reprend les coefficients de maintenance de la référence.
    """
    weight = float(weight_kg or 0.0)
    gain_kg = max(float(gmq_g_day or 0.0), 0.0) / 1000.0
    ref = reference_values(reference)
    growth = {**DEFAULT_GROWTH, **((ref or {}).get("growth") or {})}
    metabolic = pow(max(weight, 1.0) / 600.0, 0.75)
    ratio = max(weight, 1.0) / 600.0
    result = {}
    for nutrient in NUTRIENT_KEYS:
        maintenance = float(ref["maintenance"][nutrient])
        scale = metabolic if nutrient in _METABOLIC_MAINTENANCE else ratio
        result[nutrient] = maintenance * scale + float(growth[f"{nutrient}_per_kg_gain"]) * gain_kg
    result.update({
        "category": str(category or "").upper(),
        "weight_kg": weight,
        "gain_kg_day": round(gain_kg, 4),
        "intake_min_kg_dm": round(max(weight * 0.03, 0.5), 2),
        "intake_max_kg_dm": round(max(weight * 0.045, 1.0), 2),
    })
    return {key: (round(value, 2) if isinstance(value, float) else value) for key, value in result.items()}


def max_milk_limits(totals, needs, total_dm_kg, intake_capacity_kg,
                    physio_state="early_lactation", reference=None):
    """Lait maximum autorisé par l'énergie, la protéine et la capacité d'ingestion.

    Le plus faible des trois est le facteur limitant de la ration. ``totals`` et
    ``needs`` sont en UFL/PDIN/PDIE par jour ; ``intake_capacity_kg`` est en kg MS.
    """
    ref = reference_values(reference)
    per_litre = ref["per_litre"]
    state = str(physio_state or "early_lactation").lower().replace(" ", "_")
    dm_per_litre = float((ref.get("intake_per_litre") or {}).get(state, 0.45))

    def headroom(key):
        litre_need = float(per_litre.get(key, 0.0) or 0.0)
        if litre_need <= 0:
            return None
        supply = float((totals or {}).get(key, 0.0) or 0.0)
        need = float((needs or {}).get(key, 0.0) or 0.0)
        return max(supply - need, 0.0) / litre_need

    by_energy = headroom("ufl")
    by_protein = headroom("pdin")
    capacity = float(intake_capacity_kg or 0.0)
    by_capacity = (
        max(capacity - float(total_dm_kg or 0.0), 0.0) / dm_per_litre
        if (capacity > 0 and dm_per_litre > 0)
        else None
    )

    limits = {
        "by_energy": round(by_energy, 1) if by_energy is not None else None,
        "by_protein": round(by_protein, 1) if by_protein is not None else None,
        "by_capacity": round(by_capacity, 1) if by_capacity is not None else None,
    }
    present = [(key, value) for key, value in limits.items() if value is not None]
    limiting = None
    if present:
        limiting = min(present, key=lambda item: item[1])[0]
    limits["limiting"] = limiting
    limits["max_milk_l_day"] = round(min(value for _, value in present), 1) if present else None
    return limits


def ration_report(feeds, group, cfg=None, reference=None):
    """Rapport de ration : kg par aliment, totaux, couverture, lait max et coût/vache/jour.

    Enveloppe le moteur d'optimisation existant et ajoute ``milk_limits`` (l'énergie,
    la protéine et la capacité d'ingestion autorisent chacune un maximum de lait ;
    le plus faible est le facteur limitant).

    La règle de phase effective du groupe (surcharge ``phase_override`` ou
    ``physio_state``) est résolue depuis ``reference`` (table ``inra_requirements``,
    dont les règles modifiables par l'utilisateur) et injectée dans le LP : le
    calcul de l'application suit donc les règles configurées dans Paramètres.
    """
    # Import différé : services.ration_planner importe services.nutrition (cycle).
    from services import ration_planner

    phase_rules = None
    phase = None
    if group is not None:
        phase = ration_planner.phase_for_group(group, reference, cfg)
        if phase is not None:
            merged = ration_planner.normalize_rules(reference, cfg)
            phase_rules = dict(merged["phases"][str(phase)])
            phase_rules["phase"] = phase
            phase_rules["ufl_per_kg_dm_tolerance"] = merged.get("ufl_per_kg_dm_tolerance", 0.05)
    result = optimize_ration(
        feeds, group, cfg,
        phase_rules=phase_rules,
        category_by_fodder_idx=FEED_CATEGORY_BY_FODDER_IDX,
    )
    result = dict(result)
    if phase is not None:
        result["phase"] = phase
        result["phase_state"] = ration_planner.INTAKE_STATE_BY_PHASE.get(phase)
    needs = group_needs(group, cfg)
    physio_state = (group or {}).get("physio_state") or "early_lactation"
    # Le groupe peut imposer une capacité d'ingestion (kg MS) ; sinon on la
    # calcule à partir du poids et de l'objectif laitier du groupe.
    capacity = (group or {}).get("intake_max")
    if not capacity:
        capacity = intake_capacity(
            (group or {}).get("weight"), (group or {}).get("milk_target"),
            physio_state, reference,
        )
    result["milk_limits"] = max_milk_limits(
        result.get("totals") or {}, needs,
        result.get("total_ms") or 0.0, capacity,
        physio_state=physio_state, reference=reference,
    )
    result["cost_per_cow_day"] = round(float(result.get("cost") or 0.0), 3)
    return result


def calf_ration(feeds, category, weight_kg, gmq_g_day, reference=None,
                intake_min=None, intake_max=None):
    """Ration d'élevage (C1-C6) : même moteur LP, besoins de croissance.

    Minimise le coût sous contraintes UFL/PDIN/PDIE/P/Ca/Mg >= besoins de croissance
    et capacité d'ingestion MS. Retourne la même forme que l'optimiseur de vaches.
    """
    needs = growth_requirement(category, weight_kg, gmq_g_day, reference)
    lo = float(intake_min if intake_min is not None else needs["intake_min_kg_dm"])
    hi = float(intake_max if intake_max is not None else needs["intake_max_kg_dm"])
    candidates = [f for f in feeds or [] if float(f.get("qty") or 0) > 0 and float(f.get("ms") or 0) > 0]
    if len(candidates) < 1:
        return {"status": "infeasible", "message": "Aucun aliment disponible.", "per_feed": [],
                "cost": 0.0, "totals": {n: 0.0 for n in ["ufl", "pdin", "pdie", "p", "ca"]},
                "supply_vs_need": {}, "limiting": None, "needs": needs, "milk_limits": None}

    # Les colonnes de la table feeds ne portent pas Mg : on ne contraint que les
    # nutriments réellement disponibles (mg reste dans `needs` pour l'affichage).
    nutrient_names = ["ufl", "pdin", "pdie", "p", "ca"]

    def mix_from_x(x_values):
        totals = {nutrient: 0.0 for nutrient in nutrient_names}
        total_ms = 0.0
        total_cost = 0.0
        per_feed = []
        for idx, feed in enumerate(candidates):
            kg_ms = max(float(x_values[idx]), 0.0)
            ms_pct = float(feed.get("ms") or 0.0)
            kg_brut = kg_ms / (ms_pct / 100.0) if ms_pct > 0 else 0.0
            cost = float(feed.get("price") or 0.0) * kg_brut
            total_cost += cost
            total_ms += kg_ms
            for nutrient in nutrient_names:
                totals[nutrient] += float(feed.get(nutrient) or 0.0) * kg_ms
            per_feed.append({
                "id": feed.get("id"), "name": feed.get("name") or "Aliment",
                "kg_dm": kg_ms, "kg_as_fed": kg_brut, "cost": cost,
            })
        if total_ms > 0:
            for item in per_feed:
                item["%_ms"] = (item["kg_dm"] / total_ms) * 100.0
        return {"totals": totals, "total_ms": total_ms, "cost": total_cost, "per_feed": per_feed}

    n = len(candidates)
    cost_coeff = [float(f.get("price") or 0.0) * 100.0 / float(f.get("ms") or 1.0) for f in candidates]
    A_ub, b_ub = [], []
    for nutrient in nutrient_names:
        A_ub.append([-float(f.get(nutrient) or 0.0) for f in candidates])
        b_ub.append(-needs[nutrient])
    A_ub.append([-1.0] * n)
    b_ub.append(-lo)
    A_ub.append([1.0] * n)
    b_ub.append(hi)
    feed_bounds = [(0.0, _feed_max_kg_dm(f)) for f in candidates]
    solution = _linprog_solve(cost_coeff, A_ub, b_ub, bounds=feed_bounds)
    if not solution.success or solution.x is None:
        # Nutriment le plus dur à couvrir : celui dont l'écart relatif est le plus grand.
        best = mix_from_x([hi / len(candidates)] * n)  # répartition égale pour diagnostic
        gaps = {}
        for nutrient in nutrient_names:
            gaps[nutrient] = (needs[nutrient] - best["totals"][nutrient]) / max(needs[nutrient], 1e-9)
        limiting = max(gaps, key=gaps.get) if any(v > 1e-6 for v in gaps.values()) else None
        fallback = "capacité d'ingestion" if not limiting else limiting
        return {
            "status": "infeasible",
            "message": f"Ration impossible pour {category} : nutriment limitant {fallback}.",
            "per_feed": best["per_feed"], "cost": best["cost"], "totals": best["totals"],
            "supply_vs_need": {k: {"supply": best["totals"][k], "needed": needs[k],
                                   "margin": best["totals"][k] - needs[k],
                                   "ok": best["totals"][k] >= needs[k] - 1e-6} for k in nutrient_names},
            "limiting": limiting, "needs": needs, "milk_limits": None,
        }
    mix = mix_from_x(solution.x)
    supply_vs_need = {
        nutrient: {"supply": mix["totals"][nutrient], "needed": needs[nutrient],
                   "margin": mix["totals"][nutrient] - needs[nutrient],
                   "ok": mix["totals"][nutrient] >= needs[nutrient] - 1e-6}
        for nutrient in nutrient_names
    }
    return {
        "status": "optimal",
        "message": "Ration d'élevage calculée.",
        "per_feed": mix["per_feed"], "cost": mix["cost"],
        "totals": mix["totals"], "total_ms": mix["total_ms"],
        "supply_vs_need": supply_vs_need, "limiting": None, "needs": needs,
        "milk_limits": None,
    }


NUTRIENT_ALERT_RULES = {
    "feed_analysis_max_age_days": 180,
}


def nutrition_alerts(feed_rows, ration_result=None, group=None, today=None, cfg=None):
    """Alertes nutrition (phase 6.3) : analyse trop vieille, ration au-delà de la
    capacité d'ingestion, déséquilibre protéique PDIN/PDIE.
    """
    from services.core import parse_date as _parse_date

    today = _parse_date(today) or __import__("datetime").date.today()
    rules = {**NUTRIENT_ALERT_RULES, **(cfg or {})}
    out = []
    for feed in feed_rows or []:
        analysis_date = _parse_date(feed.get("analysis_date") or feed.get("analysisDate"))
        if analysis_date is None:
            continue
        age_days = (today - analysis_date).days
        if age_days > int(rules["feed_analysis_max_age_days"]):
            name = feed.get("name") or "l'aliment"
            out.append({
                "type": "analysis_too_old", "severity": "warning",
                "message": f"Analyse de {name} datée du "
                           f"{analysis_date.isoformat()} ({age_days} jours) : à refaire.",
                "key": f"analysis_too_old:{feed.get('id')}",
            })

    if ration_result and ration_result.get("status") == "optimal":
        total_dm = float(ration_result.get("total_ms") or 0.0)
        capacity = None
        if group and group.get("intake_max"):
            capacity = float(group["intake_max"])
        if capacity is not None and total_dm > capacity:
            out.append({
                "type": "ration_over_capacity", "severity": "critical",
                "message": f"Ration de {total_dm:.1f} kg MS au-dessus de la capacité "
                           f"d'ingestion ({capacity:.1f} kg MS).",
                "key": "ration_over_capacity",
            })
        supply = ration_result.get("supply_vs_need") or {}
        needed_pdin = float((supply.get("pdin") or {}).get("needed") or 0.0)
        needed_pdie = float((supply.get("pdie") or {}).get("needed") or 0.0)
        ratio = None
        if needed_pdin > 0 and needed_pdie > 0:
            ratio = (float(supply["pdin"]["supply"]) / needed_pdin) / (float(supply["pdie"]["supply"]) / needed_pdie)
        if ratio is not None and (ratio > 1.2 or ratio < 0.83):
            out.append({
                "type": "protein_imbalance", "severity": "warning",
                "message": f"Déséquilibre protéique de la ration (PDIN/PDIE = {ratio:.2f}).",
                "key": "protein_imbalance",
            })
    return out


def reference_values(reference=None):
    """Merge a partial reference mapping over DEFAULT_REFERENCE.

    Des clés de référence inconnues de la constante par défaut (ex. ``growth``,
    ajoutée depuis la table ``inra_requirements``) sont reprises telles quelles.
    """
    merged = {key: dict(value) for key, value in DEFAULT_REFERENCE.items()}
    for key, value in (reference or {}).items():
        if isinstance(value, dict):
            merged.setdefault(key, {})
            merged[key].update(value)
    return merged


def requirements(bw, milk_kg, fat_pct, protein_pct, physio_state, gestation_days, reference=None):
    """Return approximate INRA-style nutrient requirements in UFL, PDIN, PDIE, Ca, P and Mg."""
    weight, milk, fat, protein, gestation = _apply_state_defaults(
        physio_state, bw, milk_kg, fat_pct, protein_pct, gestation_days
    )
    ref = reference_values(reference)
    ratio = weight / 600.0
    metabolic = pow(ratio, 0.75)
    needs = {}
    for nutrient in NUTRIENT_KEYS:
        maintenance = float(ref["maintenance"][nutrient])
        scale = metabolic if nutrient in _METABOLIC_MAINTENANCE else ratio
        needs[nutrient] = maintenance * scale + float(ref["per_litre"][nutrient]) * milk
    if gestation > 0:
        gestation_factor = min(gestation / 283.0, 1.0)
        for nutrient in NUTRIENT_KEYS:
            needs[nutrient] += float(ref["gestation"][nutrient]) * gestation_factor
    result = {nutrient: round(value, 2) for nutrient, value in needs.items()}
    result.update({
        "body_weight_kg": weight,
        "milk_kg": milk,
        "fat_pct": fat,
        "protein_pct": protein,
        "gestation_days": gestation,
    })
    return result


def intake_capacity(bw, milk_kg, physio_state, reference=None):
    """Return an approximate dry-matter intake capacity in UEL for the selected physiological state."""
    weight, milk, _, _, _ = _apply_state_defaults(physio_state, bw, milk_kg, None, None, None)
    state = str(physio_state or "early_lactation").lower().replace(" ", "_")
    ref = reference_values(reference)
    per_100kg = ref["intake_per_100kg_bw"]
    per_litre = ref["intake_per_litre"]
    if state not in per_100kg:
        state = "early_lactation"
    capacity = (weight / 100.0) * float(per_100kg[state]) + float(per_litre[state]) * milk
    return round(capacity, 2)


def ration_coverage(feed_rows, requirement_values):
    """Simple coverage ratio summary for feed rows expressed as nutrient units per kg DM."""
    totals = {"ufl": 0.0, "pdin": 0.0, "pdie": 0.0, "ca": 0.0, "p": 0.0, "mg": 0.0}
    for row in feed_rows or []:
        dm_pct = float(row.get("dm_pct", 100.0) or 100.0)
        kg_dm = float(row.get("kg_dm", 0.0) or 0.0)
        if kg_dm <= 0 and "kg_as_fed" in row:
            kg_dm = float(row.get("kg_as_fed") or 0.0) * (dm_pct / 100.0)
        for nutrient in totals:
            totals[nutrient] += float(row.get(nutrient, 0.0) or 0.0) * kg_dm
    coverage = {}
    for key in totals:
        need = float((requirement_values or {}).get(key, 0.0) or 0.0)
        coverage[key] = round((totals[key] / need) * 100.0, 2) if need else 0.0
    return {"totals": totals, "coverage_pct": coverage}


def feed_analysis(feed):
    """Return a nutrient-dense summary for a single feed row."""
    if feed is None:
        return {}
    qty = float(feed.get("qty") or 0.0)
    dm_pct = float(feed.get("dm_pct") if feed.get("dm_pct") is not None else feed.get("ms") or 100.0)
    kg_dm = qty * (dm_pct / 100.0)
    return {
        "name": feed.get("name") or "Aliment",
        "kg_as_fed": qty,
        "kg_dm": round(kg_dm, 3),
        "dry_matter_pct": round(dm_pct, 2),
        "ufl": float(feed.get("ufl") or 0.0),
        "pdin": float(feed.get("pdin") or 0.0),
        "pdie": float(feed.get("pdie") or 0.0),
        "ca": float(feed.get("ca") or 0.0),
        "p": float(feed.get("p") or 0.0),
        "mg": float(feed.get("mg") or 0.0),
    }


def group_needs(group=None, cfg=None):
    """Return maintenance + production requirements for a group."""
    config = DEFAULT_SETTINGS.copy()
    if cfg:
        config.update(cfg)
    return _legacy_group_needs(config, group)


def ration_balance(feeds, group=None, cfg=None):
    """Return a quick total nutrient balance for a feed list."""
    config = DEFAULT_SETTINGS.copy()
    if cfg:
        config.update(cfg)
    return _legacy_ration_totals(feeds, config, group)


def optimize_ration(feeds, group, cfg=None, phase_rules=None, category_by_fodder_idx=None):
    """Optimize a ration for a herd group using the legacy Excel-compatible formulas.

    ``phase_rules`` (règles de phase configurables, ``inra_requirements.phase_rules``)
    ajoute les contraintes de parts de MS par catégorie, de ratio PDIN/UFL et de
    concentration UFL/kg MS au LP ; ``category_by_fodder_idx`` sert de repli de
    catégorie pour les aliments sans colonne ``category``.
    """
    if group is None:
        raise ValueError("group is required")
    config = DEFAULT_SETTINGS.copy()
    if cfg:
        config.update(cfg)
    return _legacy_optimize_ration(
        feeds, config, group,
        phase_rules=phase_rules,
        category_by_fodder_idx=category_by_fodder_idx,
    )


def evaluate_manual_ration(feeds, quantities, group, cfg=None, reference=None,
                           category_by_fodder_idx=None):
    """Recalculate manual feed quantities against group requirements, phase rules, and caps."""
    from services import ration_planner

    if group is None:
        raise ValueError("group is required")
    config = DEFAULT_SETTINGS.copy()
    if cfg:
        config.update(cfg)
    phase_rules = None
    phase = ration_planner.phase_for_group(group, reference, config)
    if phase is not None:
        merged = ration_planner.normalize_rules(reference, config)
        phase_rules = dict(merged["phases"][str(phase)])
        phase_rules["phase"] = phase
        phase_rules["ufl_per_kg_dm_tolerance"] = merged.get("ufl_per_kg_dm_tolerance", 0.05)
    result = _legacy_evaluate_manual_ration(
        feeds, quantities, config, group,
        phase_rules=phase_rules,
        category_by_fodder_idx=category_by_fodder_idx or FEED_CATEGORY_BY_FODDER_IDX,
    )
    if phase is not None:
        result["phase"] = phase
        result["phase_state"] = ration_planner.INTAKE_STATE_BY_PHASE.get(phase)
    return result


def suggest_ration_adjustment(feeds, group, current_quantities=None, cfg=None, reference=None,
                              category_by_fodder_idx=None):
    """Generate a strictly cap-respecting adjustment proposal with explanations."""
    from services import ration_planner

    if group is None:
        raise ValueError("group is required")
    config = DEFAULT_SETTINGS.copy()
    if cfg:
        config.update(cfg)
    phase_rules = None
    phase = ration_planner.phase_for_group(group, reference, config)
    if phase is not None:
        merged = ration_planner.normalize_rules(reference, config)
        phase_rules = dict(merged["phases"][str(phase)])
        phase_rules["phase"] = phase
        phase_rules["ufl_per_kg_dm_tolerance"] = merged.get("ufl_per_kg_dm_tolerance", 0.05)
    result = _legacy_suggest_ration_adjustment(
        feeds, config, group,
        current_quantities=current_quantities,
        phase_rules=phase_rules,
        category_by_fodder_idx=category_by_fodder_idx or FEED_CATEGORY_BY_FODDER_IDX,
    )
    if phase is not None:
        result["phase"] = phase
        result["phase_state"] = ration_planner.INTAKE_STATE_BY_PHASE.get(phase)
    return result
