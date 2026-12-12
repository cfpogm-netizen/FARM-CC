"""OperationsMixin — Tâches & alertes, coûts, fiches, CRUD générique.

Extrait de ``backend/api.py`` (comportement inchangé) ; helpers de niveau
module importés depuis ``_core``.
"""
from __future__ import annotations

import math
from urllib.parse import urlparse

from ...api._core import (
    KIND_TABLE, L, Path,
    _num, _seen_utc, _translate_notif,
    base64, costs_service, date,
    datetime, effectif_category_label, expose, fe,
    json, phase_for_group, schema,
    tempfile, timedelta, timeframe_for_state,
    timezone
)


class OperationsMixin:
    """Tâches & alertes, coûts, fiches, CRUD générique."""
    @staticmethod
    def _agricultural_plan_payload(data: dict) -> dict:
        data = dict(data or {})
        required = {
            "owner_name": "Propriétaire de la parcelle",
            "plot_number": "N° de parcelle",
            "coordinates": "Coordonnées",
            "season": "Saison",
            "current_status": "Statut actuel",
            "target_crop": "Culture cible",
            "previous_crop": "Culture précédente",
        }
        clean = {}
        for key, label in required.items():
            value = str(data.get(key) or "").strip()
            if not value:
                raise ValueError(f"{label} : renseignement obligatoire.")
            clean[key] = value[:160]

        coords = clean["coordinates"].replace(";", ",")
        parts = [part.strip() for part in coords.split(",")]
        if len(parts) != 2:
            raise ValueError("Coordonnées : utilisez le format latitude, longitude.")
        try:
            latitude, longitude = (float(part) for part in parts)
        except ValueError:
            raise ValueError("Coordonnées : latitude et longitude doivent être numériques.") from None
        if not (-90 <= latitude <= 90 and -180 <= longitude <= 180):
            raise ValueError("Coordonnées : latitude ou longitude hors limites.")
        clean["coordinates"] = f"{latitude:.6f}, {longitude:.6f}"

        try:
            area = float(str(data.get("area_ha") or "").replace(",", "."))
        except ValueError:
            raise ValueError("Superficie : saisissez une valeur numérique.") from None
        if not math.isfinite(area) or area <= 0:
            raise ValueError("Superficie : la valeur doit être strictement positive.")
        clean["area_ha"] = round(area, 3)

        status = clean["current_status"].lower()
        if status not in {"planned", "in_progress", "completed", "suspended"}:
            raise ValueError("Statut actuel : valeur non reconnue.")
        clean["current_status"] = status

        map_url = str(data.get("map_url") or "").strip()
        if map_url:
            parsed = urlparse(map_url)
            if parsed.scheme != "https" or not parsed.netloc:
                raise ValueError("Lien cartographique : utilisez une adresse HTTPS.")
            host = (parsed.hostname or "").lower()
            if not (host == "google.com" or host.endswith(".google.com") or host == "goo.gl" or host.endswith(".goo.gl")):
                raise ValueError("Lien cartographique : utilisez Google Maps ou Google Earth.")
            clean["map_url"] = map_url[:1000]
        else:
            clean["map_url"] = None

        raw_boundary = data.get("boundary_coords")
        if raw_boundary in (None, "", []):
            clean["boundary_coords"] = None
        else:
            if isinstance(raw_boundary, str):
                try:
                    points = json.loads(raw_boundary)
                except json.JSONDecodeError:
                    raise ValueError("Limites de la parcelle : format JSON invalide.") from None
            else:
                points = raw_boundary
            if not isinstance(points, list) or len(points) < 3 or len(points) > 250:
                raise ValueError("Limites de la parcelle : tracez au moins 3 sommets valides.")
            normalized_points = []
            for pt in points:
                if isinstance(pt, dict):
                    lat_v, lng_v = pt.get("lat"), pt.get("lng")
                elif isinstance(pt, (list, tuple)) and len(pt) == 2:
                    lat_v, lng_v = pt[0], pt[1]
                else:
                    raise ValueError("Limites de la parcelle : sommet de polygone invalide.")
                try:
                    plat = float(lat_v)
                    plng = float(lng_v)
                except (TypeError, ValueError):
                    raise ValueError("Limites de la parcelle : coordonnées de sommet invalides.") from None
                if not (math.isfinite(plat) and math.isfinite(plng) and -90 <= plat <= 90 and -180 <= plng <= 180):
                    raise ValueError("Limites de la parcelle : coordonnées hors limites.")
                normalized_points.append({"lat": round(plat, 6), "lng": round(plng, 6)})
            clean["boundary_coords"] = json.dumps(normalized_points)
        return clean

    @expose
    def agricultural_plans(self) -> list[dict]:
        return self.db.rows("agricultural_plans", "updated_at DESC, id DESC")

    @expose
    def save_agricultural_plan(self, data: dict) -> int:
        payload = self._agricultural_plan_payload(data)
        row_id = data.get("id")
        row_id = int(row_id) if row_id not in (None, "", "0") else None
        payload["updated_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
        if row_id is None:
            return self.db.insert("agricultural_plans", payload)
        if not self.db.con.execute(
            "SELECT 1 FROM agricultural_plans WHERE id=?", (row_id,)
        ).fetchone():
            raise ValueError("Plan agricole introuvable.")
        self.db.update("agricultural_plans", row_id, payload)
        return row_id

    @expose
    def delete_agricultural_plan(self, plan_id: int) -> bool:
        row_id = int(plan_id)
        if not self.db.con.execute(
            "SELECT 1 FROM agricultural_plans WHERE id=?", (row_id,)
        ).fetchone():
            raise ValueError("Plan agricole introuvable.")
        self.db.delete("agricultural_plans", row_id)
        return True

    # ------------------------------------------------------ tasks, alerts
    @expose
    def add_task(self, p: dict) -> int:
        kind = p.get("animal_type", "cow")
        animal_id = 0 if kind == "herd" else int(p["animal_id"])
        title = (p.get("title") or "").strip()
        if not title:
            raise ValueError("Donnez un titre à la tâche.")
        return self.db.add_care_task(kind, animal_id, title, p["due_date"], p.get("details") or None)

    @expose
    def complete_task(self, task_id: int) -> bool:
        self.db.update("care_tasks", int(task_id), {"completed": 1})
        return True

    @expose
    def worker_devices(self) -> list[dict]:
        """Tablets registered with the server — the workers a task can be sent to.

        Recently seen devices come first and are flagged ``online`` so the Tasks
        page can offer the connected workers before the other ones."""
        now = datetime.now(timezone.utc)
        out = []
        for w in self.db.list_workers():
            if w.get("revoked"):
                continue
            name = str(w.get("user_name") or "").strip() or str(w.get("device_name") or "")
            raw_seen = str(w.get("last_seen_at") or "")
            # « connecté » = le serveur a eu des nouvelles de la tablette il y a
            # moins de 5 minutes (last_seen_at est enregistré en UTC).
            seen = _seen_utc(raw_seen)
            online = bool(seen and (now - seen) < timedelta(minutes=5))
            out.append({"device_id": str(w.get("device_id") or ""), "name": name,
                        "device_name": str(w.get("device_name") or ""),
                        "last_seen_at": raw_seen, "online": online})
        out.sort(key=lambda w: (not w["online"], w["name"].lower()))
        return out

    @expose
    def add_special_task(self, p: dict) -> int:
        """Create a task for a farm worker from the Tasks page.

        It is shown in that worker's tablet under « Tâches spéciales »; when the
        worker ticks off every item the tablet sends it back, the task lands in
        the server's task history attributed to that worker (with a notification).
        """
        p = p or {}
        title_fr = str(p.get("title_fr") or p.get("title") or "").strip()
        title_ar = str(p.get("title_ar") or "").strip()
        # Le titre peut être saisi en français ou en arabe : la langue laissée
        # vide reprend l'autre, pour que la tâche s'affiche partout.
        if not (title_fr or title_ar):
            raise ValueError("Donnez un titre à la tâche.")
        if not title_fr:
            title_fr = title_ar
        if not title_ar:
            title_ar = title_fr
        # The worker the task is aimed at: picked from the tablets registered
        # with the server, so it is sent to the right one.
        want_device = str(p.get("worker_device_id") or "").strip()
        if not want_device:
            raise ValueError("Choisissez le worker à qui envoyer la tâche.")
        target = next((w for w in self.db.list_workers()
                       if str(w.get("device_id") or "") == want_device and not w.get("revoked")), None)
        if target is None:
            raise ValueError("Ce worker n'est plus connecté au serveur. Actualisez la liste des workers.")
        kind = str(p.get("kind") or "vet").strip()[:24] or "vet"
        due = str(p.get("due_date") or "").strip()[:10]
        notes = str(p.get("notes") or "").strip()[:500]
        raw_pen = str(p.get("pen_id") or "").strip()
        pen_id = int(raw_pen) if raw_pen not in ("", "0") else None
        # Optional animal the task is about → one checklist item for the worker.
        items: list[dict] = []
        animal_type = str(p.get("animal_type") or "herd").strip()
        raw_animal = str(p.get("animal_id") or "").strip()
        table = KIND_TABLE.get(animal_type)
        if table and raw_animal not in ("", "0"):
            with self.db._lock:
                row = self.db.con.execute(
                    f"SELECT id, number FROM {table} WHERE id=?", (int(raw_animal),)
                ).fetchone()
            if row is not None:
                items.append({"animal_id": int(row["id"]),
                              "animal_number": str(row["number"] or ""), "kind": animal_type})
        elif animal_type not in ("", "herd") and raw_animal not in ("", "0"):
            with self.db._lock:
                try:
                    aid_num = int(raw_animal)
                except ValueError:
                    aid_num = None
                row = None
                if aid_num is not None:
                    row = self.db.con.execute(
                        "SELECT id, animal_type_code, tag_or_batch, name, pen_id FROM species_animals "
                        "WHERE id=? AND LOWER(animal_type_code)=LOWER(?)",
                        (aid_num, animal_type),
                    ).fetchone()
                if row is None:
                    row = self.db.con.execute(
                        "SELECT id, animal_type_code, tag_or_batch, name, pen_id FROM species_animals "
                        "WHERE LOWER(animal_type_code)=LOWER(?) AND LOWER(tag_or_batch)=LOWER(?)",
                        (animal_type, raw_animal),
                    ).fetchone()
            if row is not None:
                if pen_id is None and row["pen_id"] not in (None, "", 0, "0"):
                    pen_id = int(row["pen_id"])
                items.append({
                    "animal_id": int(row["id"]),
                    "animal_number": str(row["tag_or_batch"] or row["name"] or ""),
                    "kind": str(row["animal_type_code"] or animal_type),
                })
        if not items:
            # General task (whole herd / no specific animal): a single item the
            # worker checks off — the tablet completes the task once all items
            # are done, so a task always carries at least one.
            items.append({"animal_id": None, "animal_number": "", "kind": "task"})
        target_name = (str(target.get("user_name") or "").strip()
                       or str(target.get("device_name") or "").strip())
        return self.db.add_worker_special_task(title_fr, title_ar, kind, pen_id, notes,
                                              due, items,
                                              assigned_device_id=want_device,
                                              assigned_name=target_name)

    @expose
    def delete_special_task(self, task_id: int) -> bool:
        return self.db.delete_worker_special_task(task_id)

    @expose
    def alerts(self) -> dict:
        cfg, cows, heifers, calves = self._herd()
        raw_cows, raw_heifers = self._enriched_cows_heifers()
        stats = L.herd_stats(raw_cows, self.db.rows("calves"), raw_heifers, self.today, cfg)
        tasks = [t for t in self.db.rows("care_tasks", "due_date") if not t["completed"]]
        for t in tasks:
            t["number"] = self._animal_number(t["animal_type"], t["animal_id"])
            t["overdue"] = bool(L._d(t, "due_date") and L._d(t, "due_date") < self.today)
        by_number = {(r["kind"], r["number"]): r for r in cows + heifers + calves}
        groups = []
        for key, label, default_kind in (
            ("alert_ia_repeat", "ia_repeat", "cow"),
            ("alert_heifer_ia_repeat", "heifer_ia_repeat", "heifer"),
            ("alert_calving", "calving", "cow"),
            ("alert_dry", "dry", "cow"),
            ("alert_ia", "ia", "cow"),
            ("alert_dg", "dg", "cow"),
            ("alert_heifer_dg", "heifer_dg", "heifer"),
            ("alert_weaning", "weaning", "calf"),
        ):
            groups.append({"type": label, "animals": [
                {"number": n,
                 "id": by_number.get((default_kind, n), {}).get("id"),
                 "kind": default_kind}
                for n in stats[key]]})
        sp_ia_alerts = fe.species_insemination_alerts(self.db)
        groups.append({
            "type": "species_ia_repeat",
            "animals": [
                {
                    "number": a["number"],
                    "id": a["id"],
                    "kind": a["kind"],
                    "species_code": a["species_code"],
                    "species_name_fr": a.get("species_name_fr"),
                    "species_name_ar": a.get("species_name_ar"),
                    "n_ia": a["n_ia"],
                }
                for a in sp_ia_alerts
            ],
        })
        lang = cfg.get("language", "fr")
        notifications = self.db.recent_notifications(30)
        if lang == "ar":
            notifications = [{**n, "title": _translate_notif(n.get("title", ""), lang),
                              "message": _translate_notif(n.get("message", ""), lang)}
                             for n in notifications]
        withdrawals = [self._withdrawal(w) for w in self.db.active_withdrawals(self.today)]
        payload = {
            "groups": groups,
            "tasks": tasks,
            "notifications": notifications,
            "heartbeat_alerts": self.db.recent_alert_history(30),
            "unread_heartbeat": self.db.unread_alert_history_count(),
            "unread_notifications": self.db.unread_count(),
            "withdrawals": withdrawals,
        }
        all_keys = self._current_alert_keys(payload)
        seen_set = self._seen_alert_keys(cfg)
        unseen_operational = sum(1 for k in all_keys if k not in seen_set)
        payload["unread_operational"] = unseen_operational
        payload["badge_count"] = (
            payload["unread_notifications"]
            + payload["unread_heartbeat"]
            + unseen_operational
        )
        return payload

    def _current_alert_keys(self, payload: dict) -> list[str]:
        keys: list[str] = []
        for g in payload.get("groups") or []:
            gtype = str(g.get("type") or "")
            for a in g.get("animals") or []:
                keys.append(f"grp:{gtype}:{a.get('kind') or 'cow'}:{a.get('number') or ''}")
        for t in payload.get("tasks") or []:
            if t.get("overdue"):
                keys.append(f"task:{t.get('id')}:{t.get('due_date') or ''}")
        for w in payload.get("withdrawals") or []:
            keys.append(f"wd:{w.get('id') or w.get('animal_id')}:{w.get('withdrawal_until') or ''}")
        return keys

    def _seen_alert_keys(self, cfg: dict | None = None) -> set[str]:
        raw = str((cfg if cfg is not None else self._cfg()).get("alerts_seen_keys") or "[]")
        try:
            parsed = json.loads(raw)
            if isinstance(parsed, list):
                return {str(k) for k in parsed}
        except Exception:
            pass
        return set()

    @expose
    def mark_notifications_read(self) -> bool:
        self.db.mark_notifications_read()
        self.db.mark_alert_history_read()
        try:
            current = self.alerts()
            keys = self._current_alert_keys(current)[-1000:]
            self.db.set_setting("alerts_seen_keys", json.dumps(keys, ensure_ascii=False))
        except Exception:
            pass
        return True

    @expose
    def clear_notifications(self) -> bool:
        self.db.clear_notifications()
        return True

    @expose
    def milk_log_detail(self, log_id: int) -> dict | None:
        return self.db.worker_job_log_entry(log_id)

    @expose
    def heartbeat_poll(self, force: bool = False) -> dict:
        new_alerts = self.heartbeat.pulse(force=bool(force))
        return {
            "new_alerts": new_alerts,
            "recent": self.db.recent_alert_history(30),
            "unread": self.db.unread_alert_history_count(),
        }

    @expose
    def mark_heartbeat_read(self, alert_id: int | None = None) -> bool:
        self.db.mark_alert_history_read(int(alert_id) if alert_id is not None else None)
        return True

    @expose
    def evaluate_interventions(self, trigger_point: str, metrics: dict | None = None) -> list:
        lang = self._cfg().get("language", "fr")
        return self.heartbeat.evaluate_interventions(str(trigger_point or ""), metrics or {}, lang=lang)

    # Note: ``costs()`` a été déplacé vers ``Financial management/backend/mixin.py`` (``FinanceMixin``).

    # ------------------------------------------------------------ records
    @expose
    def add_weight(self, p: dict) -> int:
        weight = _num(p.get("weight"), "Poids")
        if not 1 <= weight <= 1500:
            raise ValueError("Poids : valeur attendue entre 1 et 1500 kg.")
        return self.db.add_weight(p["animal_type"], int(p["animal_id"]), p["day"], weight, p.get("details") or None)

    @expose
    def add_animal(self, kind: str, p: dict) -> int:
        number = (p.get("number") or "").strip()
        if not number:
            raise ValueError("Le numéro de l'animal est obligatoire.")
        table = KIND_TABLE[kind]
        if any(str(r["number"]).strip() == number for r in self.db.rows(table)):
            raise ValueError(f"Le numéro {number} existe déjà.")
        allowed = {"cow": ("race", "lactation_no", "last_calving", "notes"),
                   "heifer": ("birth", "notes"), "calf": ("sex", "mother", "birth", "notes")}[kind]
        data = {"number": number, **{k: (p.get(k) or None) for k in allowed}}
        for key in ("last_calving", "birth"):
            if data.get(key):
                parsed = L.parse_date(data[key])
                if parsed is None:
                    raise ValueError("Date invalide.")
                data[key] = parsed.isoformat()
        if data.get("lactation_no") is not None:
            data["lactation_no"] = int(_num(data["lactation_no"], "Rang de lactation"))
        row_id = self.db.insert(table, data)
        if kind == "calf":
            self.db.assign_calves_to_nursrie(self.today)
        return row_id

    @expose
    def undo_last_change(self) -> bool:
        return bool(self.db.undo_last_change())

    @expose
    def preview_undo(self) -> dict | None:
        return self._build_undo_preview()

    @expose
    def backup_now(self) -> str:
        hook = self.hooks.get("backup")
        if not hook:
            raise ValueError("La sauvegarde manuelle n'est pas disponible dans ce mode.")
        return str(hook() or "")

    @expose
    def backup_export(self) -> dict:
        import base64
        import tempfile
        from datetime import datetime

        filename = f"animals_farm_sauvegarde_{datetime.now():%Y%m%d_%H%M%S}.db"
        with tempfile.TemporaryDirectory(prefix="gt_backup_") as tmpdir:
            dest = Path(tmpdir) / filename
            self.db.backup(dest)
            payload = dest.read_bytes()
        return {
            "name": filename,
            "mime": "application/x-sqlite3",
            "data": base64.b64encode(payload).decode("ascii"),
        }

    # =========================================================== CRUD générique
    @staticmethod
    def _table_label(table: str) -> str:
        return {
            "costs": "Coûts", "feeds": "Aliments", "cow_groups": "Groupes de vaches",
            "health_campaigns": "Campagnes sanitaires", "pens": "Parcs", "alerts": "Alertes",
            "weights": "Pesées", "care_tasks": "Tâches de suivi", "effectif_monthly": "Effectif mensuel",
            "expected_births": "Naissances prévues", "milk": "Relevés laitiers",
            "milk_center_payments": "Paiements laitiers", "transactions": "Transactions",
            "animal_types": "Espèces animales", "species_animals": "Sujets / Lots par espèce",
            "species_nutrition_logs": "Nutrition (espèces)", "species_health_logs": "Santé (espèces)",
            "species_production_logs": "Production (espèces)", "species_custom_logs": "Fiches de suivi (espèces)",
            "crop_types": "Types de cultures",
            "crop_cultivations": "Parcelles cultivées", "crop_care_logs": "Interventions cultures",
            "crop_harvests": "Récoltes", "warehouse_items": "Entrepôt (stocks)",
            "warehouse_movements": "Mouvements de stock", "farm_personnel": "Personnel",
        }.get(table, table)

    def _enrich_record(self, table: str, row: dict) -> dict:
        out = dict(row)
        for field in schema.spec(table)["fields"]:
            if field["type"] == "choice":
                out[field["key"] + "_label"] = schema.label(table, field["key"], row.get(field["key"]))
        if table == "costs":
            cat_val = str(row.get("category") or "other").lower()
            custom_cat = str(row.get("custom_category") or "").strip()
            out["category_label"] = custom_cat if (cat_val == "custom" and custom_cat) else self._cost_category_label(cat_val)
        elif table == "feeds":
            qty = float(row.get("qty") or 0)
            ms = float(row.get("ms") or 0)
            price = float(row.get("price") or 0)
            out["ms_kg"] = round(qty * ms / 100, 2) if qty else None
            out["cost"] = round(qty * price, 2) if qty else None
        elif table == "cow_groups":
            out["intake_range"] = f"{row.get('intake_min') or '—'} – {row.get('intake_max') or '—'}"
            out["phase"] = phase_for_group(row, self.db.inra_requirements(), self._cfg())
            frame = timeframe_for_state(row.get("physio_state"), self.db.inra_requirements(), self._cfg())
            override = row.get("phase_override")
            if override not in (None, ""):
                out["phase_days"] = f"règle de phase {str(override).strip()}"
            elif frame is None:
                out["phase_days"] = "—"
            elif frame["phase"] == 4:
                out["phase_days"] = f"{frame['days_before_calving']} j avant vêlage"
            else:
                out["phase_days"] = f"{frame['start']}–{frame['end']} j"
        elif table == "pens":
            species_code = (row.get("animal_type_code") or "cows").strip() or "cows"
            if species_code == "cows":
                occupied = self.db.con.execute(
                    "SELECT COUNT(*) FROM animals WHERE current_pen_id=?", (row["id"],)).fetchone()[0]
            else:
                occupied = int(self.db.con.execute(
                    "SELECT COALESCE(SUM(count), 0) FROM species_animals WHERE pen_id=? AND status='active'",
                    (row["id"],)).fetchone()[0] or 0)
            capacity = int(row.get("capacity") or 0)
            is_ar = self._cfg().get("language", "fr") == "ar"
            full_suffix = (" — ممتلئ" if is_ar else " — plein") if (capacity and occupied >= capacity) else ""
            out["occupied"] = occupied
            out["occupancy"] = (f"{occupied} / {capacity}{full_suffix}" if capacity else str(occupied))
            out["occupancy_pct"] = round(occupied / capacity * 100, 1) if capacity > 0 else 0.0
            out["shape"] = row.get("shape") or ("circle_oval" if row.get("habitat_type") == "pond" else "rectangle")
            out["habitat_type"] = row.get("habitat_type") or ("pond" if species_code == "fish" else "pen")
            out["status_label"] = schema.label(table, "status", row.get("status"))
        elif table == "alerts":
            out["animal_number"] = self._unified_number(row.get("animal_id"))
            out["pen_code"] = self._pen_code_for_animal(row.get("animal_id"))
        elif table in ("weights", "care_tasks"):
            out["animal_number"] = self._animal_number(row.get("animal_type"), row.get("animal_id"))
            out["animal_kind"] = schema.ANIMAL_KINDS.get(row.get("animal_type"), row.get("animal_type"))
            if table == "care_tasks":
                out["done_label"] = "Terminée" if row.get("completed") else "À faire"
        elif table == "effectif_monthly":
            out["category_label"] = effectif_category_label(row.get("category"))
        elif table == "milk":
            out["per_animal"] = L.milk_display(row).get("per_animal")
        elif table == "milk_center_payments":
            out["estimated"] = round(float(row.get("liters") or 0) * float(row.get("price_per_liter") or 0), 2)
        elif table == "transactions":
            is_ar = self._cfg().get("language", "fr") == "ar"
            out["animal_number"] = (row.get("cow_number")
                                    or self._animal_number(row.get("animal_type"), row.get("animal_id"))
                                    or (("القطيع" if is_ar else "Troupeau") if row.get("animal_type") == "herd" else ""))
        return out

    @staticmethod
    def _cost_category_label(value) -> str:
        return schema.COST_CATEGORIES.get(str(value or "other").lower(), str(value or ""))

    def _unified_number(self, animal_id) -> str | None:
        if animal_id in (None, ""):
            return None
        row = self.db.con.execute("SELECT number FROM animals WHERE id=?", (animal_id,)).fetchone()
        return row[0] if row else None

    def _pen_code_for_animal(self, animal_id) -> str | None:
        if animal_id in (None, ""):
            return None
        row = self.db.con.execute(
            "SELECT p.code FROM animals a LEFT JOIN pens p ON p.id=a.current_pen_id WHERE a.id=?",
            (animal_id,)).fetchone()
        return row[0] if row and row[0] else None

    @expose
    def form_spec(self, table: str) -> dict:
        spec = schema.spec(table)
        return {"table": table, "label": self._table_label(table),
                "noun": spec.get("noun", "élément"), "intro": spec.get("intro", ""),
                "fields": spec["fields"], "columns": spec["columns"],
                "defaults": schema.defaults(table)}

    @expose
    def records(self, table: str) -> dict:
        spec = schema.spec(table)
        rows = [self._enrich_record(table, row) for row in self.db.rows(table, spec.get("order", "id"))]
        return {"table": table, "label": self._table_label(table), "noun": spec.get("noun", "élément"),
                "intro": spec.get("intro", ""), "fields": spec["fields"], "columns": spec["columns"],
                "rows": rows, "count": len(rows), "defaults": schema.defaults(table)}

    def _check_unique(self, table: str, data: dict, row_id: int | None) -> None:
        keys = {"pens": ("code",), "cow_groups": ("name",), "effectif_monthly": ("month", "category"),
                "expected_births": ("date",)}.get(table)
        if not keys:
            return
        where = " AND ".join(f"{key}=?" for key in keys)
        values = [data.get(key) for key in keys]
        sql = f"SELECT id FROM {table} WHERE {where}" + (" AND id!=?" if row_id else "")
        if row_id:
            values.append(row_id)
        if self.db.con.execute(sql, values).fetchone():
            raise ValueError("Un enregistrement identique existe déjà.")

    @expose
    def save_record(self, table: str, data: dict) -> int:
        data = dict(data or {})
        row_id = data.pop("id", None)
        row_id = int(row_id) if row_id not in (None, "", "0") else None
        clean = schema.coerce(table, data)
        # Le stock des aliments vit dans l'entrepôt central (warehouse_items) :
        # créer/modifier une ligne d'aliment avec du stock (feeds.qty > 0) est refusé.
        if table == "feeds" and float(clean.get("qty") or 0) > 0:
            raise ValueError(
                "Le stock des aliments est géré dans l’Entrepôt central : "
                "ajoutez l’aliment dans « Entrepôt & Stocks » (puis liez-le à l’espèce) "
                "au lieu de stocker ici."
            )
        self._check_unique(table, clean, row_id)
        if table == "effectif_monthly":
            return self.db.set_effectif(clean["month"], clean["category"], clean["head_count"], clean.get("notes"))
        if table == "expected_births":
            return self.db.set_expected_birth(clean["date"], clean["number_of_births"], clean.get("notes"))
        if table == "weights" and row_id is None:
            return self.db.add_weight(clean["animal_type"], clean["animal_id"], clean["day"],
                                      clean["weight"], clean.get("details"))
        if table == "transactions" and row_id is None:
            return self.db.add_transaction(
                clean["day"], clean["category"], clean["amount"],
                description=clean.get("description"),
                animal_type=clean.get("animal_type"), animal_id=clean.get("animal_id"),
                tx_type=clean.get("tx_type") or "expense",
                scope=clean.get("scope") or "species",
                animal_type_code=clean.get("animal_type_code"),
                crop_type_code=clean.get("crop_type_code"),
            )
        if table == "milk_center_payments" and row_id is None:
            return self.db.record_milk_payment(clean["day"], clean["liters"], clean["price_per_liter"],
                                               clean.get("amount_paid") or 0, clean.get("details"))
        if table == "milk" and row_id is None:
            return self.db.insert("milk", clean)
        if row_id is None:
            result = self.db.insert(table, clean)
        else:
            if not self.db.con.execute(f"SELECT 1 FROM {table} WHERE id=?", (row_id,)).fetchone():
                raise ValueError("Enregistrement introuvable.")
            self.db.update(table, row_id, clean)
            result = row_id
        if table == "cow_groups":
            self.db.sync_group_pens()
            self.db.assign_cows_to_groups(self.today)
        return result

    @expose
    def delete_record(self, table: str, row_id: int) -> bool:
        schema.spec(table)
        row_id = int(row_id)
        if table == "pens":
            return fe.delete_habitat(self.db, row_id)
        if table == "species_animals":
            return fe.delete_species_animal(self.db, row_id)
        if table == "species_nutrition_logs":
            return fe.delete_species_nutrition(self.db, row_id)
        if table == "species_health_logs":
            return fe.delete_species_health(self.db, row_id)
        if table == "species_production_logs":
            return fe.delete_species_production(self.db, row_id)
        if table == "cow_groups":
            assigned = self.db.con.execute(
                "SELECT COUNT(*) FROM cows WHERE group_id=?", (row_id,)).fetchone()[0]
            if assigned:
                raise ValueError(f"Ce groupe contient {assigned} vache(s) ; transférez-les d'abord.")
            pen = self.db.con.execute(
                "SELECT id FROM pens WHERE group_id=?", (row_id,)).fetchone()
            if pen:
                occupied = self.db.con.execute(
                    "SELECT COUNT(*) FROM animals WHERE current_pen_id=?", (pen["id"],)).fetchone()[0]
                occupied_sp = self.db.con.execute(
                    "SELECT COALESCE(SUM(count),0) FROM species_animals "
                    "WHERE pen_id=? AND LOWER(COALESCE(status,'active')) IN ('active', 'sick')",
                    (pen["id"],),
                ).fetchone()[0]
                if occupied or occupied_sp:
                    raise ValueError(f"Le parc de ce groupe contient {occupied + occupied_sp} animal(aux) ; transférez-les d'abord.")
                fe.delete_habitat(self.db, int(pen["id"]))
            self.db.delete("cow_groups", row_id)
            self.db.sync_group_pens()
            return True
        if table == "effectif_monthly":
            self.db.delete_effectif(row_id)
        elif table == "expected_births":
            self.db.delete_expected_birth(row_id)
        else:
            self.db.delete(table, row_id)
        return True

