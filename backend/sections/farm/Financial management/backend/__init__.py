"""Package backend pour la gestion financière (Financial management)."""
from __future__ import annotations

from .analytics import (
    compute_cow_margins,
    compute_finance_ledger,
    compute_production_costs,
    compute_reconciled_financials,
    compute_scoped_analytics,
    reconciliation_notes,
    resolve_period,
)
from .mixin import FinancialManagementMixin

__all__ = [
    "FinancialManagementMixin",
    "compute_cow_margins",
    "compute_finance_ledger",
    "compute_production_costs",
    "compute_reconciled_financials",
    "compute_scoped_analytics",
    "reconciliation_notes",
    "resolve_period",
]
