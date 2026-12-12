"""Programme ovin — 3 agnelages en 2 ans, croissance GMQ, sélection, sanitaire, généalogie.

Porte les workflows de référence « Gestion du troupeau ovin.html » dans les
conventions multi-espèces de l'app :

- les animaux sont des lignes ``species_animals`` (code ``sheep``, count=1,
  attributs ``lot``, ``bw_kg``, ``w30_kg``, ``w90_kg``, ``milk_yield``,
  ``sire_ref``/``dam_ref``, ``color``, ``breed``, ``status``) ;
- les paramètres du programme (calendrier de lutte, indicateurs réalisés,
  références, tâches cochées) vivent dans ``species_settings.settings_json``
  sous la section ``sheep_program`` (réglages par espèce, additif) ;
- les ventes d'agneaux au poids vif s'enregistrent en production
  ``live_production`` (kg) aux côtés de ``meat``.

Toutes les fonctions pures (cycles, KPI, GMQ, sélection, généalogie, tâches)
n'ont aucune dépendance DB et sont testables unitairement.
"""
from __future__ import annotations

import math
from datetime import date, timedelta
from typing import Iterable

from backend.code_preload import (
    collect_ancestor_refs,
    compute_cycle_kpis,
    detect_shared_ancestor_refs,
    generate_milestone_tasks,
    generate_staggered_cycles,
    mean_or_none,
    opt_finite_float,
    period_gain_rate,
    rank_entities_by_index,
    summarize_progeny_groups,
)
from backend.code_preload.default_values import (
    SHEEP_CYCLE_TASKS,
    SHEEP_CYCLE_TASKS_AR,
    SHEEP_LAMB_MILESTONES,
    SHEEP_LAMB_MILESTONES_AR,
    SHEEP_LOTS,
    SHEEP_LOTS_AR,
)

from .species import get_species_settings, save_species_settings


def _is_ar(lang: str) -> bool:
    return str(lang or "fr").lower().startswith("ar")


def sheep_lots(lang: str = "fr") -> dict[str, str]:
    """Libellés des lots dans la langue active."""
    return SHEEP_LOTS_AR if _is_ar(lang) else SHEEP_LOTS


def lamb_milestones(lang: str = "fr") -> list[tuple[int, str]]:
    return ([(d, SHEEP_LAMB_MILESTONES_AR[d]) for d, _ in SHEEP_LAMB_MILESTONES]
            if _is_ar(lang) else SHEEP_LAMB_MILESTONES)


def cycle_tasks(lang: str = "fr") -> list[tuple[int, str]]:
    return ([(o, SHEEP_CYCLE_TASKS_AR[o]) for o, _ in SHEEP_CYCLE_TASKS]
            if _is_ar(lang) else SHEEP_CYCLE_TASKS)


def lot_cycle_label(lot, cycle, label: str, lang: str = "fr") -> str:
    """« lot A (cycle 1) : … » / « دفعة A (دورة 1) : … »."""
    if _is_ar(lang):
        return f"دفعة {lot} (دورة {cycle}): {label}"
    return f"lot {lot} (cycle {cycle}): {label}"


# ---------------------------------------------------------------- helpers
def _num(v):
    """v -> float or None (None / NaN -> None)."""
    return opt_finite_float(v)


def gmq_0_30(a: dict):
    """GMQ 0-30 j (g/j) à partir des poids naissance (bw_kg) et 30 j (w30_kg)."""
    return period_gain_rate(a.get("bw_kg"), a.get("w30_kg"), 30.0)


def gmq_30_90(a: dict):
    """GMQ 30-90 j (g/j) à partir des poids 30 j et 90 j."""
    return period_gain_rate(a.get("w30_kg"), a.get("w90_kg"), 60.0)


def _mean(xs: list[float]) -> float | None:
    return mean_or_none(xs)


def animal_view(row: dict) -> dict:
    """Ligne species_animals -> vue animal du programme ovin (GMQ calculés)."""
    out = dict(row)
    g1 = gmq_0_30(row)
    g2 = gmq_30_90(row)
    out["gmq_0_30"] = round(g1, 1) if g1 is not None else None
    out["gmq_30_90"] = round(g2, 1) if g2 is not None else None
    return out


# ---------------------------------------------------------------- sélection
def dam_milk(animals_by_tag: dict, a: dict):
    dam = animals_by_tag.get(str(a.get("dam_ref") or "").strip())
    return _num(dam.get("milk_yield")) if dam else None


def selection_ranking(animals: list[dict]) -> list[dict]:
    """Indice de sélection = 60 % GMQ 30-90 + 40 % lait de la mère (centré-réduit, moyenne 0)."""
    return rank_entities_by_index(
        animals,
        primary_fn=gmq_30_90,
        secondary_fn=dam_milk,
        weight_primary=0.6,
        weight_secondary=0.4,
    )


