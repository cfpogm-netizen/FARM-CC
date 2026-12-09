"""Generic backend helpers package (neutral defaults, domain-agnostic)."""
from __future__ import annotations

from .utils import (
    slugify, slug_hash, unique_key, to_float, to_pos_float,
    opt_num, opt_float, opt_str, opt_finite_float, deep_merge,
    parse_iso_date, parse_age_range_days, is_forbidden_token,
)
from .catalog import (
    normalize_item_prefs, normalize_custom_types, normalize_traits,
    default_characteristics, normalize_characteristics, summarize_characteristics,
    normalize_custom_sections, normalize_menu_config, build_template_metadata,
    resolve_list_profile, resolve_groups_profile,
)
from .settings import (
    build_neutral_settings, apply_template_patch,
    normalize_list_config, plan_headcount_update,
)
from .production import calculate_production_metrics, compute_yield_harvest
from .groups import (
    normalize_group_criteria, normalize_groups_config, normalize_custom_dimensions,
    entity_matches_criteria, evaluate_entity_groups, partition_entities_by_groups,
)
from .growth import mean_or_none, period_gain_rate, summarize_growth, rank_entities_by_index, summarize_progeny_groups
from .genealogy import (
    validate_parent_links, collect_ancestors, collect_ancestor_refs,
    detect_shared_ancestor_refs, build_pedigree_tree,
)
from .cycles import generate_staggered_cycles, compute_cycle_kpis, generate_milestone_tasks
from .warehouse import (
    compute_stock_adjustment, is_low_stock, compute_plot_net_yield,
    evaluate_supply_due, compute_habitat_volume,
)
from .insemination import (
    normalize_straw_type, validate_insemination_entry, summarize_insemination_attempts,
)

__all__ = [
    "slugify", "slug_hash", "unique_key", "to_float", "to_pos_float",
    "opt_num", "opt_float", "opt_str", "opt_finite_float", "deep_merge",
    "parse_iso_date", "parse_age_range_days", "is_forbidden_token",
    "normalize_item_prefs", "normalize_custom_types", "normalize_traits",
    "default_characteristics", "normalize_characteristics", "summarize_characteristics",
    "normalize_custom_sections", "normalize_menu_config", "build_template_metadata",
    "resolve_list_profile", "resolve_groups_profile",
    "build_neutral_settings", "apply_template_patch",
    "normalize_list_config", "plan_headcount_update",
    "calculate_production_metrics", "compute_yield_harvest",
    "normalize_group_criteria", "normalize_groups_config", "normalize_custom_dimensions",
    "entity_matches_criteria", "evaluate_entity_groups", "partition_entities_by_groups",
    "mean_or_none", "period_gain_rate", "summarize_growth", "rank_entities_by_index", "summarize_progeny_groups",
    "validate_parent_links", "collect_ancestors", "collect_ancestor_refs",
    "detect_shared_ancestor_refs", "build_pedigree_tree",
    "generate_staggered_cycles", "compute_cycle_kpis", "generate_milestone_tasks",
    "compute_stock_adjustment", "is_low_stock", "compute_plot_net_yield",
    "evaluate_supply_due", "compute_habitat_volume",
    "normalize_straw_type", "validate_insemination_entry", "summarize_insemination_attempts",
]
