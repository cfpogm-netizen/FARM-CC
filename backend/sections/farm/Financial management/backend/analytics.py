"""Logique métier & agrégation financière — source unique de vérité.

Reconcilie strictement :
- ``transactions`` (séparées par ``tx_type`` : ``income`` vs ``expense``),
- ``costs`` (coûts de production via ``services.costs.cost_totals`` + ``tx_type``),
- ``milk_center_payments`` (estimé ``litres * prix/L``, payé ``amount_paid``, reconnu
  ``amount_paid or estimé``, sans double comptage),

Implémentation organisée en deux modules ciblés :
- ``classification.py`` : normalisation, périodes, périmètres et partition par domaine
- ``reconciliation.py`` : marges par vache, cœur de réconciliation et synthèses API
"""
from __future__ import annotations

from .classification import (
    _DOMAIN_KEYS,
    _RE_CROPS,
    _RE_ENERGY,
    _RE_FUEL,
    _RE_INPUTS,
    _RE_LABOR,
    _RE_MAINT,
    _RE_SEEDS,
    _RE_SOLAR,
    _UNPAID_STATUSES,
    _VALID_PAYMENT_STATUSES,
    _VALID_RECURRENCE,
    _animal_names,
    _in_range,
    _milk_estimated,
    _milk_paid,
    _milk_recognized,
    _monthly_factor,
    _norm_date,
    _norm_payment_status,
    _norm_recurrence,
    _norm_scope,
    _norm_tx_type,
    _read_personnel_indicative,
    _scope_matches,
    classify_domain,
    resolve_period,
)
from .reconciliation import (
    compute_cow_margins,
    compute_finance_ledger,
    compute_production_costs,
    compute_reconciled_financials,
    compute_scoped_analytics,
    reconciliation_notes,
)

__all__ = [
    "_DOMAIN_KEYS",
    "_RE_CROPS",
    "_RE_ENERGY",
    "_RE_FUEL",
    "_RE_INPUTS",
    "_RE_LABOR",
    "_RE_MAINT",
    "_RE_SEEDS",
    "_RE_SOLAR",
    "_UNPAID_STATUSES",
    "_VALID_PAYMENT_STATUSES",
    "_VALID_RECURRENCE",
    "_animal_names",
    "_in_range",
    "_milk_estimated",
    "_milk_paid",
    "_milk_recognized",
    "_monthly_factor",
    "_norm_date",
    "_norm_payment_status",
    "_norm_recurrence",
    "_norm_scope",
    "_norm_tx_type",
    "_read_personnel_indicative",
    "_scope_matches",
    "classify_domain",
    "compute_cow_margins",
    "compute_finance_ledger",
    "compute_production_costs",
    "compute_reconciled_financials",
    "compute_scoped_analytics",
    "reconciliation_notes",
    "resolve_period",
]
