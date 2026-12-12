"""FinanceMixin — Analyse financière de la ferme.

Extrait de l'ancien ``ExpansionMixin`` (``backend/sections/farm/expansion.py``),
regroupé par domaine ; helpers importés depuis ``backend.api._core``.
"""
from __future__ import annotations

from ...api._core import L, base64, expose, fe


class FinanceMixin:
    """Analyse financière de la ferme."""

    @expose
    def finance_analytics(self, date_from: str | None = None, date_to: str | None = None,
                          scope_filter: str = "all", species_code: str = "", crop_code: str = "") -> dict:
        return fe.financial_summary(
            self.db, date_from=date_from or None, date_to=date_to or None,
            scope_filter=scope_filter or "all", species_code=species_code or "", crop_code=crop_code or "",
        )
