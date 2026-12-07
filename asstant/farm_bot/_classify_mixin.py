"""Intent classification, ranking and prediction."""
from __future__ import annotations

import re
from typing import Any

from ._common import (
    _PLACEHOLDERS,
    _QuestionEntry,
    _STOPWORDS,
    _content_words,
    _norm_text,
    _pure_content_tokens,
    _score_pure_python_entry,
    detect_message_language,
    dialogue_planner,
    np,
)

_CONFIRM_DIAGNOSIS_CUE_RE = re.compile(
    r"(?:\b(?:oui\s+c['’]?est\s+bien|c['’]?était\s+(?:de\s+la|un|une)|le\s+v[eé]t[eé]rinaire\s+a\s+confirm[eé]|"
    r"j['’]ai\s+diagnostiqu[eé]|confirme\s+que|mon\s+avis\s*:|yes\s+it\s+was|vet\s+confirmed|confirm\s+diagnosis)\b|"
    r"نعم\s+كان|كانت\s+مصابة\s+فعلا|الطبيب\s+البيطري\s+أكد|أكد\s+أن|رأيي\s*:)",
    re.IGNORECASE,
)

_MANUAL_HOWTO_CUE_RE = re.compile(
    r"^(?:how\s+(?:does|do\s+i|to)\b|explain\s+the\b|comment\s+(?:fonctionne|ajouter|enregistrer|marche|utiliser)\b|"
    r"كيف\s+(?:يعمل|تعمل|اضيف|أضيف|اسجل|أسجل|استخدم|أستخدم))",
    re.IGNORECASE,
)


