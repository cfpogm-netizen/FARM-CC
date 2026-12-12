"""Package backend pour la gestion financière (Financial management)."""
from __future__ import annotations

from .analytics import (
    classify_revenue_stream,
    compute_cow_margins,
    compute_finance_ledger,
    compute_financial_status,
    compute_production_costs,
    compute_reconciled_financials,
    compute_scoped_analytics,
    reconciliation_notes,
    resolve_period,
)
from .mixin import FinancialManagementMixin

__all__ = [
    "FinancialManagementMixin",
    "classify_revenue_stream",
    "compute_cow_margins",
    "compute_finance_ledger",
    "compute_financial_status",
    "compute_production_costs",
    "compute_reconciled_financials",
    "compute_scoped_analytics",
    "reconciliation_notes",
    "resolve_period",
]
