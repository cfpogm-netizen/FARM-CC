"""DashboardMixin — dashboard.

Extrait de ``webui/api.py`` (comportement inchangé) ; helpers de niveau
module importés depuis ``_core``.
"""
from __future__ import annotations

from ._core import KIND_TABLE, L, _translate_notif, expose, fe, timedelta


class DashboardMixin:
    """dashboard."""
    # ----------------------------------------------------------- dashboard
    @expose
    def dashboard(self) -> dict:
        cfg, cows, heifers, calves = self._herd()
        raw_cows, raw_heifers = self._enriched_cows_heifers()
        raw_calves = self.db.rows("calves")
        stats = L.herd_stats(raw_cows, raw_calves, raw_heifers, self.today, cfg)
        milk_rows = self.db.rows("milk", "day")
        series = [{"day": d.isoformat(), "liters": v} for d, v in L.milk_series(milk_rows, 30)]
        by_cow = {c["number"]: c for c in cows}
        by_heifer = {h["number"]: h for h in heifers}
        agenda = []
        for key, label in (("alert_ia_repeat", "ia_repeat"), ("alert_calving", "calving"), ("alert_dry", "dry"), ("alert_ia", "ia"), ("alert_dg", "dg")):
            for number in stats[key]:
                row = by_cow.get(number, {})
                agenda.append({"type": label, "number": number, "id": row.get("id"), "kind": "cow",
                               "n_ia": row.get("n_ia"),
                               "days_to_calving": row.get("days_to_calving"), "days_to_dry": row.get("days_to_dry"),
                               "days_since_calving": row.get("days_since_calving")})
        for number in stats["alert_heifer_ia_repeat"]:
            row = by_heifer.get(number, {})
            agenda.append({"type": "heifer_ia_repeat", "number": number, "id": row.get("id"), "kind": "heifer",
                           "n_ia": row.get("n_ia")})
        for sp_a in fe.species_insemination_alerts(self.db):
            agenda.append({
                "type": "species_ia_repeat",
                "number": sp_a["number"],
                "id": sp_a["id"],
                "kind": sp_a["kind"],
                "species_code": sp_a["species_code"],
                "n_ia": sp_a["n_ia"],
            })
        tasks = self.db.due_tasks(self.today + timedelta(days=3))
        withdrawals = self.db.active_withdrawals(self.today)
        lang = cfg.get("language", "fr")
        notifications = self.db.recent_notifications(30)
        if lang == "ar":
            notifications = [{**n, "title": _translate_notif(n.get("title", ""), lang),
                              "message": _translate_notif(n.get("message", ""), lang)}
                             for n in notifications]
        return {
            "counts": {"cows": len(cows), "heifers": len(heifers), "calves": len(calves),
                       "calves_f": stats["n_calves_f"], "calves_m": stats["n_calves_m"]},
            "notifications": notifications,
            "unread_notifications": self.db.unread_count(),
            "recent_avg": L.herd_recent_avg(milk_rows, self.today, 30),
            "milk_series": series,
            "upcoming_calvings": L.upcoming_calvings(raw_cows, raw_heifers, self.today, cfg, 6),
            "kpis": {k: stats[k] for k in ("avg_ivc1", "avg_vi1", "avg_vif", "avg_ivv", "avg_lact_months")},
            "agenda": agenda,
            "heifer_dg": stats["alert_heifer_dg"], "heifer_ia_repeat": stats["alert_heifer_ia_repeat"], "weaning": stats["alert_weaning"],
            "tasks": [{**t, "number": self._animal_number(t["animal_type"], t["animal_id"])} for t in tasks],
            "withdrawals": [self._withdrawal(w) for w in withdrawals],
            "board": [{"id": c["id"], "number": c["number"], "phase": c["phase"], "alerts": c["alerts"], "kind": "cow"}
                      for c in cows] +
                     [{"id": h["id"], "number": h["number"], "phase": h["phase"], "alerts": h["alerts"], "kind": "heifer"}
                      for h in heifers],
        }

    def _animal_number(self, animal_type: str, animal_id: int) -> str | None:
        table = KIND_TABLE.get(animal_type)
        if table:
            row = self.db.con.execute(f"SELECT number FROM {table} WHERE id=?", (animal_id,)).fetchone()
            return row[0] if row else None
        if not animal_type:
            return None
        if animal_type == "herd":
            return "Troupeau"
        # Multi-species: resolve the subject/batch tag, or the species name for
        # a species-wide task (animal_id == 0).
        sp = self.db.con.execute(
            "SELECT name_fr, name_ar FROM animal_types WHERE code=?", (animal_type,)
        ).fetchone()
        if animal_id not in (None, "", 0, "0"):
            try:
                row = self.db.con.execute(
                    "SELECT tag_or_batch FROM species_animals WHERE id=? AND animal_type_code=?",
                    (int(animal_id), animal_type),
                ).fetchone()
            except (TypeError, ValueError):
                row = None
            if row and row[0]:
                return row[0]
        if sp:
            lang = str(self._cfg().get("language") or "fr")
            return (sp["name_ar"] if lang == "ar" else sp["name_fr"]) or sp["name_fr"]
        return None

    @staticmethod
    def _withdrawal(w: dict) -> dict:
        return {k: w.get(k) for k in ("id", "animal_type", "animal_id", "animal_number", "event_type",
                                      "event_date", "withdrawal_until", "details")}

