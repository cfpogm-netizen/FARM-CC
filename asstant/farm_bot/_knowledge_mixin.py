"""Knowledge loading, catalog indexing and Jev router refresh/refit."""
from __future__ import annotations

import base64
import hashlib
import json
import threading
from pathlib import Path
from typing import Any

from ._common import (
    DEFAULT_BIN_PATH,
    DEFAULT_CATALOG_PATH,
    DEFAULT_DATASET_DIR,
    DEFAULT_KNOWLEDGE_PATH,
    _ENTRY_EMB_CACHE,
    _HAS_NUMPY,
    _QuestionEntry,
    _norm_text,
    _pure_content_tokens,
    binary_bundle,
    bundle_crypto,
    dataset_loader,
    detect_message_language,
    farm_actions,
    jev_refit,
    normalize_for_nlu,
    np,
)
from .router import JevDecisionRouter

class _KnowledgeMixin:
    def __init__(
        self,
        knowledge_path: str | Path = DEFAULT_KNOWLEDGE_PATH,
        catalog_path: str | Path | None = DEFAULT_CATALOG_PATH,
        confidence_threshold: float | None = None,
        suggestion_min_threshold: float | None = None,
        action_registry: dict[str, Any] | None = None,
        bin_path: str | Path | None = DEFAULT_BIN_PATH,
        persist_refit: bool | None = None,
    ) -> None:
        self.knowledge_path = Path(knowledge_path)
        self.catalog_path: Path | None = Path(catalog_path) if catalog_path else None
        self.bin_path: Path | None = Path(bin_path) if bin_path else None
        # Default bots (shipped knowledge + shipped bundle) persist the auto-refit
        # back into assistant.bin; custom KB/bin combinations stay in-memory only.
        auto_persist = (
            self.knowledge_path == DEFAULT_KNOWLEDGE_PATH
            and self.catalog_path in (None, DEFAULT_CATALOG_PATH)
            and self.bin_path == DEFAULT_BIN_PATH
        )
        self._persist_refit = bool(persist_refit) if persist_refit is not None else auto_persist
        self._override_threshold = confidence_threshold
        self._override_suggestion_min = suggestion_min_threshold
        self.confidence_threshold: float = 0.60
        self.suggestion_min_threshold: float = 0.25
        self.did_you_mean_min: float = 0.42
        self.max_suggestions: int = 2
        self.action_registry = action_registry or farm_actions.ACTION_REGISTRY
        self._lock = threading.RLock()
        self._mtime: float | None = None
        self._catalog_mtime: float | None = None
        self._bin_mtime: float | None = None
        self._knowledge: dict[str, Any] = {}
        self._catalog: dict[str, Any] = {}
        self._intents_by_name: dict[str, dict[str, Any]] = {}
        self._topics_by_id: dict[str, dict[str, Any]] = {}
        self._questions: list[_QuestionEntry] = []
        self._catalog_questions: list[_QuestionEntry] = []
        self._exact_question_map: dict[str, _QuestionEntry] | None = None
        self._session_entities: dict[str, dict[str, Any]] = {}
        self._session_memory: dict[str, dict[str, Any]] = {}
        self._corrections: dict[str, list[dict[str, Any]]] = {}
        self._jev_router: JevDecisionRouter | None = None
        self._router_version: int = 0
        self._sig_cache: tuple[tuple[Any, ...], dict[str, Any]] | None = None
        # Dataset mode: knowledge comes from the encrypted payload inside
        # assistant.bin instead of the (dev-only) JSON files.
        self._dataset: dict[str, Any] | None = None
        self._dataset_blob: bytes | None = None
        self._dataset_mode: bool = False
        self._benchmarks: dict[str, Any] = {}
        self._interventions: dict[str, Any] = {}
        self._heartbeat_rules: dict[str, Any] = {}
        self._knowledge_cards: list[dict[str, Any]] = []
        self._card_emb_matrix: Any = None
        self.reload_knowledge()


    def reload_knowledge(self) -> dict[str, Any]:
        """Load knowledge (bot_knowledge.json, or the encrypted dataset payload in
        ``assistant.bin``), rebuild the question index, and (re)attach the router.

        For the default paths the encrypted dataset payload (when present in the
        bundle) is authoritative — the release ships no JSON files.  An explicit
        ``knowledge_path`` override keeps the legacy JSON workflow.
        """
        with self._lock:
            default_layout = (
                self.knowledge_path == DEFAULT_KNOWLEDGE_PATH
                and self.catalog_path in (None, DEFAULT_CATALOG_PATH)
            )
            if default_layout and not self._dataset_mode:
                doc, _blob = self._read_dataset_payload()
                if doc is not None:
                    self._dataset_mode = True
                elif (DEFAULT_DATASET_DIR / "config.json").is_file():
                    self._dataset_mode = True
            if self._dataset_mode or not self.knowledge_path.exists():
                return self._reload_dataset_knowledge_locked()
            stat = self.knowledge_path.stat()
            with self.knowledge_path.open("r", encoding="utf-8") as fh:
                raw_data = json.load(fh)

            # Ignore documentation-only keys prefixed with '_'
            data = {k: v for k, v in raw_data.items() if not str(k).startswith("_")}
            cfg = data.get("config") or {}
            if self._override_threshold is not None:
                self.confidence_threshold = float(self._override_threshold)
            else:
                self.confidence_threshold = float(cfg.get("confidence_threshold", 0.60))

            if self._override_suggestion_min is not None:
                self.suggestion_min_threshold = float(self._override_suggestion_min)
            else:
                self.suggestion_min_threshold = float(cfg.get("suggestion_min_threshold", 0.25))
            conf = cfg.get("confidence") or {}
            self.did_you_mean_min = float(
                cfg.get("did_you_mean_min", conf.get("did_you_mean_min", 0.42))
            )

            self.max_suggestions = max(1, int(cfg.get("max_suggestions", 2)))

            raw_items = list(data.get("intents") or []) + list(data.get("question_groups") or [])
            labels: list[str] = []
            intents_map: dict[str, dict[str, Any]] = {}
            staged: list[tuple[str, str, str, str, str]] = []

            for item in raw_items:
                intent_name = str(item.get("intent") or item.get("group") or "").strip()
                if not intent_name or intent_name.startswith("_"):
                    continue
                group_name = str(item.get("group") or intent_name).strip()
                item_copy = dict(item)
                item_copy.setdefault("intent", intent_name)
                item_copy.setdefault("group", group_name)
                intents_map[intent_name] = item_copy

                seen_raw: set[str] = set()
                phrases = list(item.get("examples") or []) + list(item.get("questions") or [])
                for ex in phrases:
                    raw_text = str(ex or "").strip()
                    if not raw_text or raw_text in seen_raw:
                        continue
                    seen_raw.add(raw_text)
                    norm_ex = normalize_for_nlu(raw_text)
                    if not norm_ex:
                        continue
                    lang = detect_message_language(raw_text, default_lang="en")
                    labels.append(intent_name)
                    staged.append((intent_name, group_name, raw_text, norm_ex, lang))

            if len(set(labels)) < 2:
                raise ValueError("bot_knowledge.json must define at least 2 distinct intents/groups with examples.")

            entries = [
                _QuestionEntry(intent=i, group=g, raw=raw, norm=norm, lang=lang, source="knowledge")
                for i, g, raw, norm, lang in staged
            ]

            self._questions = entries
            self._knowledge = data
            self._intents_by_name = intents_map
            self._mtime = stat.st_mtime

            catalog_info = self._load_catalog_locked()
            self._refresh_jev_router_locked()
            return {
                "intents": len(intents_map),
                "groups": len({e.group for e in entries}),
                "examples": len(entries),
                "catalog_topics": catalog_info["topics"],
                "confidence_threshold": self.confidence_threshold,
                "suggestion_min_threshold": self.suggestion_min_threshold,
                "jev_router_active": self._jev_router is not None,
            }


    def _read_dataset_payload(self) -> tuple[dict[str, Any] | None, bytes | None]:
        """Read + decrypt the compiled dataset payload from ``assistant.bin``.

        Returns ``(document, raw_blob)``; ``(None, None)`` when the bundle is
        missing, legacy (no payload), or the blob cannot be decrypted.
        """
        blob: bytes | None = self._dataset_blob
        if self.bin_path is not None and self.bin_path.exists():
            try:
                with self.bin_path.open("rb") as fh:
                    data = fh.read()
                specs = binary_bundle.parse_bundle(data, str(self.bin_path))
                if binary_bundle.DATASET_PAYLOAD in specs:
                    blob = binary_bundle.extract_payload(data, specs, binary_bundle.DATASET_PAYLOAD)
            except (OSError, ValueError):
                blob = self._dataset_blob
        if not blob:
            return None, None
        try:
            doc = bundle_crypto.decrypt_dataset(blob)
        except Exception:  # noqa: BLE001 - a corrupt payload must not crash the app
            return None, None
        if not isinstance(doc, dict):
            return None, None
        return doc, blob


    def _reload_dataset_knowledge_locked(self) -> dict[str, Any]:
        """Load knowledge from the encrypted dataset payload (no JSON files).

        The release ships only ``assistant.bin``; the compiled document carries
        config, intents (with a compact suggestion digest instead of the raw
        training corpus), manual-guide topics, localized report templates and
        the situation thresholds used by the report handlers.
        """
        doc, blob = self._read_dataset_payload()
        disk_ds: dict[str, Any] | None = None
        disk_doc: dict[str, Any] | None = None
        if (DEFAULT_DATASET_DIR / "config.json").is_file():
            try:
                disk_ds = dataset_loader.load_dataset(DEFAULT_DATASET_DIR)
                disk_doc = dataset_loader.compile_dataset(disk_ds)
                if doc is None:
                    doc = disk_doc
                    blob = None
            except Exception:
                disk_ds = None
                disk_doc = None
                if doc is None:
                    doc = None
        if doc is None:
            raise FileNotFoundError(
                f"Knowledge file not found: {self.knowledge_path} "
                f"(and {self.bin_path} carries no encrypted dataset payload)"
            )
        self._dataset_mode = True
        self._dataset = doc
        self._dataset_blob = blob

        cfg = dict(doc.get("config") or {})
        if disk_doc is not None:
            merged_syns = dict(cfg.get("synonyms") or {})
            merged_syns.update((disk_doc.get("config") or {}).get("synonyms") or {})
            cfg["synonyms"] = merged_syns

        if self._override_threshold is not None:
            self.confidence_threshold = float(self._override_threshold)
        else:
            self.confidence_threshold = float(cfg.get("confidence_threshold", 0.60))
        if self._override_suggestion_min is not None:
            self.suggestion_min_threshold = float(self._override_suggestion_min)
        else:
            self.suggestion_min_threshold = float(cfg.get("suggestion_min_threshold", 0.25))
        self.did_you_mean_min = float(cfg.get("did_you_mean_min", 0.42))
        self.max_suggestions = max(1, int(cfg.get("max_suggestions", 2)))

        items = [dict(it) for it in (doc.get("intents") or [])]
        if disk_doc is not None:
            disk_intents = {
                str(it.get("intent") or "").strip(): dict(it)
                for it in (disk_doc.get("intents") or [])
                if str(it.get("intent") or "").strip()
            }
            existing_names: set[str] = set()
            for item in items:
                iname = str(item.get("intent") or item.get("group") or "").strip()
                existing_names.add(iname)
                if iname in disk_intents:
                    d_tpls = disk_intents[iname].get("templates") or {}
                    cur_tpls = dict(item.get("templates") or {})
                    for state_k, lang_map in d_tpls.items():
                        merged_state = dict(cur_tpls.get(state_k) or {})
                        if isinstance(lang_map, dict):
                            merged_state.update(lang_map)
                        cur_tpls[state_k] = merged_state
                    item["templates"] = cur_tpls
            for iname, d_item in disk_intents.items():
                if iname not in existing_names:
                    items.append(d_item)

        _lang_dir_to_code = {"english": "en", "french": "fr", "arabic": "ar"}
        intents_map: dict[str, dict[str, Any]] = {}
        staged: list[tuple[str, str, str, str, str]] = []
        for item in items:
            intent_name = str(item.get("intent") or item.get("group") or "").strip()
            if not intent_name or intent_name.startswith("_"):
                continue
            group_name = str(item.get("group") or intent_name).strip()
            item_copy = dict(item)
            item_copy.setdefault("intent", intent_name)
            item_copy.setdefault("group", group_name)
            intents_map[intent_name] = item_copy
            seen_ex: set[str] = set()
            tagged_phrases: list[tuple[str, str | None]] = [
                (str(ex or "").strip(), None) for ex in (item.get("examples") or [])
            ]
            if disk_ds is not None:
                # Enrich the compact payload digest with the full disk training
                # corpus so exact-match, EN/FR/AR classification, and DYM cover every phrasing.
                for lang_name, lang_map in (disk_ds.get("training") or {}).items():
                    lc_hint = _lang_dir_to_code.get(str(lang_name).lower())
                    for ex in (lang_map.get(intent_name) or []):
                        tagged_phrases.append((str(ex or "").strip(), lc_hint))
            for raw_text, lc_hint in tagged_phrases:
                if not raw_text or raw_text in seen_ex:
                    continue
                seen_ex.add(raw_text)
                norm_ex = normalize_for_nlu(raw_text)
                if not norm_ex:
                    continue
                lang = detect_message_language(raw_text, default_lang=lc_hint or "fr")
                staged.append((intent_name, group_name, raw_text, norm_ex, lang))

        if len(intents_map) < 2:
            raise ValueError("dataset payload must define at least 2 distinct intents.")

        synonyms = cfg.get("synonyms") or {}
        entries = [
            _QuestionEntry(
                intent=i, group=g, raw=raw, norm=norm, lang=lang, source="knowledge",
                pure_norm=_norm_text(raw),
                pure_toks=tuple(_pure_content_tokens(raw, synonyms)),
            )
            for i, g, raw, norm, lang in staged
        ]
        self._questions = entries
        self._knowledge = {
            "config": cfg,
            "intents": items,
            "version": str(doc.get("version") or ""),
            "active_languages": list(doc.get("active_languages") or []),
            "disabled_languages": list(doc.get("disabled_languages") or []),
        }
        self._intents_by_name = intents_map
        self._mtime = None  # bundle-driven: no JSON mtime to watch

        self._benchmarks = dict(doc.get("benchmarks") or {})
        self._interventions = dict(doc.get("interventions") or {})
        self._heartbeat_rules = dict(doc.get("heartbeat_rules") or {})
        self._knowledge_cards = [dict(c) for c in (doc.get("knowledge_cards") or []) if isinstance(c, dict)]
        self._card_emb_matrix = None
        emb_b64 = str(doc.get("card_embeddings_f16") or "")
        emb_dim = int(doc.get("card_embeddings_dim") or 0)
        if _HAS_NUMPY and emb_b64 and emb_dim > 0 and self._knowledge_cards:
            try:
                raw_f16 = base64.b64decode(emb_b64.encode("ascii"))
                arr = np.frombuffer(raw_f16, dtype=np.float16).astype(np.float32)
                if len(arr) == len(self._knowledge_cards) * emb_dim:
                    mat = arr.reshape((len(self._knowledge_cards), emb_dim))
                    norms = np.linalg.norm(mat, axis=1, keepdims=True)
                    self._card_emb_matrix = np.where(norms > 0, mat / np.maximum(norms, 1e-12), mat)
            except Exception:  # noqa: BLE001
                self._card_emb_matrix = None

        catalog_info = self._load_catalog_locked(disk_ds=disk_ds)
        self._refresh_jev_router_locked(from_reload=True)
        return {
            "intents": len(intents_map),
            "groups": len({e.group for e in entries}),
            "examples": len(entries),
            "catalog_topics": catalog_info["topics"],
            "knowledge_cards": len(self._knowledge_cards),
            "confidence_threshold": self.confidence_threshold,
            "suggestion_min_threshold": self.suggestion_min_threshold,
            "jev_router_active": self._jev_router is not None,
            "dataset_mode": True,
        }


    def _index_dataset_catalog_locked(self, disk_ds: dict[str, Any] | None = None) -> dict[str, Any]:
        """Index the manual-guide topics shipped inside the dataset payload."""
        doc = self._dataset or {}
        topics: dict[str, dict[str, Any]] = {}
        staged: list[tuple[str, str, str, str, str]] = []
        for topic in doc.get("topics") or []:
            topic_id = str(topic.get("id") or "").strip()
            if not topic_id or topic_id.startswith("_"):
                continue
            group_id = str(topic.get("group") or topic_id).strip()
            topics[topic_id] = topic
            seen_raw: set[str] = set()
            phrases = list(topic.get("questions") or [])
            if disk_ds is not None and not _HAS_NUMPY:
                for _lang_name, lang_map in (disk_ds.get("training") or {}).items():
                    phrases.extend(lang_map.get(topic_id) or [])
            for ex in phrases:
                raw_text = str(ex or "").strip()
                if not raw_text or raw_text in seen_raw:
                    continue
                seen_raw.add(raw_text)
                norm_ex = normalize_for_nlu(raw_text)
                if not norm_ex:
                    continue
                lang = detect_message_language(raw_text, default_lang="fr")
                staged.append((topic_id, group_id, raw_text, norm_ex, lang))
        synonyms = ((doc.get("config") or {}).get("synonyms") or {})
        self._catalog = {"topics": list(doc.get("topics") or [])}
        self._catalog_questions = [
            _QuestionEntry(
                intent=i, group=g, raw=raw, norm=norm, lang=lang, source="catalog",
                pure_norm=_norm_text(raw),
                pure_toks=tuple(_pure_content_tokens(raw, synonyms)),
            )
            for i, g, raw, norm, lang in staged
        ]
        self._topics_by_id = topics
        self._catalog_mtime = None
        return {"topics": len(topics)}


    def _load_catalog_locked(self, disk_ds: dict[str, Any] | None = None) -> dict[str, Any]:
        """Load & index the separate manual catalog file (or the dataset payload)."""
        if self._dataset_mode and self._dataset is not None:
            return self._index_dataset_catalog_locked(disk_ds=disk_ds)
        if self.catalog_path is None or not self.catalog_path.exists():
            self._catalog_questions = []
            self._topics_by_id = {}
            self._catalog = {}
            self._catalog_mtime = None
            return {"topics": 0}

        stat = self.catalog_path.stat()
        with self.catalog_path.open("r", encoding="utf-8") as fh:
            raw_data = json.load(fh)
        data = {k: v for k, v in raw_data.items() if not str(k).startswith("_")}
        self._catalog = data

        topics: dict[str, dict[str, Any]] = {}
        staged: list[tuple[str, str, str, str, str]] = []
        for topic in data.get("topics") or []:
            topic_id = str(topic.get("id") or "").strip()
            if not topic_id or topic_id.startswith("_"):
                continue
            group_id = str(topic.get("group") or topic_id).strip()
            topics[topic_id] = topic
            seen_raw: set[str] = set()
            phrases = list(topic.get("questions") or []) + list(topic.get("examples") or [])
            if isinstance(topic.get("title"), dict):
                phrases.extend(str(v) for v in topic["title"].values() if v)
            for ex in phrases:
                raw_text = str(ex or "").strip()
                if not raw_text or raw_text in seen_raw:
                    continue
                seen_raw.add(raw_text)
                norm_ex = normalize_for_nlu(raw_text)
                if not norm_ex:
                    continue
                lang = detect_message_language(raw_text, default_lang="en")
                staged.append((topic_id, group_id, raw_text, norm_ex, lang))

        synonyms = ((self._knowledge.get("config") or {}).get("synonyms") or {})
        self._catalog_questions = [
            _QuestionEntry(
                intent=i, group=g, raw=raw, norm=norm, lang=lang, source="catalog",
                pure_norm=_norm_text(raw),
                pure_toks=tuple(_pure_content_tokens(raw, synonyms)),
            )
            for i, g, raw, norm, lang in staged
        ]
        self._topics_by_id = topics
        self._catalog_mtime = stat.st_mtime
        return {"topics": len(topics)}


    def _corpus_fingerprint(self) -> str:
        if self._dataset_blob is not None:
            # Dataset mode: fingerprint the encrypted payload shipped in the bundle
            # (matches the build-time corpus_sha256); no external JSON involved.
            return hashlib.sha256(self._dataset_blob).hexdigest()[:16]
        if self._dataset_mode and self._dataset is not None:
            raw_json = json.dumps(self._dataset, sort_keys=True, ensure_ascii=False).encode("utf-8")
            return hashlib.sha256(raw_json).hexdigest()[:16]
        kb = self.knowledge_path.read_bytes()
        cat = b""
        if self.catalog_path is not None and self.catalog_path.exists():
            cat = self.catalog_path.read_bytes()
        return jev_refit.corpus_fingerprint(kb, cat if cat else None)


    def _router_drifted(self, router: JevDecisionRouter) -> bool:
        """True when the knowledge text or class set changed since the head was trained."""
        if router.meta.get("corpus_sha256") != self._corpus_fingerprint():
            return True
        trained = {c for c in router.class_sources if c != router.meta.get("ood_class")}
        loaded = set(self._intents_by_name) | set(self._topics_by_id)
        return trained != loaded


    def _refresh_jev_router_locked(self, from_reload: bool = False) -> None:
        """(Re)load the router from assistant.bin; auto-refit when the corpus drifted."""
        self._sig_cache = None
        self._exact_question_map = None
        router: JevDecisionRouter | None = None
        if _HAS_NUMPY and self.bin_path is not None and self.bin_path.exists():
            try:
                router = JevDecisionRouter(self.bin_path)
            except Exception:  # noqa: BLE001 - a corrupt bundle must not crash the app
                router = None
        self._jev_router = router
        # Bundle rebuilt with a newer dataset payload: re-sync knowledge first
        # (refit below then sees the new class set + fingerprint).  Only bots
        # already running in dataset mode resync — a bot pointed at an explicit
        # knowledge JSON keeps the legacy workflow and ignores the payload.
        if (
            not from_reload
            and self._dataset_mode
            and router is not None
            and router.dataset_blob is not None
            and router.dataset_blob != self._dataset_blob
        ):
            self._reload_dataset_knowledge_locked()
            return
        if router is not None and self._router_drifted(router):
            self._run_refit_locked(router, persist=self._persist_refit)
        try:
            self._bin_mtime = self.bin_path.stat().st_mtime if self.bin_path is not None else None
        except OSError:
            self._bin_mtime = None


    def _run_refit_locked(self, router: JevDecisionRouter, persist: bool) -> None:
        """Re-fit the MLP head + prototypes on the current knowledge (pure NumPy)."""
        old_meta = dict(router.meta)
        old_classes: list[str] = list(router.meta.get("classes") or [])
        loaded = set(self._intents_by_name) | set(self._topics_by_id)
        # Keep trained class indices stable where possible; append new classes.
        new_classes = [c for c in old_classes if c in loaded] + sorted(
            c for c in loaded if c not in old_classes
        )

        new_meta = dict(old_meta)
        new_meta["classes"] = new_classes
        new_meta["class_sources"] = {
            c: ("knowledge" if c in self._intents_by_name else "catalog") for c in new_classes
        }
        new_meta["corpus_sha256"] = self._corpus_fingerprint()

        examples = (
            [(e.raw, e.intent, e.lang) for e in self._questions]
            + [(e.raw, e.intent, e.lang) for e in self._catalog_questions]
        )
        head, payloads = jev_refit.build_refit_arrays(router, examples, self._corrections, new_meta)
        router.apply_head(head, new_meta)
        self._router_version += 1
        self._sig_cache = None
        self._exact_question_map = None

        if persist and self.bin_path is not None:
            try:
                # The router's memmap views block the atomic in-place replace on
                # Windows; drop them, rewrite the bundle, re-attach on the new file.
                router._detach_mmaps()
                try:
                    binary_bundle.replace_payloads(self.bin_path, payloads)
                finally:
                    if router._q_emb is None:  # views still closed: re-open them
                        specs = binary_bundle.read_manifest(self.bin_path)
                        router._attach_mmaps(specs)
                self._bin_mtime = self.bin_path.stat().st_mtime
            except OSError:  # frozen / read-only bundle: refit stays in-memory
                pass


    def record_correction(self, text: str, intent: str) -> dict[str, Any]:
        """Teach the engine that *text* belongs to *intent* (re-fits the head)."""
        with self._lock:
            router = self._jev_router
            if router is None:
                raise RuntimeError("JevDecisionRouter is not active (assistant.bin missing?)")
            valid = set(self._intents_by_name) | set(self._topics_by_id)
            if intent not in valid:
                raise ValueError(f"Unknown intent/topic for correction: {intent!r}")
            lang = detect_message_language(text, default_lang="en")
            self._corrections.setdefault(intent, []).append({"text": text, "lang": lang})
            self._run_refit_locked(router, persist=self._persist_refit)
            sig = router.classify(text)
            return {
                "intent": intent,
                "text": text,
                "probability": float(sig["class_probs"].get(intent, 0.0)),
            }


    def _entry_emb(self, entry: _QuestionEntry) -> Any:
        """Lazily embed a knowledge question (cached process-wide; static table)."""
        if entry.emb is not None:
            return entry.emb
        router = self._jev_router
        if router is None:
            return None
        key = (router._table_fp, entry.raw)
        vec = _ENTRY_EMB_CACHE.get(key)
        if vec is None:
            vec = router.embed_query(entry.raw)
            if len(_ENTRY_EMB_CACHE) < 8192:
                _ENTRY_EMB_CACHE[key] = vec
        entry.emb = vec
        return vec


    def _exact_question_entry(self, text: str) -> _QuestionEntry | None:
        """Return the training/catalog entry whose normalized text matches exactly."""
        key = _norm_text(text)
        if not key:
            return None
        if self._exact_question_map is None:
            cache: dict[str, _QuestionEntry] = {}
            for entry in self._questions:
                k = entry.pure_norm or _norm_text(entry.raw)
                if k and k not in cache:
                    cache[k] = entry
            self._exact_question_map = cache
        return self._exact_question_map.get(key)