def progeny_summary(animals: list[dict]) -> list[dict]:
    """Évaluation des pères/mères selon la descendance (n, GMQ moyen, lait des filles, son lait)."""
    return summarize_progeny_groups(animals, gain_fn=gmq_30_90)


# ---------------------------------------------------------------- calendrier de lutte
def mating_cycles(program: dict, today: date | None = None) -> list[dict]:
    """3 agnelages en 2 ans : lots A/B/C décalés de ``stagger_days`` (81 j), cycle de ``cycle_days`` (243 j).

    Jalons par lutte : flushing -21 j, lutte 0 j, agnelage +152 j, sevrage +212 j.
    """
    return generate_staggered_cycles(
        program,
        today=today,
        default_lots_count=3,
        default_stagger_days=81,
        default_cycle_days=243,
        default_flushing_days=21,
        default_event_offset_days=152,
        default_weaning_offset_days=212,
        cycles_per_lot=3,
        lot_codes="ABC",
    )


def repro_kpis(program: dict) -> dict:
    """Indicateurs techniques : fertilité, prolificité, viabilité au sevrage,
    agneaux sevrés/brebis/an et intervalle entre agnelages (jours)."""
    return compute_cycle_kpis(program, default_interval_days=243.0)


# ---------------------------------------------------------------- sanitaire
def health_tasks(animals: list[dict], program: dict, today: date | None = None,
                 done: dict | None = None, lang: str = "fr") -> list[dict]:
    """Tâches sanitaires à venir : jalons agneaux (par animal) + jalons de cycle (par lot).

    Clé stable de chaque tâche (cohérente avec la référence HTML) :
    - agneaux : ``<tag><jour>`` ; cycles : ``<lot><cycle><offset>``.
    """
    return generate_milestone_tasks(
        animals,
        mating_cycles(program, today),
        entity_milestones=lamb_milestones(lang),
        cycle_tasks=cycle_tasks(lang),
        done_map=done,
        today=today,
        lot_filter=("lamb", "elamb"),
        cycle_label_fn=lambda lot, cyc, lbl: lot_cycle_label(lot, cyc, lbl, lang),
    )


# ---------------------------------------------------------------- généalogie
def ancestors(animals_by_tag: dict, tag: str, limit: int = 6) -> set[str]:
    """Ancêtres (père/mère, récursif jusqu'à ``limit`` générations, sûr en cycle)."""
    return collect_ancestor_refs(animals_by_tag, tag, limit=limit)


def inbreeding_warning(animals_by_tag: dict, a: dict) -> list[str]:
    """Ancêtres communs entre père et mère (3 générations) — signal de consanguinité."""
    return detect_shared_ancestor_refs(animals_by_tag, a)


def animal_card(animals: list[dict], tag: str, today: date | None = None,
                lang: str = "fr") -> dict:
    """Fiche individuelle : caractéristiques, GMQ, grands-parents, descendance, alertes."""
    animals = list(animals)
    by_tag = {str(a.get("tag_or_batch") or "").strip(): a for a in animals if a.get("tag_or_batch")}
    a = by_tag.get(str(tag or "").strip())
    if not a:
        return {"tag": tag, "found": False}
    today = today or date.today()
    kids = [k for k in animals if str(k.get("sire_ref") or "").strip() == tag or str(k.get("dam_ref") or "").strip() == tag]
    birth = str(a.get("birth_or_stock_date") or "").strip()
    age_months = None
    if birth:
        try:
            age_months = max(0, (today - date.fromisoformat(birth)).days) // 30
        except ValueError:
            pass
    sire, dam = by_tag.get(str(a.get("sire_ref") or "").strip()), by_tag.get(str(a.get("dam_ref") or "").strip())
    done = {}
    tasks = [t for t in health_tasks(animals, {}, today, done, lang)
             if t["label"].endswith(f" — {tag}") and not t["done"]]
    return {
        "found": True,
        "tag": tag, "sex": a.get("sex"), "birth": birth or None, "age_months": age_months,
        "race": a.get("breed") or None, "color": a.get("color") or None,
        "lot": sheep_lots(lang).get(str(a.get("lot") or ""), a.get("lot")),
        "status": a.get("status") or "active",
        "sire": a.get("sire_ref") or None, "dam": a.get("dam_ref") or None,
        "grandparents": [sire.get("sire_ref") if sire else None, sire.get("dam_ref") if sire else None,
                         dam.get("sire_ref") if dam else None, dam.get("dam_ref") if dam else None],
        "bw_kg": a.get("bw_kg"), "w30_kg": a.get("w30_kg"), "w90_kg": a.get("w90_kg"),
        "gmq_0_30": round(gmq_0_30(a), 0) if gmq_0_30(a) is not None else None,
        "gmq_30_90": round(gmq_30_90(a), 0) if gmq_30_90(a) is not None else None,
        "milk_yield": a.get("milk_yield"),
        "dam_milk": _num(dam.get("milk_yield")) if dam else None,
        "offspring": [str(k.get("tag_or_batch")) for k in kids],
        "avg_offspring_gmq": round(_mean([gmq_30_90(k) for k in kids]) or 0.0) if kids else None,
        "inbreeding": inbreeding_warning(by_tag, a),
        "upcoming_care": tasks[:5],
        "notes": a.get("notes") or "",
    }


