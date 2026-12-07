"""AssistantMixin — Assistant hors ligne.

Extrait de ``webui/api.py`` (comportement inchangé) ; helpers de niveau
module importés depuis ``_core``.
"""
from __future__ import annotations

from ._core import L, expose, farm_bot, re


class AssistantMixin:
    """Assistant hors ligne."""
    # ======================================================= Assistant hors ligne
    def _assistant_group_example(self) -> dict | None:
        """Pick a real group for assistant suggestion chips (never hardcode G1)."""
        try:
            self.db.ensure_default_cow_groups()
            groups = self.db.rows("cow_groups", "id")
        except Exception:                              # noqa: BLE001 - suggestions must not break
            return None
        if not groups:
            return None
        configured = self._cfg().get("ration_group")
        if configured not in (None, "", 0):
            for group in groups:
                if str(group.get("id")) == str(configured):
                    return group
        # Prefer a short code-like name (G1, T1, B2) for a concise chip.
        for group in groups:
            if re.fullmatch(r"[A-Za-z]{1,4}\s*-?\s*\d{1,3}", str(group.get("name") or "").strip()):
                return group
        return groups[0]

    @staticmethod
    def _assistant_group_label(group: dict | None) -> str:
        name = str((group or {}).get("name") or "").strip()
        if not name:
            return ""
        # "Haute production (30 L)" -> "Haute production" for a readable chip.
        return re.sub(r"\s*\([^)]*\)\s*$", "", name).strip() or name

    @expose
    def assistant_suggestions(self, lang: str | None = None) -> dict:
        cfg = self._cfg()
        # Use provided lang if valid, otherwise fall back to config
        effective_lang = lang if lang in ("fr", "ar", "en") else cfg.get("language", "fr")
        enabled = bool(int(cfg.get("assistant_enabled", 1) or 0))
        bot = farm_bot.get_default_assistant()
        bot._maybe_reload()
        kb_cfg = bot._knowledge.get("config") or {}
        sugg_map = kb_cfg.get("suggested_commands") or {}
        suggestions = list(sugg_map.get(effective_lang) or sugg_map.get("fr") or [])
        label = self._assistant_group_label(self._assistant_group_example())
        if label:
            suggestions = [s.replace("{group}", label) for s in suggestions]
        else:
            fallback = {"fr": "votre groupe", "en": "your group", "ar": "مجموعتكم"}.get(effective_lang, "your group")
            suggestions = [s.replace("{group}", fallback) for s in suggestions]
        return {"enabled": enabled, "suggestions": suggestions}

    @expose
    def assistant_ask(self, message: str = "", confirmed: bool = False,
                      cancelled: bool = False, pending: dict | None = None,
                      client_type: str = "desktop", session_id: str | None = None,
                      lang_override: str | None = None) -> dict:
        cfg = self._cfg()
        lang = lang_override if lang_override in ("fr", "ar", "en") else cfg.get("language", "fr")
        enabled = bool(int(cfg.get("assistant_enabled", 1) or 0))
        return farm_bot.ask_assistant(
            str(message or ""),
            db=self.db,
            today=self.today,
            lang=lang,
            enabled=enabled,
            confirmed=bool(confirmed),
            cancelled=bool(cancelled),
            pending=pending if isinstance(pending, dict) else None,
            client_type=str(client_type or "desktop"),
            session_id=str(session_id or "default"),
            settings_changed_hook=self.hooks.get("settings_changed"),
        )

    @expose
    def assistant_report(self, report_type: str = "overview", params: dict | None = None,
                         lang: str | None = None) -> dict:
        from asstant import mobile_adapter
        cfg = self._cfg()
        eff_lang = lang if lang in ("fr", "ar", "en") else cfg.get("language", "fr")
        return mobile_adapter.build_mobile_full_report(
            report_type=str(report_type or "overview"),
            params=params if isinstance(params, dict) else {},
            db=self.db,
            today=self.today,
            lang=eff_lang,
        )

    @expose
    def save_assistant_health_note(self, payload: dict | None = None) -> dict:
        import uuid

        p = dict(payload or {})
        day_iso = self.today.isoformat()
        species = str(p.get("species") or "cows").strip().lower()
        animal_type = str(p.get("animal_type") or ("cow" if species == "cows" else species)).strip().lower()
        animal_id = p.get("animal_id")
        animal_tag = str(p.get("animal_tag") or "").strip()
        pen_id = p.get("pen_id")
        title = str(p.get("title") or "Animal Health Observation").strip()[:160]
        summary = str(p.get("summary") or p.get("report_text") or title).strip()[:1000]
        top_cause = str(p.get("top_cause") or "").strip()[:140]

        if animal_type in ("cow", "heifer", "calf"):
            tbl = {"cow": "cows", "heifer": "heifers", "calf": "calves"}[animal_type]
            resolved_id = None
            if animal_id is not None:
                row = self.db.con.execute(f"SELECT id FROM {tbl} WHERE id=?", (int(animal_id),)).fetchone()
                if row:
                    resolved_id = int(row["id"])
            elif animal_tag:
                row = self.db.con.execute(
                    f"SELECT id FROM {tbl} WHERE LOWER(number)=LOWER(?)", (animal_tag,)
                ).fetchone()
                if row:
                    resolved_id = int(row["id"])
            if resolved_id is not None:
                ev_id = self.db.add_health_event(
                    animal_type,
                    resolved_id,
                    "vet_visit",
                    self.today,
                    details=summary,
                    user="assistant",
                )
                return {
                    "ok": True,
                    "saved_to": "events",
                    "record_id": ev_id,
                    "animal_type": animal_type,
                    "animal_id": resolved_id,
                    "event_date": day_iso,
                }

        if species != "cows" or animal_type not in ("cow", "heifer", "calf"):
            sp_code = species if species and species != "cows" else animal_type
            ref_id = int(animal_id) if animal_id is not None and animal_type == "species_animal" else None
            if ref_id is None and animal_tag:
                sa = self.db.con.execute(
                    "SELECT id, pen_id FROM species_animals WHERE LOWER(tag_or_batch)=LOWER(?) LIMIT 1",
                    (animal_tag,),
                ).fetchone()
                if sa:
                    ref_id = int(sa["id"])
                    if pen_id is None:
                        pen_id = sa["pen_id"]
            cur = self.db.con.execute(
                "INSERT INTO species_health_logs(animal_type_code, animal_ref_id, pen_id, event_type, "
                "event_date, title, treatment, notes) VALUES(?,?,?,?,?,?,?,?)",
                (
                    sp_code,
                    ref_id,
                    int(pen_id) if pen_id is not None else None,
                    "observation",
                    day_iso,
                    title,
                    top_cause or None,
                    summary,
                ),
            )
            self.db.con.commit()
            return {
                "ok": True,
                "saved_to": "species_health_logs",
                "record_id": cur.lastrowid,
                "species": sp_code,
                "event_date": day_iso,
            }

        note_key = f"health_obs_{day_iso}_{uuid.uuid4().hex[:8]}"
        cur = self.db.con.execute(
            "INSERT INTO notifications(key, created, category, severity, title, message, is_read) "
            "VALUES(?,?,?,?,?,?,0)",
            (note_key, day_iso, "health_observation", "warning", title, summary),
        )
        self.db.con.commit()
        return {
            "ok": True,
            "saved_to": "notifications",
            "record_id": cur.lastrowid,
            "event_date": day_iso,
        }

    @expose
    def mobile_alerts(self, since: str | None = None, force: bool = False,
                      user_name: str | None = None) -> dict:
        from asstant import mobile_adapter
        cfg = self._cfg()
        eff_lang = cfg.get("language", "fr")
        eff_user = str(user_name or cfg.get("owner_name") or cfg.get("user_name") or "").strip()
        hb = self.heartbeat_poll(force=bool(force))
        recent = list(hb.get("recent") or [])
        if since:
            s_clean = str(since).strip()
            recent = [a for a in recent if str(a.get("created_at") or "") > s_clean]
        adapted_hb = mobile_adapter.adapt_alerts_for_mobile(recent, lang=eff_lang, user_name=eff_user)
        adapted_new = mobile_adapter.adapt_alerts_for_mobile(list(hb.get("new_alerts") or []), lang=eff_lang, user_name=eff_user)
        return {
            "new_alerts": adapted_new,
            "recent": adapted_hb,
            "unread": int(hb.get("unread") or 0) + self.db.unread_count(),
            "language": eff_lang,
        }

    @expose
    def assistant_reload(self) -> dict:
        return farm_bot.reload_knowledge()

    @expose
    def assistant_training_state(self, lang_filter: str = "all") -> dict:
        from asstant import custom_training as ct
        lf = str(lang_filter or "all").strip().lower()
        entries = self.db.list_assistant_training(lang=lf if lf in ct.SUPPORTED_LANGS else None)
        all_entries = self.db.list_assistant_training()
        counts = {"all": len(all_entries), "ar": 0, "fr": 0, "en": 0}
        for e in all_entries:
            lg = e.get("lang")
            if lg in counts:
                counts[lg] += 1
        live_vars = ct.collect_farm_variables(self.db, today=self.today)
        return {
            "entries": entries,
            "counts": counts,
            "variables": [
                {**v, "current": live_vars.get(v["name"], 0)}
                for v in ct.VARIABLE_CATALOG
            ],
            "operators": [">", ">=", "<", "<=", "==", "!="],
            "entry_types": list(ct.SUPPORTED_ENTRY_TYPES),
            "langs": list(ct.SUPPORTED_LANGS),
        }

    @expose
    def assistant_training_save(self, payload: dict) -> dict:
        saved = self.db.save_assistant_training(payload or {})
        return {"saved": True, "entry": saved}

    @expose
    def assistant_training_toggle(self, entry_id: int, enabled: bool) -> dict:
        entry = self.db.toggle_assistant_training(int(entry_id), bool(enabled))
        return {"updated": True, "entry": entry}

    @expose
    def assistant_training_delete(self, entry_id: int) -> bool:
        return self.db.delete_assistant_training(int(entry_id))

    @expose
    def assistant_training_test(self, query: str = "", entry_id: int | None = None) -> dict:
        from asstant import custom_training as ct
        q = str(query or "").strip()
        if entry_id not in (None, "", 0) and not q:
            entry = self.db.get_assistant_training(int(entry_id))
            if not entry:
                raise ValueError("Élément introuvable.")
            res = ct.execute_entry(entry, self.db, today=self.today, user_message="")
            res["confidence"] = 1.0
            return {
                "query": (entry.get("triggers") or [entry.get("title")])[0],
                "matched": True,
                "lang": res["data"]["lang"],
                "response": res,
                "variables": ct.collect_farm_variables(self.db, today=self.today),
            }
        if not q:
            raise ValueError("Saisissez une question à tester.")
        bot = farm_bot.get_default_assistant()
        eff_lang = ct.detect_lang(q, default=self._cfg().get("language", "fr"))
        response = bot.ask(q, context={"db": self.db, "today": self.today, "lang": eff_lang})
        return {
            "query": q,
            "matched": str(response.get("action") or "") not in ("fallback", "did_you_mean"),
            "lang": (response.get("data") or {}).get("lang") or eff_lang,
            "response": response,
            "variables": ct.collect_farm_variables(self.db, today=self.today, user_message=q),
        }

