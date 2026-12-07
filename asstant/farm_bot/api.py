"""Module-level convenience API around FarmAssistant."""
from __future__ import annotations

import threading
from typing import Any

from .assistant import FarmAssistant
from .router import JevDecisionRouter

_DEFAULT_BOT: FarmAssistant | None = None


_DEFAULT_LOCK = threading.Lock()


def get_default_assistant() -> FarmAssistant:
    global _DEFAULT_BOT
    with _DEFAULT_LOCK:
        if _DEFAULT_BOT is None:
            _DEFAULT_BOT = FarmAssistant()
        return _DEFAULT_BOT


def reload_knowledge() -> dict[str, Any]:
    """Reload ``asstant/dataset/bot_knowledge.json`` on the shared assistant instance."""
    return get_default_assistant().reload_knowledge()


def detach_all_router_mmaps() -> None:
    """Release every router's memmap views so ``assistant.bin`` can be replaced."""
    JevDecisionRouter.detach_all_mmaps()


def reattach_all_router_mmaps() -> None:
    """Re-open router memmap views after ``assistant.bin`` has been rebuilt."""
    JevDecisionRouter.reattach_all_mmaps()


def ask_assistant(user_message: str, **context: Any) -> dict[str, Any]:
    """Clean entry point: returns { reply, action, data, confidence }."""
    return get_default_assistant().ask(user_message, context=context)
