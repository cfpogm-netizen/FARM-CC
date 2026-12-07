"""DeveloperMixin — Phase 4 — Developer Studio.

Extrait de ``webui/api.py`` (comportement inchangé) ; helpers de niveau
module importés depuis ``_core``.
"""
from __future__ import annotations

from ._core import L, Path, expose, farm_bot, json, log, re


class DeveloperMixin:
    """Phase 4 — Developer Studio."""
    # ======================================================= Phase 4: Developer Studio
    def _dataset_root(self):
        from pathlib import Path
        return Path(__file__).resolve().parent.parent.parent / "asstant" / "dataset"

    def _is_dev_unlocked(self) -> bool:
        cfg = self._cfg()
        return bool(self._dev_unlocked or int(cfg.get("dev_mode_enabled", 0) or 0))

    def _require_dev_access(self) -> None:
        if not self._is_dev_unlocked():
            raise ValueError("Mode Développeur verrouillé : saisissez le code PIN développeur.")

    @staticmethod
    def _read_json_file(path, default=None):
        if not path.is_file():
            return {} if default is None else default
        with path.open("r", encoding="utf-8") as fh:
            return json.load(fh)

    @staticmethod
    def _write_json_file(path, data) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(path.suffix + ".tmp")
        with tmp.open("w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False, indent=2)
            fh.write("\n")
        tmp.replace(path)

    @expose
    def dev_status(self) -> dict:
        ds = self._dataset_root()
        return {
            "unlocked": self._is_dev_unlocked(),
            "dev_mode_enabled": bool(int(self._cfg().get("dev_mode_enabled", 0) or 0)),
            "dataset_present": ds.is_dir(),
        }

    @expose
    def dev_unlock(self, pin: str = "", persist: bool = True) -> dict:
        cfg = self._cfg()
        expected = str(cfg.get("dev_mode_pin") or "2026").strip()
        if str(pin or "").strip() != expected:
            raise ValueError("Code PIN développeur incorrect.")
        self._dev_unlocked = True
        if persist:
            self.db.set_setting("dev_mode_enabled", 1)
        return self.dev_status()

    @expose
    def dev_lock(self) -> dict:
        self._dev_unlocked = False
        self.db.set_setting("dev_mode_enabled", 0)
        return self.dev_status()

    @expose
    def dev_studio_state(self) -> dict:
        self._require_dev_access()
        ds = self._dataset_root()
        cfg = self._read_json_file(ds / "config.json", {})
        tools_dir = ds / "tools"
        benchmarks = self._read_json_file(tools_dir / "science_benchmarks.json", {})
        interventions = self._read_json_file(tools_dir / "intervention_rules.json", {})
        heartbeat_rules = self._read_json_file(tools_dir / "heartbeat_rules.json", {})

        # Collect tool intents
        intents_by_id: dict[str, dict] = {}
        tool_files: dict[str, str] = {}
        if tools_dir.is_dir():
            for tf in sorted(tools_dir.glob("*.json")):
                if tf.name in {"science_benchmarks.json", "intervention_rules.json", "heartbeat_rules.json"}:
                    continue
                doc = self._read_json_file(tf, {})
                for item in doc.get("intents") or []:
                    iid = str(item.get("intent_id") or "").strip()
                    if iid:
                        intents_by_id[iid] = dict(item)
                        tool_files[iid] = tf.name

        # Collect knowledge cards + training phrases + responds across FR/AR/EN
        langs = ("french", "arabic", "english")
        cards_by_id: dict[str, dict] = {}
        training_by_lang: dict[str, dict] = {}
        responds_by_lang: dict[str, dict] = {}
        for lg in langs:
            tdoc = self._read_json_file(ds / lg / "training.json", {})
            training_by_lang[lg] = dict(tdoc.get("intents") or {})
            r_map: dict[str, dict] = {}
            rdir = ds / lg / "responds"
            if rdir.is_dir():
                for rf in sorted(rdir.glob("*.json")):
                    rdoc = self._read_json_file(rf, {})
                    for iid, entry in (rdoc.get("intents") or {}).items():
                        r_map[iid] = {**dict(entry), "_file": rf.name}
            responds_by_lang[lg] = r_map
            kdir = ds / lg / "knowledge"
            if kdir.is_dir():
                for kf in sorted(kdir.glob("*.json")):
                    kdoc = self._read_json_file(kf, {})
                    for card in kdoc.get("cards") or []:
                        cid = str(card.get("card_id") or "").strip()
                        if not cid:
                            continue
                        slot = cards_by_id.setdefault(cid, {
                            "card_id": cid,
                            "topic_id": card.get("topic_id") or cid,
                            "category": card.get("category") or kf.stem,
                            "file": kf.name,
                            "locales": {},
                        })
                        slot["locales"][lg] = dict(card)

        intent_entries = []
        for iid, spec in sorted(intents_by_id.items()):
            intent_entries.append({
                "intent_id": iid,
                "file": tool_files.get(iid, "static.json"),
                "type": spec.get("type", "action"),
                "group": spec.get("group", iid),
                "action_id": spec.get("action_id", ""),
                "nav_target": spec.get("nav_target", ""),
                "report_template": spec.get("report_template", ""),
                "training": {lg: list(training_by_lang[lg].get(iid) or []) for lg in langs},
                "responds": {lg: responds_by_lang[lg].get(iid) or {} for lg in langs},
            })

        bot = farm_bot.get_default_assistant()
        return {
            "config": cfg,
            "active_languages": list(cfg.get("active_languages") or ["french", "arabic"]),
            "disabled_languages": list(cfg.get("disabled_languages") or ["english"]),
            "synonyms": dict(cfg.get("synonyms") or {}),
            "actions": sorted(bot.action_registry.keys()),
            "knowledge_categories": [
                "nutrition_rationing", "milk_quality", "cattle_management",
                "farm_economics", "algeria_dairy_system",
            ],
            "knowledge_cards": list(cards_by_id.values()),
            "intent_entries": intent_entries,
            "intervention_rules": interventions,
            "heartbeat_rules": heartbeat_rules,
            "science_benchmarks": benchmarks,
            "validation": farm_bot.validate_knowledge(),
        }

    @expose
    def dev_suggest_phrases(self, title_fr: str = "", title_ar: str = "",
                            keywords: list | None = None, entry_type: str = "knowledge_card") -> dict:
        self._require_dev_access()
        tfr = str(title_fr or "").strip()
        tar = str(title_ar or "").strip()
        kws = [str(k).strip() for k in (keywords or []) if str(k).strip()]
        kw_fr = next((k for k in kws if not re.search(r"[\u0600-\u06FF]", k)), "")
        kw_ar = next((k for k in kws if re.search(r"[\u0600-\u06FF]", k)), "")
        fr_list: list[str] = []
        ar_list: list[str] = []
        if tfr:
            core = tfr.lower()
            fr_list.extend([
                tfr,
                f"comment gérer {core}",
                f"conseil scientifique sur {core}",
                f"explique {core}",
                f"quelles normes pour {core}",
            ])
        if kw_fr:
            fr_list.append(f"recommandations {kw_fr}")
        if tar:
            ar_list.extend([
                tar,
                f"كيف أتعامل مع {tar}",
                f"نصائح علمية حول {tar}",
                f"اشرح لي {tar}",
                f"ما هي معايير {tar}",
            ])
        if kw_ar:
            ar_list.append(f"إرشادات {kw_ar}")
        return {
            "fr": list(dict.fromkeys(x for x in fr_list if x)),
            "ar": list(dict.fromkeys(x for x in ar_list if x)),
        }

    @expose
    def dev_save_knowledge_entry(self, payload: dict) -> dict:
        self._require_dev_access()
        p = dict(payload or {})
        ds = self._dataset_root()
        entry_type = str(p.get("entry_type") or "knowledge_card")

        # Optional synonyms update in config.json
        if isinstance(p.get("synonyms"), dict):
            cfg = self._read_json_file(ds / "config.json", {})
            syns = dict(cfg.get("synonyms") or {})
            for k, v in p["synonyms"].items():
                kk, vv = str(k or "").strip(), str(v or "").strip()
                if kk and vv:
                    syns[kk] = vv
                elif kk and kk in syns and not vv:
                    del syns[kk]
            cfg["synonyms"] = syns
            self._write_json_file(ds / "config.json", cfg)

        if entry_type == "knowledge_card":
            cid = re.sub(r"[^a-zA-Z0-9_-]+", "_", str(p.get("card_id") or "").strip()).strip("_")
            if not cid:
                raise ValueError("L'identifiant de fiche (card_id) est obligatoire.")
            cat = str(p.get("category") or "cattle_management").strip()
            topic_id = str(p.get("topic_id") or cid).strip()
            locales = p.get("locales") or {}
            for lg in ("french", "arabic", "english"):
                loc = dict(locales.get(lg) or {})
                if lg in ("french", "arabic"):
                    for req in ("title", "scientific_principle", "practical_advice"):
                        if not str(loc.get(req) or "").strip():
                            raise ValueError(f"[{lg}] Champ obligatoire manquant : {req}")
                elif not str(loc.get("title") or "").strip():
                    loc = dict(locales.get("french") or locales.get("arabic") or {})
                    if not str(loc.get("title") or "").strip():
                        continue
                kpath = ds / lg / "knowledge" / f"{cat}.json"
                kdoc = self._read_json_file(kpath, {"language": lg, "category": cat, "cards": []})
                cards = [c for c in (kdoc.get("cards") or []) if str(c.get("card_id") or "") != cid]
                kws = loc.get("keywords") or []
                if isinstance(kws, str):
                    kws = [x.strip() for x in kws.split(",") if x.strip()]
                cards.append({
                    "card_id": cid,
                    "topic_id": topic_id,
                    "category": cat,
                    "title": str(loc.get("title") or "").strip(),
                    "keywords": kws,
                    "scientific_principle": str(loc.get("scientific_principle") or "").strip(),
                    "practical_advice": str(loc.get("practical_advice") or "").strip(),
                    "algeria_context": str(loc.get("algeria_context") or "").strip(),
                    "source_reference": str(loc.get("source_reference") or "INRAE / FAO / ITElv").strip(),
                })
                kdoc["cards"] = cards
                self._write_json_file(kpath, kdoc)
            # Also allow adding training phrases to science_advisory
            extra_train = p.get("training") or {}
            for lg in ("french", "arabic", "english"):
                phrases = [str(x).strip() for x in (extra_train.get(lg) or []) if str(x).strip()]
                if phrases:
                    tpath = ds / lg / "training.json"
                    tdoc = self._read_json_file(tpath, {"language": lg, "intents": {}})
                    intents = dict(tdoc.get("intents") or {})
                    cur_p = list(intents.get("science_advisory") or [])
                    intents["science_advisory"] = list(dict.fromkeys(cur_p + phrases))
                    tdoc["intents"] = intents
                    self._write_json_file(tpath, tdoc)
        else:
            iid = re.sub(r"[^a-zA-Z0-9_]+", "_", str(p.get("intent_id") or "").strip()).strip("_")
            if not iid:
                raise ValueError("L'identifiant d'intention (intent_id) est obligatoire.")
            is_guide = entry_type == "manual_guide"
            tfile = str(p.get("tool_file") or ("manual_guides.json" if is_guide else "custom_intents.json"))
            tpath = ds / "tools" / tfile
            tdoc = self._read_json_file(tpath, {"intents": []})
            spec = {
                "intent_id": iid,
                "type": "manual_guide" if is_guide else str(p.get("intent_type") or "action"),
                "group": str(p.get("group") or iid),
            }
            if is_guide:
                spec["action_id"] = "manual_guide"
                spec["nav_target"] = str(p.get("nav_target") or "#/dashboard")
            else:
                aid = str(p.get("action_id") or "").strip()
                if aid and aid not in farm_bot.farm_actions.ACTION_REGISTRY:
                    raise ValueError(f"Action inconnue : {aid}")
                spec["action_id"] = aid
                if spec["type"] == "report" and p.get("report_template"):
                    spec["report_template"] = str(p.get("report_template")).strip()
            intents_list = [x for x in (tdoc.get("intents") or []) if str(x.get("intent_id") or "") != iid]
            intents_list.append(spec)
            tdoc["intents"] = intents_list
            self._write_json_file(tpath, tdoc)

            rfile = Path(tfile).name
            train_map = p.get("training") or {}
            resp_map = p.get("responds") or {}
            for lg in ("french", "arabic", "english"):
                phrases = [str(x).strip() for x in (train_map.get(lg) or []) if str(x).strip()]
                if lg in ("french", "arabic") and not phrases:
                    raise ValueError(f"[{lg}] Au moins une phrase d'entraînement est requise.")
                if lg == "english" and not phrases:
                    phrases = [str(x).strip() for x in (train_map.get("french") or train_map.get("arabic") or []) if str(x).strip()]
                if phrases:
                    tr_path = ds / lg / "training.json"
                    tr_doc = self._read_json_file(tr_path, {"language": lg, "intents": {}})
                    tr_intents = dict(tr_doc.get("intents") or {})
                    tr_intents[iid] = list(dict.fromkeys(phrases))
                    tr_doc["intents"] = tr_intents
                    self._write_json_file(tr_path, tr_doc)
                r_entry = dict(resp_map.get(lg) or {})
                if r_entry:
                    rp_path = ds / lg / "responds" / rfile
                    rp_doc = self._read_json_file(rp_path, {"language": lg, "intents": {}, "group_labels": {}})
                    rp_intents = dict(rp_doc.get("intents") or {})
                    rp_intents[iid] = {k: v for k, v in r_entry.items() if k != "_file"}
                    rp_doc["intents"] = rp_intents
                    self._write_json_file(rp_path, rp_doc)

        return {"saved": True, "validation": farm_bot.validate_knowledge()}

    @expose
    def dev_delete_knowledge_entry(self, entry_type: str, entry_id: str, category: str = "") -> dict:
        self._require_dev_access()
        ds = self._dataset_root()
        eid = str(entry_id or "").strip()
        if entry_type == "knowledge_card":
            for lg in ("french", "arabic", "english"):
                kdir = ds / lg / "knowledge"
                if not kdir.is_dir():
                    continue
                for kf in sorted(kdir.glob("*.json")):
                    if category and kf.stem != category:
                        continue
                    kdoc = self._read_json_file(kf, {})
                    orig = list(kdoc.get("cards") or [])
                    filtered = [c for c in orig if str(c.get("card_id") or "") != eid]
                    if len(filtered) != len(orig):
                        kdoc["cards"] = filtered
                        self._write_json_file(kf, kdoc)
        else:
            tdir = ds / "tools"
            if tdir.is_dir():
                for tf in sorted(tdir.glob("*.json")):
                    if tf.name in {"science_benchmarks.json", "intervention_rules.json", "heartbeat_rules.json"}:
                        continue
                    tdoc = self._read_json_file(tf, {})
                    orig = list(tdoc.get("intents") or [])
                    filtered = [x for x in orig if str(x.get("intent_id") or "") != eid]
                    if len(filtered) != len(orig):
                        tdoc["intents"] = filtered
                        self._write_json_file(tf, tdoc)
            for lg in ("french", "arabic", "english"):
                tr_path = ds / lg / "training.json"
                if tr_path.is_file():
                    tr_doc = self._read_json_file(tr_path, {})
                    intents = dict(tr_doc.get("intents") or {})
                    if eid in intents:
                        del intents[eid]
                        tr_doc["intents"] = intents
                        self._write_json_file(tr_path, tr_doc)
        return {"deleted": True, "validation": farm_bot.validate_knowledge()}

    @expose
    def dev_save_intervention_rule(self, rule: dict) -> dict:
        self._require_dev_access()
        ds = self._dataset_root()
        r = dict(rule or {})
        rid = re.sub(r"[^a-zA-Z0-9_-]+", "_", str(r.get("id") or "").strip()).strip("_")
        if not rid:
            raise ValueError("L'identifiant de règle (id) est obligatoire.")
        if not str(r.get("prompt_fr") or "").strip() or not str(r.get("prompt_ar") or "").strip():
            raise ValueError("Les messages d'intervention FR et AR sont obligatoires.")
        aid = str(r.get("action_id") or "").strip()
        if aid and aid not in farm_bot.farm_actions.ACTION_REGISTRY:
            raise ValueError(f"Action inconnue : {aid}")
        r["id"] = rid
        r["enabled"] = bool(r.get("enabled", True))
        path = ds / "tools" / "intervention_rules.json"
        doc = self._read_json_file(path, {
            "version": "1.0",
            "trigger_points": ["milk_save", "ration_edit", "expense_save", "health_log", "dashboard_load"],
            "modes": ["silent_audit", "inline_banner", "chat_prompt"],
            "rules": [],
        })
        rules = [x for x in (doc.get("rules") or []) if str(x.get("id") or "") != rid]
        rules.append(r)
        doc["rules"] = rules
        self._write_json_file(path, doc)
        return {"saved": True, "rules": rules, "validation": farm_bot.validate_knowledge()}

    @expose
    def dev_delete_intervention_rule(self, rule_id: str) -> dict:
        self._require_dev_access()
        ds = self._dataset_root()
        path = ds / "tools" / "intervention_rules.json"
        doc = self._read_json_file(path, {"rules": []})
        doc["rules"] = [x for x in (doc.get("rules") or []) if str(x.get("id") or "") != str(rule_id)]
        self._write_json_file(path, doc)
        return {"deleted": True, "rules": doc["rules"]}

    @expose
    def dev_save_heartbeat_rule(self, rule: dict) -> dict:
        self._require_dev_access()
        ds = self._dataset_root()
        r = dict(rule or {})
        rid = re.sub(r"[^a-zA-Z0-9_-]+", "_", str(r.get("id") or "").strip()).strip("_")
        if not rid:
            raise ValueError("L'identifiant de règle Heartbeat (id) est obligatoire.")
        for req in ("title_fr", "title_ar", "body_fr", "body_ar"):
            if not str(r.get(req) or "").strip():
                raise ValueError(f"Champ obligatoire manquant : {req}")
        ph_fr = set(re.findall(r"\{([a-zA-Z0-9_]+)\}", str(r["body_fr"])))
        ph_ar = set(re.findall(r"\{([a-zA-Z0-9_]+)\}", str(r["body_ar"])))
        if ph_fr != ph_ar:
            raise ValueError(f"Variables {{...}} incohérentes entre FR {sorted(ph_fr)} et AR {sorted(ph_ar)}")
        r["id"] = rid
        r["enabled"] = bool(r.get("enabled", True))
        r["threshold"] = float(r.get("threshold") or 0.0)
        r["cooldown_hours"] = float(r.get("cooldown_hours") if r.get("cooldown_hours") not in (None, "") else 24.0)
        path = ds / "tools" / "heartbeat_rules.json"
        doc = self._read_json_file(path, {"version": "1.0", "cooldown_hours": 24, "worsening_delta_pct": 10.0, "rules": []})
        rules = [x for x in (doc.get("rules") or []) if str(x.get("id") or "") != rid]
        rules.append(r)
        doc["rules"] = rules
        self._write_json_file(path, doc)
        return {"saved": True, "rules": rules, "validation": farm_bot.validate_knowledge()}

    @expose
    def dev_delete_heartbeat_rule(self, rule_id: str) -> dict:
        self._require_dev_access()
        ds = self._dataset_root()
        path = ds / "tools" / "heartbeat_rules.json"
        doc = self._read_json_file(path, {"rules": []})
        doc["rules"] = [x for x in (doc.get("rules") or []) if str(x.get("id") or "") != str(rule_id)]
        self._write_json_file(path, doc)
        return {"deleted": True, "rules": doc["rules"]}

    @expose
    def dev_test_query(self, query: str = "", lang: str | None = None) -> dict:
        self._require_dev_access()
        q = str(query or "").strip()
        if not q:
            raise ValueError("Saisissez une phrase à tester.")
        bot = farm_bot.get_default_assistant()
        bot._maybe_reload()
        eff_lang = lang if lang in ("fr", "ar", "en") else self._cfg().get("language", "fr")
        with bot._lock:
            diag = bot._classify_locked(q)
        top_matches = []
        for name, score in sorted((diag.get("scores") or {}).items(), key=lambda x: -x[1])[:5]:
            top_matches.append({
                "intent": name,
                "score": round(float(score), 4),
                "prob": round(float((diag.get("class_probs") or {}).get(name, 0.0)), 4),
                "proto": round(float((diag.get("proto_sims") or {}).get(name, 0.0)), 4),
            })
        response = bot.ask(q, context={"db": self.db, "today": self.today, "lang": eff_lang})
        return {
            "query": q,
            "lang": eff_lang,
            "confidence": round(float(response.get("confidence") or 0.0), 4),
            "p_ood": round(float(diag.get("p_ood") or 0.0), 4),
            "max_proto": round(float(diag.get("max_proto") or 0.0), 4),
            "top_matches": top_matches,
            "response": response,
        }

    @expose
    def dev_simulate_trigger(self, metrics: dict | None = None, lang: str = "fr",
                             breed: str | None = None, trigger_point: str | None = None) -> dict:
        self._require_dev_access()
        m = dict(metrics or {})
        eff_lang = "ar" if lang == "ar" else "fr"
        sim = self.heartbeat.simulate_rules(m, lang=eff_lang, breed=breed, trigger_point=trigger_point)
        # Also synthesize a non-persisted audit preview card if farm figures provided
        preview_report = ""
        if sim["heartbeat_alerts"]:
            lines = [f"### {'معاينة تقرير التدقيق' if eff_lang == 'ar' else 'Aperçu du rapport d’audit'}"]
            for al in sim["heartbeat_alerts"]:
                lines.append(f"- **{al['title']}** ({al['severity']}) : {al['body']}")
            preview_report = "\n".join(lines)
        return {
            **sim,
            "preview_report_markdown": preview_report,
        }

    @expose
    def dev_validate_dataset(self) -> dict:
        self._require_dev_access()
        return farm_bot.validate_knowledge()

    @expose
    def dev_build_and_reload(self) -> dict:
        self._require_dev_access()
        val = farm_bot.validate_knowledge()
        if not val.get("valid"):
            return {"ok": False, "validation": val, "log": "Validation échouée — corrigez les erreurs avant compilation."}
        from pathlib import Path
        import sys
        root = Path(__file__).resolve().parent.parent.parent
        if str(root) not in sys.path:
            sys.path.insert(0, str(root))
        from scripts import build_jev_router as bj
        logs: list[str] = []
        # Release memmap views held by any live assistant before replacing the
        # bundle (Windows otherwise raises WinError 5 / 1224).
        farm_bot.detach_all_router_mmaps()
        res = bj.rebuild_bundle_offline(progress_cb=lambda msg: logs.append(str(msg)))
        reload_res = farm_bot.reload_knowledge()
        farm_bot.reattach_all_router_mmaps()
        # Verify zero plaintext leak inside assistant.bin
        bin_bytes = farm_bot.DEFAULT_BIN_PATH.read_bytes()
        plaintext_leak = b'"scientific_principle"' in bin_bytes
        return {
            "ok": bool(res.get("encrypted")) and not plaintext_leak,
            "build": res,
            "reload": reload_res,
            "validation": farm_bot.validate_knowledge(),
            "plaintext_leak": plaintext_leak,
            "log": "\n".join(logs),
        }

