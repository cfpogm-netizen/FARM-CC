"""Événements, reproduction/IA, santé, lait, coûts/transactions, cibles INRA, notifications et effectifs."""
from __future__ import annotations

import csv
import hashlib
import hmac
import json
import math
import os
import secrets
import shutil
import sqlite3
import sys
import threading
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from backend.core import logic as L
from backend.core.logic import DEFAULT_SETTINGS
from services.core import (
    NURSRIE_PEN_CODE,
    get_category as _get_category,
    is_nursrie_eligible,
    nursrie_max_age_days,
)
from services.ration_planner import timeframe_for_state
from backend.code_preload import (
    normalize_straw_type as _preload_normalize_straw_type,
    validate_insemination_entry as _preload_validate_insemination,
)
from backend.code_preload.default_values import STRAW_TYPE_KEYS
from .schema import (
    ANIMAL_TYPES,
    CATEGORY_FR_NAMES,
    HEALTH_EVENT_TYPES,
    LEGACY_EVENT_FIELDS,
    SCHEMA,
    TABLES,
)


class HerdMilkHealthMixin:
    def events_for_animal(self, animal_type: str, animal_id: int) -> list[dict]:
        if animal_type not in set(ANIMAL_TYPES.values()):
            raise ValueError(f"Type d'animal invalide : {animal_type}")
        return [dict(row) for row in self.con.execute(
            "SELECT * FROM events WHERE animal_type=? AND animal_id=? ORDER BY event_date,id",
            (animal_type, animal_id))]

    def all_events(self, event_type: str | None = None) -> list[dict]:
        if event_type:
            rows = self.con.execute("SELECT * FROM events WHERE event_type=? ORDER BY event_date,id", (event_type,))
        else:
            rows = self.con.execute("SELECT * FROM events ORDER BY event_date,id")
        return [dict(row) for row in rows]

    def all_cow_milk(self) -> list[dict]:
        return [dict(row) for row in self.con.execute(
            "SELECT * FROM cow_milk ORDER BY cow_number,day")]

    def repro_animals(self) -> list[dict]:
        """Animaux du modèle unifié prêts pour ``services.repro.repro_alerts`` :
        lignes de ``animals`` + ``repro_events`` + ``has_calved`` déduit des vêlages."""
        out = []
        for row in self.rows("animals"):
            animal = dict(row)
            animal["repro_events"] = [dict(e) for e in self.con.execute(
                "SELECT * FROM repro_events WHERE animal_id=? ORDER BY date,id", (animal["id"],))]
            animal["has_calved"] = any(e["event_type"] == "calving" for e in animal["repro_events"])
            out.append(animal)
        return out

    def due_tasks(self, today) -> list[dict]:
        day = L.parse_date(today).isoformat()
        return [dict(row) for row in self.con.execute(
            "SELECT * FROM care_tasks WHERE completed=0 AND due_date<=? ORDER BY due_date,id", (day,))]

    @staticmethod
    def _normalize_straw_type(value: str | None) -> str | None:
        if value is None or not str(value).strip():
            return None
        return _preload_normalize_straw_type(value, allowed=STRAW_TYPE_KEYS, default="standard")

    def add_event(self, animal_type: str, animal_id: int, event_type: str, event_date,
                  details: str | None = None, user: str | None = None, withdrawal_until=None,
                  somatic_cell_count: float | None = None, sire: str | None = None,
                  inseminator: str | None = None, result: str | None = None,
                  calving_ease: str | None = None, calf_sex: str | None = None,
                  calf_weight: float | None = None, linked_calf_id: int | None = None,
                  straw_serial: str | None = None, straw_type: str | None = None) -> int:
        if animal_type not in set(ANIMAL_TYPES.values()):
            raise ValueError(f"Type d'animal invalide : {animal_type}")
        if not isinstance(event_type, str) or not event_type.strip():
            raise ValueError("Le type d'événement est obligatoire.")
        parsed_date = L.parse_date(event_date)
        if parsed_date is None:
            raise ValueError("La date de l'événement est obligatoire.")
        parsed_withdrawal = L.parse_date(withdrawal_until)
        if parsed_withdrawal and parsed_withdrawal < parsed_date:
            raise ValueError("La fin du délai d'attente ne peut pas précéder la date de l'événement.")
        if somatic_cell_count is not None:
            cell_count = float(somatic_cell_count)
            if not math.isfinite(cell_count) or cell_count < 0:
                raise ValueError("Le comptage des cellules somatiques doit être un nombre positif valide.")
            somatic_cell_count = cell_count
        clean_serial = str(straw_serial).strip() or None if straw_serial is not None else None
        clean_type = self._normalize_straw_type(straw_type)
        clean_sire = (str(sire).strip() or None) if sire is not None else None
        if clean_serial and not clean_sire:
            clean_sire = clean_serial
        table = next(table for table, kind in ANIMAL_TYPES.items() if kind == animal_type)
        if not self.con.execute(f"SELECT 1 FROM {table} WHERE id=?", (animal_id,)).fetchone():
            raise ValueError(f"Animal introuvable : {animal_type} #{animal_id}")
        return self.insert("events", {
            "animal_type": animal_type, "animal_id": animal_id, "event_type": event_type.strip(),
            "event_date": parsed_date.isoformat(), "details": details, "user": user,
            "withdrawal_until": parsed_withdrawal.isoformat() if parsed_withdrawal else None,
            "somatic_cell_count": somatic_cell_count,
            "sire": clean_sire, "straw_serial": clean_serial, "straw_type": clean_type,
            "inseminator": inseminator, "result": result,
            "calving_ease": calving_ease, "calf_sex": calf_sex, "calf_weight": calf_weight,
            "linked_calf_id": linked_calf_id,
        })

    def record_calving(self, animal_id: int, event_date, calf_number: str, calf_sex: str | None = None,
                       calf_weight: float | None = None, calving_ease: str | None = None,
                       details: str | None = None, animal_type: str = "cow") -> int:
        day = L.parse_date(event_date)
        if day is None or not calf_number.strip():
            raise ValueError("La date de vêlage et le numéro du veau sont obligatoires.")
        if self.con.execute("SELECT 1 FROM calves WHERE number=?", (calf_number.strip(),)).fetchone():
            raise ValueError(f"Le numéro de veau existe déjà : {calf_number}")
        if calf_weight is not None:
            calf_weight = float(calf_weight)
            if not math.isfinite(calf_weight) or not 1 <= calf_weight <= 100:
                raise ValueError("Le poids du veau doit être compris entre 1 et 100 kg.")
        if animal_type not in {"cow", "heifer"}:
            raise ValueError(f"Type d'animal invalide pour un vêlage : {animal_type}")
        table = next(table for table, kind in ANIMAL_TYPES.items() if kind == animal_type)
        before_animal_row = self.con.execute(f"SELECT * FROM {table} WHERE id=?", (animal_id,)).fetchone()
        if before_animal_row is None:
            raise ValueError(f"Animal introuvable : {animal_type} #{animal_id}")
        before_animal = dict(before_animal_row)
        old_events = [dict(row) for row in self.con.execute(
            "SELECT * FROM events WHERE animal_type='cow' AND animal_id=? AND legacy_field='last_calving'",
            (animal_id,))] if animal_type == "cow" else []
        try:
            self.con.execute("BEGIN")
            calf_cursor = self.con.execute(
                "INSERT INTO calves(number,sex,mother,birth) VALUES(?,?,?,?)",
                (calf_number.strip(), calf_sex, before_animal["number"], day.isoformat()))
            calf_id = calf_cursor.lastrowid
            calf_row = self.con.execute("SELECT * FROM calves WHERE id=?", (calf_id,)).fetchone()

            if animal_type == "cow":
                self.con.execute("UPDATE cows SET last_calving=? WHERE id=?", (day.isoformat(), animal_id))
                self._sync_legacy_events("cows", animal_id, {"last_calving": day.isoformat()})
                event = self.con.execute(
                    "SELECT * FROM events WHERE animal_type='cow' AND animal_id=? AND legacy_field='last_calving'",
                    (animal_id,)).fetchone()
                self.con.execute(
                    "UPDATE events SET details=?,user=?,calving_ease=?,calf_sex=?,calf_weight=?,linked_calf_id=? WHERE id=?",
                    (details, self.current_user, calving_ease, calf_sex, calf_weight, calf_id, event["id"]))
                event_id = event["id"]
            else:
                cursor = self.con.execute(
                    "INSERT INTO events(animal_type,animal_id,event_type,event_date,details,user,calving_ease,"
                    "calf_sex,calf_weight,linked_calf_id) VALUES(?,?,?,?,?,?,?,?,?,?)",
                    (animal_type, animal_id, "calving", day.isoformat(), details, self.current_user,
                     calving_ease, calf_sex, calf_weight, calf_id))
                event_id = cursor.lastrowid
            event_row = self.con.execute("SELECT * FROM events WHERE id=?", (event_id,)).fetchone()

            # Modèle consolidé : si la mère existe dans animals, créer automatiquement
            # le veau (linked dam_id + père de la dernière IA) avec son premier poids.
            unified_calf_id = None
            dam_unified = self.con.execute(
                "SELECT id FROM animals WHERE number=?", (before_animal["number"],)).fetchone()
            if dam_unified and not self.con.execute(
                    "SELECT 1 FROM animals WHERE number=?", (calf_number.strip(),)).fetchone():
                sire_or_semen = None
                ai_sire = self.con.execute(
                    "SELECT sire FROM events WHERE animal_type=? AND animal_id=? "
                    "AND event_type IN ('ai','insemination') AND sire IS NOT NULL "
                    "ORDER BY event_date DESC LIMIT 1", (animal_type, animal_id)).fetchone()
                if ai_sire:
                    sire_or_semen = ai_sire["sire"]
                nursrie = self.ensure_nursrie_pen()
                max_age = nursrie_max_age_days(self.settings())
                pen_id = nursrie["id"] if is_nursrie_eligible(day, today=date.today(), max_age_days=max_age) else None
                cursor2 = self.con.execute(
                    "INSERT INTO animals(number, birth_date, sex, dam_id, sire_or_semen, status,"
                    " current_category_code, current_pen_id) VALUES(?,?,?,?,?,'calf','C1',?)",
                    (calf_number.strip(), day.isoformat(), calf_sex, dam_unified["id"], sire_or_semen, pen_id))
                unified_calf_id = cursor2.lastrowid
                if calf_weight is not None:
                    self.con.execute(
                        "INSERT INTO weights(animal_type, animal_id, day, weight, date, weight_kg)"
                        " VALUES('calf',?,?,?,?,?)",
                        (unified_calf_id, day.isoformat(), calf_weight, day.isoformat(), calf_weight))
            after_animal = self.con.execute(f"SELECT * FROM {table} WHERE id=?", (animal_id,)).fetchone()
            self._audit(table, animal_id, "calving",
                        {"animal": before_animal, "legacy_events": old_events,
                         "calf_id": calf_id, "event_id": event_id,
                         "unified_calf_id": unified_calf_id},
                        {"animal": dict(after_animal), "event": dict(event_row), "calf": dict(calf_row)})
            self.con.commit()
            return calf_id
        except Exception:
            self.con.rollback()
            raise

    def create_calf(self, calf_number: str, birth_date, sex: str | None = None,
                    dam_id: int | None = None, sire_or_semen: str | None = None,
                    weight_kg: float | None = None) -> int:
        """Crée un veau dans le modèle consolidé (animals C1) avec son premier poids.

        Sert à saisir un vêlage manuellement : le veau est lié à sa mère (dam_id)
        et porte le père/sperme de la dernière insémination si fourni.
        """
        day = L.parse_date(birth_date)
        if day is None or not calf_number.strip():
            raise ValueError("Le numéro du veau et la date de naissance sont obligatoires.")
        if self.con.execute("SELECT 1 FROM animals WHERE number=?", (calf_number.strip(),)).fetchone():
            raise ValueError(f"L'animal existe déjà : {calf_number}")
        if dam_id is not None and not self.con.execute(
                "SELECT 1 FROM animals WHERE id=?", (dam_id,)).fetchone():
            raise ValueError("Mère introuvable dans le modèle consolidé.")
        if weight_kg is not None:
            weight = float(weight_kg)
            if not math.isfinite(weight) or not 1 <= weight <= 100:
                raise ValueError("Le poids du veau doit être compris entre 1 et 100 kg.")
        try:
            self.con.execute("BEGIN")
            nursrie = self.ensure_nursrie_pen()
            max_age = nursrie_max_age_days(self.settings())
            pen_id = nursrie["id"] if is_nursrie_eligible(day, today=date.today(), max_age_days=max_age) else None
            cursor = self.con.execute(
                "INSERT INTO animals(number, birth_date, sex, dam_id, sire_or_semen,"
                " status, current_category_code, current_pen_id) VALUES(?,?,?,?,?,'calf','C1',?)",
                (calf_number.strip(), day.isoformat(), sex, dam_id, sire_or_semen, pen_id))
            animal_id = cursor.lastrowid
            if weight_kg is not None:
                self.con.execute(
                    "INSERT INTO weights(animal_type, animal_id, day, weight, date, weight_kg)"
                    " VALUES('calf',?,?,?,?,?)",
                    (animal_id, day.isoformat(), weight, day.isoformat(), weight))
            self.con.commit()
            return animal_id
        except Exception:
            self.con.rollback()
            raise

    def add_health_event(self, animal_type: str, animal_id: int, event_type: str, event_date,
                         details: str | None = None, user: str | None = None, withdrawal_until=None,
                         somatic_cell_count: float | None = None) -> int:
        if event_type not in HEALTH_EVENT_TYPES:
            raise ValueError(f"Type d'événement sanitaire invalide : {event_type}")
        return self.add_event(animal_type, animal_id, event_type, event_date, details, user,
                              withdrawal_until, somatic_cell_count)

    def health_events(self) -> list[dict]:
        placeholders = ",".join("?" for _ in HEALTH_EVENT_TYPES)
        animal_names = "CASE e.animal_type " + " ".join(
            f"WHEN '{kind}' THEN (SELECT number FROM {table} WHERE id=e.animal_id)"
            for table, kind in ANIMAL_TYPES.items()) + " END"
        cur = self.con.execute(
            f"SELECT e.*, {animal_names} AS animal_number "
            f"FROM events e WHERE e.event_type IN ({placeholders}) ORDER BY e.event_date DESC,e.id DESC",
            tuple(HEALTH_EVENT_TYPES))
        return [dict(row) for row in cur]

    def active_withdrawals(self, today) -> list[dict]:
        day = L.parse_date(today).isoformat()
        return [event for event in self.health_events()
                if event["withdrawal_until"] and event["event_date"] <= day <= event["withdrawal_until"]]

    def _insemination_rows_raw(self, animal_type: str, animal_id: int) -> list[dict]:
        rows = [dict(r) for r in self.con.execute(
            "SELECT * FROM events WHERE animal_type=? AND animal_id=? "
            "AND event_type IN ('insemination','ai') ORDER BY event_date, id",
            (animal_type, animal_id),
        )]
        non_iaf_dates = {r["event_date"] for r in rows if r.get("legacy_field") != "iaf"}
        filtered = []
        for r in rows:
            if r.get("legacy_field") == "iaf" and r["event_date"] in non_iaf_dates:
                continue
            filtered.append(r)
        return filtered

    def inseminations_for_animal(self, animal_type: str, animal_id: int) -> list[dict]:
        if animal_type not in {"cow", "heifer"}:
            raise ValueError("Les inséminations ne concernent que les vaches et les génisses.")
        table = next(t for t, k in ANIMAL_TYPES.items() if k == animal_type)
        animal = self.con.execute(f"SELECT * FROM {table} WHERE id=?", (animal_id,)).fetchone()
        if animal is None:
            raise ValueError(f"Animal introuvable : {animal_type} #{animal_id}")
        iaf_date = None
        if animal["iaf"]:
            parsed = L.parse_date(animal["iaf"])
            iaf_date = parsed.isoformat() if parsed else str(animal["iaf"])[:10]
        rows = self._insemination_rows_raw(animal_type, animal_id)
        out = []
        for idx, r in enumerate(rows, start=1):
            serial = r.get("straw_serial") or r.get("sire") or ""
            out.append({
                "id": r["id"],
                "index": idx,
                "animal_type": animal_type,
                "animal_id": animal_id,
                "event_date": r["event_date"],
                "straw_serial": serial,
                "straw_type": r.get("straw_type") or "standard",
                "sire": r.get("sire") or serial,
                "inseminator": r.get("inseminator") or "",
                "details": r.get("details") or "",
                "legacy_field": r.get("legacy_field"),
                "is_fertile": bool(iaf_date and r["event_date"] == iaf_date),
            })
        return out

    def sync_animal_insemination_slots(self, animal_type: str, animal_id: int) -> None:
        if animal_type not in {"cow", "heifer"}:
            return
        table = "cows" if animal_type == "cow" else "heifers"
        max_slots = 7 if animal_type == "cow" else 5
        animal = self.con.execute(f"SELECT * FROM {table} WHERE id=?", (animal_id,)).fetchone()
        if animal is None:
            return
        rows = self._insemination_rows_raw(animal_type, animal_id)
        # Clear existing ia1..iaN legacy_field markers first to avoid UNIQUE constraint clashes
        self.con.execute(
            "UPDATE events SET legacy_field=NULL WHERE animal_type=? AND animal_id=? "
            "AND legacy_field GLOB 'ia[0-9]*'",
            (animal_type, animal_id),
        )
        slot_values: dict[str, str | None] = {f"ia{i}": None for i in range(1, max_slots + 1)}
        for idx, r in enumerate(rows[:max_slots], start=1):
            field = f"ia{idx}"
            slot_values[field] = r["event_date"]
            if r.get("legacy_field") != "iaf":
                self.con.execute("UPDATE events SET legacy_field=? WHERE id=?", (field, r["id"]))
        sets = ",".join(f"{k}=?" for k in slot_values)
        self.con.execute(f"UPDATE {table} SET {sets} WHERE id=?", [*slot_values.values(), animal_id])
        self.con.commit()

    def save_insemination(self, animal_type: str, animal_id: int, data: dict) -> dict:
        if animal_type not in {"cow", "heifer"}:
            raise ValueError("Les inséminations ne concernent que les vaches et les génisses.")
        table = "cows" if animal_type == "cow" else "heifers"
        if not self.con.execute(f"SELECT 1 FROM {table} WHERE id=?", (animal_id,)).fetchone():
            raise ValueError(f"Animal introuvable : {animal_type} #{animal_id}")
        payload = dict(data or {})
        cleaned = _preload_validate_insemination(
            payload,
            require_straw_serial=True,
            allowed_straw_types=STRAW_TYPE_KEYS,
            default_straw_type="standard",
        )
        parsed_date = L.parse_date(cleaned["event_date"])
        straw_serial = cleaned["straw_serial"]
        straw_type = cleaned["straw_type"]
        inseminator = cleaned["inseminator"]
        details = cleaned["details"]
        sire = cleaned["sire"]
        event_id = payload.get("id")
        if event_id not in (None, "", 0, "0"):
            eid = int(event_id)
            existing = self.con.execute(
                "SELECT * FROM events WHERE id=? AND animal_type=? AND animal_id=? AND event_type IN ('insemination','ai')",
                (eid, animal_type, animal_id),
            ).fetchone()
            if existing is None:
                raise ValueError("Insémination introuvable.")
            old_date = existing["event_date"]
            self.update("events", eid, {
                "event_type": "insemination",
                "event_date": parsed_date.isoformat(),
                "straw_serial": straw_serial,
                "straw_type": straw_type,
                "sire": sire,
                "inseminator": inseminator,
                "details": details,
            })
            if existing["legacy_field"] == "iaf" or (
                self.con.execute(f"SELECT iaf FROM {table} WHERE id=?", (animal_id,)).fetchone()["iaf"] == old_date
            ):
                self.con.execute(f"UPDATE {table} SET iaf=? WHERE id=?", (parsed_date.isoformat(), animal_id))
                self.con.commit()
        else:
            eid = self.insert("events", {
                "animal_type": animal_type,
                "animal_id": animal_id,
                "event_type": "insemination",
                "event_date": parsed_date.isoformat(),
                "straw_serial": straw_serial,
                "straw_type": straw_type,
                "sire": sire,
                "inseminator": inseminator,
                "details": details,
                "user": self.current_user,
            })
        self.sync_animal_insemination_slots(animal_type, animal_id)
        self._emit_write_hook("events")
        saved = next((item for item in self.inseminations_for_animal(animal_type, animal_id) if item["id"] == eid), None)
        return saved or {"id": eid}

    def delete_insemination(self, animal_type: str, animal_id: int, event_id: int) -> None:
        if animal_type not in {"cow", "heifer"}:
            raise ValueError("Type d'animal invalide.")
        row = self.con.execute(
            "SELECT * FROM events WHERE id=? AND animal_type=? AND animal_id=? AND event_type IN ('insemination','ai')",
            (int(event_id), animal_type, int(animal_id)),
        ).fetchone()
        if row is None:
            raise ValueError("Insémination introuvable.")
        self.delete_event(int(event_id))

    def enrich_insemination_counts(self, cows: list[dict], heifers: list[dict]) -> tuple[list[dict], list[dict]]:
        """Attache ``_cycle_ia_dates`` et ``_pregnant_confirmed`` depuis ``events``."""
        by_animal: dict[tuple[str, int], list[dict]] = {}
        pos_checks: dict[tuple[str, int], list[str]] = {}
        for ev in self.con.execute(
            "SELECT animal_type, animal_id, event_type, event_date, legacy_field, result "
            "FROM events WHERE animal_type IN ('cow','heifer') "
            "AND event_type IN ('insemination','ai','pregnancy_check') ORDER BY event_date, id"
        ):
            key = (ev["animal_type"], int(ev["animal_id"]))
            if ev["event_type"] == "pregnancy_check":
                if L.pregnancy_result_positive(ev["result"]):
                    pos_checks.setdefault(key, []).append(ev["event_date"])
            else:
                by_animal.setdefault(key, []).append(dict(ev))

        def enrich(rows: list[dict], kind: str) -> list[dict]:
            out = []
            for r in rows:
                copy_r = dict(r)
                key = (kind, int(r["id"]))
                evs = by_animal.get(key, [])
                non_iaf_dates = {e["event_date"] for e in evs if e.get("legacy_field") != "iaf"}
                ia_dates = []
                for e in evs:
                    if e.get("legacy_field") == "iaf" and e["event_date"] in non_iaf_dates:
                        continue
                    d = L.parse_date(e["event_date"])
                    if d:
                        ia_dates.append(d)
                if not ia_dates:
                    limit = 7 if kind == "cow" else 5
                    ia_dates = [d for d in (L._d(r, f"ia{i}") for i in range(1, limit + 1)) if d]
                copy_r["_cycle_ia_dates"] = ia_dates
                checks = [L.parse_date(c) for c in pos_checks.get(key, [])]
                checks = [c for c in checks if c]
                last_ia = max(ia_dates) if ia_dates else None
                copy_r["_pregnant_confirmed"] = bool(
                    L._d(r, "iaf") or (checks and (last_ia is None or max(checks) >= last_ia))
                )
                out.append(copy_r)
            return out

        return enrich(cows, "cow"), enrich(heifers, "heifer")

    def delete_event(self, event_id: int) -> None:
        row = self.con.execute("SELECT * FROM events WHERE id=?", (event_id,)).fetchone()
        self.delete("events", event_id)
        if row and row["animal_type"] in {"cow", "heifer"} and row["event_type"] in {"insemination", "ai"}:
            kind = row["animal_type"]
            aid = int(row["animal_id"])
            table = "cows" if kind == "cow" else "heifers"
            animal = self.con.execute(f"SELECT iaf FROM {table} WHERE id=?", (aid,)).fetchone()
            if animal and (row["legacy_field"] == "iaf" or animal["iaf"] == row["event_date"]):
                other_same = self.con.execute(
                    "SELECT 1 FROM events WHERE animal_type=? AND animal_id=? "
                    "AND event_type IN ('insemination','ai') AND event_date=?",
                    (kind, aid, row["event_date"]),
                ).fetchone()
                if not other_same:
                    self.con.execute(f"UPDATE {table} SET iaf=NULL WHERE id=?", (aid,))
                    self.con.commit()
            self.sync_animal_insemination_slots(kind, aid)

    def add_health_campaign(self, title: str, campaign_type: str, campaign_date, details: str | None = None) -> int:
        if not title.strip() or not campaign_type.strip():
            raise ValueError("Le nom et le type de campagne sont obligatoires.")
        day = L.parse_date(campaign_date)
        if day is None:
            raise ValueError("La date de campagne est obligatoire.")
        return self.insert("health_campaigns", {
            "title": title.strip(), "campaign_type": campaign_type.strip(),
            "campaign_date": day.isoformat(), "details": details,
        })

    def cow_milk_rows(self, number: str) -> list[dict]:
        cur = self.con.execute("SELECT * FROM cow_milk WHERE cow_number=? ORDER BY day", (number,))
        return [dict(r) for r in cur]

    def set_cow_milk(self, number: str, day: str, liters) -> None:
        """Ajoute/remplace le relevé du jour ; litres vides = suppression du relevé."""
        self.set_cow_milk_record(number, day, liters)

    def set_cow_milk_record(self, number: str, day: str, liters, fat=None, protein=None,
                            somatic_cell_count=None) -> None:
        parsed_day = L.parse_date(day)
        if parsed_day is None:
            raise ValueError("La date de production est obligatoire.")
        before_row = self.con.execute(
            "SELECT * FROM cow_milk WHERE cow_number=? AND day=?", (number, parsed_day.isoformat())
        ).fetchone()
        try:
            if liters is None:
                if before_row:
                    self.con.execute("DELETE FROM cow_milk WHERE id=?", (before_row["id"],))
                    self._audit("cow_milk", before_row["id"], "delete", dict(before_row), None)
            else:
                liters = float(liters)
                if not math.isfinite(liters) or not (0 < liters <= 120):
                    raise ValueError("La quantité de lait doit être comprise entre 0 et 120 L.")
                metrics = [fat, protein, somatic_cell_count]
                for value in metrics:
                    if value is not None and (not math.isfinite(float(value)) or float(value) < 0):
                        raise ValueError("Les données de qualité doivent être des nombres positifs valides.")
                self.con.execute(
                    "INSERT INTO cow_milk(cow_number,day,liters,fat,protein,somatic_cell_count) VALUES(?,?,?,?,?,?) "
                    "ON CONFLICT(cow_number,day) DO UPDATE SET liters=excluded.liters,fat=excluded.fat,"
                    "protein=excluded.protein,somatic_cell_count=excluded.somatic_cell_count",
                    (number, parsed_day.isoformat(), liters, fat, protein, somatic_cell_count))
                after_row = self.con.execute(
                    "SELECT * FROM cow_milk WHERE cow_number=? AND day=?", (number, parsed_day.isoformat())
                ).fetchone()
                self._audit("cow_milk", after_row["id"], "update" if before_row else "insert",
                            dict(before_row) if before_row else None, dict(after_row))
            self.con.commit()
            self._emit_write_hook("cow_milk")
        except Exception:
            self.con.rollback()
            raise

    def import_milking_csv(self, path: str | Path) -> int:
        imported = 0
        cows = {row["number"] for row in self.rows("cows")}
        with open(path, newline="", encoding="utf-8-sig") as source:
            reader = csv.DictReader(source)
            required = {"cow_number", "day", "liters"}
            if not reader.fieldnames or not required.issubset({name.strip() for name in reader.fieldnames}):
                raise ValueError("CSV requis : colonnes cow_number, day, liters; fat, protein et somatic_cell_count sont facultatives.")
            try:
                self.con.execute("BEGIN")
                for line, raw in enumerate(reader, 2):
                    row = {key.strip(): (value.strip() if value else "") for key, value in raw.items() if key}
                    number = row.get("cow_number", "")
                    if number not in cows:
                        raise ValueError(f"Ligne {line} : vache inconnue « {number} ».")
                    optional = {
                        key: (float(row[key].replace(",", ".")) if row.get(key) else None)
                        for key in ("fat", "protein", "somatic_cell_count")
                    }
                    day, liters = L.parse_date(row.get("day")), float(row.get("liters", "").replace(",", "."))
                    if day is None or not math.isfinite(liters) or not (0 < liters <= 120):
                        raise ValueError(f"Ligne {line} : date ou quantité invalide (0–120 L).")
                    if any(value is not None and (not math.isfinite(value) or value < 0) for value in optional.values()):
                        raise ValueError(f"Ligne {line} : données de qualité invalides.")
                    before_row = self.con.execute(
                        "SELECT * FROM cow_milk WHERE cow_number=? AND day=?", (number, day.isoformat())
                    ).fetchone()
                    self.con.execute(
                        "INSERT INTO cow_milk(cow_number,day,liters,fat,protein,somatic_cell_count) "
                        "VALUES(?,?,?,?,?,?) ON CONFLICT(cow_number,day) DO UPDATE SET "
                        "liters=excluded.liters,fat=excluded.fat,protein=excluded.protein,"
                        "somatic_cell_count=excluded.somatic_cell_count",
                        (number, day.isoformat(), liters, optional["fat"], optional["protein"],
                         optional["somatic_cell_count"]))
                    after_row = self.con.execute(
                        "SELECT * FROM cow_milk WHERE cow_number=? AND day=?", (number, day.isoformat())
                    ).fetchone()
                    self._audit("cow_milk", after_row["id"], "update" if before_row else "insert",
                                dict(before_row) if before_row else None, dict(after_row))
                    imported += 1
                self.con.commit()
            except Exception:
                self.con.rollback()
                raise
        return imported

    def import_feeds_csv(self, path: str | Path) -> int:
        """Import d'analyses d'aliments (phase 6.1) : une ligne par aliment.
        Colonne obligatoire ``name`` ; nutriments facultatifs ``ms, uel, ufl, pdin,
        pdie, p, ca, cb, price, qty`` et ``analysis_date``. Les aliments inconnus sont
        créés, les connus sont mis à jour (upsert par nom) : on ne duplique jamais."""
        importable = ("ms", "uel", "ufl", "pdin", "pdie", "p", "ca", "cb", "price", "qty")
        by_name = {row["name"]: row["id"] for row in self.rows("feeds")}
        imported = 0
        with open(path, newline="", encoding="utf-8-sig") as source:
            reader = csv.DictReader(source)
            if not reader.fieldnames or "name" not in {col.strip() for col in reader.fieldnames}:
                raise ValueError(
                    "CSV requis : colonne name (nom de l'aliment) ; colonnes facultatives : "
                    "ms, uel, ufl, pdin, pdie, p, ca, cb, price, qty, analysis_date.")
            try:
                self.con.execute("BEGIN")
                for line, raw in enumerate(reader, 2):
                    row = {key.strip(): (value.strip() if value else "") for key, value in raw.items() if key}
                    name = row.get("name", "")
                    if not name:
                        raise ValueError(f"Ligne {line} : nom de l'aliment manquant (name).")
                    values = {"name": name}
                    for key in importable:
                        if row.get(key):
                            values[key] = float(row[key].replace(",", "."))
                    parsed_day = L.parse_date(row.get("analysis_date"))
                    if parsed_day:
                        values["analysis_date"] = parsed_day.isoformat()
                    before = self.con.execute("SELECT * FROM feeds WHERE name=?", (name,)).fetchone()
                    if before:
                        self.update("feeds", before["id"], {k: v for k, v in values.items() if k != "name"})
                        action, row_id = "update", before["id"]
                    else:
                        row_id = self.insert("feeds", values)
                        action = "insert"
                    after = self.con.execute("SELECT * FROM feeds WHERE id=?", (row_id,)).fetchone()
                    self._audit("feeds", row_id, action, dict(before) if before else None, dict(after))
                    by_name[name] = row_id
                    imported += 1
                self.con.commit()
            except Exception:
                self.con.rollback()
                raise
        return imported

    def record_feed_cost(self, group_code: str, per_feed: list[dict], head_count: float,
                        days: float, date_value, notes: str = None) -> int:
        """Coût alimentaire automatique (phase 7) : lignes ``costs`` (catégorie ``feed``),
        une par aliment de la ration, au montant ration × têtes × jours. Il reste ainsi
        séparé des coûts manuels, qui portent les autres catégories. Retourne le nombre
        de lignes créées."""
        from services.costs import feed_cost_entries
        entries = feed_cost_entries(group_code, per_feed, head_count, days, date_value, notes)
        for entry in entries:
            self.insert("costs", entry)
        return len(entries)

    def import_costs_csv(self, path: str | Path) -> int:
        """Import des coûts (phase 7) : colonnes obligatoires ``date`` et ``amount`` ;
        facultatives ``category`` (feed, vet, labor, energy, bedding, other),
        ``animal_group_code`` et ``notes``. Chaque ligne est insérée dans ``costs``."""
        from services.costs import COST_CATEGORIES
        imported = 0
        with open(path, newline="", encoding="utf-8-sig") as source:
            reader = csv.DictReader(source)
            if not reader.fieldnames or not {"date", "amount"}.issubset({col.strip() for col in reader.fieldnames}):
                raise ValueError(
                    "CSV requis : colonnes date, amount ; facultatives : category, animal_group_code, notes.")
            for line, raw in enumerate(reader, 2):
                row = {key.strip(): (value.strip() if value else "") for key, value in raw.items() if key}
                try:
                    parsed_day = L.parse_date(row.get("date"))
                except ValueError:
                    parsed_day = None
                if parsed_day is None:
                    raise ValueError(f"Ligne {line} : date invalide « {row.get('date')} ».")
                try:
                    amount = float((row.get("amount") or "0").replace(",", "."))
                except ValueError:
                    raise ValueError(f"Ligne {line} : montant invalide « {row.get('amount')} ».")
                if amount <= 0:
                    raise ValueError(f"Ligne {line} : montant doit être positif.")
                category = (row.get("category") or "other").lower()
                if category not in COST_CATEGORIES:
                    raise ValueError(f"Ligne {line} : catégorie inconnue « {category} » "
                                     f"(choisir : {', '.join(COST_CATEGORIES)}).")
                self.insert("costs", {
                    "date": parsed_day.isoformat(), "category": category, "amount": amount,
                    "animal_group_code": row.get("animal_group_code") or None,
                    "notes": row.get("notes") or None,
                })
                imported += 1
        return imported

    def costs_between(self, start=None, end=None) -> list[dict]:
        """Lignes de coûts d'une période (bornes facultatives) pour les KPIs."""
        parsed_start, parsed_end = L.parse_date(start), L.parse_date(end)
        start_iso, end_iso = (parsed_start.isoformat() if parsed_start else None,
                              parsed_end.isoformat() if parsed_end else None)
        rows = self.con.execute(
            "SELECT * FROM costs WHERE (? IS NULL OR date >= ?) AND (? IS NULL OR date <= ?) ORDER BY date, id",
            (start_iso, start_iso, end_iso, end_iso))
        return [dict(r) for r in rows]

    def heifer_replacement_costs(self) -> list[dict]:
        """Coût de remplacement (phase 7) : pour chaque génisse du modèle unifié, coûts
        cumulés affectés à son numéro (colonne ``animal_group_code``), coupés à son
        premier vêlage (repro_events). Classé du coût le plus élevé au moins élevé."""
        first_calving = {row["animal_id"]: row["d"] for row in self.con.execute(
            "SELECT animal_id, MIN(date) d FROM repro_events WHERE event_type='calving' GROUP BY animal_id")}
        from services.costs import replacement_cost
        results = []
        for animal in self.rows("animals"):
            number = animal.get("number")
            if not number:
                continue
            rows = [dict(r) for r in self.con.execute(
                "SELECT * FROM costs WHERE animal_group_code=?", (number,))]
            if not rows:
                continue
            entry = replacement_cost(rows, first_calving.get(animal["id"]))
            results.append({"animal_id": animal["id"], "number": number,
                            "first_calving": first_calving.get(animal["id"]), **entry})
        results.sort(key=lambda row: row["total"], reverse=True)
        return results

    def save_report(self, report: dict) -> int:
        """Enregistre un rapport généré (``services.reports.herd_report``) dans la
        table ``reports`` pour pouvoir le rouvrir ; ``payload_json`` porte le rapport
        entier (sections + période)."""
        period = report.get("period") or {}
        payload = json.dumps(report, default=str, ensure_ascii=False)
        return self.insert("reports", {
            "type": str(period.get("type") or "monthly"),
            "period_start": str(period.get("start") or ""),
            "period_end": str(period.get("end") or ""),
            "payload_json": payload,
        })

    def list_reports(self) -> list[dict]:
        """Rapports enregistrés, du plus récent au plus ancien."""
        rows = self.rows("reports", order="id DESC")
        return rows

    def load_report(self, report_id: int) -> dict:
        """Rapport sauvegardé par identifiant (payload dé-sérialisé)."""
        row = self.con.execute("SELECT * FROM reports WHERE id=?", (report_id,)).fetchone()
        if row is None:
            raise ValueError(f"Rapport introuvable : {report_id}")
        data = dict(row)
        data["payload"] = json.loads(row["payload_json"] or "{}")
        return data

    def add_transaction(self, day, category: str, amount: float, cow_number: str | None = None,
                        description: str | None = None, animal_type: str | None = None,
                        animal_id: int | None = None, *, tx_type: str = "expense",
                        scope: str = "species", animal_type_code: str | None = None,
                        crop_type_code: str | None = None) -> int:
        parsed_day = L.parse_date(day)
        amount = float(amount)
        if parsed_day is None or not category.strip() or not math.isfinite(amount) or amount <= 0:
            raise ValueError("Date, catégorie et montant positif sont requis.")
        if cow_number and not self.con.execute("SELECT 1 FROM cows WHERE number=?", (cow_number,)).fetchone():
            raise ValueError(f"Vache introuvable : {cow_number}")
        if animal_type == "herd":
            if animal_id not in (None, 0):
                raise ValueError("Une dépense de troupeau ne doit pas référencer un animal.")
            animal_id = 0
        elif animal_type:
            if animal_type not in set(ANIMAL_TYPES.values()) or animal_id is None:
                raise ValueError("Type et animal de dépense invalides.")
            table = next(table for table, kind in ANIMAL_TYPES.items() if kind == animal_type)
            animal = self.con.execute(f"SELECT number FROM {table} WHERE id=?", (animal_id,)).fetchone()
            if not animal:
                raise ValueError(f"Animal introuvable : {animal_type} #{animal_id}")
            if animal_type == "cow":
                cow_number = animal["number"]
        elif animal_id is not None:
            raise ValueError("Un identifiant d'animal nécessite son type.")
        norm_tx_type = str(tx_type or "expense").strip().lower()
        if norm_tx_type not in {"expense", "income"}:
            norm_tx_type = "expense"
        norm_scope = str(scope or "species").strip().lower()
        if norm_scope not in {"species", "crop", "overhead"}:
            norm_scope = "species"
        return self.insert("transactions", {
            "day": parsed_day.isoformat(), "category": category.strip(), "amount": amount,
            "cow_number": cow_number, "description": description,
            "animal_type": animal_type, "animal_id": animal_id,
            "tx_type": norm_tx_type, "scope": norm_scope,
            "animal_type_code": (animal_type_code or "cows") if norm_scope == "species" else None,
            "crop_type_code": crop_type_code if norm_scope == "crop" else None,
        })

    def add_weight(self, animal_type: str, animal_id: int, day, weight: float, details=None) -> int:
        if animal_type not in set(ANIMAL_TYPES.values()):
            raise ValueError(f"Type d'animal invalide : {animal_type}")
        parsed_day, weight = L.parse_date(day), float(weight)
        if parsed_day is None or not math.isfinite(weight) or not (1 <= weight <= 1500):
            raise ValueError("Date et poids valide (1–1500 kg) requis.")
        table = next(table for table, kind in ANIMAL_TYPES.items() if kind == animal_type)
        if not self.con.execute(f"SELECT 1 FROM {table} WHERE id=?", (animal_id,)).fetchone():
            raise ValueError(f"Animal introuvable : {animal_type} #{animal_id}")
        existing = self.con.execute(
            "SELECT id FROM weights WHERE animal_type=? AND animal_id=? AND day=?",
            (animal_type, animal_id, parsed_day.isoformat())).fetchone()
        if existing:
            self.update("weights", existing["id"], {"weight": weight, "details": details})
            return existing["id"]
        return self.insert("weights", {
            "animal_type": animal_type, "animal_id": animal_id, "day": parsed_day.isoformat(),
            "weight": weight, "details": details,
        })

    def save_ration(self, group_name: str, per_feed: list[dict], date_value=None,
                    notes: str = None, physio_state: str = None,
                    phase_conflicts: list[dict] | None = None) -> int:
        """Persiste une ration optimisée (rations + ration_items), une ligne par aliment.

        ``per_feed`` est la liste produite par le moteur de rationnement : chaque entrée
        porte ``id`` (aliment de la table feeds) et la quantité en kg brut/vache/jour
        (``kg_brut`` ou ``kg_as_fed``). Les aliments inconnus ou à quantité nulle sont
        ignorés ; l'identifiant retourné permet de retrouver la ration stockée.

        ``phase_conflicts`` : conflits de règles de phase (liste structurée du moteur,
        section 5 du plan : contrainte violée, valeur requise, meilleure atteignable)
        journalisés dans ``rations.phase_conflicts`` quand la ration est enregistrée
        malgré un écart confirmé par l'utilisateur.
        """
        parsed_day = L.parse_date(date_value or date.today())
        items = []
        feed_map = {row["id"]: row for row in self.rows("feeds")}
        for entry in per_feed or []:
            feed_id = entry.get("feed_id") or entry.get("id")
            if feed_id not in feed_map:
                continue
            kg_as_fed = float(entry.get("kg_as_fed") if entry.get("kg_as_fed") is not None
                              else entry.get("kg_brut") or 0.0)
            if kg_as_fed <= 0:
                continue
            items.append({"feed_id": feed_id, "kg_as_fed": round(kg_as_fed, 3)})
        conflicts_json = json.dumps(phase_conflicts, ensure_ascii=False) if phase_conflicts else None
        ration_id = self.insert("rations", {
            "group_name": group_name, "physio_state": physio_state,
            "date": parsed_day.isoformat(), "notes": notes,
            "phase_conflicts": conflicts_json,
        })
        for item in items:
            self.insert("ration_items", {"ration_id": ration_id, **item})
        return ration_id

    def add_care_task(
        self,
        animal_type: str,
        animal_id: int,
        title: str,
        due_date,
        details=None,
        *,
        source: str | None = None,
        stage_key: str | None = None,
    ) -> int:
        parsed = L.parse_date(due_date)
        animal_type = str(animal_type or "").strip()
        try:
            animal_id = int(animal_id or 0)
        except (TypeError, ValueError):
            animal_id = -1
        if animal_type == "herd":
            valid_animal = animal_id == 0
        elif animal_type in set(ANIMAL_TYPES.values()):
            table = next(table for table, kind in ANIMAL_TYPES.items() if kind == animal_type)
            valid_animal = bool(self.con.execute(f"SELECT 1 FROM {table} WHERE id=?", (animal_id,)).fetchone())
        else:
            # Multi-espèces : tout type d'animal configuré accepte une tâche
            # « espèce entière » (animal_id == 0) ou rattachée à un sujet/lot.
            species_row = (self.con.execute(
                "SELECT 1 FROM animal_types WHERE code=?", (animal_type,)).fetchone()
                if animal_type else None)
            if species_row and animal_id == 0:
                valid_animal = True
            elif species_row and animal_id > 0:
                valid_animal = bool(self.con.execute(
                    "SELECT 1 FROM species_animals WHERE id=? AND animal_type_code=?",
                    (animal_id, animal_type)).fetchone())
            else:
                valid_animal = False
        if not valid_animal or not title.strip() or parsed is None:
            raise ValueError("Animal, tâche et échéance sont obligatoires.")
        payload = {
            "animal_type": animal_type,
            "animal_id": animal_id,
            "title": title.strip(),
            "due_date": parsed.isoformat(),
            "details": details,
        }
        if source is not None:
            self._ensure_column("care_tasks", "source", "TEXT")
            payload["source"] = source
        if stage_key is not None:
            self._ensure_column("care_tasks", "stage_key", "TEXT")
            payload["stage_key"] = stage_key
        return self.insert("care_tasks", payload)

    def record_milk_payment(self, day, liters: float, price_per_liter: float,
                            amount_paid: float = 0, details=None) -> int:
        parsed = L.parse_date(day)
        liters, price_per_liter, amount_paid = float(liters), float(price_per_liter), float(amount_paid)
        if (parsed is None or not all(math.isfinite(value) for value in (liters, price_per_liter, amount_paid))
                or liters <= 0 or price_per_liter < 0 or amount_paid < 0):
            raise ValueError("La date et le volume doivent être valides; prix et montant reçu ne peuvent pas être négatifs.")
        return self.insert("milk_center_payments", {
            "day": parsed.isoformat(), "liters": liters, "price_per_liter": price_per_liter,
            "amount_paid": amount_paid, "details": details,
        })

    def _seed_growth_targets(self) -> None:
        targets = [
            ("C1", 500.0, 90.0, "Holstein calf target"),
            ("C2", 650.0, 150.0, "Early heifer target"),
            ("C3", 700.0, 220.0, "Mid heifer target"),
            ("C4", 750.0, 300.0, "Late heifer target"),
            ("C5", 600.0, 350.0, "Pre-breeding target"),
            ("C6", 450.0, 500.0, "Pre-calving target"),
            ("COW", 300.0, 550.0, "Mature cow target"),
        ]
        self.con.executemany(
            "INSERT OR IGNORE INTO growth_targets(category, min_gmq, target_end_weight_kg, notes) VALUES(?,?,?,?)",
            targets,
        )
        self.con.commit()

    def growth_targets(self) -> list[dict]:
        return [dict(row) for row in self.con.execute("SELECT * FROM growth_targets ORDER BY category")]

    def _seed_inra_requirements(self) -> None:
        """Seed the INRA reference parameters used by the nutrition service.

        Values come from DEFAULT_SETTINGS (maintenance and per-litre requirements for a
        600 kg cow) plus intake-capacity and gestation/growth coefficients. They are stored
        as JSON so an agronomist can adjust them from the UI without a code change.
        """
        from services.ration_planner import DEFAULT_PHASE_RULES
        seed = {
            "maintenance": {
                "ufl": float(DEFAULT_SETTINGS["maint_ufl"]),
                "pdin": float(DEFAULT_SETTINGS["maint_pdin"]),
                "pdie": float(DEFAULT_SETTINGS["maint_pdie"]),
                "p": float(DEFAULT_SETTINGS["maint_p"]),
                "ca": float(DEFAULT_SETTINGS["maint_ca"]),
                "mg": 10.0,
            },
            "per_litre": {
                "ufl": float(DEFAULT_SETTINGS["litre_ufl"]),
                "pdin": float(DEFAULT_SETTINGS["litre_pdin"]),
                "pdie": float(DEFAULT_SETTINGS["litre_pdie"]),
                "p": float(DEFAULT_SETTINGS["litre_p"]),
                "ca": float(DEFAULT_SETTINGS["litre_ca"]),
                "mg": 0.20,
            },
            "gestation": {
                "ufl": 1.5, "pdin": 75.0, "pdie": 60.0, "ca": 8.0, "p": 5.0, "mg": 2.0,
            },
            "intake_per_100kg_bw": {
                "early_lactation": 2.3, "mid_lactation": 2.1, "late_lactation": 2.0, "dry_period": 2.2,
            },
            "intake_per_litre": {
                "early_lactation": 0.45, "mid_lactation": 0.35, "late_lactation": 0.25, "dry_period": 0.0,
            },
            # Coefficients de croissance pour les rations C1-C6 (indicatif INRA, à valider).
            "growth": {
                "ufl_per_kg_gain": 2.8, "pdin_per_kg_gain": 45.0, "pdie_per_kg_gain": 40.0,
                "p_per_kg_gain": 1.0, "ca_per_kg_gain": 8.0, "mg_per_kg_gain": 0.8,
            },
            # Règles de rationnement par phase (section 3 du cahier des charges).
            "phase_rules": DEFAULT_PHASE_RULES,
        }
        self.con.executemany(
            "INSERT OR IGNORE INTO inra_requirements(key_name, value_json) VALUES(?,?)",
            [(key, json.dumps(value, sort_keys=True)) for key, value in seed.items()],
        )
        self.con.commit()

    def inra_requirements(self) -> dict:
        return {
            row["key_name"]: json.loads(row["value_json"])
            for row in self.con.execute("SELECT key_name, value_json FROM inra_requirements")
        }

    def set_inra_requirement(self, key_name: str, value: dict) -> None:
        """Met à jour (ou crée) une référence INRA persistée.

        C'est le chemin d'écriture des règles configurables (ex. ``phase_rules``) :
        l'interface « Paramètres → Règles de ration par phase » y stocke les règles
        modifiées ou ajoutées par l'utilisateur ; le calcul de ration en use ensuite.
        """
        self.con.execute(
            "INSERT INTO inra_requirements(key_name, value_json) VALUES(?,?) "
            "ON CONFLICT(key_name) DO UPDATE SET value_json = excluded.value_json",
            (key_name, json.dumps(value, sort_keys=True, ensure_ascii=False)),
        )
        self.con.commit()

    def add_notification(self, key, category, severity, title, message) -> bool:
        """True si la notification est nouvelle (la clé unique évite les doublons)."""
        cur = self.con.execute(
            "INSERT OR IGNORE INTO notifications(key,created,category,severity,title,message) VALUES(?,?,?,?,?,?)",
            (key, datetime.now().isoformat(timespec="seconds"), category, severity, title, message))
        self.con.commit()
        return cur.rowcount > 0

    def add_alert(self, alert_type: str, message_ar: str, animal_id: int | None = None,
                 severity: str = "info", due_date=None, status: str = "open") -> bool:
        if not alert_type or not message_ar.strip():
            raise ValueError("Le type et le message de l'alerte sont obligatoires.")
        if severity not in {"info", "warning", "critical"}:
            raise ValueError("Niveau de gravité invalide.")
        if status not in {"open", "done", "dismissed"}:
            raise ValueError("Statut d'alerte invalide.")
        payload = {
            "type": alert_type,
            "animal_id": animal_id,
            "message_ar": message_ar.strip(),
            "severity": severity,
            "due_date": L.parse_date(due_date).isoformat() if due_date is not None else None,
            "status": status,
        }
        cur = self.con.execute(
            "INSERT OR IGNORE INTO alerts(type, animal_id, message_ar, severity, due_date, status) "
            "VALUES(:type, :animal_id, :message_ar, :severity, :due_date, :status)",
            payload,
        )
        self.con.commit()
        return cur.rowcount > 0

    def recent_notifications(self, n: int = 20) -> list[dict]:
        cur = self.con.execute("SELECT * FROM notifications ORDER BY created DESC, id DESC LIMIT ?", (n,))
        return [dict(r) for r in cur]

    def unread_count(self) -> int:
        return self.con.execute("SELECT COUNT(*) FROM notifications WHERE is_read=0").fetchone()[0]

    def mark_notifications_read(self) -> None:
        self.con.execute("UPDATE notifications SET is_read=1 WHERE is_read=0")
        self.con.commit()

    def clear_notifications(self) -> int:
        cur = self.con.execute("DELETE FROM notifications")
        self.con.commit()
        return cur.rowcount

    def prune_notifications(self, keep: int = 300) -> None:
        self.con.execute("DELETE FROM notifications WHERE id NOT IN (SELECT id FROM notifications ORDER BY id DESC LIMIT ?)", (keep,))
        self.con.commit()

    def recent_alert_history(self, limit: int = 30, unread_only: bool = False) -> list[dict]:
        sql = "SELECT * FROM alert_history"
        if unread_only:
            sql += " WHERE is_read=0"
        sql += " ORDER BY id DESC LIMIT ?"
        return [dict(r) for r in self.con.execute(sql, (int(limit),))]

    def unread_alert_history_count(self) -> int:
        return int(self.con.execute("SELECT COUNT(*) FROM alert_history WHERE is_read=0").fetchone()[0])

    def mark_alert_history_read(self, alert_id: int | None = None) -> None:
        now_iso = datetime.now().isoformat(timespec="seconds")
        if alert_id is not None:
            self.con.execute(
                "UPDATE alert_history SET is_read=1, read_at=? WHERE id=? AND is_read=0",
                (now_iso, int(alert_id)),
            )
        else:
            self.con.execute(
                "UPDATE alert_history SET is_read=1, read_at=? WHERE is_read=0",
                (now_iso,),
            )
        self.con.commit()

    def effectif_for_month(self, month) -> list[dict]:
        """Effectifs saisis pour un mois ``AAAA-MM`` (toutes catégories)."""
        from services.effectif import normalize_month
        key = normalize_month(month)
        return [dict(row) for row in self.con.execute(
            "SELECT * FROM effectif_monthly WHERE month=? ORDER BY category", (key,))]

    def effectif_for_month_or_latest(self, month) -> list[dict]:
        """Effectif du mois, ou du dernier mois connu avant celui-ci."""
        from services.effectif import normalize_month
        key = normalize_month(month)
        row = self.con.execute(
            "SELECT month FROM effectif_monthly WHERE month<=? ORDER BY month DESC LIMIT 1",
            (key,)).fetchone()
        return self.effectif_for_month(row["month"]) if row else []

    def effectif_months(self) -> list[str]:
        return [row[0] for row in self.con.execute(
            "SELECT DISTINCT month FROM effectif_monthly ORDER BY month DESC")]

    def set_effectif(self, month, category, head_count, notes=None) -> int:
        """Crée ou met à jour le couple (mois, catégorie)."""
        from services.effectif import normalize_category, normalize_count, normalize_month
        key = normalize_month(month)
        code = normalize_category(category)
        count = normalize_count(head_count, "effectif")
        try:
            before = self.con.execute(
                "SELECT * FROM effectif_monthly WHERE month=? AND category=?", (key, code)).fetchone()
            self.con.execute(
                "INSERT INTO effectif_monthly(month, category, head_count, notes) VALUES(?,?,?,?) "
                "ON CONFLICT(month, category) DO UPDATE SET "
                "head_count=excluded.head_count, notes=excluded.notes",
                (key, code, count, notes))
            after = self.con.execute(
                "SELECT * FROM effectif_monthly WHERE month=? AND category=?", (key, code)).fetchone()
            self._audit("effectif_monthly", after["id"], "update" if before else "insert",
                        dict(before) if before else None, dict(after))
            self.con.commit()
            return after["id"]
        except Exception:
            self.con.rollback()
            raise

    def delete_effectif(self, row_id: int) -> None:
        self.delete("effectif_monthly", row_id)

    def expected_birth_rows(self, start=None, end=None) -> list[dict]:
        """Naissances prévues, éventuellement bornées par deux dates."""
        if start is not None and end is not None:
            first = L.parse_date(start).isoformat()
            last = L.parse_date(end).isoformat()
            rows = self.con.execute(
                "SELECT * FROM expected_births WHERE date>=? AND date<=? ORDER BY date, id",
                (first, last))
        else:
            rows = self.con.execute("SELECT * FROM expected_births ORDER BY date, id")
        return [dict(row) for row in rows]

    def set_expected_birth(self, day, number_of_births, notes=None) -> int:
        """Crée ou met à jour une date de naissance prévue (nombre explicite)."""
        from services.effectif import normalize_count
        parsed = L.parse_date(day)
        if parsed is None:
            raise ValueError("La date de naissance prévue est obligatoire.")
        count = normalize_count(number_of_births, "nombre de naissances")
        try:
            before = self.con.execute("SELECT * FROM expected_births WHERE date=?",
                                      (parsed.isoformat(),)).fetchone()
            self.con.execute(
                "INSERT INTO expected_births(date, number_of_births, notes) VALUES(?,?,?) "
                "ON CONFLICT(date) DO UPDATE SET number_of_births=excluded.number_of_births, "
                "notes=excluded.notes",
                (parsed.isoformat(), count, notes))
            after = self.con.execute("SELECT * FROM expected_births WHERE date=?",
                                     (parsed.isoformat(),)).fetchone()
            self._audit("expected_births", after["id"], "update" if before else "insert",
                        dict(before) if before else None, dict(after))
            self.con.commit()
            return after["id"]
        except Exception:
            self.con.rollback()
            raise

    def delete_expected_birth(self, row_id: int) -> None:
        self.delete("expected_births", row_id)

    def import_effectif_csv(self, path: str | Path) -> dict:
        """Importe un fichier d'effectif et/ou de naissances prévues (CSV ou Excel).

        Formats : large (``month,C1…COW``), long (``month,category,head_count``),
        naissances (``date,number_of_births``) ou combiné (modèle exporté).
        """
        from services.effectif import parse_effectif_file
        parsed = parse_effectif_file(path)
        if not parsed["effectif"] and not parsed["births"]:
            raise ValueError("Le fichier ne contient aucune ligne exploitable.")
        try:
            self.con.execute("BEGIN")
            for record in parsed["effectif"]:
                before = self.con.execute(
                    "SELECT * FROM effectif_monthly WHERE month=? AND category=?",
                    (record["month"], record["category"])).fetchone()
                self.con.execute(
                    "INSERT INTO effectif_monthly(month, category, head_count, notes) VALUES(?,?,?,?) "
                    "ON CONFLICT(month, category) DO UPDATE SET "
                    "head_count=excluded.head_count, notes=excluded.notes",
                    (record["month"], record["category"], record["head_count"], record["notes"]))
                after = self.con.execute(
                    "SELECT * FROM effectif_monthly WHERE month=? AND category=?",
                    (record["month"], record["category"])).fetchone()
                self._audit("effectif_monthly", after["id"], "update" if before else "insert",
                            dict(before) if before else None, dict(after))
            for record in parsed["births"]:
                before = self.con.execute("SELECT * FROM expected_births WHERE date=?",
                                          (record["date"],)).fetchone()
                self.con.execute(
                    "INSERT INTO expected_births(date, number_of_births, notes) VALUES(?,?,?) "
                    "ON CONFLICT(date) DO UPDATE SET number_of_births=excluded.number_of_births, "
                    "notes=excluded.notes",
                    (record["date"], record["number_of_births"], record["notes"]))
                after = self.con.execute("SELECT * FROM expected_births WHERE date=?",
                                         (record["date"],)).fetchone()
                self._audit("expected_births", after["id"], "update" if before else "insert",
                            dict(before) if before else None, dict(after))
            self.con.commit()
        except Exception:
            self.con.rollback()
            raise
        return {"effectif": len(parsed["effectif"]), "births": len(parsed["births"])}

    def export_effectif_template(self, path: str | Path, language: str = "fr") -> Path:
        """Écrit un modèle d'import (CSV ou Excel) avec en-têtes FR ou AR."""
        from services.effectif import template_headers
        destination = Path(path)
        destination.parent.mkdir(parents=True, exist_ok=True)
        headers = template_headers(language)
        if destination.suffix.lower() in {".xlsx", ".xlsm"}:
            try:
                from backend.core.localization import translated
                sheet_title = translated("Effectif", language)[:31]
            except Exception:
                sheet_title = "Effectif"
            try:
                import openpyxl
                workbook = openpyxl.Workbook()
                sheet = workbook.active
                sheet.title = sheet_title
                sheet.sheet_view.rightToLeft = language == "ar"
                sheet.append(headers)
                workbook.save(destination)
            except ImportError:
                from services._xlsx_fallback import write_xlsx
                write_xlsx(destination, [{"title": sheet_title, "rows": [headers], "rtl": language == "ar"}])
            return destination
        with open(destination, "w", newline="", encoding="utf-8-sig") as target:
            writer = csv.writer(target)
            writer.writerow(headers)
        return destination

    def seed_effectif_from_animals(self, month=None) -> int:
        """Pré-remplit l'effectif d'un mois à partir des animaux enregistrés.

        Action explicite de l'utilisateur : elle remplace les lignes du mois
        pour les sept catégories officielles, sans toucher aux autres mois.
        """
        from services.core import get_category
        from services.effectif import CATEGORY_CODES, month_start, normalize_month
        key = normalize_month(month or date.today())
        snapshot = month_start(key)          # même convention que le moteur : début de mois
        counts = {code: 0 for code in CATEGORY_CODES}
        if self.count("animals"):
            for animal in self.repro_animals():
                code = get_category(animal, snapshot)
                if code in counts:
                    counts[code] += 1
        else:
            counts["COW"] = self.count("cows")
            for row in self.rows("heifers"):
                counts[self._category_for_legacy_record(row.get("birth")) or "C5"] += 1
            counts["C1"] += self.count("calves")
        if not any(counts.values()):
            return 0
        try:
            self.con.execute("BEGIN")
            for code in CATEGORY_CODES:
                before = self.con.execute(
                    "SELECT * FROM effectif_monthly WHERE month=? AND category=?", (key, code)).fetchone()
                self.con.execute(
                    "INSERT INTO effectif_monthly(month, category, head_count, notes) VALUES(?,?,?,?) "
                    "ON CONFLICT(month, category) DO UPDATE SET head_count=excluded.head_count",
                    (key, code, counts[code], None))
                after = self.con.execute(
                    "SELECT * FROM effectif_monthly WHERE month=? AND category=?", (key, code)).fetchone()
                self._audit("effectif_monthly", after["id"], "update" if before else "insert",
                            dict(before) if before else None, dict(after))
            self.con.commit()
        except Exception:
            self.con.rollback()
            raise
        return len(CATEGORY_CODES)

    def expected_calving_suggestions(self, today=None) -> list[dict]:
        """Dates de vêlage prévues (suggestions, sans hypothèse de nombre de veaux)."""
        from services.effectif import expected_calving_suggestions
        return expected_calving_suggestions(self.repro_animals(), today or date.today())
