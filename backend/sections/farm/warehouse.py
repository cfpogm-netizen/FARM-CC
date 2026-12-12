"""WarehouseMixin — Entrepôt & stocks.

Extrait de l'ancien ``ExpansionMixin`` (``backend/sections/farm/expansion.py``),
regroupé par domaine ; helpers importés depuis ``backend.api._core``.
"""
from __future__ import annotations

from ...api._core import L, base64, expose, fe


class WarehouseMixin:
    """Entrepôt & stocks."""

    @expose
    def warehouse_overview(self, category: str = "", low_only: bool = False, search: str = "") -> dict:
        return fe.warehouse_overview(
            self.db,
            category=category or "",
            low_only=bool(low_only),
            search=search or "",
        )

    @expose
    def clean_warehouse_placeholders(self) -> dict:
        return fe.clean_warehouse_placeholders(self.db)

    @expose
    def list_species_feeds(self, code: str) -> dict:
        return fe.list_species_feeds(self.db, code)

    @expose
    def link_species_feed(self, code: str, warehouse_item_id: int,
                          custom_name: str = "", ration_share_note: str = "") -> dict:
        return fe.link_species_feed(
            self.db, code, int(warehouse_item_id),
            custom_name=custom_name or "",
            ration_share_note=ration_share_note or "",
        )

    @expose
    def unlink_species_feed(self, code: str, link_or_wh_id: int) -> dict:
        return fe.unlink_species_feed(self.db, code, int(link_or_wh_id))

    @expose
    def save_warehouse_item(self, data: dict) -> int:
        return fe.save_warehouse_item(self.db, dict(data or {}))

    @expose
    def adjust_warehouse_stock(self, item_id: int, delta: float, movement_type: str = "adjustment",
                               reason: str = "", movement_date: str | None = None) -> dict:
        return fe.adjust_warehouse_item(
            self.db, int(item_id), float(delta), movement_type=movement_type or "adjustment",
            reason=reason or "", movement_date=movement_date or None,
        )

    @expose
    def delete_warehouse_item(self, row_id: int) -> bool:
        rid = int(row_id)
        if not self.db.con.execute("SELECT 1 FROM warehouse_items WHERE id=?", (rid,)).fetchone():
            raise ValueError("Article introuvable.")
        self.db.con.execute("DELETE FROM warehouse_movements WHERE item_id=?", (rid,))
        self.db.con.execute("DELETE FROM species_feed_links WHERE warehouse_item_id=?", (rid,))
        self.db.con.commit()
        self.db.delete("warehouse_items", rid)
        return True

    # Consolidation 3.0 — parcelles fourragères & fournisseurs gérés depuis l'entrepôt

    @expose
    def warehouse_forage_overview(self) -> dict:
        return fe.warehouse_forage_overview(self.db)

    @expose
    def fodder_export_plot_harvest(self, plot_id: int, fresh_kg: float | None = None) -> dict:
        res = fe.export_fodder_plot_harvest(self.db, int(plot_id), None if fresh_kg in (None, "") else float(fresh_kg))
        self._fodder_invalidate()
        return res

    @expose
    def record_supplier_delivery(self, line_id: int, units: float, delivery_date: str | None = None) -> dict:
        res = fe.record_supplier_delivery(self.db, int(line_id), float(units or 0.0), str(delivery_date or ""))
        self._fodder_invalidate()
        return res