class _ClassifyMixin:
    def _apply_health_routing_calibration(
        self,
        text: str,
        sig: dict[str, Any],
        scores: dict[str, float],
        frame: dict[str, Any],
        entities: dict[str, Any],
    ) -> tuple[dict[str, float], bool]:
        """Calibrate health_analysis score from multilingual clinical/vet/species signals.

        Returns ``(calibrated_scores, ungate_ood)``. Preserves exact non-health matches,
        cattle herd sick counts/lists (``cow_health_report``), and explicit diagnosis
        confirmations (``confirm_diagnosis``).
        """
        out = dict(scores or {})
        if "health_analysis" not in self._intents_by_name:
            return out, False
        raw = str(text or "").strip()
        if _CONFIRM_DIAGNOSIS_CUE_RE.search(raw) or _MANUAL_HOWTO_CUE_RE.search(raw):
            return out, False

        has_clinical = bool(frame.get("has_clinical_symptoms"))
        has_vet = bool(frame.get("has_vet_terms"))
        non_cattle = frame.get("non_cattle_species")
        has_habitat = bool(frame.get("has_habitat"))
        has_specific = bool(frame.get("has_specific_cow"))
        has_health_signal = bool(frame.get("has_health_signal"))
        content_n = int(frame.get("content_token_count") or sig.get("content_n") or 0)
        speech_act = frame.get("speech_act")

        # Keep cattle herd counts/lists/existence/followup queries on cow_health_report / alerts
        if (
            not has_clinical
            and speech_act in {"count", "existence", "table_list", "followup"}
            and non_cattle is None
            and not has_specific
            and not has_habitat
        ):
            return out, False

        # Pure-Python fallback: keep bare cow tag lookups ("vache 104", "cow 104") directly executable
        if (
            self._jev_router is None
            and entities.get("cow_id")
            and frame.get("has_cow_terms")
            and content_n >= 1
            and not has_health_signal
            and not frame.get("has_milk_terms")
            and not frame.get("has_feed_terms")
            and not frame.get("has_table_terms")
            and not frame.get("has_report_terms")
            and not frame.get("has_growth_terms")
            and not frame.get("has_finance_terms")
            and not frame.get("filters")
            and "cow_lookup" in self._intents_by_name
        ):
            out["cow_lookup"] = max(float(out.get("cow_lookup", 0.0)), 0.88)

        # Keep bare cow health history record lookups ("سجل البقرة 104 الصحي") in query engine
        if (
            has_specific
            and not has_clinical
            and not has_vet
            and non_cattle is None
            and not has_habitat
            and not entities.get("symptoms")
        ):
            return out, False

        should_boost = content_n >= 2 and (
            has_clinical
            or (has_health_signal and (non_cattle is not None or has_habitat or has_specific or has_vet))
        )
        if not should_boost:
            return out, False

        sym_count = len(entities.get("symptoms") or [])
        boost = 0.78
        if sym_count >= 2 or (has_clinical and (entities.get("species") or has_specific or has_habitat or has_vet)):
            boost = 0.88
        if sym_count >= 3 or (has_clinical and has_vet and (entities.get("species") or has_specific)):
            boost = 0.92
        cur = float(out.get("health_analysis", 0.0))
        out["health_analysis"] = max(cur, boost)
        return out, True

    def _classify_locked(self, text: str) -> dict[str, Any]:
        """Blended class scores + OOD/short-query gates for one query."""
        key = (text, self._router_version)
        if self._sig_cache is not None and self._sig_cache[0] == key:
            return self._sig_cache[1]

        norm_text = _norm_text(text)
        content = [
            t for t in norm_text.split()
            if t not in _STOPWORDS and t not in _PLACEHOLDERS and len(t) > 1
        ]
        # An exact training/catalog question is unambiguous: let it win outright
        # instead of trusting a blurry neural approximation (e.g. "تقرير البقر"
        # must be the printable report, not the generic farm report).
        exact = self._exact_question_entry(text)
        if exact is not None:
            out = {
                "vec": None,
                "scores": {exact.intent: 1.0},
                "class_probs": {exact.intent: 1.0},
                "proto_sims": {exact.intent: 1.0},
                "p_ood": 0.0,
                "max_proto_cos": 1.0,
                "max_canon_cos": 1.0,
                "ood_gated": False,
                "short": len(content) <= 1,
                "content_n": len(content),
                "q_toks": [],
                "q_norm": norm_text,
            }
            self._sig_cache = (key, out)
            return out

        router = self._jev_router
        if router is None:
            synonyms = (self._knowledge.get("config") or {}).get("synonyms") or {}
            q_toks = _pure_content_tokens(text, synonyms)
            lex_scores: dict[str, float] = {}
            for entry in list(self._questions) + list(self._catalog_questions):
                e_norm = entry.pure_norm or _norm_text(entry.raw)
                e_toks = list(entry.pure_toks) if entry.pure_toks else _pure_content_tokens(entry.raw, synonyms)
                sc = _score_pure_python_entry(norm_text, q_toks, e_norm, e_toks)
                if sc > lex_scores.get(entry.intent, 0.0):
                    lex_scores[entry.intent] = sc
            top_sc = max(lex_scores.values(), default=0.0)
            out = {
                "vec": None,
                "scores": lex_scores,
                "class_probs": lex_scores,
                "proto_sims": lex_scores,
                "p_ood": max(0.0, 1.0 - top_sc),
                "max_proto_cos": top_sc,
                "max_canon_cos": top_sc,
                "ood_gated": top_sc < 0.25,
                "short": len(content) <= 1,
                "content_n": len(content),
                "q_toks": q_toks,
                "q_norm": norm_text,
            }
            self._sig_cache = (key, out)
            return out

        sig = router.classify(text)
        norm_text = _norm_text(text)
        content = [
            t for t in norm_text.split()
            if t not in _STOPWORDS and t not in _PLACEHOLDERS and len(t) > 1
        ]
        short = len(content) <= router.short_max_tokens
        scores = {
            cls: max(p, 0.5 * p + 0.5 * s)
            for cls, (p, s) in (
                (cls, (sig["class_probs"][cls], sig["proto_sims"].get(cls, 0.0)))
                for cls in sig["class_probs"]
            )
        }
        ood_gated = (
            sig["p_ood"] >= router.ood_prob_threshold
            and sig["max_proto_cos"] < router.proto_cos_gate
            and sig["max_canon_cos"] < router.ood_exemplar_threshold
        )
        out = {
            "vec": sig["vec"],
            "scores": scores,
            "class_probs": sig["class_probs"],
            "proto_sims": sig["proto_sims"],
            "p_ood": sig["p_ood"],
            "max_proto_cos": sig["max_proto_cos"],
            "max_canon_cos": sig["max_canon_cos"],
            "ood_gated": ood_gated,
            "short": short,
            "content_n": len(content),
        }
        self._sig_cache = (key, out)
        return out


    def _short_cap(
        self,
        sig: dict[str, Any],
        top_class: str | None,
        entities: dict[str, Any] | None = None,
    ) -> float | None:
        """Confidence cap for terse queries, so fragments never auto-execute.

        * ≤ ``short_query_max_tokens`` (1) content token  -> always capped,
          unless an explicit cow/group entity and high prototype similarity
          strongly identify a direct lookup/metric command (e.g., "vache 104").
        * ≤ 2 content tokens whose top match is a *catalog guide topic* **and**
          whose raw top score is below ``short_catalog_exec_floor`` (0.75) ->
          capped: a 2-word fragment like "foddr stck" (raw 0.65) is not a
          confident guide request, while genuine terse guide queries
          ("how does this app work", raw 0.999) and knowledge-action tops
          ("Growth performance", "show cow 101") stay executable.
        """
        router = self._jev_router
        raw_top = float((sig.get("scores") or {}).get(top_class or "", 0.0))
        # Greetings and help are legitimately one content token ("hello", "اهلا",
        # "aide").  Never cap a near-exact match for these speech acts, otherwise
        # a perfectly valid greeting falls into the did_you_mean band.
        if top_class in {"greeting", "help"} and raw_top >= 0.95:
            return None
        if entities and (entities.get("cow_id") or entities.get("group_id")):
            proto_sim = float((sig.get("proto_sims") or {}).get(top_class or "", 0.0))
            if (
                top_class in {"cow_lookup", "milk_average", "milk_chart", "best_feed_mix", "group_needs", "herd_summary"}
                and raw_top >= 0.78
                and (proto_sim >= 0.65 or router is None)
            ):
                return None
        if top_class == "health_analysis" and not sig["short"] and raw_top >= 0.75:
            return None
        if router is None:
            if sig["short"]:
                return 0.57
            if sig.get("content_n", 0) <= 2:
                if raw_top < 0.85:
                    return 0.57
            return None
        if sig["short"]:
            return router.short_conf_cap
        if sig.get("content_n", 0) <= 2:
            proto_sim = float((sig.get("proto_sims") or {}).get(top_class or "", 0.0))
            if proto_sim < 0.30 and raw_top < 0.85:
                return router.short_conf_cap
            if router.class_sources.get(top_class or "") == "catalog":
                if raw_top < router.short_catalog_exec_floor:
                    return router.short_conf_cap
        return None


    def _effective_score(self, sig: dict[str, Any], score: float) -> float:
        """Apply the short-query confidence cap so terse queries never auto-execute."""
        if sig["short"]:
            router = self._jev_router
            cap = router.short_conf_cap if router is not None else 0.57
            return min(score, cap)
        return score


    def _rank_entries(
        self,
        entries: list[_QuestionEntry],
        sig: dict[str, Any],
        preferred_lang: str | None,
        cutoff: float,
    ) -> list[dict[str, Any]]:
        """Best-scoring question per intent (cosine), one winner per group, sorted desc.

        Only intents whose blended score reaches *cutoff* are embedded, which keeps
        the did_you_mean path a handful of Viterbi encodes.
        """
        vec = sig["vec"]
        if not entries:
            return []
        if vec is None:
            scores = sig["scores"]
            synonyms = (self._knowledge.get("config") or {}).get("synonyms") or {}
            q_norm = str(sig.get("q_norm") or "")
            q_toks = list(sig.get("q_toks") or [])
            by_intent_lex: dict[str, tuple[_QuestionEntry, float, float]] = {}
            for entry in entries:
                intent = entry.intent
                if scores.get(intent, 0.0) < cutoff:
                    continue
                e_norm = entry.pure_norm or _norm_text(entry.raw)
                e_toks = list(entry.pure_toks) if entry.pure_toks else _pure_content_tokens(entry.raw, synonyms)
                adj = _score_pure_python_entry(q_norm, q_toks, e_norm, e_toks)
                cur = by_intent_lex.get(intent)
                if cur is None or (
                    adj > cur[2] + 1e-4
                    or (abs(adj - cur[2]) <= 1e-4 and entry.lang == preferred_lang and cur[0].lang != preferred_lang)
                ):
                    by_intent_lex[intent] = (entry, scores.get(intent, 0.0), adj)
            items_lex = [
                {
                    "intent": intent,
                    "group": entry.group,
                    "question": entry.raw,
                    "lang": entry.lang,
                    "score": self._effective_score(sig, scores[intent]),
                    "source": entry.source,
                }
                for intent, (entry, _sc, _adj) in by_intent_lex.items()
            ]
            best_lex: dict[str, dict[str, Any]] = {}
            for item in items_lex:
                grp = str(item["group"])
                prev = best_lex.get(grp)
                if prev is None or float(item["score"]) > float(prev["score"]):
                    best_lex[grp] = item
            return sorted(best_lex.values(), key=lambda item: (-float(item["score"]), item["lang"] != preferred_lang))
        scores = sig["scores"]
        live_intents = {e.intent for e in entries}
        nq = max(1, int(sig.get("content_n") or 1))
        by_intent: dict[str, tuple[_QuestionEntry, float]] = {}
        for entry in entries:
            intent = entry.intent
            sc = scores.get(intent, 0.0)
            if sc < cutoff or intent not in live_intents:
                continue
            evec = self._entry_emb(entry)
            if evec is None:
                continue
            # Length-density discount: an entry far longer than the query is a more
            # specific question, so a fragment should suggest the closest-shortest
            # wording, not the longest matching one.
            cos = float(np.dot(evec, vec))
            ne = len(_content_words(entry.raw))
            adj = cos * min(1.0, nq / max(1, ne))
            cur = by_intent.get(intent)
            if cur is None:
                by_intent[intent] = (entry, adj)
            else:
                c_entry, c_adj = cur
                if adj > c_adj + 1e-4 or (abs(adj - c_adj) <= 1e-4 and entry.lang == preferred_lang):
                    by_intent[intent] = (entry, adj)

        items: list[dict[str, Any]] = []
        for intent, (entry, _cos) in by_intent.items():
            items.append({
                "intent": intent,
                "group": entry.group,
                "question": entry.raw,
                "lang": entry.lang,
                "score": self._effective_score(sig, scores[intent]),
                "source": entry.source,
            })

        best_by_group: dict[str, dict[str, Any]] = {}
        for item in items:
            grp = str(item["group"])
            prev = best_by_group.get(grp)
            if prev is None or float(item["score"]) > float(prev["score"]):
                best_by_group[grp] = item
        return sorted(
            best_by_group.values(),
            key=lambda item: (-float(item["score"]), item["lang"] != preferred_lang),
        )


    def _maybe_reload(self) -> None:
        # Dataset-mode bots source knowledge from the encrypted bundle payload,
        # not from the JSON files — their reloads follow the bin path below.
        need_kb = False
        if not self._dataset_mode:
            try:
                current_mtime = self.knowledge_path.stat().st_mtime
                if self._mtime is None or current_mtime != self._mtime:
                    need_kb = True
            except OSError:
                pass
        if need_kb:
            self.reload_knowledge()
            return
        with self._lock:
            need_cat = False
            need_bin = False
            if not self._dataset_mode and self.catalog_path is not None:
                try:
                    if self.catalog_path.exists():
                        cat_mtime = self.catalog_path.stat().st_mtime
                        if self._catalog_mtime is None or cat_mtime != self._catalog_mtime:
                            need_cat = True
                    elif self._catalog_mtime is not None:
                        need_cat = True
                except OSError:
                    pass
            if self.bin_path is not None:
                try:
                    if self.bin_path.exists():
                        bin_mtime = self.bin_path.stat().st_mtime
                        if self._bin_mtime is None or bin_mtime != self._bin_mtime:
                            need_bin = True
                except OSError:
                    pass
            if need_cat:
                self._load_catalog_locked()
                self._refresh_jev_router_locked()
            elif need_bin:
                self._refresh_jev_router_locked()


    def rank_groups(
        self,
        text: str,
        preferred_lang: str | None = None,
    ) -> list[dict[str, Any]]:
        """Rank bot_knowledge question groups by neural score (one winner per group)."""
        self._maybe_reload()
        with self._lock:
            if not self._questions:
                self.reload_knowledge()
            sig = self._classify_locked(text)
            cutoff = self.suggestion_min_threshold if sig["scores"] else 0.0
            return self._rank_entries(self._questions, sig, preferred_lang, cutoff)


    def rank_catalog(
        self,
        text: str,
        preferred_lang: str | None = None,
    ) -> list[dict[str, Any]]:
        """Rank manual_catalog topics by neural score (one winner per group)."""
        self._maybe_reload()
        with self._lock:
            if not self._catalog_questions:
                return []
            sig = self._classify_locked(text)
            cutoff = self.suggestion_min_threshold if sig["scores"] else 0.0
            return self._rank_entries(self._catalog_questions, sig, preferred_lang, cutoff)


    def predict_intent(self, text: str) -> tuple[str, float]:
        """Classify user text into (best_intent_name, calibrated confidence)."""
        self._maybe_reload()
        entities = self.extract_entities(text)
        lang = detect_message_language(text, default_lang="fr")
        frame = dialogue_planner.parse_semantic_frame(text, entities, lang)
        with self._lock:
            sig = self._classify_locked(text)
            if not sig["scores"]:
                cal_scores, ungate = self._apply_health_routing_calibration(text, sig, {}, frame, entities)
                if not cal_scores:
                    return "fallback", 0.0
                best = max(cal_scores, key=cal_scores.get)
                return best, cal_scores[best]
            cal_scores, ungate = self._apply_health_routing_calibration(text, sig, sig["scores"], frame, entities)
            cap = self._short_cap({**sig, "scores": cal_scores}, max(cal_scores, key=cal_scores.get), entities)
            scores = (
                {k: min(v, cap) for k, v in cal_scores.items()} if cap is not None else cal_scores
            )
            valid = set(self._intents_by_name)
            best, best_sc = "fallback", 0.0
            for cls, sc in scores.items():
                if cls not in valid:
                    continue
                if dialogue_planner.is_intent_vetoed(cls, frame, entities):
                    continue
                if sc > best_sc:
                    best, best_sc = cls, sc
            router = self._jev_router
            if sig["ood_gated"] and not ungate:
                ood_cap = router.ood_fallback_conf_cap if router is not None else 0.19
                return "fallback", min(best_sc, ood_cap)
            return best, best_sc
