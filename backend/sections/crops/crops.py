"""CropsMixin — Cultures : types, parcelles, soins et récoltes.

Extrait de l'ancien ``ExpansionMixin`` (``backend/sections/farm/expansion.py``),
regroupé par domaine ; helpers importés depuis ``backend.api._core``.
"""
from __future__ import annotations

from ...api._core import L, base64, expose, fe


class CropsMixin:
    """Cultures : types, parcelles, soins et récoltes."""

    @expose
    def save_crop_type(self, data: dict) -> dict:
        return fe.save_crop_type(self.db, dict(data or {}))

    @expose
    def toggle_crop_type(self, code: str, enabled: bool) -> dict:
        return fe.toggle_crop_type(self.db, code, bool(enabled))

    @expose
    def delete_crop_type(self, code: str) -> bool:
        return fe.delete_crop_type(self.db, code)

    @expose
    def crop_overview(self, code: str) -> dict:
        return fe.crop_overview(self.db, code)

    @expose
    def save_crop_cultivation(self, data: dict) -> int:
        return fe.save_crop_cultivation(self.db, dict(data or {}))

    @expose
    def delete_crop_cultivation(self, row_id: int) -> bool:
        rid = int(row_id)
        if not self.db.con.execute("SELECT 1 FROM crop_cultivations WHERE id=?", (rid,)).fetchone():
            raise ValueError("Parcelle introuvable.")
        has_harvest = self.db.con.execute(
            "SELECT COUNT(*) FROM crop_harvests WHERE cultivation_id=?", (rid,)).fetchone()[0]
        if has_harvest:
            raise ValueError("Cette parcelle possède des récoltes enregistrées ; archivez-la plutôt que de la supprimer.")
        self.db.con.execute("DELETE FROM crop_care_logs WHERE cultivation_id=?", (rid,))
        self.db.con.commit()
        self.db.delete("crop_cultivations", rid)
        return True

    @expose
    def save_crop_care(self, data: dict) -> dict:
        return fe.save_crop_care(self.db, dict(data or {}))

    @expose
    def delete_crop_care(self, row_id: int) -> bool:
        rid = int(row_id)
        if not self.db.con.execute("SELECT 1 FROM crop_care_logs WHERE id=?", (rid,)).fetchone():
            raise ValueError("Intervention culturale introuvable.")
        self.db.delete("crop_care_logs", rid)
        return True

    @expose
    def calculate_harvest_yield(self, data: dict) -> dict:
        return fe.calculate_harvest_yield(dict(data or {}))

    @expose
    def record_crop_harvest(self, data: dict) -> dict:
        return fe.record_crop_harvest(self.db, dict(data or {}))

    @expose
    def export_harvest_to_storage(self, harvest_id: int, location: str = "",
                                  min_stock_threshold: float = 0.0) -> dict:
        return fe.export_harvest_to_storage(
            self.db, int(harvest_id), location=location or "",
            min_stock_threshold=float(min_stock_threshold or 0.0),
        )

    @expose
    def delete_crop_harvest(self, row_id: int) -> bool:
        rid = int(row_id)
        row = self.db.con.execute("SELECT exported_to_storage FROM crop_harvests WHERE id=?", (rid,)).fetchone()
        if row is None:
            raise ValueError("Récolte introuvable.")
        if int(row["exported_to_storage"] or 0):
            raise ValueError("Cette récolte a déjà été exportée vers l'entrepôt.")
        self.db.delete("crop_harvests", rid)
        return True
