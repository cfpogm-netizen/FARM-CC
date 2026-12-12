"""LegoMixin — Catalogue Lego, templates et sauvegarde.

Extrait de l'ancien ``ExpansionMixin`` (``backend/sections/farm/expansion.py``),
regroupé par domaine ; helpers importés depuis ``backend.api._core``.
"""
from __future__ import annotations

from ...api._core import L, base64, expose, fe


class LegoMixin:
    """Catalogue Lego, templates et sauvegarde."""

    @expose
    def backup_restore(self, data_b64: str) -> dict:
        raw = str(data_b64 or "").strip()
        if not raw:
            raise ValueError("Aucune donnée de sauvegarde reçue.")
        if raw.startswith("data:") and "," in raw:
            raw = raw.split(",", 1)[1]
        if len(raw) > 80_000_000:
            raise ValueError("Le fichier de sauvegarde est trop volumineux.")
        try:
            payload = base64.b64decode(raw, validate=True)
        except Exception:  # noqa: BLE001
            raise ValueError("Encodage base64 invalide pour le fichier de sauvegarde.") from None
        return self.db.restore_from_bytes(payload)

    # ================================================= Lego Catalog & Empty Starters

    @expose
    def lego_catalog_state(self, page_route: str = "") -> dict:
        return fe.lego_catalog_state(self.db, page_route=str(page_route or ""))

    @expose
    def list_lego_block_types(self) -> list[dict]:
        return fe.list_lego_block_types(self.db)

    @expose
    def list_lego_templates(self, block_type: str = "", include_disabled: bool = False) -> list[dict]:
        return fe.list_lego_templates(
            self.db, str(block_type or ""), include_disabled=bool(include_disabled)
        )

    @expose
    def save_lego_template(self, data: dict) -> dict:
        return fe.save_lego_template(self.db, dict(data or {}))

    @expose
    def list_lego_page_blocks(self, page_route: str = "", include_hidden: bool = False) -> list[dict]:
        return fe.list_lego_page_blocks(
            self.db, str(page_route or ""), include_hidden=bool(include_hidden)
        )

    @expose
    def save_lego_page_block(self, data: dict) -> dict:
        return fe.save_lego_page_block(self.db, dict(data or {}))

    @expose
    def delete_lego_page_block(self, block_id_or_key, page_route: str = "") -> bool:
        return fe.delete_lego_page_block(self.db, block_id_or_key, page_route=str(page_route or ""))
