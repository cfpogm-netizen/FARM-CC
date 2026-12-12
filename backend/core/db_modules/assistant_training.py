"""Jeux d’entraînement personnalisés de l’assistant IA."""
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


class AssistantTrainingDbMixin:
    @staticmethod
    def _training_row_to_dict(row) -> dict:
        raw_triggers = row["triggers"] or "[]"
        try:
            triggers = json.loads(raw_triggers)
            if not isinstance(triggers, list):
                triggers = []
        except Exception:
            triggers = []
        return {
            "id": int(row["id"]),
            "entry_type": str(row["entry_type"] or "fact"),
            "lang": str(row["lang"] or "fr"),
            "title": str(row["title"] or ""),
            "triggers": [str(x).strip() for x in triggers if str(x).strip()],
            "content": str(row["content"] or ""),
            "else_content": str(row["else_content"] or ""),
            "condition_expr": str(row["condition_expr"] or ""),
            "formula_expr": str(row["formula_expr"] or ""),
            "unit": str(row["unit"] or ""),
            "category": str(row["category"] or "general"),
            "enabled": bool(int(row["enabled"] if row["enabled"] is not None else 1)),
            "created_at": str(row["created_at"] or ""),
            "updated_at": str(row["updated_at"] or ""),
        }

    def list_assistant_training(self, lang: str | None = None, enabled_only: bool = False) -> list[dict]:
        clauses = []
        params: list = []
        if lang and lang in ("ar", "fr", "en"):
            clauses.append("lang = ?")
            params.append(lang)
        if enabled_only:
            clauses.append("enabled = 1")
        where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
        with self._lock:
            rows = self.con.execute(
                f"SELECT * FROM assistant_training{where} ORDER BY id DESC",
                tuple(params),
            ).fetchall()
        return [self._training_row_to_dict(r) for r in rows]

    def get_assistant_training(self, entry_id: int) -> dict | None:
        with self._lock:
            row = self.con.execute(
                "SELECT * FROM assistant_training WHERE id=?",
                (int(entry_id),),
            ).fetchone()
        return self._training_row_to_dict(row) if row else None

    def save_assistant_training(self, payload: dict) -> dict:
        from asstant import custom_training as ct
        p = dict(payload or {})
        etype = str(p.get("entry_type") or "fact").strip().lower()
        if etype not in ct.SUPPORTED_ENTRY_TYPES:
            raise ValueError(f"Type d'entraînement invalide : {etype}")
        lang = str(p.get("lang") or "fr").strip().lower()
        if lang not in ct.SUPPORTED_LANGS:
            raise ValueError(f"Langue invalide : {lang}")
        title = str(p.get("title") or "").strip()
        if not title:
            raise ValueError("Le titre est obligatoire.")

        raw_trig = p.get("triggers")
        if isinstance(raw_trig, str):
            triggers = [x.strip() for x in raw_trig.splitlines() if x.strip()]
        elif isinstance(raw_trig, list):
            triggers = [str(x).strip() for x in raw_trig if str(x).strip()]
        else:
            triggers = []
        if not triggers:
            triggers = [title]

        content = str(p.get("content") or "").strip()
        else_content = str(p.get("else_content") or "").strip()
        condition_expr = str(p.get("condition_expr") or "").strip()
        formula_expr = str(p.get("formula_expr") or "").strip()
        unit = str(p.get("unit") or "").strip()
        category = str(p.get("category") or "general").strip() or "general"
        enabled = 1 if p.get("enabled", True) else 0

        if etype == "fact" and not content:
            raise ValueError("Le texte de connaissance / réponse est obligatoire.")
        if etype == "condition":
            if not condition_expr:
                raise ValueError("La condition à évaluer est obligatoire.")
            ct.validate_expr(condition_expr, mode="bool")
            if not content:
                raise ValueError("La réponse lorsque la condition est vraie est obligatoire.")
        if etype == "calculation":
            if not formula_expr:
                raise ValueError("La formule de calcul est obligatoire.")
            ct.validate_expr(formula_expr, mode="math")

        trig_json = json.dumps(list(dict.fromkeys(triggers)), ensure_ascii=False)
        entry_id = p.get("id")
        with self._lock:
            if entry_id not in (None, "", 0):
                eid = int(entry_id)
                cur = self.con.execute(
                    "UPDATE assistant_training SET "
                    "entry_type=?, lang=?, title=?, triggers=?, content=?, else_content=?, "
                    "condition_expr=?, formula_expr=?, unit=?, category=?, enabled=?, "
                    "updated_at=CURRENT_TIMESTAMP WHERE id=?",
                    (etype, lang, title, trig_json, content, else_content,
                     condition_expr, formula_expr, unit, category, enabled, eid),
                )
                if cur.rowcount == 0:
                    raise ValueError("Élément introuvable.")
            else:
                cur = self.con.execute(
                    "INSERT INTO assistant_training("
                    "entry_type, lang, title, triggers, content, else_content, "
                    "condition_expr, formula_expr, unit, category, enabled"
                    ") VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                    (etype, lang, title, trig_json, content, else_content,
                     condition_expr, formula_expr, unit, category, enabled),
                )
                eid = int(cur.lastrowid)
            self.con.commit()
        return self.get_assistant_training(eid) or {}

    def toggle_assistant_training(self, entry_id: int, enabled: bool) -> dict:
        with self._lock:
            self.con.execute(
                "UPDATE assistant_training SET enabled=?, updated_at=CURRENT_TIMESTAMP WHERE id=?",
                (1 if enabled else 0, int(entry_id)),
            )
            self.con.commit()
        return self.get_assistant_training(int(entry_id)) or {}

    def delete_assistant_training(self, entry_id: int) -> bool:
        with self._lock:
            cur = self.con.execute("DELETE FROM assistant_training WHERE id=?", (int(entry_id),))
            self.con.commit()
            return cur.rowcount > 0
