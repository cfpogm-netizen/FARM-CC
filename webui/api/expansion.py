"""ExpansionMixin — Animals Farm Expansion (enclos, bassins, personnel).

Extrait de ``webui/api.py`` (comportement inchangé) ; helpers de niveau
module importés depuis ``_core``.
"""
from __future__ import annotations

from ._core import L, base64, expose, fe


class ExpansionMixin:
    """Animals Farm Expansion (enclos, bassins, personnel)."""
    # ================================================= Animals Farm Expansion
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

    @expose
    def catalog_state(self) -> dict:
        return {
            "animal_types": fe.list_animal_types(self.db),
            "crop_types": fe.list_crop_types(self.db),
            "icon_catalog": fe.ICON_CATALOG,
            "habitat_types": list(fe.HABITAT_TYPES),
            "habitat_shapes": list(fe.HABITAT_SHAPES),
            "production_catalog": fe.PRODUCTION_TYPES_CATALOG,
            "production_calculation_methods": fe.PRODUCTION_CALCULATION_METHODS,
            "module_catalog": fe.ANIMAL_MODULE_CATALOG,
            "species_templates": fe.list_species_templates(),
        }

    @expose
    def save_animal_type(self, data: dict) -> dict:
        return fe.save_animal_type(self.db, dict(data or {}))

    @expose
    def toggle_animal_type(self, code: str, enabled: bool) -> dict:
        return fe.toggle_animal_type(self.db, code, bool(enabled))

    @expose
    def delete_animal_type(self, code: str) -> bool:
        return fe.delete_animal_type(self.db, code)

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
    def species_overview(self, code: str) -> dict:
        return fe.species_overview(self.db, code)

    @expose
    def save_species_animal(self, data: dict) -> int:
        return fe.save_species_animal(self.db, dict(data or {}))

    @expose
    def delete_species_animal(self, row_id: int) -> bool:
        return fe.delete_species_animal(self.db, int(row_id))

    @expose
    def set_species_headcount(self, code: str, target_count=None, delta=None) -> dict:
        return fe.set_species_headcount(self.db, code, target_count=target_count, delta=delta)

    @expose
    def set_species_animal_status(self, row_id: int, status: str) -> dict:
        return fe.set_species_animal_status(self.db, int(row_id), status)

    @expose
    def save_habitat(self, data: dict) -> dict:
        return fe.save_habitat(self.db, dict(data or {}))

    @expose
    def delete_habitat(self, pen_id: int) -> bool:
        return fe.delete_habitat(self.db, int(pen_id))

    @expose
    def save_species_nutrition(self, data: dict) -> dict:
        return fe.save_species_nutrition(self.db, dict(data or {}))

    @expose
    def delete_species_nutrition(self, row_id: int) -> bool:
        return fe.delete_species_nutrition(self.db, int(row_id))

    @expose
    def save_species_health(self, data: dict) -> int:
        return fe.save_species_health(self.db, dict(data or {}))

    @expose
    def delete_species_health(self, row_id: int) -> bool:
        return fe.delete_species_health(self.db, int(row_id))

    @expose
    def save_species_production(self, data: dict) -> int:
        return fe.save_species_production(self.db, dict(data or {}))

    @expose
    def delete_species_production(self, row_id: int) -> bool:
        return fe.delete_species_production(self.db, int(row_id))

    @expose
    def export_species_production_to_warehouse(self, row_id: int, location: str = "",
                                               min_stock_threshold: float = 0.0) -> dict:
        return fe.export_species_production_to_warehouse(
            self.db, int(row_id), str(location or ""), float(min_stock_threshold or 0.0)
        )

    # --------------------------------------------- custom menu sections (logs)
    @expose
    def list_species_custom_logs(self, code: str, section_key: str = "") -> list[dict]:
        return fe.list_species_custom_logs(self.db, code, section_key or "")

    @expose
    def save_species_custom_log(self, data: dict) -> dict:
        return fe.save_species_custom_log(self.db, dict(data or {}))

    @expose
    def delete_species_custom_log(self, row_id: int) -> bool:
        return fe.delete_species_custom_log(self.db, int(row_id))

    # ------------------------------------------------------- per-species tasks
    @expose
    def save_species_task(self, data: dict) -> int:
        d = dict(data or {})
        code = str(d.get("animal_type") or d.get("animal_type_code") or "").strip()
        if not code or not self.db.con.execute("SELECT 1 FROM animal_types WHERE code=?", (code,)).fetchone():
            raise ValueError("Espèce invalide.")
        title = str(d.get("title") or "").strip()
        parsed = L.parse_date(d.get("due_date"))
        if not title or parsed is None:
            raise ValueError("Tâche et échéance sont obligatoires.")
        try:
            animal_id = int(d.get("animal_id") or 0)
        except (TypeError, ValueError):
            raise ValueError("Sujet / lot invalide.") from None
        details = d.get("details") or None
        row_id = d.get("id")
        if row_id not in (None, "", 0, "0"):
            rid = int(row_id)
            task = self.db.con.execute("SELECT animal_type FROM care_tasks WHERE id=?", (rid,)).fetchone()
            if not task:
                raise ValueError("Tâche introuvable.")
            self.db.update("care_tasks", rid, {
                "animal_type": code, "animal_id": animal_id, "title": title,
                "due_date": parsed.isoformat(), "details": details,
            })
            return rid
        return self.db.add_care_task(code, animal_id, title, parsed.isoformat(), details)

    @expose
    def toggle_species_task(self, task_id: int, done: bool) -> bool:
        tid = int(task_id)
        if not self.db.con.execute("SELECT 1 FROM care_tasks WHERE id=?", (tid,)).fetchone():
            raise ValueError("Tâche introuvable.")
        self.db.update("care_tasks", tid, {"completed": 1 if done else 0})
        return True

    @expose
    def delete_species_task(self, task_id: int) -> bool:
        tid = int(task_id)
        if not self.db.con.execute("SELECT 1 FROM care_tasks WHERE id=?", (tid,)).fetchone():
            raise ValueError("Tâche introuvable.")
        self.db.delete("care_tasks", tid)
        return True

    # ------------------------------- Lego templates, groups, genealogy, growth
    @expose
    def list_species_templates(self) -> list[dict]:
        return fe.list_species_templates()

    @expose
    def apply_species_template(self, code: str, template_key: str = "", mode: str = "replace",
                               source_code: str = "") -> dict:
        return fe.apply_species_template(
            self.db,
            code,
            template_key=str(template_key or "").strip() or None,
            mode=str(mode or "replace"),
            source_code=str(source_code or "").strip() or None,
        )

    @expose
    def list_animal_groups(self, code: str) -> list[dict]:
        return fe.list_animal_groups(self.db, code)

    @expose
    def save_animal_group(self, code: str, data: dict) -> dict:
        return fe.save_animal_group(self.db, code, dict(data or {}))

    @expose
    def delete_animal_group(self, code: str, group_id: int) -> bool:
        return fe.delete_animal_group(self.db, code, int(group_id))

    @expose
    def evaluate_animal_groups(self, code: str, apply_assignments: bool = False) -> dict:
        return fe.evaluate_animal_groups(self.db, code, apply_assignments=bool(apply_assignments), today=self.today)

    @expose
    def species_genealogy(self, code: str, animal_id: int | str | None = None) -> dict:
        return fe.species_genealogy(self.db, code, animal_id)

    @expose
    def species_growth_summary(self, code: str) -> dict:
        return fe.species_growth_summary(self.db, code)

    @expose
    def save_species_weight(self, code: str, data: dict) -> dict:
        return fe.save_species_weight(self.db, code, dict(data or {}))

    @expose
    def delete_species_weight(self, code: str, weight_id: int) -> dict:
        return fe.delete_species_weight(self.db, code, int(weight_id))

    @expose
    def sync_stage_health_tasks(self, code: str) -> dict:
        return fe.sync_stage_health_tasks(self.db, code, today=self.today)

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
    def production_types_catalog(self) -> list[dict]:
        return list(fe.PRODUCTION_TYPES_CATALOG)

    # ================================================= Programme ovin (agneaux, 3 agnelages en 2 ans)
    @expose
    def sheep_program(self, code: str, card_tag: str = "") -> dict:
        lang = str(self._cfg().get("language", "fr") or "fr")
        return fe.sheep_program_summary(self.db, code, self.today,
                                        str(card_tag or "").strip(), lang)

    @expose
    def save_sheep_program(self, code: str, data: dict) -> dict:
        res = fe.save_sheep_program(self.db, code, dict(data or {}))
        return res

    @expose
    def toggle_sheep_task(self, code: str, task_key: str, done: bool) -> dict:
        return fe.toggle_sheep_task(self.db, code, str(task_key or ""), bool(done))

    @expose
    def get_species_settings(self, code: str) -> dict:
        res = fe.get_species_settings(self.db, code)
        if str(code or "").strip() == "cows":
            cfg = self._cfg()
            res["cow_setting_groups"] = [
                {
                    "title": title,
                    "fields": [
                        {"key": key, "label": self.SETTING_LABELS[key], "value": cfg.get(key)}
                        for key in keys if key != "notif_interval"
                    ],
                }
                for title, keys in self.SETTING_GROUPS
            ]
            res["cow_switches"] = [
                {"key": "dry_mandatory_vl14", "label": self.SETTING_SWITCHES["dry_mandatory_vl14"],
                 "value": bool(int(cfg.get("dry_mandatory_vl14", 1) or 0))}
            ]
            res["cow_phase_rules"] = self.ration_rules()
        return res

    @expose
    def save_species_settings(self, code: str, data: dict) -> dict:
        payload = dict(data or {})
        if str(code or "").strip() == "cows":
            cow_vals = payload.get("cow_values")
            cow_sw = payload.get("cow_switches")
            if (isinstance(cow_vals, dict) and cow_vals) or (isinstance(cow_sw, dict) and cow_sw):
                self.save_settings({"values": cow_vals or {}, "switches": cow_sw or {}})
            cow_pr = payload.get("cow_phase_rules")
            if isinstance(cow_pr, dict) and cow_pr:
                self.save_ration_rules(cow_pr)
        fe.save_species_settings(self.db, code, payload)
        return self.get_species_settings(code)

    @expose
    def reset_species_settings(self, code: str) -> dict:
        if str(code or "").strip() == "cows":
            for key in self.SETTING_LABELS:
                if key != "notif_interval":
                    self.db.set_setting(key, L.DEFAULT_SETTINGS[key])
            self.db.set_setting("dry_mandatory_vl14", L.DEFAULT_SETTINGS["dry_mandatory_vl14"])
            self.reset_ration_rules()
        fe.reset_species_settings(self.db, code)
        return self.get_species_settings(code)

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

    @expose
    def finance_analytics(self, date_from: str | None = None, date_to: str | None = None,
                          scope_filter: str = "all", species_code: str = "", crop_code: str = "") -> dict:
        return fe.financial_summary(
            self.db, date_from=date_from or None, date_to=date_to or None,
            scope_filter=scope_filter or "all", species_code=species_code or "", crop_code=crop_code or "",
        )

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
    def save_soil_analysis(self, data: dict) -> dict:
        return fe.save_soil_analysis(self.db, dict(data or {}))

    @expose
    def delete_soil_analysis(self, row_id: int) -> bool:
        return fe.delete_soil_analysis(self.db, int(row_id))

    @expose
    def ingest_soil_readings(self, payload) -> dict:
        return fe.ingest_soil_readings(self.db, payload)

    @expose
    def compare_soil_readings(self, before_id=None, after_id=None, zone_code: str = "",
                              intervention_ref: str = "", before_date: str = "",
                              after_date: str = "", lang: str | None = None) -> dict:
        eff_lang = str(lang or self._cfg().get("language", "fr") or "fr")
        b_id = int(before_id) if before_id not in (None, "", 0, "0") else None
        a_id = int(after_id) if after_id not in (None, "", 0, "0") else None
        return fe.compare_soil_readings(
            self.db,
            before_id=b_id,
            after_id=a_id,
            zone_code=zone_code or "",
            intervention_ref=intervention_ref or "",
            before_date=before_date or "",
            after_date=after_date or "",
            lang=eff_lang,
        )

    @expose
    def generate_soil_lab_report(self, zone_code: str = "", before_id=None, after_id=None,
                                 lang: str | None = None, save_to_office: bool = True) -> dict:
        eff_lang = str(lang or self._cfg().get("language", "fr") or "fr")
        b_id = int(before_id) if before_id not in (None, "", 0, "0") else None
        a_id = int(after_id) if after_id not in (None, "", 0, "0") else None
        return fe.generate_soil_lab_report(
            self.db,
            zone_code=zone_code or "",
            before_id=b_id,
            after_id=a_id,
            lang=eff_lang,
            save_to_office=bool(save_to_office),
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
    def register_soil_sensor(self, data: dict) -> dict:
        return fe.register_soil_sensor(self.db, dict(data or {}))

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





