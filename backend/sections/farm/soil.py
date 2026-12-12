"""SoilMixin — Analyses et capteurs de sol.

Extrait de l'ancien ``ExpansionMixin`` (``backend/sections/farm/expansion.py``),
regroupé par domaine ; helpers importés depuis ``backend.api._core``.
"""
from __future__ import annotations

from ...api._core import L, base64, expose, fe


class SoilMixin:
    """Analyses et capteurs de sol."""

    @expose
    def soil_overview(self, zone_code: str = "", date_from: str = "", date_to: str = "",
                      event_tag: str = "", lang: str | None = None) -> dict:
        eff_lang = str(lang or self._cfg().get("language", "fr") or "fr")
        return fe.soil_overview(
            self.db,
            zone_code=zone_code or "",
            date_from=date_from or "",
            date_to=date_to or "",
            event_tag=event_tag or "",
            lang=eff_lang,
        )

    @expose
    def soil_detect_material(self, protocols=None, probes=None) -> dict:
        return fe.detect_soil_materials(
            self.db,
            protocols=protocols,
            probes=probes if isinstance(probes, dict) else None,
        )

    @expose
    def soil_sensors(self) -> list[dict]:
        return fe.list_soil_sensors(self.db)

    @expose
    def soil_control_sensor(self, sensor_id, action: str, params: dict | None = None) -> dict:
        return fe.control_soil_sensor(
            self.db,
            sensor_id,
            str(action or ""),
            params=dict(params or {}) if isinstance(params, dict) else {},
            api=self,
            user="ui",
        )

    @expose
    def soil_page_elements(self) -> list[dict]:
        return fe.list_soil_page_elements(self.db, include_hidden=True)

    @expose
    def soil_manage_page_element(self, action: str, data: dict | None = None) -> dict:
        return fe.manage_soil_page_element(
            self.db,
            str(action or ""),
            dict(data or {}) if isinstance(data, dict) else {},
            user="ui",
        )

    @expose
    def soil_downloads_list(self) -> list[dict]:
        from asstant import ai_harness
        return ai_harness.list_downloaded_drivers()

    @expose
    def soil_download_driver(
        self,
        url: str,
        filename: str = "",
        expected_sha256: str = "",
        allow_private: bool = False,
        force_restart: bool = False,
    ) -> dict:
        from asstant import ai_harness
        return ai_harness.resumable_download_driver(
            str(url or ""),
            filename=str(filename or ""),
            expected_sha256=str(expected_sha256 or ""),
            allow_private=bool(allow_private),
            force_restart=bool(force_restart),
        )

    @expose
    def soil_install_driver(
        self,
        package_filename: str,
        addon_id: str = "",
        sensor_id: str = "",
        protocol: str = "",
        zone_code: str = "PLOT-1",
        enable: bool = True,
    ) -> dict:
        from asstant import ai_harness
        return ai_harness.install_driver_package(
            str(package_filename or ""),
            addon_id=str(addon_id or ""),
            sensor_id=str(sensor_id or ""),
            protocol=str(protocol or ""),
            zone_code=str(zone_code or "PLOT-1"),
            enable=bool(enable),
            db=self.db,
        )
