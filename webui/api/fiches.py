"""FichesMixin — Fiches animales, lait vache, tâches, finances, croissance, audit.

Extrait de ``webui/api.py`` (comportement inchangé) ; helpers de niveau
module importés depuis ``_core``.
"""
from __future__ import annotations

from ._core import (
    DB_ANIMAL_TYPES, DB_TABLES, KIND_TABLE,
    L, Path, _num,
    base64, date, datetime,
    expose, json, schema,
    timedelta
)


class FichesMixin:
    """Fiches animales, lait vache, tâches, finances, croissance, audit."""
    # ---------------------------------------------------------- fiches animales
    ANIMAL_FIELDS = {
        "cow": [
            ("number", "N° de la vache", "text", True),
            ("race", "Race (code)", "choice", False),
            ("lactation_no", "N° lactation", "int", False),
            ("weight", "Poids (kg)", "float", False),
            ("group_id", "Groupe de rationnement", "choice", False),
            ("prev_calving", "Vêlage précédent", "date", False),
            ("last_calving", "Dernier vêlage", "date", False),
            ("heat1", "1re chaleur", "date", False),
            ("iaf", "IA fécondante", "date", False),
            ("dry_date", "Date de tarissement", "date", False),
            ("notes", "Observations", "textarea", False),
        ],
        "heifer": [
            ("number", "N° de la génisse", "text", True),
            ("birth", "Date de naissance", "date", False),
            ("iaf", "IA fécondante", "date", False),
            ("notes", "Observations", "textarea", False),
        ],
        "calf": [
            ("number", "N° du veau", "text", True),
            ("sex", "Sexe", "choice", False),
            ("mother", "N° de la mère", "text", False),
            ("birth", "Date de naissance", "date", False),
            ("pen_id", "Parc", "choice", False),
            ("notes", "Observations", "textarea", False),
        ],
    }

    def _animal_form_fields(self, kind: str) -> list[dict]:
        fields = []
        for key, label, field_type, required in self.ANIMAL_FIELDS[kind]:
            field = {"key": key, "label": label, "type": field_type, "required": required}
            if key == "race":
                field["choices"] = [{"value": race, "label": race} for race in schema.RACES]
            if key == "sex":
                field["choices"] = schema._choices(schema.SEX_CHOICES)
            if key == "weight":
                field.update(step=0.1, min=1, max=1500)
            if key == "group_id":
                field["type"] = "choice"
                field["choices"] = [{"value": "", "label": "—"}] + [
                    {"value": str(group["id"]), "label": group["name"]}
                    for group in self.db.rows("cow_groups", "name")]
            if key == "pen_id":
                from services.core import nursrie_max_age_days
                self.db.ensure_nursrie_pen()
                max_age = nursrie_max_age_days(self._cfg())
                field["type"] = "choice"
                field["choices"] = [{"value": "", "label": f"Automatique (NURSRIE 0–{max_age} j)"}] + [
                    {"value": str(p["id"]),
                     "label": p["code"] if not p.get("name") or p["name"] == p["code"] else f"{p['code']} — {p['name']}"}
                    for p in self.db.rows("pens", "code")
                    if (p.get("animal_type_code") or "cows") == "cows"
                ]
            fields.append(field)
        return fields

    def _require_species_type(self, kind: str) -> dict | None:
        c = str(kind or "").strip()
        if not c:
            return None
        row = self.db.con.execute("SELECT * FROM animal_types WHERE code=?", (c,)).fetchone()
        return dict(row) if row else None

    @expose
    def animal_form(self, kind: str) -> dict:
        if kind not in KIND_TABLE:
            sp = self._require_species_type(kind)
            if not sp:
                raise ValueError("Type d'animal inconnu.")
            return {
                "kind": kind,
                "is_species": True,
                "title": sp.get("name_fr") or kind,
                "fields": [],
            }
        title = {"cow": "vache", "heifer": "génisse", "calf": "veau"}[kind]
        return {"kind": kind, "title": f"Fiche {title}", "fields": self._animal_form_fields(kind)}

    @expose
    def save_animal(self, kind: str, data: dict) -> int:
        if kind not in KIND_TABLE:
            raise ValueError("Type d'animal inconnu.")
        table, data = KIND_TABLE[kind], dict(data or {})
        row_id = data.pop("id", None)
        row_id = int(row_id) if row_id not in (None, "", "0") else None
        allowed = {key for key, *_ in self.ANIMAL_FIELDS[kind]}
        clean = {key: value for key, value in data.items() if key in allowed}
        calf_pen_raw = clean.pop("pen_id", None) if kind == "calf" else None
        weight = clean.pop("weight", None)
        if weight not in (None, ""):
            weight = _num(weight, "Poids")
            if not 1 <= weight <= 1500:
                raise ValueError("Poids : valeur attendue entre 1 et 1500 kg.")
        else:
            weight = None
        number = str(clean.get("number") or "").strip()
        if not number:
            raise ValueError("Le numéro de l'animal est obligatoire.")
        clean["number"] = number
        duplicate = next((row for row in self.db.rows(table)
                          if str(row.get("number")).strip() == number and row["id"] != row_id), None)
        if duplicate:
            raise ValueError(f"Le numéro {number} existe déjà.")
        for key, _label, field_type, _required in self.ANIMAL_FIELDS[kind]:
            if key == "pen_id":
                continue
            value = clean.get(key)
            if field_type == "date":
                if value in (None, ""):
                    clean[key] = None
                else:
                    parsed = L.parse_date(value)
                    if parsed is None:
                        raise ValueError("Date invalide.")
                    clean[key] = parsed.isoformat()
            elif key == "group_id":
                clean[key] = int(value) if value not in (None, "") else None
            elif field_type == "int" and value not in (None, ""):
                clean[key] = int(_num(value, "N° lactation"))
            elif field_type == "choice" and value in (None, ""):
                clean[key] = None
            elif field_type == "textarea":
                clean[key] = (str(value).strip() or None) if value is not None else None
            elif field_type == "text" and key != "number":
                clean[key] = (str(value).strip() or None) if value is not None else None
        if row_id is None:
            row_id = self.db.insert(table, clean)
        else:
            if not self.db.con.execute(f"SELECT 1 FROM {table} WHERE id=?", (row_id,)).fetchone():
                raise ValueError("Animal introuvable.")
            self.db.update(table, row_id, clean)
        if kind == "cow":
            if weight is not None:
                current = self.db.latest_weight("cow", row_id)
                if current is None or abs(current - weight) > 1e-9:
                    self.db.add_weight("cow", row_id, self.today, weight, "Fiche animal")
            self.db.assign_cows_to_groups(self.today)
        elif kind == "calf":
            self.db.assign_calves_to_nursrie(self.today)
            if calf_pen_raw not in (None, ""):
                pen_id = int(calf_pen_raw)
                u = self.db.con.execute("SELECT id, current_pen_id FROM animals WHERE number=?", (number,)).fetchone()
                if u and u["current_pen_id"] != pen_id:
                    self.db.move_animal(u["id"], pen_id, reason="Fiche veau", event_date=self.today)
        return row_id

    @expose
    def delete_animal(self, kind: str, animal_id: int) -> bool:
        aid = int(animal_id)
        if kind not in KIND_TABLE:
            if not self._require_species_type(kind):
                raise ValueError("Type d'animal inconnu.")
            row = self.db.con.execute(
                "SELECT id FROM species_animals WHERE id=? AND animal_type_code=?",
                (aid, kind),
            ).fetchone()
            if not row:
                raise ValueError("Animal introuvable.")
            self.db.delete("species_animals", aid)
            return True
        self.db.delete(KIND_TABLE[kind], aid)
        return True

    @expose
    def upload_photo(self, kind: str, animal_id: int, filename: str, data_b64: str) -> str:
        aid = int(animal_id)
        is_species = kind not in KIND_TABLE
        if is_species:
            if not self._require_species_type(kind):
                raise ValueError("Type d'animal inconnu.")
            if not self.db.con.execute(
                "SELECT id FROM species_animals WHERE id=? AND animal_type_code=?",
                (aid, kind),
            ).fetchone():
                raise ValueError("Animal introuvable.")
        suffix = Path(str(filename or "")).suffix.lower()
        if suffix not in (".png", ".jpg", ".jpeg", ".bmp", ".webp"):
            raise ValueError("Format d'image non pris en charge.")
        try:
            payload = base64.b64decode(str(data_b64 or ""), validate=True)
        except Exception:                                   # noqa: BLE001
            raise ValueError("Image illisible.") from None
        if not payload or len(payload) > 8 * 1024 * 1024:
            raise ValueError("Image vide ou supérieure à 8 Mo.")
        folder = Path(self.db.path).parent / "photos"
        folder.mkdir(parents=True, exist_ok=True)
        destination = folder / f"{kind}_{aid}_{datetime.now():%Y%m%d_%H%M%S}{suffix}"
        destination.write_bytes(payload)
        target_table = "species_animals" if is_species else KIND_TABLE[kind]
        self.db.update(target_table, aid, {"photo_path": str(destination)})
        return str(destination)

    @expose
    def animal_photo(self, kind: str, animal_id: int) -> dict:
        """Photo de la fiche, encodée pour l'affichage dans la page web."""
        aid = int(animal_id)
        if kind not in KIND_TABLE:
            if not self._require_species_type(kind):
                raise ValueError("Type d'animal inconnu.")
            r = self.db.con.execute(
                "SELECT * FROM species_animals WHERE id=? AND animal_type_code=?",
                (aid, kind),
            ).fetchone()
            row = dict(r) if r else None
        else:
            row = next((r for r in self.db.rows(KIND_TABLE[kind]) if r["id"] == aid), None)
        if row is None:
            raise ValueError("Animal introuvable.")
        raw = row.get("photo_path")
        if not raw:
            return {"url": None}
        path = Path(str(raw))
        if not path.exists():
            return {"url": None}
        mime = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
                ".bmp": "image/bmp", ".webp": "image/webp"}.get(path.suffix.lower(), "image/png")
        payload = base64.b64encode(path.read_bytes()).decode("ascii")
        return {"url": f"data:{mime};base64,{payload}"}

    @expose
    def delete_event(self, event_id: int) -> bool:
        self.db.delete_event(int(event_id))
        return True

    # --------------------------------------------------------------- lait vache
    @expose
    def cow_milk(self, number: str) -> dict:
        number = (number or "").strip()
        if not number:
            raise ValueError("Numéro de vache manquant.")
        rows = self.db.cow_milk_rows(number)
        stats = L.cow_milk_stats(rows, self.today)
        return {"number": number, "rows": list(reversed(rows)),
                "series": [{"day": d.isoformat(), "liters": v} for d, v in stats["series"][-120:]],
                "stats": {k: v for k, v in stats.items() if k != "series"},
                "projection": L.cow_lactation_projection(rows, None, self.today)}

    @expose
    def save_cow_milk_record(self, number: str, day: str, liters, fat=None, protein=None, scc=None) -> bool:
        parsed = L.parse_date(day)
        if parsed is None:
            raise ValueError("Date invalide.")
        value = _num(liters, "Litres", allow_empty=True)
        if value is not None and not (0 < value <= 120):
            raise ValueError("Litres : valeur attendue entre 0 et 120.")
        self.db.set_cow_milk_record(number, parsed.isoformat(), value,
                                    fat=_num(fat, "Matière grasse", allow_empty=True),
                                    protein=_num(protein, "Protéine", allow_empty=True),
                                    somatic_cell_count=_num(scc, "Cellules somatiques", allow_empty=True))
        return True

    # ------------------------------------------------------------------ tâches
    @expose
    def tasks(self) -> dict:
        tasks = self.db.rows("care_tasks", "due_date")
        horizon = (self.today + timedelta(days=7)).isoformat()
        out = []
        for task in tasks:
            due = L._d(task, "due_date")
            out.append({**task, "number": self._animal_number(task["animal_type"], task["animal_id"]),
                        "overdue": bool(due and due < self.today), "soon": bool(due and due <= self.today + timedelta(days=7))})
        # Tâches destinées aux workers (tablette) : les tâches ouvertes
        # apparaissent dans la liste « à faire », les tâches exécutées restent
        # dans l'historique, attribuées au worker qui les a réalisées (done_by)
        # avec la date de fin (done_at).
        try:
            with self.db._lock:
                specials = self.db.con.execute(
                    "SELECT id, title_fr, title_ar, kind, notes, due_date, status, "
                    "done_by, done_at, assigned_name FROM worker_special_tasks "
                    "ORDER BY CASE WHEN status='done' THEN 1 ELSE 0 END, id"
                ).fetchall()
        except Exception:
            specials = []
        lang = "ar" if str(self.db.settings().get("language") or "fr") == "ar" else "fr"
        for sp in specials:
            is_done = str(sp["status"] or "open") == "done"
            title = (str(sp["title_ar"] or sp["title_fr"] or "") if lang == "ar"
                     else str(sp["title_fr"] or sp["title_ar"] or ""))
            done_day = str(sp["done_at"] or "")[:10]
            out.append({
                "id": int(sp["id"]),
                "animal_type": "herd",
                "animal_id": 0,
                "animal_number": "",
                "number": "",
                "title": title,
                "details": str(sp["notes"] or ""),
                "due_date": ((done_day or str(sp["due_date"] or "")) if is_done
                             else str(sp["due_date"] or "")),
                "completed": 1 if is_done else 0,
                "completed_by": str(sp["done_by"] or "") if is_done else "",
                "worker": str(sp["assigned_name"] or "") if not is_done else "",
                "source": "special",
                "special_status": str(sp["status"] or "open"),
                "overdue": False,
                "soon": False,
            })
        # Animaux réellement présents sur la ferme, par catégorie / espèce.
        # Sert au rapport des tâches pour n'afficher que les catégories qui
        # existent (et non tous les types d'animaux configurés, souvent vides).
        animal_counts: dict[str, int] = {}
        for kind, table in KIND_TABLE.items():
            try:
                animal_counts[kind] = int(
                    self.db.con.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0] or 0)
            except Exception:
                animal_counts[kind] = 0
        try:
            for code, total in self.db.con.execute(
                "SELECT animal_type_code, COALESCE(SUM(CASE WHEN status='active' THEN count ELSE 0 END), 0) "
                "FROM species_animals GROUP BY animal_type_code"
            ).fetchall():
                code = str(code or "").strip()
                if code and code != "cows" and int(total or 0) > 0:
                    animal_counts[code] = int(total or 0)
        except Exception:
            pass
        animal_counts["herd"] = 1
        return {"tasks": out,
                "due": [t for t in out if not t["completed"] and t["soon"]],
                "animal_counts": animal_counts,
                "counts": {"open": sum(1 for t in out if not t["completed"]),
                           "overdue": sum(1 for t in out if not t["completed"] and t["overdue"]),
                           "week": sum(1 for t in out
                                       if not t["completed"] and t["due_date"]
                                       and t["due_date"] <= horizon)}}

    # ---------------------------------------------------------------- finances
    @expose
    def finance(self) -> dict:
        tx = self.db.rows("transactions", "day DESC")
        payments = self.db.rows("milk_center_payments", "day DESC")
        totals: dict[str, list[float]] = {}
        for payment in payments:
            bucket = totals.setdefault(payment["day"][:7], [0.0, 0.0])
            bucket[0] += float(payment["liters"]) * float(payment["price_per_liter"])
        for row in tx:
            bucket = totals.setdefault(row["day"][:7], [0.0, 0.0])
            bucket[1] += float(row["amount"])
        months = [{"month": month, "revenue": round(values[0], 2), "cost": round(values[1], 2),
                   "margin": round(values[0] - values[1], 2)}
                  for month, values in sorted(totals.items(), reverse=True)]
        cows = self.db.rows("cows")
        names = {(kind, row["id"]): row["number"]
                 for kind, table in (("cow", "cows"), ("heifer", "heifers"), ("calf", "calves"))
                 for row in self.db.rows(table)}
        paid_months = {p["day"][:7] for p in payments}
        costs_by_cow: dict[int, float] = {}
        for row in tx:
            if row["day"][:7] not in paid_months:
                continue
            key = row["animal_id"] if row.get("animal_type") == "cow" else None
            if key is None and row.get("cow_number"):
                cow = next((c for c in cows if c["number"] == row["cow_number"]), None)
                key = cow["id"] if cow else None
            if key is not None:
                costs_by_cow[key] = costs_by_cow.get(key, 0.0) + float(row["amount"])
        litres_total = sum(float(p["liters"]) for p in payments)
        weighted = (sum(float(p["liters"]) * float(p["price_per_liter"]) for p in payments) / litres_total
                    if litres_total else 0.0)
        margins = []
        for cow in cows:
            liters = sum(float(r["liters"]) for r in self.db.cow_milk_rows(cow["number"])
                         if any(r["day"][:7] == p["day"][:7] for p in payments))
            revenue = liters * weighted
            cost = costs_by_cow.get(cow["id"], 0.0)
            margins.append({"id": cow["id"], "number": cow["number"], "liters": round(liters, 2),
                            "revenue": round(revenue, 2), "cost": round(cost, 2),
                            "margin": round(revenue - cost, 2)})
        health = self.db.health_events()
        advanced = {}
        for event in self.db.all_events("insemination"):
            if event.get("legacy_field") is None and event["animal_type"] == "cow":
                number = next((c["number"] for c in cows if c["id"] == event["animal_id"]), None)
                if number:
                    advanced[number] = advanced.get(number, 0) + 1
        ranking = []
        for cow in cows:
            recent = [r for r in self.db.cow_milk_rows(cow["number"])
                      if 0 <= (self.today - L.parse_date(r["day"])).days < 30]
            avg = sum(float(r["liters"]) for r in recent) / len(recent) if recent else None
            services = sum(bool(cow.get(f"ia{i}")) for i in range(1, 8)) + advanced.get(cow["number"], 0)
            issues = sum(e["animal_type"] == "cow" and e["animal_id"] == cow["id"]
                         and e["event_type"] in {"disease", "mastitis", "treatment"} for e in health)
            score = max(0, services - 1) + 2 * issues + (2 if avg is not None and avg < 10 else 0)
            ranking.append({"id": cow["id"], "number": cow["number"],
                            "avg": None if avg is None else round(avg, 2),
                            "services": services, "issues": issues, "score": score})
        ranking.sort(key=lambda r: (-r["score"], r["number"]))
        is_ar = self._cfg().get("language", "fr") == "ar"
        transactions = [{**row, "animal_number": (row.get("cow_number")
                         or names.get((row.get("animal_type"), row.get("animal_id")),
                                      ("القطيع" if is_ar else "Troupeau") if row.get("animal_type") == "herd" else ""))}
                        for row in tx]
        return {"months": months, "payments": payments, "margins": margins, "ranking": ranking[:20],
                "transactions": transactions, "weighted_price": round(weighted, 2),
                "totals": {"revenue": round(sum(m["revenue"] for m in months), 2),
                           "cost": round(sum(m["cost"] for m in months), 2),
                           "margin": round(sum(m["margin"] for m in months), 2)}}

    # ---------------------------------------------------------------- croissance
    @expose
    def growth(self) -> dict:
        from services.core import DEFAULT_GROWTH_TARGETS, gmq_per_category

        maps = {kind: {row["id"]: row for row in self.db.rows(table)}
                for kind, table in KIND_TABLE.items()}
        weights = self.db.rows("weights", "day DESC")
        rows = []
        for row in weights:
            animal = maps.get(row.get("animal_type"), {}).get(row.get("animal_id"), {})
            rows.append({**row, "number": animal.get("number", ""),
                         "kind_label": schema.ANIMAL_KINDS.get(row.get("animal_type"), "")})
        series = []
        averages: dict[str, list[float]] = {}
        for kind, animals in maps.items():
            for animal_id, animal in animals.items():
                animal_weights = [w for w in weights
                                  if w.get("animal_type") == kind and w.get("animal_id") == animal_id]
                if len(animal_weights) < 2:
                    continue
                gmq_rows = gmq_per_category({"id": animal_id, "birth_date": animal.get("birth") or animal.get("last_calving"),
                                             "has_calved": kind == "cow", "weights": animal_weights}, animal_weights)
                if not gmq_rows:
                    continue
                entry = gmq_rows[-1]
                category = entry.get("category") or ("COW" if kind == "cow" else "C1")
                target = DEFAULT_GROWTH_TARGETS.get(category, {})
                minimum = target.get("min_gmq_g_day")
                gmq_value = float(entry.get("gmq_g_day") or 0)
                status = "—" if minimum is None else ("OK" if gmq_value >= minimum else "Sous cible")
                item = {"id": animal_id, "kind": kind, "number": animal.get("number", ""),
                        "category": category, "gmq": round(gmq_value, 1), "target": minimum,
                        "status": status, "weights": sorted(
                            [{"day": w["day"], "weight": w["weight"]} for w in animal_weights],
                            key=lambda w: w["day"])}
                series.append(item)
                averages.setdefault(category, []).append(gmq_value)
        group_rows = [{"category": category, "gmq": round(sum(values) / len(values), 1),
                       "target": (DEFAULT_GROWTH_TARGETS.get(category) or {}).get("min_gmq_g_day")}
                      for category, values in sorted(averages.items())]
        heifers = []
        for heifer in self.db.rows("heifers", "number"):
            first_ai = next((heifer.get(f"ia{i}") for i in range(1, 6) if heifer.get(f"ia{i}")), None)
            birth = L._d(heifer, "birth")
            age = (L.parse_date(first_ai) - birth).days if first_ai and birth else None
            costs = sum(float(t["amount"]) for t in self.db.rows("transactions")
                        if t.get("animal_type") == "heifer" and t.get("animal_id") == heifer["id"])
            heifers.append({"id": heifer["id"], "number": heifer["number"], "birth": heifer.get("birth"),
                            "first_ai": first_ai, "age_days": age, "costs": round(costs, 2)})
        return {"weights": rows, "series": series, "groups": group_rows, "heifers": heifers,
                "targets": DEFAULT_GROWTH_TARGETS,
                "tasks": [t for t in self.db.rows("care_tasks", "due_date") if not t["completed"]]}

    # ------------------------------------------------------------------ audit
    AUDIT_TABLE_LABELS = {
        "cows": "Vaches", "heifers": "Génisses", "calves": "Veaux", "milk": "Relevés laitiers",
        "cow_milk": "Contrôles laitiers", "feeds": "Aliments", "cow_groups": "Groupes de vaches",
        "events": "Événements", "health_campaigns": "Campagnes sanitaires", "transactions": "Transactions",
        "weights": "Pesées", "care_tasks": "Tâches de suivi", "app_users": "Utilisateurs",
        "milk_center_payments": "Paiements de la laiterie", "pens": "Parcs", "alerts": "Alertes",
        "effectif_monthly": "Effectif mensuel", "expected_births": "Naissances prévues",
        "costs": "Coûts", "milk_records": "Relevés de traite", "pen_movements": "Déplacements de parcs",
        "repro_events": "Événements de reproduction", "rations": "Rations", "ration_items": "Éléments de ration",
        "reports": "Rapports", "animals": "Animaux", "categories": "Catégories",
        "category_history": "Historique des catégories", "inra_requirements": "Besoins INRA",
    }
    AUDIT_TABLE_LABELS_AR = {
        "cows": "الأبقار", "heifers": "العجلات", "calves": "العجول", "milk": "قراءات الحليب",
        "cow_milk": "مراقبة الحليب", "feeds": "الأعلاف", "cow_groups": "مجموعات الأبقار",
        "events": "الأحداث", "health_campaigns": "الحملات الصحية", "transactions": "المعاملات",
        "weights": "الأوزان", "care_tasks": "مهام المتابعة", "app_users": "المستخدمون",
        "milk_center_payments": "مدفوعات مركز الحليب", "pens": "الحظائر", "alerts": "التنبيهات",
        "effectif_monthly": "العدد الشهري", "expected_births": "الولادات المتوقعة",
        "costs": "التكاليف", "milk_records": "سجلات الحلب", "pen_movements": "تنقلات الحظائر",
        "repro_events": "أحداث التكاثر", "rations": "الحصص الغذائية", "ration_items": "مكوّنات الحصة",
        "reports": "التقارير", "animals": "الحيوانات", "categories": "الفئات",
        "category_history": "سجل الفئات", "inra_requirements": "احتياجات INRA",
    }
    AUDIT_FIELD_LABELS = {
        "number": "Numéro", "name": "Nom", "race": "Race", "lactation_no": "N° de lactation",
        "last_calving": "Dernier vêlage", "heat1": "Première chaleur", "iaf": "Insémination fécondante",
        "dry_date": "Date de tarissement", "notes": "Notes", "birth": "Date de naissance", "sex": "Sexe",
        "mother": "Mère", "day": "Date", "lactating": "Vaches en lactation", "delivered": "Lait livré (L)",
        "calves_count": "Nombre de veaux", "calves_milk": "Lait aux veaux (L)", "self_milk": "Lait autoconsommé (L)",
        "ms": "Matière sèche (%)", "ufl": "UFL", "pdin": "PDIN", "pdie": "PDIE", "p": "Phosphore",
        "ca": "Calcium", "cb": "Fibre brute (%)", "price": "Prix par kg brut", "qty": "Quantité brute (kg)",
        "weight": "Poids (kg)", "milk_target": "Lait visé (L/j)", "amount": "Montant", "category": "Catégorie",
        "title": "Titre", "description": "Description", "animal_type": "Type d'animal", "event_type": "Type d'événement",
        "event_date": "Date de l'événement", "details": "Détails", "completed": "Terminée", "due_date": "Échéance",
        "liters": "Volume (L)", "price_per_liter": "Prix par litre", "amount_paid": "Montant payé",
        "code": "Code", "capacity": "Capacité", "status": "Statut", "month": "Mois", "head_count": "Effectif",
        "date": "Date", "number_of_births": "Naissances prévues", "message_ar": "Message", "severity": "Gravité",
        "animal_group_code": "Groupe", "analysis_date": "Analyse du",
        "category_code": "Catégorie", "campaign_date": "Date", "campaign_type": "Type de campagne",
        "intake_min": "Ingestion min (kg MS/j)", "intake_max": "Ingestion max (kg MS/j)", "uel": "UEL",
        "animal_id": "Animal", "type": "Type", "animal": "Animal",
        "straw_serial": "N° série paillette", "straw_type": "Type de paillette",
    }
    AUDIT_FIELD_LABELS_AR = {
        "number": "الرقم", "name": "الاسم", "race": "السلالة", "lactation_no": "رقم موسم الحلب",
        "last_calving": "آخر ولادة", "heat1": "أول شبق", "iaf": "التلقيح المخصّب",
        "dry_date": "تاريخ التجفيف", "notes": "ملاحظات", "birth": "تاريخ الميلاد", "sex": "الجنس",
        "mother": "الأم", "day": "التاريخ", "lactating": "الأبقار الحلوب", "delivered": "الحليب المسلّم (ل)",
        "calves_count": "عدد العجول", "calves_milk": "الحليب للعجول (ل)", "self_milk": "الحليب المستهلك محليًا (ل)",
        "ms": "المادة الجافة (%)", "ufl": "UFL", "pdin": "PDIN", "pdie": "PDIE", "p": "الفوسفور",
        "ca": "الكالسيوم", "cb": "الألياف الخام (%)", "price": "السعر للكغ خام", "qty": "الكمية الخام (كغ)",
        "weight": "الوزن (كغ)", "milk_target": "الحليب المستهدف (ل/يوم)", "amount": "المبلغ", "category": "الفئة",
        "title": "العنوان", "description": "الوصف", "animal_type": "نوع الحيوان", "event_type": "نوع الحدث",
        "event_date": "تاريخ الحدث", "details": "التفاصيل", "completed": "منجزة", "due_date": "الموعد",
        "liters": "الكمية (ل)", "price_per_liter": "السعر للتر", "amount_paid": "المبلغ المدفوع",
        "code": "الرمز", "capacity": "السعة", "status": "الحالة", "month": "الشهر", "head_count": "العدد",
        "date": "التاريخ", "number_of_births": "الولادات المتوقعة", "message_ar": "الرسالة", "severity": "الخطورة",
        "animal_group_code": "المجموعة", "analysis_date": "تاريخ التحليل",
        "category_code": "رمز الفئة", "campaign_date": "تاريخ الحملة", "campaign_type": "نوع الحملة",
        "intake_min": "الحد الأدنى للاستيعاب", "intake_max": "الحد الأقصى للاستيعاب", "uel": "UEL",
        "animal_id": "الحيوان", "type": "النوع", "animal": "الحيوان",
        "straw_serial": "الرقم التسلسلي للقشة", "straw_type": "نوع القشة",
    }
    AUDIT_ACTIONS = {"insert": "Ajout", "update": "Modification", "delete": "Suppression",
                     "calving": "Vêlage enregistré", "batch_update": "Ration appliquée"}
    AUDIT_ACTIONS_AR = {"insert": "إضافة", "update": "تعديل", "delete": "حذف",
                        "calving": "تسجيل ولادة", "batch_update": "تطبيق الحصة"}
    AUDIT_VALUE_LABELS = {
        "available": ("Disponible", "متاح"), "maintenance": ("Maintenance", "صيانة"),
        "closed": ("Fermé", "مغلق"), "open": ("Ouverte", "مفتوح"),
        "done": ("Terminée", "منجز"), "dismissed": ("Ignorée", "تم تجاهله"),
        "M": ("Mâle", "ذكر"), "F": ("Femelle", "أنثى"),
        "cow": ("Vache", "بقرة"), "heifer": ("Génisse", "عجلة"),
        "calf": ("Veau", "عجل"), "herd": ("Troupeau", "القطيع"),
        "standard": ("Standard", "عادية"), "sexed": ("Sexée (sélectionnée)", "محددة الجنس"),
    }

    def _audit_preview(self, data, table: str, lang: str = "fr") -> tuple[str, str]:
        if not isinstance(data, dict):
            return "—", ""
        is_ar = lang == "ar"
        field_labels = self.AUDIT_FIELD_LABELS_AR if is_ar else self.AUDIT_FIELD_LABELS
        lines = []
        for key, value in data.items():
            if key in ("id", "__related_events__", "photo_path") or value in (None, ""):
                continue
            if isinstance(value, (dict, list)):
                continue
            label = field_labels.get(key, key.replace("_", " ").capitalize())
            if key in ("completed", "is_read"):
                value = ("نعم" if value else "لا") if is_ar else ("Oui" if value else "Non")
            elif str(value) in self.AUDIT_VALUE_LABELS:
                value = self.AUDIT_VALUE_LABELS[str(value)][1 if is_ar else 0]
            lines.append(f"{label}: {value}" if is_ar else f"{label} : {value}")
        if not lines:
            return "—", ""
        more = (f"… و{len(lines) - 3} أخرى" if is_ar else f"… et {len(lines) - 3} autre(s)")
        preview = lines[:3] + ([more] if len(lines) > 3 else [])
        return "\n".join(preview), "\n".join(lines)

    def _undo_item_label(self, row: dict, before, after, lang: str = "fr") -> str:
        is_ar = lang == "ar"
        action = row.get("action")
        if action == "batch_update" and isinstance(before, list):
            return f"{len(before)} عنصر(عناصر)" if is_ar else f"{len(before)} élément(s)"
        sources = []
        if action == "calving":
            if isinstance(after, dict):
                sources.extend([after.get("calf"), after.get("animal")])
            if isinstance(before, dict):
                sources.append(before.get("animal"))
        else:
            sources.extend([after, before])
        for src in sources:
            if not isinstance(src, dict):
                continue
            for key in ("number", "cow_number", "name", "title", "code", "day", "month", "date", "category"):
                val = src.get(key)
                if val not in (None, ""):
                    if key in ("number", "cow_number"):
                        return f"رقم {val}" if is_ar else f"N° {val}"
                    return str(val)
        row_id = row.get("row_id")
        return f"#{row_id}" if row_id else "—"

    def _build_undo_preview(self) -> dict | None:
        raw_row = self.db.con.execute("SELECT * FROM audit_log WHERE undone=0 ORDER BY id DESC LIMIT 1").fetchone()
        if not raw_row:
            return None
        row = dict(raw_row)
        lang = self._cfg().get("language", "fr")
        is_ar = lang == "ar"
        table_labels = self.AUDIT_TABLE_LABELS_AR if is_ar else self.AUDIT_TABLE_LABELS
        action_labels = self.AUDIT_ACTIONS_AR if is_ar else self.AUDIT_ACTIONS
        field_labels = self.AUDIT_FIELD_LABELS_AR if is_ar else self.AUDIT_FIELD_LABELS
        table = row["table_name"]
        action = row["action"]
        try:
            before = json.loads(row["before_json"]) if row.get("before_json") else None
            after = json.loads(row["after_json"]) if row.get("after_json") else None
        except json.JSONDecodeError:
            before = after = None

        undoable = (
            table in DB_TABLES
            and table != "audit_log"
            and (
                action == "insert"
                or (action == "calving" and table in DB_ANIMAL_TYPES and bool(before))
                or (action == "delete" and bool(before))
                or (action == "update" and bool(before))
                or (action == "batch_update" and isinstance(before, list))
            )
        )
        table_label = table_labels.get(table, self._table_label(table))
        action_label = action_labels.get(action, action.replace("_", " ").capitalize())
        item_label = self._undo_item_label(row, before, after, lang)
        created = str(row.get("created_at") or "")
        try:
            created = datetime.fromisoformat(created).strftime("%d/%m/%Y %H:%M")
        except ValueError:
            pass

        details: list[str] = []
        if action == "update" and isinstance(before, dict) and isinstance(after, dict):
            changed = [k for k in after if k != "id" and before.get(k) != after.get(k)]
            def _fmt_val(k, v):
                if v in (None, ""):
                    return "—"
                if k in ("completed", "is_read"):
                    return ("نعم" if v else "لا") if is_ar else ("Oui" if v else "Non")
                if str(v) in self.AUDIT_VALUE_LABELS:
                    return self.AUDIT_VALUE_LABELS[str(v)][1 if is_ar else 0]
                return str(v)
            for k in changed[:6]:
                lbl = field_labels.get(k, k.replace("_", " ").capitalize())
                b_txt = _fmt_val(k, before.get(k))
                a_txt = _fmt_val(k, after.get(k))
                details.append(f"{lbl}: {b_txt} ← {a_txt}" if is_ar else f"{lbl} : {a_txt} → {b_txt}")
            if len(changed) > 6:
                details.append(f"… و{len(changed) - 6} حقول أخرى" if is_ar else f"… et {len(changed) - 6} autre(s) champ(s)")
        elif action == "insert":
            _, full = self._audit_preview(after, table, lang)
            details = [ln for ln in full.splitlines()[:5] if ln]
        elif action == "delete":
            _, full = self._audit_preview(before, table, lang)
            details = [ln for ln in full.splitlines()[:5] if ln]
        elif action == "calving" and isinstance(after, dict):
            calf = after.get("calf") if isinstance(after.get("calf"), dict) else {}
            ev = after.get("event") if isinstance(after.get("event"), dict) else {}
            if calf.get("number"):
                details.append(f"العجل الذي سيتم حذفه: {calf['number']}" if is_ar else f"Veau à supprimer : {calf['number']}")
            if ev.get("event_date"):
                details.append(f"تاريخ الولادة: {ev['event_date']}" if is_ar else f"Date du vêlage : {ev['event_date']}")
        elif action == "batch_update" and isinstance(before, list):
            names = [str(item.get("name") or item.get("number") or f"#{item.get('id')}") for item in before[:4] if isinstance(item, dict)]
            if names:
                details.append((", ".join(names)) + ("…" if len(before) > 4 else ""))

        if not undoable:
            summary = "لا يمكن التراجع عن هذا التعديل." if is_ar else "Cette modification ne peut pas être annulée."
        elif action == "insert":
            summary = (f"سيتم إلغاء الإضافة وحذف السجل ({table_label} — {item_label})."
                       if is_ar else f"L’ajout sera annulé et l’enregistrement supprimé ({table_label} — {item_label}).")
        elif action == "delete":
            summary = (f"سيتم إلغاء الحذف واستعادة السجل ({table_label} — {item_label})."
                       if is_ar else f"La suppression sera annulée et l’enregistrement restauré ({table_label} — {item_label}).")
        elif action == "update":
            summary = (f"سيتم التراجع عن التعديل وإرجاع القيم السابقة ({table_label} — {item_label})."
                       if is_ar else f"La modification sera annulée et les valeurs précédentes rétablies ({table_label} — {item_label}).")
        elif action == "calving":
            summary = (f"سيتم إلغاء الولادة المسجّلة وحذف بطاقة العجل المُنشأة ({item_label})."
                       if is_ar else f"Le vêlage enregistré sera annulé et la fiche du veau supprimée ({item_label}).")
        elif action == "batch_update":
            summary = (f"سيتم إلغاء الحصة المطبّقة وإرجاع القيم السابقة ({table_label})."
                       if is_ar else f"La ration appliquée sera annulée et les valeurs précédentes rétablies ({table_label}).")
        else:
            summary = f"{action_label} ({table_label} — {item_label})"

        return {
            "id": row["id"],
            "undoable": undoable,
            "table": table,
            "table_label": table_label,
            "action": action,
            "action_label": action_label,
            "item_label": item_label,
            "created": created,
            "summary": summary,
            "details": details,
        }

    @expose
    def audit(self, limit: int = 400) -> dict:
        lang = self._cfg().get("language", "fr")
        is_ar = lang == "ar"
        table_labels = self.AUDIT_TABLE_LABELS_AR if is_ar else self.AUDIT_TABLE_LABELS
        action_labels = self.AUDIT_ACTIONS_AR if is_ar else self.AUDIT_ACTIONS
        rows = self.db.rows("audit_log", "id DESC")[:int(limit)]
        out = []
        for row in rows:
            try:
                before = json.loads(row["before_json"]) if row.get("before_json") else None
                after = json.loads(row["after_json"]) if row.get("after_json") else None
            except json.JSONDecodeError:
                before = after = None
            if row["action"] == "update" and isinstance(before, dict) and isinstance(after, dict):
                changed = {key: after.get(key) for key in after
                           if key != "id" and before.get(key) != after.get(key)}
                before_changed = {key: before.get(key) for key in changed}
                before_preview, before_full = self._audit_preview(before_changed, row["table_name"], lang)
                after_preview, after_full = self._audit_preview(changed, row["table_name"], lang)
            elif row["action"] == "delete":
                before_preview, before_full = self._audit_preview(before, row["table_name"], lang)
                after_preview, after_full = ("محذوف" if is_ar else "Supprimé"), ""
            elif row["action"] == "insert":
                before_preview, before_full = "—", ""
                after_preview, after_full = self._audit_preview(after, row["table_name"], lang)
            else:
                before_preview, before_full = self._audit_preview(before, row["table_name"], lang)
                after_preview, after_full = self._audit_preview(after, row["table_name"], lang)
            created = str(row.get("created_at") or "")
            try:
                created = datetime.fromisoformat(created).strftime("%d/%m/%Y %H:%M")
            except ValueError:
                pass
            action = action_labels.get(row["action"], row["action"].replace("_", " ").capitalize())
            if row.get("undone"):
                action += " (ملغى)" if is_ar else " (annulée)"
            out.append({"id": row["id"], "created": created,
                        "table": table_labels.get(row["table_name"], row["table_name"]),
                        "row_id": "—" if row["action"] == "batch_update" else row["row_id"],
                        "action": action, "user": row.get("user") or "",
                        "before": before_preview, "after": after_preview,
                        "before_full": before_full, "after_full": after_full})
        return {"rows": out, "count": len(out)}

