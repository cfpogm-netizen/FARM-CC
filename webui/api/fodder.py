"""FodderMixin — Planification des fourrages.

Extrait de ``webui/api.py`` (comportement inchangé) ; helpers de niveau
module importés depuis ``_core``.
"""
from __future__ import annotations

import hashlib
import json
from datetime import date, timedelta

from ._core import expose, fe, fodder_engine


# Aliments de l'outil « تقدير احتياجات القطيع من الأعلاف » reliés au catalogue
# fourrager (fodder_feeds) par leur index. Les valeurs kg/prix ne servent que
# de repli si la base ne fournit pas encore l'aliment.
ESTIMATE_FEEDS: tuple[dict, ...] = (
    {"code": "em", "idx": 3, "name_ar": "سيلاج الذرة", "name_fr": "Ensilage de maïs", "unit": "بولة", "kg": 1350.0, "price": 16.0},
    {"code": "pa", "idx": 2, "name_ar": "التبن", "name_fr": "Paille", "unit": "حزمة", "kg": 18.4, "price": 25.0},
    {"code": "lf", "idx": 10, "name_ar": "الفصة الجافة", "name_fr": "Luzerne foin", "unit": "حزمة", "kg": 54.8, "price": 45.0},
    {"code": "le", "idx": 1, "name_ar": "الفصة الملفوفة", "name_fr": "Luzerne enrubannée", "unit": "", "kg": 0.0, "price": 45.0},
    {"code": "sb", "idx": 11, "name_ar": "نخالة القمح", "name_fr": "Son de blé", "unit": "قنطار", "kg": 100.0, "price": 23.0},
    {"code": "c18", "idx": 12, "name_ar": "مركّز VL 18%", "name_fr": "Concentré VL 18%", "unit": "قنطار", "kg": 100.0, "price": 60.0},
    {"code": "c16", "idx": 13, "name_ar": "مركّز VL 16%", "name_fr": "Concentré VL 16%", "unit": "قنطار", "kg": 100.0, "price": 60.0},
    {"code": "c14", "idx": 14, "name_ar": "مركّز VL 14%", "name_fr": "Concentré VL 14%", "unit": "قنطار", "kg": 100.0, "price": 60.0},
    {"code": "ml", "idx": 8, "name_ar": "الدبس", "name_fr": "Mélasse", "unit": "", "kg": 0.0, "price": 16.0},
    {"code": "lt", "idx": 16, "name_ar": "الحليب", "name_fr": "Lait", "unit": "", "kg": 0.0, "price": 65.0},
    {"code": "my", "idx": 21, "name_ar": "مثبّت السموم الفطرية", "name_fr": "Capteur de mycotoxines", "unit": "", "kg": 0.0, "price": 2000.0},
    {"code": "cmv", "idx": 17, "name_ar": "مكمّل CMV", "name_fr": "Complément CMV", "unit": "", "kg": 0.0, "price": 220.0},
)

# Correspondance entre les phases du moteur fourrager (0–8) et les stades de
# l'outil HTML (10 stades). Les phases 0–3 mois sont utilisées pour les deux
# sous-stades veaux 0–40 j et 40–90 j.
ESTIMATE_STAGE_PHASE: dict[str, int] = {
    "c1": 0, "c2": 1, "c0": 2, "y1": 3, "y2": 3,
    "y3": 4, "y4": 5, "y5": 6, "y6": 7, "y7": 8,
}


def _estimate_day(value) -> date | None:
    try:
        return date.fromisoformat(str(value or "")[:10])
    except (TypeError, ValueError):
        return None


