"""Sheep program backend facade (3 agnelages en 2 ans)."""
from __future__ import annotations

from services.farm_expansion.sheep_program import (
    ancestors,
    animal_card,
    animal_view,
    cycle_tasks,
    gmq_0_30,
    gmq_30_90,
    health_tasks,
    inbreeding_warning,
    lamb_milestones,
    lot_cycle_label,
    mating_cycles,
    progeny_summary,
    repro_kpis,
    save_sheep_program,
    selection_ranking,
    sheep_lots,
    sheep_program_summary,
    toggle_sheep_task,
)

__all__ = [
    "sheep_lots",
    "lamb_milestones",
    "cycle_tasks",
    "lot_cycle_label",
    "gmq_0_30",
    "gmq_30_90",
    "animal_view",
    "selection_ranking",
    "progeny_summary",
    "mating_cycles",
    "repro_kpis",
    "health_tasks",
    "ancestors",
    "inbreeding_warning",
    "animal_card",
    "sheep_program_summary",
    "save_sheep_program",
    "toggle_sheep_task",
]
