"""HealthMixin — Santé & moteur de diagnostic (M4).

Extrait de ``backend/api.py`` (comportement inchangé) ; helpers de niveau
module importés depuis ``_core``.
"""
from __future__ import annotations

import backend.api as _api_pkg  # référence au moment de l'appel :
# tests/test_health_api.py fait le monkeypatch backend.api._health_engine

from ...api._core import DB_ANIMAL_TYPES, HEALTH_LABELS, L, _engine_unavailable, _num, date, expose, fe

_KB_SPECIES_ALIASES: dict[str, str] = {
    "cow": "cow",
    "cows": "cow",
    "heifer": "cow",
    "calf": "cow",
    "sheep": "sheep",
    "chicken": "chicken",
    "turkey": "chicken",
    "pigeons": "chicken",
    "camels": "cow",
}


class HealthMixin:
    """Santé & moteur de diagnostic (M4)."""
    # ------------------------------------------------------------- health
    def _cows_to_watch(self, health_events: list[dict] | None = None) -> list[dict]:
        cows = self.db.rows("cows")
        health = health_events if health_events is not None else self.db.health_events()
        advanced: dict[str, int] = {}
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
        return ranking

    @expose
    def cows_to_watch(self) -> list[dict]:
        return self._cows_to_watch()[:20]

    @expose
    def health(self) -> dict:
        today = self.today
        events = self.db.health_events()
        withdrawals = self.db.active_withdrawals(today)
        campaigns = self.db.rows("health_campaigns", "campaign_date")
        scc = [e for e in events if e["event_type"] == "somatic_cell_count" and e.get("somatic_cell_count") is not None]
        return {"events": [self._health_line(e) for e in reversed(events)][:120],
                "withdrawals": [self._withdrawal(w) for w in withdrawals],
                "campaigns": list(reversed(campaigns)),
                "scc": [{"day": e["event_date"], "value": e["somatic_cell_count"], "number": e.get("animal_number")}
                        for e in scc][-30:],
                "ranking": self._cows_to_watch(events)[:20],
                "labels": HEALTH_LABELS}

    @staticmethod
    def _health_line(e: dict) -> dict:
        return {"id": e["id"], "animal_type": e["animal_type"], "animal_id": e["animal_id"],
                "number": e.get("animal_number"), "type": e["event_type"], "date": e["event_date"],
                "details": e.get("details"), "withdrawal_until": e.get("withdrawal_until"),
                "scc": e.get("somatic_cell_count")}

    @expose
    def add_health_event(self, p: dict) -> int:
        return self.db.add_health_event(
            p.get("animal_type", "cow"), int(p["animal_id"]), p.get("event_type"), p["event_date"],
            p.get("details") or None, withdrawal_until=p.get("withdrawal_until") or None,
            somatic_cell_count=_num(p.get("somatic_cell_count"), "Cellules somatiques", allow_empty=True))

    # ------------------------------------------------ health engine (M4)
    @expose
    def health_diseases(self, p: dict | None = None) -> dict:
        """Parcourir / chercher la base de connaissances vétérinaire (M4).

        ``p``: ``species`` optionnelle (``cow``|``sheep``|``chicken``) et
        ``q`` optionnelle (recherche plein-texte sur nom, définition,
        symptômes, traitement, notes). Avec ``q`` : recherche classée (FTS5,
        repli LIKE) ; sans ``q`` : simple liste (``limit``, défaut 50)."""
        p = p or {}
        eng = _api_pkg._health_engine()
        if eng is None:
            _engine_unavailable()
        species = p.get("species")
        if species is not None and species not in eng.SPECIES:
            raise ValueError(f"Espèce inconnue : {species} (attendu : {'/'.join(eng.SPECIES)}).")
        try:
            limit = min(int(p.get("limit") or 50), 200)
        except (TypeError, ValueError):
            raise ValueError("limit doit être un entier.")
        q = str(p.get("q") or "").strip()
        if q:
            records = eng.search_kb(q, species=species, limit=limit)
        else:
            records = eng.list_kb(species=species, limit=limit)
        return {"diseases": [r.to_dict() for r in records], "count": len(records)}

    @expose
    def health_diagnose(self, p: dict) -> dict:
        """Top maladies probables pour des symptômes donnés (moteur hors-ligne).

        ``p``: ``species`` (défaut ``cow``), ``symptoms`` (liste de tags),
        ``notes`` (texte libre), ``top_k`` (défaut 3). Le moteur est
        sans état ici : pour apprendre du cas et l'enregistrer côté ferme,
        confirmer ensuite avec :meth:`health_case`."""
        eng = _api_pkg._health_engine()
        if eng is None:
            _engine_unavailable()
        p = p or {}
        species = p.get("species") or "cow"
        symptoms = p.get("symptoms")
        if symptoms is not None and not isinstance(symptoms, (list, tuple)):
            raise ValueError("symptoms doit être une liste de textes.")
        notes = p.get("notes")
        if notes is not None and not isinstance(notes, str):
            notes = str(notes)
        results = eng.diagnose(
            species,
            symptoms=[str(s) for s in symptoms] if symptoms else None,
            notes=notes,
            top_k=int(p.get("top_k") or 3),
        )
        notifiable = any(r.urgency_level == "critical_notifiable" for r in results)
        return {
            "species": species,
            "results": [r.to_dict() for r in results],
            "notifiable": notifiable,
            "disclaimer": eng.DISCLAIMER,
        }

    @expose
    def health_case(self, p: dict) -> dict:
        """Enregistrer un diagnostic confirmé/corrigé (M4 : 3 stockages).

        ``p``: ``species`` (défaut ``cow``) + ``disease_id`` (id KB confirmé,
        obligatoire), ``symptoms``/``notes`` optionnels, ``animal_type`` +
        ``animal_id`` (+ ``event_type`` par défaut ``disease``, ``date`` par
        défaut aujourd'hui, ``withdrawal_until``) pour l'événement ferme.

        Raccorde les trois stockages prévus au plan :
        * ``case_history`` du moteur (``learn_from_case`` — apprentissage
          incrémental, le contenu de la KB n'est jamais modifié) ;
        * une ligne ``events`` ferme (bovins) ou ``species_health_logs``
          (autres espèces) quand un animal ou parc est identifié ;
        * une ligne ``alerts`` (``notifiable_disease`` / ``critical``) quand
          la maladie confirmée est une zoonose à déclaration obligatoire —
          la déduplication par clé ouverte est gérée par ``DB.add_alert``."""
        eng = _api_pkg._health_engine()
        if eng is None:
            _engine_unavailable()
        p = p or {}
        raw_species = str(p.get("species") or "").strip().lower()
        disease_id = str(p.get("disease_id") or "").strip()
        if not disease_id:
            raise ValueError("disease_id est obligatoire (id de la base de connaissances).")
        record = eng.get_disease(disease_id)
        if record is None:
            raise ValueError(f"Maladie inconnue dans la base de connaissances : {disease_id}.")
        kb_species = record.species
        if raw_species and _KB_SPECIES_ALIASES.get(raw_species) == kb_species:
            species = "cow" if raw_species in ("cow", "cows", "heifer", "calf") else raw_species
        else:
            species = kb_species
        symptoms = p.get("symptoms")
        if symptoms is not None and not isinstance(symptoms, (list, tuple)):
            raise ValueError("symptoms doit être une liste de textes.")

        # 1) moteur : audit du cas + apprentissage incrémental
        case_id = eng.learn_from_case(
            kb_species,
            [str(s) for s in symptoms] if symptoms else None,
            disease_id,
            notes=str(p.get("notes") or "").strip() or None,
            animal_id=str(p["animal_id"]) if p.get("animal_id") is not None else None,
        )

        # 2) ferme : événement sanitaire bovin ou species_health_logs pour les autres espèces
        event_id: int | None = None
        species_health_log_id: int | None = None
        raw_atype = str(p.get("animal_type") or "").strip().lower()
        if not raw_atype:
            raw_atype = "cow" if species == "cow" else species
        is_cattle = raw_atype in DB_ANIMAL_TYPES.values() and species == "cow"
        if p.get("animal_id") is not None:
            event_type = str(p.get("event_type") or "disease")
            event_date = p.get("date") or self.today.isoformat()
            if is_cattle:
                event_id = self.db.add_health_event(
                    raw_atype, int(p["animal_id"]), event_type,
                    event_date,
                    details=f"{record.name} — confirmé via l'API santé",
                    user="api",
                    withdrawal_until=p.get("withdrawal_until") or None,
                )
            else:
                sp_code = raw_atype if raw_atype not in DB_ANIMAL_TYPES.values() else species
                aid = int(p["animal_id"])
                sa_row = self.db.con.execute(
                    "SELECT id, animal_type_code, pen_id FROM species_animals "
                    "WHERE id=? AND LOWER(animal_type_code)=LOWER(?)",
                    (aid, sp_code),
                ).fetchone()
                if sa_row is None:
                    sa_row = self.db.con.execute(
                        "SELECT id, animal_type_code, pen_id FROM species_animals WHERE id=?",
                        (aid,),
                    ).fetchone()
                if sa_row is not None:
                    sp_code = str(sa_row["animal_type_code"] or sp_code)
                    pen_id = p.get("pen_id") if p.get("pen_id") not in (None, "", 0, "0") else sa_row["pen_id"]
                else:
                    pen_id = p.get("pen_id") if p.get("pen_id") not in (None, "", 0, "0") else None
                created_sp_log = fe.save_species_health(self.db, {
                    "animal_type_code": sp_code,
                    "animal_ref_id": aid,
                    "pen_id": pen_id,
                    "event_type": event_type,
                    "event_date": event_date,
                    "title": record.name,
                    "treatment": (record.treatment_methods or "")[:240],
                    "withdrawal_until": p.get("withdrawal_until") or None,
                    "notes": f"{record.name} — confirmé via l'API santé",
                })
                species_health_log_id = int(created_sp_log["id"])
        elif not is_cattle and p.get("pen_id") not in (None, "", 0, "0"):
            created_sp_log = fe.save_species_health(self.db, {
                "animal_type_code": species,
                "pen_id": int(p["pen_id"]),
                "event_type": str(p.get("event_type") or "disease"),
                "event_date": p.get("date") or self.today.isoformat(),
                "title": record.name,
                "treatment": (record.treatment_methods or "")[:240],
                "withdrawal_until": p.get("withdrawal_until") or None,
                "notes": f"{record.name} — confirmé via l'API santé",
            })
            species_health_log_id = int(created_sp_log["id"])

        # 3) ferme : alerte critique si maladie à déclaration obligatoire
        notifiable = record.urgency_level == "critical_notifiable"
        alert_created = False
        if notifiable:
            animal_id = int(p["animal_id"]) if (is_cattle and p.get("animal_id") is not None) else None
            alert_created = self.db.add_alert(
                "notifiable_disease",
                f"مرض قابل للتبليغ مؤكد: {record.name}",
                animal_id, severity="critical")

        return {
            "case_id": case_id,
            "disease_id": disease_id,
            "disease_name": record.name,
            "species": species,
            "urgency_level": record.urgency_level,
            "notifiable": notifiable,
            "event_id": event_id,
            "species_health_log_id": species_health_log_id,
            "alert_created": alert_created,
            "disclaimer": eng.DISCLAIMER,
        }