# ---------------------------------------------------------------- couche DB
def sheep_program_summary(db, code: str, today: date | None = None, card_tag: str = "",
                          lang: str = "fr") -> dict:
    """Vue complète du programme ovin : animaux (GMQ), calendrier, KPI, sélection,
    tâches sanitaires, ventes récentes vivantes/matière première + fiche individuelle.

    ``lang`` vaut ``"fr"`` (défaut) ou ``"ar"`` : les libellés de lots, les jalons
    sanitaires et la mention « lot X (cycle Y) » suivent la langue active.
    """
    code = str(code or "sheep").strip()
    settings = get_species_settings(db, code)
    program = dict(settings.get("sheep_program") or {})
    if code == "sheep" and not program:
        from .species import _default_sheep_program
        program = _default_sheep_program()
    animals = [
        dict(r)
        for r in db.con.execute(
            "SELECT * FROM species_animals WHERE animal_type_code=? AND status='active' ORDER BY tag_or_batch",
            (code,),
        ).fetchall()
    ]
    animals = [animal_view(a) for a in animals]
    from ._base import PRODUCTION_TYPES_CATALOG
    keep = {"live_production", "meat", "other",
            "Animaux vivants (poids vif)", "Viande", "Autre"}
    qmarks = ",".join("?" for _ in keep)
    prod_logs = [
        dict(r)
        for r in db.con.execute(
            f"""SELECT * FROM species_production_logs
               WHERE animal_type_code=? AND metric_type IN ({qmarks})
               ORDER BY log_date DESC, id DESC LIMIT 40""",
            (code, *sorted(keep)),
        ).fetchall()
    ]
    label_map = {p["key"]: (p.get("name_ar") if _is_ar(lang) else p.get("name_fr"))
                 for p in PRODUCTION_TYPES_CATALOG}
    for p in prod_logs:
        p["metric_type"] = label_map.get(p["metric_type"], p["metric_type"])
    card = animal_card(animals, card_tag, today, lang) if str(card_tag or "").strip() else None
    return {
        "species": settings.get("species") or {},
        "lots": sheep_lots(lang),
        "animals": animals,
        "program": program,
        "cycles": mating_cycles(program, today),
        "kpis": repro_kpis(program),
        "selection": selection_ranking(animals),
        "progeny": progeny_summary(animals),
        "health_tasks": health_tasks(animals, program, today, program.get("done_tasks"), lang),
        "recent_production": prod_logs,
        "card": card,
    }


def save_sheep_program(db, code: str, data: dict) -> dict:
    """Enregistre (fusionne) la section ``sheep_program`` des réglages d'espèce."""
    return save_species_settings(db, code, {"sheep_program": dict(data or {})})


def toggle_sheep_task(db, code: str, task_key: str, done: bool) -> dict:
    """Coche / décoche une tâche sanitaire du programme ovin."""
    key = str(task_key or "").strip()
    if not key:
        raise ValueError("Tâche introuvable.")
    current = get_species_settings(db, code)
    done_map = dict((current.get("sheep_program") or {}).get("done_tasks") or {})
    done_map[key] = bool(done)
    return save_sheep_program(db, code, {"done_tasks": done_map})


__all__ = [
    "SHEEP_LOTS", "SHEEP_LAMB_MILESTONES", "SHEEP_CYCLE_TASKS",
    "SHEEP_LOTS_AR", "SHEEP_LAMB_MILESTONES_AR", "SHEEP_CYCLE_TASKS_AR",
    "sheep_lots", "lamb_milestones", "cycle_tasks", "lot_cycle_label",
    "gmq_0_30", "gmq_30_90", "animal_view", "selection_ranking", "progeny_summary",
    "mating_cycles", "repro_kpis", "health_tasks", "ancestors", "inbreeding_warning",
    "animal_card", "sheep_program_summary", "save_sheep_program", "toggle_sheep_task",
]
