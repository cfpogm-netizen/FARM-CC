"""PersonnelMixin — Personnel de la ferme.

Extrait de l'ancien ``ExpansionMixin`` (``backend/sections/farm/expansion.py``),
regroupé par domaine ; helpers importés depuis ``backend.api._core``.
"""
from __future__ import annotations

from ...api._core import L, base64, expose, fe


class PersonnelMixin:
    """Personnel de la ferme."""

    @expose
    def personnel_overview(self) -> dict:
        return fe.personnel_overview(self.db)

    @expose
    def save_personnel(self, data: dict) -> int:
        return fe.save_personnel(self.db, dict(data or {}))

    @expose
    def delete_personnel(self, row_id: int) -> bool:
        rid = int(row_id)
        if not self.db.con.execute("SELECT 1 FROM farm_personnel WHERE id=?", (rid,)).fetchone():
            raise ValueError("Membre du personnel introuvable.")
        self.db.delete("farm_personnel", rid)
        return True

    # ================================================= Soil Analyses Laboratory
