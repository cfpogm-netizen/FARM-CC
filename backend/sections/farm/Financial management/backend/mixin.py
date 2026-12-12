"""FinancialManagementMixin — Points d'entrée RPC unifiés pour la gestion financière."""
from __future__ import annotations

from backend.api._core import expose
from backend.sections.farm.financial_management.frontend.ui_spec import get_financial_ui_spec

from .analytics import (
    compute_finance_ledger,
    compute_production_costs,
    compute_scoped_analytics,
)


class FinancialManagementMixin:
    """Façade RPC unifiée pour ``#/finance``, ``#/costs`` et ``#/financial-management``."""

    @expose
    def financial_ui_spec(self) -> dict:
        return get_financial_ui_spec()

    @expose
    def finance(
        self,
        date_from: str | None = None,
        date_to: str | None = None,
        scope_filter: str = "all",
        species_code: str = "",
        crop_code: str = "",
        days: int | None = None,
    ) -> dict:
        is_ar = self._cfg().get("language", "fr") == "ar"
        data = compute_finance_ledger(
            self.db,
            is_ar=is_ar,
            date_from=date_from,
            date_to=date_to,
            scope_filter=scope_filter,
            species_code=species_code,
            crop_code=crop_code,
            days=days,
            today=self.today,
        )
        data["ui_spec"] = get_financial_ui_spec()
        return data

    @expose
    def costs(
        self,
        days: int | None = 90,
        date_from: str | None = None,
        date_to: str | None = None,
        scope_filter: str = "all",
        species_code: str = "",
        crop_code: str = "",
    ) -> dict:
        data = compute_production_costs(
            self.db,
            self.today,
            days=days,
            date_from=date_from,
            date_to=date_to,
            scope_filter=scope_filter,
            species_code=species_code,
            crop_code=crop_code,
        )
        data["ui_spec"] = get_financial_ui_spec()
        return data

    @expose
    def finance_analytics(
        self,
        date_from: str | None = None,
        date_to: str | None = None,
        scope_filter: str = "all",
        species_code: str = "",
        crop_code: str = "",
        days: int | None = None,
    ) -> dict:
        return compute_scoped_analytics(
            self.db,
            date_from=date_from,
            date_to=date_to,
            scope_filter=scope_filter,
            species_code=species_code,
            crop_code=crop_code,
            days=days,
            today=self.today,
        )
