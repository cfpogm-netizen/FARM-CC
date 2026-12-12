"""FarmDashboardMixin — Farm dashboard multi-espèces.

Extrait de l'ancien ``ExpansionMixin`` (``backend/sections/farm/expansion.py``),
regroupé par domaine ; helpers importés depuis ``backend.api._core``.
"""
from __future__ import annotations

from ...api._core import L, base64, expose, fe


class FarmDashboardMixin:
    """Farm dashboard multi-espèces."""

    @expose
    def farm_dashboard(self, date_from: str | None = None, date_to: str | None = None,
                       scope_filter: str = "all") -> dict:
        cow_dash = self.dashboard()
        return fe.farm_dashboard(
            self.db,
            self.today,
            cow_dash,
            date_from=date_from or None,
            date_to=date_to or None,
            scope_filter=scope_filter or "all",
        )
