"""FarmAssistant composed from focused mixins."""
from __future__ import annotations

from ._knowledge_mixin import _KnowledgeMixin
from ._classify_mixin import _ClassifyMixin
from ._entities_mixin import _EntitiesMixin
from ._followup_mixin import _FollowupMixin
from ._memory_mixin import _MemoryMixin
from ._ask_mixin import _AskMixin


class FarmAssistant(
    _KnowledgeMixin,
    _ClassifyMixin,
    _EntitiesMixin,
    _FollowupMixin,
    _MemoryMixin,
    _AskMixin,
):
    """Offline Question-Group + Manual Catalog assistant driven by the Jev decision engine."""