class FodderMixin:
    """Planification des fourrages."""
    # ---------------------------------------------- planification des fourrages
    def _fodder_invalidate(self) -> None:
        self._fodder_cache = None

    @expose
    def fodder_state(self) -> dict:
        lang = self._cfg().get("language", "fr")
        if self._fodder_cache is None or self._fodder_cache.get("lang") != lang:
            state = self.db.fodder_get_state()
            results = fodder_engine.compute_all(state, lang=lang)
            self._fodder_cache = {
                "lang": lang,
                "state": state,
                "results": results,
                "phase_labels_ar": fodder_engine.PHASE_LABELS_AR,
                "phase_labels_fr": fodder_engine.PHASE_LABELS_FR,
                "calf_band_labels_ar": fodder_engine.CALF_BAND_LABELS_AR,
                "calf_band_labels_fr": fodder_engine.CALF_BAND_LABELS_FR,
                "crop_feed_indices": fodder_engine.CROP_FEED_INDICES,
            }
        res = dict(self._fodder_cache)
        res["warehouse_feed_links"] = fe.list_species_feeds(self.db, "cows")
        # L'estimateur « besoins du troupeau » est calculé à part : il s'appuie
        # sur les animaux individuels et sur la surcouche entrepôt, qui ne sont
        # pas dans le cache du planificateur.
        res["estimate"] = self._estimate_payload(self.db.fodder_get_state())
        return res

    # ------------------------------- estimateur des besoins du troupeau
    def _estimate_milk_by_cow(self) -> dict[str, float]:
        """Dernier relevé de lait par vache (colonne informative de l'outil)."""
        out: dict[str, float] = {}
        try:
            rows = self.db.con.execute(
                "SELECT c.cow_number, c.liters FROM cow_milk c "
                "JOIN (SELECT cow_number, MAX(day) AS d FROM cow_milk GROUP BY cow_number) m "
                "ON m.cow_number=c.cow_number AND m.d=c.day"
            ).fetchall()
        except Exception:
            return out
        for row in rows:
            try:
                out[str(row["cow_number"])] = float(row["liters"] or 0)
            except (TypeError, ValueError):
                continue
        return out

    @staticmethod
    def _estimate_ai_date(row: dict, count: int = 7) -> str:
        if row.get("iaf"):
            return str(row["iaf"])[:10]
        for i in range(count, 0, -1):
            value = row.get(f"ia{i}")
            if value:
                return str(value)[:10]
        return ""

    def _estimate_herd_from_animals(self, today: date, gestation: int, dry_days: int) -> list[dict]:
        """Effectifs individuels réels : vaches, génisses et veaux."""
        milk = self._estimate_milk_by_cow()
        rows: list[dict] = []
        for cow in self.db.rows("cows", "number"):
            last = str(cow.get("last_calving") or "")[:10]
            last_day = _estimate_day(last)
            ai = self._estimate_ai_date(cow)
            ai_day = _estimate_day(ai)
            expected = ""
            if ai_day:
                expected_day = ai_day + timedelta(days=gestation)
                # Une IA antérieure au dernier vêlage est périmée : on ne
                # démarre pas une nouvelle lactation dans le passé.
                if not last_day or expected_day > last_day:
                    expected = expected_day.isoformat()
            dry_day = _estimate_day(cow.get("dry_date"))
            dry = bool(dry_day and dry_day <= today)
            expected_day = _estimate_day(expected)
            if not dry and expected_day:
                # Tarissement seulement avant le vêlage : une date prévue déjà
                # passée signifie que la lactation a repris (stade c1).
                days_to_calving = (expected_day - today).days
                dry = 0 <= days_to_calving <= dry_days
            t = "T" if dry or (not last and not expected) else "L"
            rows.append({
                "id": str(cow.get("number") or ""), "t": t, "b": str(cow.get("race") or ""),
                "d": last or today.isoformat(), "n": expected,
                "m": milk.get(str(cow.get("number") or ""), ""), "kind": "cow",
            })
        for heifer in self.db.rows("heifers", "number"):
            birth = str(heifer.get("birth") or "")[:10]
            ai = self._estimate_ai_date(heifer, 5)
            ai_day = _estimate_day(ai)
            expected = (ai_day + timedelta(days=gestation)).isoformat() if ai_day else ""
            if expected:
                rows.append({
                    "id": str(heifer.get("number") or ""), "t": "L" if expected <= today.isoformat() else "T", "b": "",
                    "d": "", "n": expected, "m": "", "kind": "heifer",
                })
            else:
                rows.append({
                    "id": str(heifer.get("number") or ""), "t": "Y", "b": "",
                    "d": birth or today.isoformat(), "n": "", "m": "", "kind": "heifer",
                })
        for calf in self.db.rows("calves", "number"):
            birth = str(calf.get("birth") or "")[:10]
            rows.append({
                "id": str(calf.get("number") or ""), "t": "Y", "b": "",
                "d": birth or today.isoformat(), "n": "", "m": "", "kind": "calf",
            })
        return rows

    def _estimate_herd_from_groups(self, state: dict, today: date, gestation: int, dry_days: int) -> list[dict]:
        """Repli : groupes fourragers agrégés quand aucun animal individuel n'existe."""
        rows: list[dict] = []
        for group in state.get("cows") or []:
            label = str(group.get("label") or "V")
            count = max(0, min(500, int(round(float(group.get("count") or 0)))))
            last = str(group.get("last_calving") or "")[:10]
            ai = str(group.get("ai_date") or "")[:10]
            ai_day = _estimate_day(ai)
            expected = (ai_day + timedelta(days=gestation)).isoformat() if ai_day else ""
            expected_day = _estimate_day(expected)
            dry = bool(expected_day and 0 <= (expected_day - today).days <= dry_days)
            t = "T" if dry or not last else "L"
            for i in range(count):
                rows.append({
                    "id": label if count == 1 else f"{label}-{i + 1}", "t": t, "b": "",
                    "d": last or today.isoformat(), "n": expected, "m": "", "kind": "group",
                })
        for calf in state.get("calves") or []:
            label = str(calf.get("label") or "J")
            count = max(0, min(500, int(round(float(calf.get("count") or 0)))))
            birth = str(calf.get("birth_date") or "")[:10] or today.isoformat()
            for i in range(count):
                rows.append({
                    "id": label if count == 1 else f"{label}-{i + 1}", "t": "Y", "b": "",
                    "d": birth, "n": "", "m": "", "kind": "group",
                })
        return rows

    def _estimate_feeds(self, state: dict) -> list[dict]:
        by_idx = {int(f["idx"]): f for f in state.get("feeds") or []}
        out = []
        for default in ESTIMATE_FEEDS:
            db_feed = by_idx.get(int(default["idx"])) or {}
            kg = float(db_feed.get("kg_per_unit") or 0)
            price = float(db_feed.get("price_per_kg") or 0)
            stock_units = float(db_feed.get("stock_units") or 0)
            stock_kg = float(db_feed.get("warehouse_stock_kg") or 0)
            if not stock_kg and kg > 0:
                stock_kg = stock_units * kg
            out.append({
                "code": default["code"], "fodder_idx": int(default["idx"]),
                "name_ar": str(db_feed.get("name_ar") or default["name_ar"]),
                "name_fr": str(db_feed.get("name_fr") or default["name_fr"]),
                "unit": str(db_feed.get("unit") or default["unit"]),
                "quantity_unit": "L" if default["code"] == "lt" else "kg",
                "kg_per_unit": kg if kg > 0 else float(default["kg"]),
                "price_per_kg": price if price > 0 else float(default["price"]),
                "stock_units": stock_units, "stock_kg": stock_kg,
            })
        return out

    def _estimate_rations(self, state: dict) -> dict[str, dict[str, float]]:
        rows = state.get("rations") or []
        idx_by_code = {item["code"]: int(item["idx"]) for item in ESTIMATE_FEEDS}
        out: dict[str, dict[str, float]] = {}
        for stage, phase_idx in ESTIMATE_STAGE_PHASE.items():
            if phase_idx >= len(rows):
                continue
            phase = rows[phase_idx] or []
            values: dict[str, float] = {}
            for code, feed_idx in idx_by_code.items():
                if feed_idx < len(phase):
                    value = float(phase[feed_idx] or 0)
                    if value != 0:
                        values[code] = value
            out[stage] = values
        return out

    def _estimate_payload(self, state: dict) -> dict:
        """Construit les données de l'estimateur « besoins du troupeau ».

        Lecture seule : effectifs réels, prix/stock du catalogue fourrager
        (avec surcouche entrepôt), rations de la planification et paramètres.
        L'estimateur reste interactif côté navigateur ; aucune écriture dans
        ``warehouse_items`` ou ``warehouse_movements``.
        """
        settings = state.get("settings") or {}
        today = self.today
        gestation = int(float(settings.get("gestation") or 283))
        dry_days = int(float(settings.get("dry_days") or 60))
        herd = self._estimate_herd_from_animals(today, gestation, dry_days)
        source = "animals"
        if not herd:
            herd = self._estimate_herd_from_groups(state, today, gestation, dry_days)
            source = "fodder_groups" if herd else "empty"
        feeds = self._estimate_feeds(state)
        rations = self._estimate_rations(state)
        payload = {
            "today": today.isoformat(),
            "herd": herd,
            "feeds": feeds,
            "rations": rations,
            "settings": {
                "start": str(settings.get("ref_date") or today.isoformat())[:10],
                "days": max(1, min(1095, int(float(settings.get("horizon_days") or 90)))),
                "keep": float(settings.get("calves_kept_pct") if settings.get("calves_kept_pct") is not None else 100),
                "gestation": gestation,
                "dry_days": dry_days,
            },
            "sources": {
                "herd": source,
                "feeds": "fodder_feeds+warehouse_items",
                "rations": "fodder_rations",
                "counts": {
                    "cows": sum(1 for r in herd if r.get("kind") == "cow"),
                    "heifers": sum(1 for r in herd if r.get("kind") == "heifer"),
                    "calves": sum(1 for r in herd if r.get("kind") == "calf"),
                    "total": len(herd),
                },
            },
        }
        signature_src = {
            "herd": payload["herd"],
            "feeds": [
                {k: f.get(k) for k in ("code", "price_per_kg", "kg_per_unit", "unit", "stock_kg")}
                for f in feeds
            ],
            "rations": rations,
            "settings": payload["settings"],
        }
        payload["signature"] = hashlib.sha1(
            json.dumps(signature_src, sort_keys=True, ensure_ascii=False, default=str).encode("utf-8")
        ).hexdigest()[:16]
        return payload

    @expose
    def fodder_estimate(self) -> dict:
        """Estimateur des besoins du troupeau (lecture seule, lié à la base)."""
        return self._estimate_payload(self.db.fodder_get_state())

    @expose
    def fodder_results(self, settings_override: dict | None = None) -> dict:
        lang = self._cfg().get("language", "fr")
        state = self.db.fodder_get_state()
        if settings_override and isinstance(settings_override, dict):
            state = dict(state)
            merged_settings = dict(state["settings"])
            merged_settings.update(settings_override)
            state["settings"] = merged_settings
            return fodder_engine.compute_all(state, lang=lang)
        return self.fodder_state()["results"]

    @expose
    def fodder_save_settings(self, updates: dict) -> dict:
        self.db.fodder_save_settings(updates or {})
        self._fodder_invalidate()
        return self.fodder_state()

    @expose
    def fodder_save_cow_group(self, payload: dict) -> dict:
        self.db.fodder_save_cow_group(payload or {})
        self._fodder_invalidate()
        return self.fodder_state()

    @expose
    def fodder_delete_cow_group(self, gid: int) -> dict:
        self.db.fodder_delete_cow_group(int(gid))
        self._fodder_invalidate()
        return self.fodder_state()

    @expose
    def fodder_clear_cows(self) -> dict:
        self.db.fodder_clear_cows()
        self._fodder_invalidate()
        return self.fodder_state()

    @expose
    def fodder_import_cows(self, rows: list, replace: bool = False) -> dict:
        self.db.fodder_import_cows(list(rows or []), bool(replace))
        self._fodder_invalidate()
        return self.fodder_state()

    @expose
    def fodder_save_calf(self, payload: dict) -> dict:
        self.db.fodder_save_calf(payload or {})
        self._fodder_invalidate()
        return self.fodder_state()

    @expose
    def fodder_delete_calf(self, cid: int) -> dict:
        self.db.fodder_delete_calf(int(cid))
        self._fodder_invalidate()
        return self.fodder_state()

    @expose
    def fodder_clear_calves(self) -> dict:
        self.db.fodder_clear_calves()
        self._fodder_invalidate()
        return self.fodder_state()

    @expose
    def fodder_import_calves(self, rows: list, replace: bool = False) -> dict:
        self.db.fodder_import_calves(list(rows or []), bool(replace))
        self._fodder_invalidate()
        return self.fodder_state()

    @expose
    def fodder_save_feed(self, payload: dict) -> dict:
        self.db.fodder_save_feed(payload or {})
        self._fodder_invalidate()
        return self.fodder_state()

    @expose
    def fodder_save_ration(
        self,
        phase_idx: int,
        feed_idx: int,
        kg_per_head_day: float,
        days_limit: float | None = None,
        update_limit: bool = False,
    ) -> dict:
        self.db.fodder_save_ration(int(phase_idx), int(feed_idx), float(kg_per_head_day or 0.0), days_limit, bool(update_limit))
        self._fodder_invalidate()
        return self.fodder_state()

    @expose
    def fodder_save_plot(self, payload: dict) -> dict:
        self.db.fodder_save_plot(payload or {})
        self._fodder_invalidate()
        return self.fodder_state()

    @expose
    def fodder_delete_plot(self, pid: int) -> dict:
        self.db.fodder_delete_plot(int(pid))
        self._fodder_invalidate()
        return self.fodder_state()

    @expose
    def fodder_save_supplier(self, payload: dict) -> dict:
        self.db.fodder_save_supplier(payload or {})
        self._fodder_invalidate()
        return self.fodder_state()

    @expose
    def fodder_delete_supplier(self, sid: int) -> dict:
        self.db.fodder_delete_supplier(int(sid))
        self._fodder_invalidate()
        return self.fodder_state()

    @expose
    def fodder_save_supply_line(self, payload: dict) -> dict:
        self.db.fodder_save_supply_line(payload or {})
        self._fodder_invalidate()
        return self.fodder_state()

    @expose
    def fodder_delete_supply_line(self, lid: int) -> dict:
        self.db.fodder_delete_supply_line(int(lid))
        self._fodder_invalidate()
        return self.fodder_state()

    @expose
    def fodder_dismiss_alert(self, key: str) -> dict:
        self.db.fodder_dismiss_alert(str(key))
        self._fodder_invalidate()
        return self.fodder_state()

    @expose
    def fodder_restore_alerts(self) -> dict:
        self.db.fodder_restore_alerts()
        self._fodder_invalidate()
        return self.fodder_state()

    @expose
    def fodder_seed_demo(self) -> dict:
        lang = self._cfg().get("language", "fr")
        self.db.fodder_seed_demo(lang=lang)
        self._fodder_invalidate()
        return self.fodder_state()

    @expose
    def fodder_seed_from_herd(self) -> dict:
        self.db.fodder_seed_from_herd()
        self._fodder_invalidate()
        return self.fodder_state()

    @expose
    def fodder_reset_defaults(self) -> dict:
        self.db.fodder_reset_defaults()
        self._fodder_invalidate()
        return self.fodder_state()

