"""HealthMixin — Santé & moteur de diagnostic (M4).

Extrait de ``webui/api.py`` (comportement inchangé) ; helpers de niveau
module importés depuis ``_core``.
"""
from __future__ import annotations

import webui.api as _api_pkg  # référence au moment de l'appel :
# tests/test_health_api.py fait le monkeypatch webui.api._health_engine

from ._core import DB_ANIMAL_TYPES, HEALTH_LABELS, _engine_unavailable, _num, date, expose


class HealthMixin:
    """Santé & moteur de diagnostic (M4)."""
    # ------------------------------------------------------------- health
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
        * une ligne ``events`` ferme via :meth:`db.DB.add_health_event`
          quand un animal est identifié ;
        * une ligne ``alerts`` (``notifiable_disease`` / ``critical``) quand
          la maladie confirmée est une zoonose à déclaration obligatoire —
          la déduplication par clé ouverte est gérée par ``DB.add_alert``."""
        eng = _api_pkg._health_engine()
        if eng is None:
            _engine_unavailable()
        p = p or {}
        species = p.get("species") or "cow"
        disease_id = str(p.get("disease_id") or "").strip()
        if not disease_id:
            raise ValueError("disease_id est obligatoire (id de la base de connaissances).")
        record = eng.get_disease(disease_id)
        if record is None:
            raise ValueError(f"Maladie inconnue dans la base de connaissances : {disease_id}.")
        if species and record.species != species:
            species = record.species  # la KB fait foi de l'espèce de la maladie
        symptoms = p.get("symptoms")
        if symptoms is not None and not isinstance(symptoms, (list, tuple)):
            raise ValueError("symptoms doit être une liste de textes.")

        # 1) moteur : audit du cas + apprentissage incrémental
        case_id = eng.learn_from_case(
            species,
            [str(s) for s in symptoms] if symptoms else None,
            disease_id,
            notes=str(p.get("notes") or "").strip() or None,
            animal_id=str(p["animal_id"]) if p.get("animal_id") is not None else None,
        )

        # 2) ferme : événement sanitaire (les pipelines délais/SCC/heartbeat le voient)
        event_id: int | None = None
        if p.get("animal_id") is not None:
            animal_type = str(p.get("animal_type") or "cow")
            if animal_type not in DB_ANIMAL_TYPES.values():
                raise ValueError(f"Type d'animal inconnu : {animal_type}.")
            event_type = str(p.get("event_type") or "disease")
            event_id = self.db.add_health_event(
                animal_type, int(p["animal_id"]), event_type,
                p.get("date") or self.today.isoformat(),
                details=f"{record.name} — confirmé via l'API santé",
                user="api",
                withdrawal_until=p.get("withdrawal_until") or None,
            )

        # 3) ferme : alerte critique si maladie à déclaration obligatoire
        notifiable = record.urgency_level == "critical_notifiable"
        alert_created = False
        if notifiable:
            animal_id = int(p["animal_id"]) if p.get("animal_id") is not None else None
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
            "alert_created": alert_created,
            "disclaimer": eng.DISCLAIMER,
        }

