"""AddonsMixin — API backend pour les addons Lego, l'AI Office (.md) et le Harness."""
from __future__ import annotations

from asstant import ai_harness
from ...agents import addons_loader

from ...api._core import expose


class AddonsMixin:
    """Expose la gestion des addons, de l'espace AI Office et des approbations Harness."""

    # ------------------------------------------------------------- Lego Addons
    @expose
    def addon_list(self) -> dict:
        return {"addons": addons_loader.discover_addons()}

    @expose
    def addon_call(self, addon_id: str, action: str = "summary", params: dict | None = None) -> dict:
        return addons_loader.call_addon(
            str(addon_id or "").strip(),
            str(action or "summary").strip() or "summary",
            params if isinstance(params, dict) else {},
            core_db=self.db,
            api=self,
        )

    @expose
    def addon_verify(self, addon_id: str) -> dict:
        return ai_harness.verify_addon(str(addon_id or "").strip())

    @expose
    def addon_test(self, addon_id: str) -> dict:
        return ai_harness.test_addon(str(addon_id or "").strip(), core_db=self.db)

    @expose
    def addon_toggle(self, addon_id: str, enabled: bool) -> dict:
        aid = ai_harness.validate_addon_id(str(addon_id or "").strip())
        en = bool(enabled)
        if en:
            ver = ai_harness.test_addon(aid, core_db=self.db)
            if not ver.get("ok"):
                raise ValueError(
                    "Vérification et tests échoués avant activation : "
                    + "; ".join(ver.get("errors") or ["manifeste, syntaxe ou test invalide"])
                )
        res = addons_loader.set_addon_enabled(aid, en)
        return {**res, "addons": addons_loader.discover_addons()}

    @expose
    def addon_remove(self, addon_id: str) -> dict:
        aid = ai_harness.validate_addon_id(str(addon_id or "").strip())
        res = addons_loader.remove_addon(aid)
        try:
            import json as _json
            ai_harness.ensure_harness_schema(self.db)
            rows = self.db.con.execute(
                "SELECT id, args_json FROM ai_harness_approvals WHERE status='pending'"
            ).fetchall()
            now = ai_harness._utcnow_iso()
            stale_ids = []
            for r in rows:
                try:
                    args = _json.loads(r["args_json"] or "{}")
                except (ValueError, TypeError):
                    args = {}
                if str(args.get("addon_id") or "").strip().lower() == aid:
                    stale_ids.append(r["id"])
            if stale_ids:
                q = ",".join("?" for _ in stale_ids)
                self.db.con.execute(
                    f"UPDATE ai_harness_approvals SET status='rejected', resolved_at=? WHERE id IN ({q})",
                    [now, *stale_ids],
                )
                self.db.con.commit()
        except Exception:
            pass
        return {**res, "addons": addons_loader.discover_addons()}

    @expose
    def addon_asset(self, addon_id: str, rel_path: str) -> dict:
        aid = ai_harness.validate_addon_id(str(addon_id or "").strip())
        return addons_loader.read_addon_asset(aid, str(rel_path or ""))

    @expose
    def addon_set_theme(self, addon_id: str, theme: str) -> dict:
        aid = ai_harness.validate_addon_id(str(addon_id or "").strip())
        res = addons_loader.set_addon_theme(aid, str(theme or "glass").strip().lower())
        return {**res, "addons": addons_loader.discover_addons()}

    @expose
    def addon_templates(self) -> dict:
        return addons_loader.discover_templates()

    @expose
    def addon_create_widget_template(
        self, theme: str = "glass", addon_id: str = "", name: str = "", enable: bool = True
    ) -> dict:
        th = ai_harness.normalize_widget_theme(str(theme or "glass"), slot="nav,dashboard", category="widget")
        base_id = str(addon_id or "").strip()
        if base_id:
            aid = ai_harness.validate_addon_id(base_id)
        else:
            existing = {a["id"] for a in addons_loader.discover_addons()}
            idx = 1
            while f"widget_template_{idx}" in existing:
                idx += 1
            aid = f"widget_template_{idx}"
        title_fr = str(name or "").strip() or f"Modèle Widget ({th})"
        title_ar = f"قالب أداة ({th})" if not str(name or "").strip() else str(name).strip()
        res = ai_harness.scaffold_addon(
            aid,
            title_fr,
            name_ar=title_ar,
            description="Modèle de widget tableau de bord animé prêt à personnaliser par l’agent.",
            description_ar="قالب أداة لوحة تحكم متحركة جاهز للتخصيص بواسطة الوكيل.",
            category="widget",
            slot="nav,dashboard",
            icon="dashboard",
            theme=th,
            scopes=["read_farm"],
            template="animated_widget",
        )
        ver = ai_harness.verify_addon(aid)
        if not ver.get("ok"):
            raise ValueError("; ".join(ver.get("errors") or ["Erreur vérification modèle"]))
        if enable:
            addons_loader.set_addon_enabled(aid, True)
            res["enabled"] = True
        return {**res, "addons": addons_loader.discover_addons()}

    @expose
    def addon_create_panel_template(
        self,
        target_page: str = "dashboard",
        theme: str = "surface",
        addon_id: str = "",
        name: str = "",
        enable: bool = True,
    ) -> dict:
        clean_target = str(target_page or "dashboard").strip().lower().lstrip("#/")
        slot_val = clean_target if clean_target.startswith("page:") else f"page:{clean_target or 'dashboard'}"
        th = ai_harness.normalize_widget_theme(str(theme or "surface"), slot=slot_val, category="panel")
        base_id = str(addon_id or "").strip()
        if base_id:
            aid = ai_harness.validate_addon_id(base_id)
        else:
            existing = {a["id"] for a in addons_loader.discover_addons()}
            idx = 1
            while f"panel_template_{idx}" in existing:
                idx += 1
            aid = f"panel_template_{idx}"
        title_fr = str(name or "").strip() or f"Panneau ({clean_target or 'page'})"
        title_ar = f"لوحة ({clean_target or 'page'})" if not str(name or "").strip() else str(name).strip()
        res = ai_harness.scaffold_addon(
            aid,
            title_fr,
            name_ar=title_ar,
            description="Modèle de panneau fonctionnel dynamique prêt à intégrer dans une page existante.",
            description_ar="قالب لوحة وظائف ديناميكية جاهز للإدماج في صفحة حالية.",
            category="panel",
            slot=slot_val,
            icon="tools",
            theme=th,
            scopes=["read_farm"],
            template="function_panel",
        )
        ver = ai_harness.verify_addon(aid)
        if not ver.get("ok"):
            raise ValueError("; ".join(ver.get("errors") or ["Erreur vérification panneau"]))
        if enable:
            addons_loader.set_addon_enabled(aid, True)
            res["enabled"] = True
        return {**res, "addons": addons_loader.discover_addons()}

    # ------------------------------------------------------------ AI Office
    @expose
    def office_list(self, category: str | None = None, service: str | None = None,
                    include_system: bool = False) -> dict:
        cat = str(category).strip() if category else None
        svc = str(service).strip() if service else None
        return {
            "files": ai_harness.list_office_files(
                category=cat,
                service=svc,
                include_agent_history=False,
                include_system=bool(include_system),
            ),
            "categories": list(ai_harness.OFFICE_CATEGORIES),
            "services": list(ai_harness.OFFICE_SERVICE_KEYS),
        }

    @expose
    def office_read(self, rel_path: str) -> dict:
        return ai_harness.read_office_file(str(rel_path or ""))

    @expose
    def office_create_note(self, title: str = "", content: str = "",
                           service: str = "general", priority: str = "normal",
                           rel_path: str | None = None) -> dict:
        return ai_harness.create_technician_note(
            title=str(title or ""),
            content=str(content or ""),
            service=str(service or "general"),
            priority=str(priority or "normal"),
            rel_path=str(rel_path).strip() if rel_path else None,
        )

    @expose
    def office_save(self, rel_path: str, content: str, category: str | None = "analysis") -> dict:
        return ai_harness.write_office_file(
            str(rel_path or ""),
            str(content or ""),
            category=str(category).strip() if category else None,
            append=False,
        )

    @expose
    def office_delete(self, rel_path: str) -> dict:
        return ai_harness.delete_office_file(str(rel_path or ""))

    # ---------------------------------------------------- Hardware & Harness
    @expose
    def hardware_probe(self) -> dict:
        return ai_harness.probe_hardware()

    @expose
    def ai_harness_build_status(self) -> dict:
        return ai_harness.get_build_state()

    @expose
    def ai_harness_state(self, session_id: str | None = None, limit: int = 20) -> dict:
        sid = str(session_id).strip() if session_id else None
        return ai_harness.list_harness_state(self.db, session_id=sid, limit=int(limit or 20))

    @expose
    def ai_harness_approve(self, approval_id: str, decision: str) -> dict:
        res = ai_harness.resolve_approval_request(self.db, str(approval_id or ""), str(decision or ""))
        return {
            **res,
            "addons": addons_loader.discover_addons(),
        }
