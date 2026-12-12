"""Couche SQLite : façade DB assemblant les mixins par domaine."""
from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

from backend.core.db_modules import (
    ANIMAL_TYPES,
    CATEGORY_FR_NAMES,
    HEALTH_EVENT_TYPES,
    LEGACY_EVENT_FIELDS,
    SCHEMA,
    TABLES,
    AssistantTrainingDbMixin,
    CoreCrudMixin,
    FodderDbMixin,
    HerdMilkHealthMixin,
    MobileAuthDbMixin,
    WorkerSyncDbMixin,
)


def app_root_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def default_db_path() -> Path:
    env = os.environ.get("ANIMALS_FARM_DB") or os.environ.get("GESTION_TROUPEAU_DB")
    if env:
        p = Path(env)
        if str(p) != ":memory:":
            p.parent.mkdir(parents=True, exist_ok=True)
        return p
    app_dir = app_root_dir()
    base = app_dir / "Data"
    base.mkdir(parents=True, exist_ok=True)
    target = base / "animals_farm.db"
    if not target.exists():
        legacy_candidates = [
            base / "troupeau.db",
            app_dir / "data" / "troupeau.db",
            Path.home() / ".animals_farm" / "animals_farm.db",
            Path.home() / ".gestion_troupeau" / "troupeau.db",
        ]
        for legacy in legacy_candidates:
            try:
                if legacy.exists() and legacy.resolve() != target.resolve():
                    shutil.copy2(legacy, target)
                    break
            except OSError:
                pass
    return target


class DB(
    CoreCrudMixin,
    HerdMilkHealthMixin,
    FodderDbMixin,
    MobileAuthDbMixin,
    WorkerSyncDbMixin,
    AssistantTrainingDbMixin,
):
    """Base SQLite unifiée (CRUD générique, troupeau, fourrages, mobile/ouvriers, entraînement)."""
