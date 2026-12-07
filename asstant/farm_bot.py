"""Offline Jev Decision Engine for the multilingual Farm Assistant (EN/FR/AR).

All intent & manual-topic classification is owned by a single neural decision
engine compiled into ``asstant/assistant.bin`` (a JEVBIN01 bundle: static int8
embedding table + pruned pure-Python Unigram tokenizer + 2-layer MLP decision
head + per-class prototypes).  See ``asstant/readme.md``.

The surface-scoring fallback pipeline (Damerau-Levenshtein token F1, character
3-gram TF-IDF, synonym arbitration, guide-query regexes) has been retired: the
router gets clean calibrated freedom over light normalization only
(``normalize_for_nlu()`` + ``_collapse_repeats()``).

Three confidence tiers drive ``ask()``:

* **High  (>= 0.60)**: execute the matching action handler or emit the Manual
  Catalog guide card.
* **Medium (0.25 - 0.59)**: ``did_you_mean`` with 1-2 closest questions from
  distinct groups.
* **Low / OOD (< 0.25, or passing the OOD gate)**: clean localized fallback.

When the knowledge JSON is edited or a user correction is recorded, a pure-NumPy
auto-refit re-learns the decision head and prototypes and rewrites the mutable
sections of ``assistant.bin`` atomically (see :mod:`asstant.jev_refit`).

Layout: this file is a thin facade. The implementation lives in the
``farm_bot/`` folder next to it:

- ``_knowledge_mixin.py``: Knowledge loading, catalog indexing and Jev router refresh/refit.
- ``_classify_mixin.py``: Intent classification, ranking and prediction.
- ``_entities_mixin.py``: Entity extraction, suggestions, did-you-mean and fallback replies.
- ``_followup_mixin.py``: Follow-up detection, polarity replies and tabular follow-ups.
- ``_memory_mixin.py``: Cross-turn memory buffer.
- ``_ask_mixin.py``: Public ask() entry point, card matrix and the main dispatch pipeline.
- ``_common.py``: Shared constants, normalization and tokenizer helpers.
- ``router.py``: JevDecisionRouter + pure-Python Unigram tokenizer.
- ``assistant.py``: FarmAssistant class composed from the mixins above.
- ``validation.py``: Dataset and knowledge validation helpers.
- ``api.py``: Module-level convenience API."""
from __future__ import annotations

import sys
from importlib import import_module
from pathlib import Path

# Package-like facade: the real code lives in the sibling folder
# (which has no ``__init__.py``, so this file wins the import).
_IMPL_DIR = Path(__file__).resolve().with_suffix("")
__path__ = [str(_IMPL_DIR)]

_EXPORTS = {
    "_common": (
        "DEFAULT_KNOWLEDGE_PATH",
        "DEFAULT_CATALOG_PATH",
        "DEFAULT_DATASET_DIR",
        "DEFAULT_BIN_PATH",
        "_ARABIC_CHAR_RE",
        "_ARABIC_DIACRITICS_RE",
        "_ARABIC_DIGIT_TRANS",
        "_EN_MARKERS",
        "_FR_MARKERS",
        "_STOPWORDS",
        "_PLACEHOLDERS",
        "_DAY_WORDS",
        "CATALOG_LEAD_MARGIN",
        "_ENTRY_EMB_CACHE",
        "normalize_for_nlu",
        "_collapse_repeats",
        "_norm_text",
        "_content_words",
        "_ARABIC_PREFIXES",
        "_light_stem",
        "_meaningful_tokens",
        "_char_trigrams",
        "_has_lexical_overlap",
        "detect_message_language",
        "_QuestionEntry",
        "_ASCII_PUNCT",
        "_clean_for_encoder",
        "_EXTRA_PURE_SYNONYMS",
        "_AR_KNOWN_THREE_LETTER_ROOTS",
        "_strip_ar_light",
        "_pure_content_tokens",
        "_token_sim",
        "_score_pure_python_entry",
        "np",
        "_HAS_NUMPY",
        "binary_bundle",
        "bundle_crypto",
        "dataset_loader",
        "dialogue_planner",
        "farm_actions",
        "farm_query_engine",
        "jev_refit",
        "slot_extractor",
    ),
    "router": (
        "_PureUnigramTokenizer",
        "JevDecisionRouter",
    ),
    "validation": (
        "_REQUIRED_REPORT_BLOCKS",
        "_TOOL_TYPES",
        "_REPORT_BLOCK_RE",
        "_PLACEHOLDER_RE",
        "_AUXILIARY_TOOLS_FILES",
        "validate_dataset_tree",
        "validate_knowledge",
    ),
    "api": (
        "_DEFAULT_BOT",
        "_DEFAULT_LOCK",
        "get_default_assistant",
        "reload_knowledge",
        "detach_all_router_mmaps",
        "reattach_all_router_mmaps",
        "ask_assistant",
    ),
    "_knowledge_mixin": ("_KnowledgeMixin",),
    "_classify_mixin": ("_ClassifyMixin",),
    "_entities_mixin": ("_EntitiesMixin",),
    "_followup_mixin": ("_FollowupMixin",),
    "_memory_mixin": ("_MemoryMixin",),
    "_ask_mixin": ("_AskMixin",),
    "assistant": ("FarmAssistant",),
}

for _name, _names in _EXPORTS.items():
    _mod = import_module(f"{__name__}.{_name}")
    for _attr in _names:
        globals()[_attr] = getattr(_mod, _attr)

del _name, _names, _mod, _attr

__all__ = [
    "DEFAULT_KNOWLEDGE_PATH",
    "DEFAULT_CATALOG_PATH",
    "DEFAULT_DATASET_DIR",
    "DEFAULT_BIN_PATH",
    "CATALOG_LEAD_MARGIN",
    "normalize_for_nlu",
    "detect_message_language",
    "JevDecisionRouter",
    "validate_dataset_tree",
    "validate_knowledge",
    "get_default_assistant",
    "reload_knowledge",
    "detach_all_router_mmaps",
    "reattach_all_router_mmaps",
    "ask_assistant",
    "FarmAssistant",
]
