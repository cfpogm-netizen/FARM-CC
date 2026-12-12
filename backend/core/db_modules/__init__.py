"""Sous-modules SQLite découpés par domaine pour la classe DB."""
from .assistant_training import AssistantTrainingDbMixin
from .core_crud import CoreCrudMixin
from .fodder import FodderDbMixin
from .herd_milk_health import HerdMilkHealthMixin
from .mobile_auth import MobileAuthDbMixin
from .schema import (
    ANIMAL_TYPES,
    CATEGORY_FR_NAMES,
    HEALTH_EVENT_TYPES,
    LEGACY_EVENT_FIELDS,
    SCHEMA,
    TABLES,
)
from .worker_sync import WorkerSyncDbMixin

__all__ = [
    "SCHEMA", "TABLES", "ANIMAL_TYPES", "CATEGORY_FR_NAMES",
    "HEALTH_EVENT_TYPES", "LEGACY_EVENT_FIELDS",
    "CoreCrudMixin", "HerdMilkHealthMixin", "FodderDbMixin",
    "MobileAuthDbMixin", "WorkerSyncDbMixin", "AssistantTrainingDbMixin",
]
