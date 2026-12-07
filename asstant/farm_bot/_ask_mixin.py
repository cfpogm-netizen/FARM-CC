"""Public ask() entry point, card matrix and the main dispatch pipeline."""
from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from ._common import (
    CATALOG_LEAD_MARGIN,
    _HAS_NUMPY,
    _STOPWORDS,
    _has_lexical_overlap,
    detect_message_language,
    dialogue_planner,
    farm_query_engine,
    normalize_for_nlu,
    np,
    slot_extractor,
)

class _AskMixin:
    def _ensure_card_matrix_locked(self) -> Any:
        if self._card_emb_matrix is not None:
            return self._card_emb_matrix
        if not _HAS_NUMPY or not self._knowledge_cards or self._jev_router is None:
            return None
        vecs = []
        for card in self._knowledge_cards:
            parts = [
                str(card.get("title") or ""),
                " ".join(str(k) for k in (card.get("keywords") or [])),
                str(card.get("scientific_principle") or ""),
                str(card.get("practical_advice") or ""),
                str(card.get("algeria_context") or ""),
            ]
            vecs.append(self._jev_router.embed_query(" ".join(parts)))
        self._card_emb_matrix = np.vstack(vecs).astype(np.float32)
        return self._card_emb_matrix


    def semantic_card_search(self, text: str, lang: str, top_k: int = 3) -> list[tuple[dict[str, Any], float]]:
        """Rank compiled scientific advisory cards using Potion-128M cosine + keyword hits."""
        cards = self._knowledge_cards
        if not cards:
            return []
        msg_norm = normalize_for_nlu(text)
        msg_tokens = {t for t in msg_norm.split() if len(t) >= 3 and t not in _STOPWORDS}

        cos_scores: list[float] = [0.0] * len(cards)
        mat = self._ensure_card_matrix_locked()
        if _HAS_NUMPY and mat is not None and self._jev_router is not None and len(mat) == len(cards):
            q_vec = self._jev_router.embed_query(text)
            dots = mat @ q_vec
            cos_scores = [float(x) for x in dots]

        scored: list[tuple[dict[str, Any], float]] = []
        for idx, card in enumerate(cards):
            sim = cos_scores[idx]
            if str(card.get("lang") or "") == lang:
                sim += 0.08
            kw_bonus = 0.0
            for kw in card.get("keywords") or []:
                kw_norm = normalize_for_nlu(str(kw))
                if kw_norm and kw_norm in msg_norm:
                    kw_bonus += 0.04
            title_norm = normalize_for_nlu(str(card.get("title") or ""))
            for tok in title_norm.split():
                if len(tok) >= 4 and tok in msg_tokens:
                    kw_bonus += 0.02
            sim += min(0.14, kw_bonus)
            scored.append((card, min(0.99, sim)))
        scored.sort(key=lambda item: (-item[1], str(item[0].get("lang") or "") != lang))
        return scored[:max(1, top_k)]


    def ask(self, user_message: str, context: dict[str, Any] | None = None) -> dict[str, Any]:
        """Route user message through the Jev decision engine's three confidence bands."""
        ctx = dict(context or {})
        result = self._ask_core(user_message, ctx)
        session_id = str(ctx.get("session_id") or "default")
        result["reply"] = self._strip_prompt_echo(result.get("reply", ""), user_message)
        self._remember_turn(session_id, user_message, result)
        if str(ctx.get("client_type") or "desktop").lower() == "mobile":
            try:
                from asstant import mobile_adapter
            except ImportError:  # standalone mode (``asstant/`` on sys.path)
                import mobile_adapter
            lang = str((result.get("data") or {}).get("lang") or ctx.get("lang") or "fr")
            result = mobile_adapter.adapt_assistant_response(
                result,
                action_id=str(result.get("action") or ""),
                context=ctx,
                lang=lang,
            )
        return result


    def _ask_core(self, user_message: str, context: dict[str, Any] | None = None) -> dict[str, Any]:
        self._maybe_reload()
        ctx = dict(context or {})
        cfg = self._knowledge.get("config") or {}
        default_lang = str(ctx.get("lang") or "fr")
        lang = detect_message_language(user_message, default_lang=default_lang)
        ctx["lang"] = lang
        polarity = self._polarity_kind(user_message)
        if polarity is not None and isinstance(ctx.get("pending"), dict):
            ctx["confirmed"] = polarity == "yes"
            ctx["cancelled"] = polarity == "no"
        ctx.setdefault("message", user_message)
        ctx.setdefault("setting_aliases", cfg.get("setting_aliases") or {})
        ctx.setdefault("nav_targets", cfg.get("nav_targets") or {})
        ctx.setdefault("app_profile", cfg.get("app_profile") or {})
        ctx.setdefault("benchmarks", self._benchmarks)
        ctx.setdefault("knowledge_cards", self._knowledge_cards)

        pending = ctx.get("pending")
        if isinstance(pending, dict) and (ctx.get("confirmed") or ctx.get("cancelled")):
            intent_meta = self._intents_by_name.get("update_setting") or {}
            action_id = intent_meta.get("action_id", "update_setting")
            handler = self.action_registry.get(action_id)
            if handler:
                reply, data = handler({}, intent_meta, ctx)
                return {
                    "reply": reply,
                    "action": action_id,
                    "data": data,
                    "confidence": 1.0,
                }

        enabled = ctx.get("enabled")
        if enabled is None and ctx.get("db") is not None:
            try:
                enabled = bool(int(ctx["db"].settings().get("assistant_enabled", 1) or 0))
            except Exception:
                enabled = True
        if enabled is False:
            dis_map = cfg.get("disabled") or {}
            reply = str(dis_map.get(lang) or dis_map.get("fr") or dis_map.get("en") or "")
            return {"reply": reply, "action": "disabled", "data": {"disabled": True}, "confidence": 0.0}

        session_id = str(ctx.get("session_id") or "default")
        if polarity is not None:
            return self._polarity_reply(polarity, session_id, lang, ctx)
        ref_today = ctx.get("today") if isinstance(ctx.get("today"), date) else None
        entities = self.extract_entities(user_message, today=ref_today)
        self._resolve_followup_entities(user_message, entities, session_id)
        frame = dialogue_planner.parse_semantic_frame(user_message, entities, lang)
        slots = slot_extractor.extract_slots(user_message, entities=entities, today=ref_today, lang=lang)

        followup = self._followup_reply(user_message, entities, session_id, lang, ctx)
        if followup is not None:
            return followup

        try:
            from asstant import custom_training as _custom_training
        except ImportError:  # standalone mode (``asstant/`` on sys.path)
            import custom_training as _custom_training
        trained_hit = _custom_training.match_and_execute(
            ctx.get("db"),
            user_message,
            today=ref_today,
            ui_lang=lang,
        )
        if trained_hit is not None:
            return trained_hit

        with self._lock:
            mem_snapshot = dict(self._session_memory.get(session_id) or {})
            session_state = dict(self._session_entities.get(session_id) or {})

        mem_hit = dialogue_planner.resolve_from_memory(
            user_message,
            frame,
            mem_snapshot,
            entities=entities,
            lang=lang,
            db=ctx.get("db"),
            today=ref_today,
        )
        if mem_hit is not None:
            return mem_hit

        ctx_slots = dialogue_planner.resolve_conversational_context(
            slots,
            session_state,
            mem_snapshot,
            text=user_message,
            today=ref_today,
            lang=lang,
        )
        if ctx_slots is not None and ctx.get("db") is not None:
            ctx_hit = farm_query_engine.execute_query(
                ctx_slots,
                db=ctx.get("db"),
                today=ref_today,
                lang=lang,
            )
            if ctx_hit is not None:
                ctx_hit["data"]["resolved_from_memory"] = True
                return ctx_hit

        comp_hit = dialogue_planner.execute_compositional_query(
            user_message,
            frame,
            entities=entities,
            lang=lang,
            db=ctx.get("db"),
            today=ref_today,
        )
        if comp_hit is not None:
            return comp_hit

        # Ambiguous format/domain without a subject ("المخطط", "un rapport",
        # "chart", "مريض", "alerte") gets a clickable clarification instead of
        # a low-confidence did_you_mean suggestion.
        clarification = dialogue_planner.build_format_clarification(user_message, lang)
        if clarification is not None:
            return clarification

        if slots.get("prefer_query_engine") and ctx.get("db") is not None:
            eng_hit = farm_query_engine.execute_query(
                slots,
                db=ctx.get("db"),
                today=ref_today,
                lang=lang,
            )
            if eng_hit is not None:
                return eng_hit

        with self._lock:
            sig = self._classify_locked(user_message)
            cal_scores, ungate_health = self._apply_health_routing_calibration(
                user_message, sig, sig["scores"], frame, entities
            )
            # Semantic guardrails block clearly incompatible classes before ranking
            filtered_raw = {
                cls: sc
                for cls, sc in cal_scores.items()
                if not dialogue_planner.is_intent_vetoed(cls, frame, entities)
            }
            raw_top_cls = max(filtered_raw, key=filtered_raw.get) if filtered_raw else None
            short_cap = self._short_cap({**sig, "scores": cal_scores}, raw_top_cls, entities)
            if short_cap is not None:
                capped_scores = {k: min(v, short_cap) for k, v in filtered_raw.items()}
            else:
                capped_scores = filtered_raw
            effective_ood = bool(sig["ood_gated"] and not ungate_health)
            sig = {**sig, "scores": capped_scores, "ood_gated": effective_ood}
            scores = capped_scores
            intent_names = set(self._intents_by_name)
            topic_ids = set(self._topics_by_id)
            top_score_action = max(
                (sc for cls, sc in scores.items() if cls in intent_names),
                default=0.0,
            )
            top_score_catalog = max(
                (sc for cls, sc in scores.items() if cls in topic_ids),
                default=0.0,
            )
            top_action_intent = next(
                (cls for cls, sc in scores.items() if cls in intent_names and sc == top_score_action and top_score_action > 0.0),
                None,
            )
            top_catalog_intent = next(
                (cls for cls, sc in scores.items() if cls in topic_ids and sc == top_score_catalog and top_score_catalog > 0.0),
                None,
            )

            if sig["ood_gated"]:
                if slots.get("is_farm_query") and sig.get("content_n", 0) >= 2 and ctx.get("db") is not None:
                    eng_hit = farm_query_engine.execute_query(
                        slots,
                        db=ctx.get("db"),
                        today=ref_today,
                        lang=lang,
                    )
                    if eng_hit is not None:
                        return eng_hit
                # OOD gate: clean fallback regardless of the raw class probability.
                best = max(top_score_action, top_score_catalog)
                router = self._jev_router
                cap = router.ood_fallback_conf_cap if router is not None else 0.19
                return self._fallback_reply(lang, min(best, cap), entities, ctx)

            # Band 1: Manual Catalog guide card when a topic clearly leads.
            if (
                top_catalog_intent is not None
                and top_score_catalog >= self.confidence_threshold
                and (
                    top_score_action < self.confidence_threshold
                    or top_score_catalog > top_score_action + CATALOG_LEAD_MARGIN
                )
            ):
                topic = self._topics_by_id[top_catalog_intent]
                return self._manual_guide_reply(
                    topic, {"intent": top_catalog_intent, "score": top_score_catalog}, lang, entities
                )

            # Band 1: confident action match -> answer directly
            if (
                top_action_intent is not None
                and top_score_action >= self.confidence_threshold
                and top_action_intent in self._intents_by_name
            ):
                intent_name = str(top_action_intent)
                intent_meta = self._intents_by_name[intent_name]
                action_id = str(intent_meta.get("action_id") or intent_name)
                handler = self.action_registry.get(action_id)
                if handler is None:
                    return self._fallback_reply(lang, top_score_action, entities, ctx)

                # Report intents pull their multi-block Markdown template from the
                # compiled dataset payload (dataset.mode only; legacy JSONs have none).
                report_template = intent_meta.get("report_template")
                if report_template and self._dataset is not None:
                    ctx["report_md"] = (
                        ((self._dataset.get("reports") or {}).get(lang) or {}).get(str(report_template), "")
                    )
                if action_id == "science_advisory" and self._knowledge_cards:
                    hits = self.semantic_card_search(user_message, lang, top_k=1)
                    if hits:
                        ctx["matched_card"] = hits[0][0]
                        ctx["matched_similarity"] = hits[0][1]

                reply, data = handler(entities, intent_meta, ctx)
                out_data = dict(data or {})
                out_data.setdefault("intent", intent_name)
                out_data.setdefault("group", str(intent_meta.get("group") or intent_name))
                out_data.setdefault("entities", entities)
                out_data.setdefault("lang", lang)
                if entities.get("cow_id") or entities.get("group_id"):
                    mem = self._session_entities.setdefault(session_id, {})
                    if entities.get("cow_id"):
                        mem["cow_id"] = entities["cow_id"]
                    if entities.get("group_id"):
                        mem["group_id"] = entities["group_id"]
                return {
                    "reply": reply,
                    "action": action_id,
                    "data": out_data,
                    "confidence": round(top_score_action, 4),
                }

            # Universal Farm Query Engine fallback before medium/low suggestions for
            # multi-word farm-domain queries so novel/dialectal questions get live data.
            if slots.get("is_farm_query") and sig.get("content_n", 0) >= 2 and ctx.get("db") is not None:
                eng_hit = farm_query_engine.execute_query(
                    slots,
                    db=ctx.get("db"),
                    today=ref_today,
                    lang=lang,
                )
                if eng_hit is not None:
                    return eng_hit

            # Bands 2 & 3: did_you_mean suggestions, semantic science card rescue, or fallback.
            top_overall = max(top_score_action, top_score_catalog)
            # Keep a second distinct-group suggestion reachable for terse
            # fragments ("lait", "ration"): a retrained head can drop the only
            # catalog cross-source candidate just below the cut (0.311 vs 0.32
            # after the compare_periods corpus grew), so the factor stays low.
            cutoff = max(self.suggestion_min_threshold, top_overall * 0.53)
            if top_overall >= self.suggestion_min_threshold:
                action_ranked = self._rank_entries(self._questions, sig, lang, cutoff)
                catalog_ranked = self._rank_entries(self._catalog_questions, sig, lang, cutoff)
            else:
                action_ranked, catalog_ranked = [], []

            merged_by_group: dict[str, dict[str, Any]] = {}
            for item in action_ranked + catalog_ranked:
                grp = str(item["group"])
                prev = merged_by_group.get(grp)
                if prev is None or float(item["score"]) > float(prev["score"]):
                    merged_by_group[grp] = item
            merged = sorted(
                merged_by_group.values(),
                key=lambda item: (-float(item["score"]), item["lang"] != lang),
            )

            best_conf = float(merged[0]["score"]) if merged else top_overall
            # Band 2: suggest 1 or 2 closest questions from distinct groups.
            # Enforce lexical overlap whenever score is below confidence_threshold
            # so unrelated veterinary/manual articles are never suggested at medium/low confidence.
            if merged and best_conf >= self.suggestion_min_threshold:
                min_second = max(self.suggestion_min_threshold, best_conf * 0.53)
                chosen: list[dict[str, Any]] = [merged[0]]
                for item in merged[1:]:
                    if len(chosen) >= self.max_suggestions:
                        break
                    if float(item["score"]) >= min_second:
                        chosen.append(item)
                filtered: list[dict[str, Any]] = []
                for item in chosen:
                    score = float(item["score"])
                    overlap = _has_lexical_overlap(user_message, str(item.get("question") or ""))
                    if overlap and score >= self.suggestion_min_threshold:
                        filtered.append(item)
                if filtered:
                    return self._did_you_mean_reply(lang, filtered, entities)

            # Unified Band 2 lexical rescue when neural scores missed due to terse/typoed wording
            if not sig["ood_gated"]:
                lex_filtered = self._lexical_dym_candidates(user_message, lang, sig, frame, entities)
                if lex_filtered:
                    return self._did_you_mean_reply(lang, lex_filtered, entities)

            # Open-ended non-OOD agricultural question rescue via pre-embedded science cards
            if (
                not sig["ood_gated"]
                and not sig["short"]
                and sig.get("content_n", 0) >= 3
                and self._knowledge_cards
                and "science_advisory" in self.action_registry
            ):
                hits = self.semantic_card_search(user_message, lang, top_k=1)
                if hits and hits[0][1] >= 0.48:
                    card, sim = hits[0]
                    intent_meta = self._intents_by_name.get("science_advisory") or {
                        "intent": "science_advisory",
                        "group": "science_advisory",
                        "action_id": "science_advisory",
                        "templates": {},
                    }
                    ctx["matched_card"] = card
                    ctx["matched_similarity"] = sim
                    reply, data = self.action_registry["science_advisory"](entities, intent_meta, ctx)
                    out_data = dict(data or {})
                    out_data.setdefault("intent", "science_advisory")
                    out_data.setdefault("group", "science_advisory")
                    out_data.setdefault("entities", entities)
                    out_data.setdefault("lang", lang)
                    return {
                        "reply": reply,
                        "action": "science_advisory",
                        "data": out_data,
                        "confidence": round(max(float(best_conf), float(sim)), 4),
                    }

            if slots.get("is_farm_query") and ctx.get("db") is not None and not sig["short"]:
                eng_hit = farm_query_engine.execute_query(
                    slots,
                    db=ctx.get("db"),
                    today=ref_today,
                    lang=lang,
                )
                if eng_hit is not None:
                    return eng_hit

            # Band 3 (< 25%): return negative answer
            return self._fallback_reply(lang, best_conf, entities, ctx)
