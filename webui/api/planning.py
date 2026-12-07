"""PlanningMixin — Effectif, parcs & bassins, généalogie.

Extrait de ``webui/api.py`` (comportement inchangé) ; helpers de niveau
module importés depuis ``_core``.
"""
from __future__ import annotations

from ._core import (
    EFFECTIF_CATEGORIES, L, LACTATION_PHASE_LABELS,
    Path, _iso, base64,
    date, effectif_category_label, effectif_service,
    expose, genealogy_service, lactation_phase,
    tempfile
)


class PlanningMixin:
    """Effectif, parcs & bassins, généalogie."""
    # ----------------------------------------------------------------- effectif
    @expose
    def effectif(self, month: str | None = None) -> dict:
        today = self.today
        current = f"{today.year:04d}-{today.month:02d}"
        months = set(self.db.effectif_months())
        for offset in range(-12, 13):
            months.add(effectif_service.normalize_month(
                effectif_service.add_months(effectif_service.month_start(current), offset)))
        months = sorted(months, reverse=True)
        selected = effectif_service.normalize_month(month or current)
        if selected not in months:
            months.append(selected)
            months.sort(reverse=True)
        count_rows = self.db.effectif_for_month(selected)
        counts = {row["category"]: int(row["head_count"] or 0) for row in count_rows}
        counts["total"] = sum(counts.values())
        births = self.db.expected_birth_rows()
        start, end = effectif_service.month_start(selected), effectif_service.month_end(selected)
        monthly_rows = self.db.rows("effectif_monthly")
        series = effectif_service.daily_series(monthly_rows, births, start, end)
        summary = effectif_service.series_summary(series)
        warnings = effectif_service.validate(monthly_rows, births, start, end)
        births_month = sum(int(row["number_of_births"]) for row in births
                           if start <= L.parse_date(row["date"]) <= end)
        phases = []
        from services.core import get_category
        for animal in self.db.repro_animals():
            if get_category(animal, today) != "COW":
                continue
            events = animal.get("repro_events") or []
            calvings = [L.parse_date(e.get("date")) for e in events if e.get("event_type") == "calving"]
            last_calving = max((d for d in calvings if d), default=None)
            inseminations = [L.parse_date(e.get("date")) for e in events
                             if e.get("event_type") in {"insemination", "ai"}
                             and not str(e.get("result") or "").lower().startswith("neg")]
            last_ai = max((d for d in inseminations if d), default=None)
            next_calving = None
            if last_ai:
                try:
                    from services.core import expected_calving_date
                    next_calving = expected_calving_date(last_ai)
                except Exception:                           # noqa: BLE001
                    next_calving = None
            if next_calving and next_calving < today:
                next_calving = None
            days_in_milk = (today - last_calving).days if last_calving else None
            days_to_calving = (next_calving - today).days if next_calving else None
            phase = effectif_service.lactation_phase(days_in_milk, days_to_calving, self._cfg())
            phases.append({"number": animal.get("number") or f"#{animal.get('id')}",
                           "last_calving": _iso(last_calving), "days_in_milk": days_in_milk,
                           "phase": phase, "phase_label": LACTATION_PHASE_LABELS.get(phase, "Phase inconnue"),
                           "next_calving": _iso(next_calving)})
        return {"month": selected, "months": months, "counts": counts, "births": births,
                "series": [{"date": _iso(day["date"]), "total": day["total"],
                            "births": day["births"], "counts": day["counts"]} for day in series],
                "summary": summary, "warnings": warnings, "births_month": births_month,
                "categories": [{"code": code, "label": effectif_category_label(code)}
                               for code in EFFECTIF_CATEGORIES],
                "phases": phases}

    @expose
    def seed_effectif(self, month: str | None = None) -> int:
        return int(self.db.seed_effectif_from_animals(month))

    @expose
    def effectif_template(self) -> dict:
        folder = Path(tempfile.mkdtemp(prefix="gt_effectif_"))
        target = folder / "modele_effectif.xlsx"
        self.db.export_effectif_template(str(target), self._cfg().get("language", "fr"))
        return {"name": target.name, "mime": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                "data": base64.b64encode(target.read_bytes()).decode("ascii")}

    @expose
    def import_effectif_file(self, filename: str, data_b64: str) -> int:
        suffix = Path(str(filename or "")).suffix.lower()
        if suffix not in (".csv", ".xlsx", ".xlsm"):
            raise ValueError("Format attendu : CSV ou Excel (.xlsx).")
        try:
            payload = base64.b64decode(str(data_b64 or ""), validate=True)
        except Exception:                                   # noqa: BLE001
            raise ValueError("Fichier illisible.") from None
        if not payload:
            raise ValueError("Fichier vide.")
        folder = Path(tempfile.mkdtemp(prefix="gt_import_"))
        target = folder / f"effectif{suffix}"
        target.write_bytes(payload)
        return self.db.import_effectif_csv(str(target))

    @expose
    def import_csv(self, kind: str, filename: str, data_b64: str) -> int:
        """Imports CSV : relevés de lait, analyses d'aliments, coûts."""
        handlers = {"milk": self.db.import_milking_csv,
                    "feeds": self.db.import_feeds_csv,
                    "costs": self.db.import_costs_csv}
        if kind not in handlers:
            raise ValueError("Type d'import inconnu.")
        if Path(str(filename or "")).suffix.lower() not in (".csv", ".txt"):
            raise ValueError("Format attendu : CSV.")
        try:
            payload = base64.b64decode(str(data_b64 or ""), validate=True)
        except Exception:                                   # noqa: BLE001
            raise ValueError("Fichier illisible.") from None
        if not payload:
            raise ValueError("Fichier vide.")
        folder = Path(tempfile.mkdtemp(prefix="gt_import_"))
        target = folder / f"{kind}.csv"
        target.write_bytes(payload)
        return handlers[kind](str(target))

    # -------------------------------------------------------------------- parcs
    @expose
    def pens(self) -> dict:
        """Parcs = groupes : un parc par groupe, contenant les vaches du groupe + NURSRIE."""
        self.db.ensure_default_cow_groups()
        self.db.ensure_nursrie_pen()
        self.db.sync_group_pens()
        self.db.assign_cows_to_groups(self.today)
        self.db.assign_calves_to_nursrie(self.today)
        groups = [self._enrich_record("cow_groups", row)
                  for row in self.db.rows("cow_groups", "name")]
        group_by_id = {group["id"]: group for group in groups}
        pens_by_group = {pen["group_id"]: pen for pen in self.db.rows("pens", "code")
                         if pen.get("group_id") is not None and (pen.get("animal_type_code") or "cows") == "cows"}
        cows = self.db.rows("cows", "number")
        counts = {}
        for cow in cows:
            group_id = cow.get("group_id")
            if group_id is not None:
                counts[group_id] = counts.get(group_id, 0) + 1
        pens = []
        for group in groups:
            pen = pens_by_group.get(group["id"])
            if pen is None:
                continue
            occupied = counts.get(group["id"], 0)
            out = self._enrich_record("pens", pen)
            out.update({
                "group_id": group["id"], "name": group["name"], "group_name": group["name"],
                "physio_state": group.get("physio_state"),
                "physio_state_label": group.get("physio_state_label"),
                "phase": group.get("phase"), "phase_days": group.get("phase_days"),
                "occupied": occupied, "occupancy": str(occupied),
            })
            pens.append(out)
        rows = []
        for cow in cows:
            group_id = cow.get("group_id")
            group = group_by_id.get(group_id)
            pen = pens_by_group.get(group_id)
            rows.append({"id": cow["id"], "kind": "cow", "number": cow.get("number") or f"#{cow['id']}",
                         "category": "COW", "pen_id": pen["id"] if pen else None,
                         "group_id": group_id, "group_name": group.get("name") if group else ""})
        from services.core import NURSRIE_PEN_CODE, nursrie_max_age_days, is_nursrie_eligible
        cfg2 = self._cfg()
        is_ar = str(cfg2.get("language") or "fr").lower() == "ar"
        nursrie_pen_row = self.db.con.execute(
            "SELECT * FROM pens WHERE UPPER(code)=?", (NURSRIE_PEN_CODE,)
        ).fetchone()
        if nursrie_pen_row:
            nrow = self._enrich_record("pens", dict(nursrie_pen_row))
            calves = self.db.rows("calves", "number")
            max_age = nursrie_max_age_days(cfg2)
            today2 = self.today
            nursrie_calves = []
            for calf in calves:
                num = str(calf.get("number") or "").strip()
                u = self.db.con.execute("SELECT id, current_pen_id FROM animals WHERE number=?", (num,)).fetchone() if num else None
                in_pen = (u["current_pen_id"] == nrow["id"]) if (u and u["current_pen_id"] is not None) else is_nursrie_eligible(calf.get("birth"), today2, max_age, cfg2)
                if in_pen:
                    nursrie_calves.append((calf, u["id"] if u else None))
            nrow.update({
                "group_id": None, "name": "NURSRIE", "group_name": "NURSRIE",
                "physio_state": "nursrie",
                "physio_state_label": f"العجول (0–{max_age} يوم)" if is_ar else f"Veaux (0–{max_age} j)",
                "phase": None, "phase_days": f"0–{max_age} j",
                "occupied": len(nursrie_calves), "occupancy": str(len(nursrie_calves)),
                "nursrie_max_age_days": max_age, "is_nursrie": True,
            })
            pens.append(nrow)
            for calf, uid in nursrie_calves:
                rows.append({
                    "id": calf["id"], "unified_id": uid, "kind": "calf",
                    "number": calf.get("number") or f"#{calf['id']}",
                    "category": "C1", "pen_id": nrow["id"],
                    "group_id": None, "group_name": "NURSRIE",
                })
        return {"pens": pens, "groups": groups, "animals": rows, "counts": {},
                "suggested": {}, "categories": []}

    @expose
    def assign_cow_group(self, cow_id: int, group_id: int) -> bool:
        """Déplace une vache vers le groupe (et le parc) choisi."""
        cow = next((row for row in self.db.rows("cows") if row["id"] == int(cow_id)), None)
        if cow is None:
            raise ValueError("Vache introuvable.")
        group = next((row for row in self.db.rows("cow_groups")
                      if row["id"] == int(group_id)), None)
        if group is None:
            raise ValueError("Groupe introuvable.")
        data = {"group_id": group["id"]}
        pen = self.db.con.execute("SELECT id FROM pens WHERE group_id=?", (group["id"],)).fetchone()
        self.db.update("cows", cow["id"], data)
        if pen:
            existing = self.db.con.execute(
                "SELECT 1 FROM animals WHERE number=?", (cow["number"],)).fetchone()
            if existing is not None:
                self.db.con.execute("UPDATE animals SET current_pen_id=? WHERE number=?",
                                    (pen["id"], cow["number"]))
                self.db.con.commit()
        return True

    @expose
    def move_animal(self, animal_id: int, pen_id: int, reason: str | None = None) -> dict:
        return self.db.move_animal(int(animal_id), int(pen_id), reason=reason or "Déplacement manuel (web)")

    # --------------------------------------------------------------- généalogie
    @expose
    def genealogy(self, animal_id: int | None = None) -> dict:
        animals = [dict(row) for row in self.db.rows("animals", "number")]
        selected = None
        if animals:
            selected = int(animal_id) if animal_id not in (None, "", 0) else animals[0]["id"]
            if not any(row["id"] == selected for row in animals):
                selected = animals[0]["id"]
        weights_by_animal: dict[int, list] = {}
        for weight in self.db.rows("weights", "day"):
            if weight.get("animal_id") is not None:
                weights_by_animal.setdefault(weight["animal_id"], []).append(weight)
        offspring = []
        if selected is not None:
            for child in sorted(genealogy_service.get_offspring(selected, animals), key=lambda r: r.get("number") or ""):
                birth = child.get("birth_date")
                child_weights = weights_by_animal.get(child.get("id"), [])
                gmq_entry = None
                if child_weights and birth:
                    from services.core import gmq_per_category
                    values = gmq_per_category({"id": child.get("id"), "birth_date": birth,
                                               "weights": child_weights}, child_weights)
                    if values:
                        gmq_entry = values[-1]
                category = (gmq_entry or {}).get("category") or "-"
                target = (self._growth_targets().get(category) or {}).get("min_gmq_g_day")
                gmq_value = gmq_entry.get("gmq_g_day") if gmq_entry else None
                offspring.append({"id": child.get("id"), "number": child.get("number") or "—",
                                  "sex": child.get("sex") or "—", "birth": birth,
                                  "category": category,
                                  "gmq": None if gmq_value is None else round(float(gmq_value), 1),
                                  "status": ("—" if gmq_value is None or target is None
                                             else ("OK" if gmq_value >= target else "Sous cible"))})
        return {"animals": [{"id": row["id"], "number": row.get("number") or f"#{row['id']}"} for row in animals],
                "selected": selected,
                "pedigree": genealogy_service.get_pedigree(selected, animals, depth=3) if selected is not None else None,
                "offspring": offspring}

    @staticmethod
    def _growth_targets() -> dict:
        from services.core import DEFAULT_GROWTH_TARGETS
        return DEFAULT_GROWTH_TARGETS

