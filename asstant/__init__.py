"""Offline Farm Assistant package (`asstant`).

Houses the Jev decision engine (`farm_bot.py` + `binary_bundle.py` +
`jev_refit.py`), modular action handlers (`farm_actions.py`), the compiled
encrypted knowledge payload (`bundle_crypto.py`, `dataset_loader.py`), the
single release bundle (`assistant.bin`), and the architecture guide
(`readme.md`).  The modular `dataset/` tree and the legacy plain-text
knowledge JSONs are dev-only, living under `asstant/dataset/`; the release
ships knowledge inside `assistant.bin` only.
"""
from __future__ import annotations

from . import (
    binary_bundle,
    bundle_crypto,
    dataset_loader,
    farm_actions,
    farm_query_engine,
    heartbeat,
    jev_refit,
    slot_extractor,
)
from .farm_bot import (
    DEFAULT_BIN_PATH,
    DEFAULT_CATALOG_PATH,
    DEFAULT_KNOWLEDGE_PATH,
    FarmAssistant,
    JevDecisionRouter,
    ask_assistant,
    detect_message_language,
    detach_all_router_mmaps,
    get_default_assistant,
    normalize_for_nlu,
    reattach_all_router_mmaps,
    reload_knowledge,
    validate_dataset_tree,
    validate_knowledge,
)
from .heartbeat import HeartbeatMonitor

__all__ = [
    "DEFAULT_BIN_PATH",
    "DEFAULT_CATALOG_PATH",
    "DEFAULT_KNOWLEDGE_PATH",
    "FarmAssistant",
    "HeartbeatMonitor",
    "JevDecisionRouter",
    "ask_assistant",
    "binary_bundle",
    "bundle_crypto",
    "dataset_loader",
    "detect_message_language",
    "detach_all_router_mmaps",
    "farm_actions",
    "farm_query_engine",
    "get_default_assistant",
    "heartbeat",
    "jev_refit",
    "normalize_for_nlu",
    "reattach_all_router_mmaps",
    "reload_knowledge",
    "slot_extractor",
    "validate_dataset_tree",
    "validate_knowledge",
]
