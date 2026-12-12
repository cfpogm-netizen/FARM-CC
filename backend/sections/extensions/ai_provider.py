"""AIProviderMixin — Connecteur IA multi-fournisseurs + chat de ferme.

Porte côté serveur l'agent IA de l'app phone (OpenAI / Google Gemini /
Anthropic Claude) :

* configuration des providers (clé API, modèle, URL) — les clés sont
  **chiffrées** dans ``settings`` ; seules des valeurs masquées ou des
  drapeaux sont retournés au frontend ;
* test de connexion par fournisseur ;
* chat enrichi du collecteur de données de ferme (instantané en lecture
  seule via ``backend.agents.agent_provider``), avec boucle d'outils et provenance ;
* historique de sessions persisté en base (tables ``ai_chat_*``).

L'assistant local hors ligne (``assistant_ask``) reste le repli quand aucun
fournisseur n'est configuré : routes, base et comportement existants intacts.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone

import asstant.ai_harness as ai_harness
import asstant.ai_providers as ai
from ...api._core import expose


def _utcnow_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


#: Suggestions de chat par langue (mêmes familles de prompts que l'app phone).
AI_CHAT_SUGGESTIONS: dict[str, list[str]] = {
    "fr": [
        "Fais un point sur l'état de ma ferme",
        "Analyse mes relevés de sol et rédige un rapport dans le Bureau IA",
        "Analyse ma production laitière des 30 derniers jours",
        "Vérifie mes stocks d'aliments et leur consommation",
        "Fais-moi un résumé financier du mois",
        "Quelles vaches arrivent en fin de lactation ?",
    ],
    "ar": [
        "فعل لي نظرة شاملة على حالة المزرعة",
        "حلّل تحاليل التربة وأنشئ تقريرًا في مكتب الذكاء الاصطناعي",
        "حلّل إنتاج الحليب خلال آخر 30 يوماً",
        "تحقق من مخزون الأعلاف ومعدلات الاستهلاك",
        "لخص لي الحسابات المالية لهذا الشهر",
        "أي بقار تقترب من نهاية فترة الرضاعة؟",
    ],
    "en": [
        "Give me a snapshot of my farm",
        "Analyze soil lab readings and write a report to the AI Office",
        "Analyze my milk production over the last 30 days",
        "Check my feed stocks and consumption",
        "Summarize this month's finances for me",
        "Which cows are approaching the end of lactation?",
    ],
}


class AIProviderMixin:
    """Connecteur IA multi-fournisseurs (lecture seule sur les données de ferme)."""

    # -------------------------------------------------------- schéma (additif)
    def _ensure_ai_chat_schema(self) -> None:
        con = self.db.con
        con.execute(
            "CREATE TABLE IF NOT EXISTS ai_chat_sessions("
            "id TEXT PRIMARY KEY, title TEXT NOT NULL DEFAULT '', provider TEXT NOT NULL DEFAULT '',"
            "created_at TEXT NOT NULL, updated_at TEXT NOT NULL)")
        con.execute(
            "CREATE TABLE IF NOT EXISTS ai_chat_messages("
            "id INTEGER PRIMARY KEY AUTOINCREMENT, session_id TEXT NOT NULL,"
            "role TEXT NOT NULL, content TEXT NOT NULL, meta TEXT NOT NULL DEFAULT '',"
            "created_at TEXT NOT NULL)")
        con.execute(
            "CREATE INDEX IF NOT EXISTS idx_ai_chat_messages_session ON ai_chat_messages(session_id, id)")
        con.commit()

    def _ai_lang(self, lang: str | None) -> str:
        cfg = self._cfg()
        return lang if lang in ("fr", "ar", "en") else str(cfg.get("language") or "fr")

    # ----------------------------------------------------------- providers
    @expose
    def ai_provider_status(self) -> dict:
        cfg = self._cfg()
        providers = [ai.provider_view(self.db, p) for p in ai.PROVIDER_IDS]
        active = ai.active_provider(self.db)
        farm_data_ready = True
        try:
            from ...agents import agent_catalog
            catalog, _desc = agent_catalog.build_catalog(self.db, self, None)
            farm_data_ready = bool(catalog.get("datasets"))
        except Exception:  # noqa: BLE001 - le statut ne doit jamais planter
            farm_data_ready = False
        return {
            "active_provider": active,
            "assistant_enabled": bool(int(cfg.get("assistant_enabled", 1) or 0)),
            "providers": providers,
            "farm_data": {"datasets_discovered": farm_data_ready},
        }

    @expose
    def ai_provider_save(self, provider: str, api_key: str | None = None,
                         model: str | None = None, base_url: str | None = None,
                         activate: bool | None = None) -> dict:
        p = str(provider or "").strip().lower()
        if p not in ai.PROVIDER_CATALOG:
            raise ValueError("Fournisseur inconnu.")
        key = str(api_key or "").strip()
        if key:
            if len(key) < 8:
                raise ValueError("Clé API trop courte.")
            ai.store_api_key(self.db, p, key)
        if model is not None:
            m = str(model).strip()
            if m:
                if len(m) > 120:
                    raise ValueError("Modèle invalide.")
                self.db.set_setting(f"ai_{p}_model", m)
            else:
                self.db.set_setting(f"ai_{p}_model", "")
        if base_url is not None:
            try:
                self.db.set_setting(f"ai_{p}_base_url", ai.normalize_base_url(p, base_url))
            except ai.ProviderError:
                raise ValueError("URL de base invalide (http/https requis).")
        if activate is None:
            activate = True
        if activate:
            if ai.load_api_key(self.db, p):
                ai.set_active_provider(self.db, p)
        return self.ai_provider_status()

    @expose
    def ai_provider_test(self, provider: str) -> dict:
        p = str(provider or "").strip().lower()
        if p not in ai.PROVIDER_CATALOG:
            raise ValueError("Fournisseur inconnu.")
        if ai.load_api_key(self.db, p) is None:
            res = {"status": ai.DISCONNECTED, "reason": "missing_api_key",
                   "verified_model": "", "message": "Clé API manquante."}
        else:
            res = ai.verify_provider(self.db, p)
        self.db.set_setting(
            f"ai_test_{p}",
            json.dumps({"status": res.get("status"), "reason": res.get("reason") or "",
                        "error": res.get("message") or "", "verified_model": res.get("verified_model") or "",
                        "at": _utcnow_iso()}, ensure_ascii=False))
        return {
            "provider": p,
            "status": res.get("status"),
            "reason": res.get("reason") or "",
            "message": res.get("message") or "",
            "verified_model": res.get("verified_model") or "",
            "state": self.ai_provider_status(),
        }

    @expose
    def ai_provider_models(self, provider: str, api_key: str | None = None,
                           base_url: str | None = None) -> dict:
        p = str(provider or "").strip().lower()
        if p not in ai.PROVIDER_CATALOG:
            raise ValueError("Fournisseur inconnu.")
        return ai.list_provider_models(self.db, p, api_key=api_key, base_url=base_url)

    @expose
    def ai_provider_activate(self, provider: str | None = None) -> dict:
        p = str(provider or "").strip().lower()
        if p:
            if p not in ai.PROVIDER_CATALOG:
                raise ValueError("Fournisseur inconnu.")
            if not ai.load_api_key(self.db, p):
                raise ValueError("Configurez d'abord la clé API de ce fournisseur.")
            ai.set_active_provider(self.db, p)
        else:
            ai.set_active_provider(self.db, None)
        return self.ai_provider_status()

    @expose
    def ai_provider_disconnect(self, provider: str) -> dict:
        p = str(provider or "").strip().lower()
        if p not in ai.PROVIDER_CATALOG:
            raise ValueError("Fournisseur inconnu.")
        was_active = str(self.db.settings().get("ai_active_provider") or "").strip().lower() == p
        ai.clear_api_key(self.db, p)
        self.db.set_setting(f"ai_{p}_model", "")
        self.db.set_setting(f"ai_{p}_base_url", "")
        self.db.set_setting(f"ai_test_{p}", "")
        if was_active:
            ai.set_active_provider(self.db, None)
        return self.ai_provider_status()

    # ---------------------------------------------------------------- chat
    def _ai_session_get(self, session_id: str, provider: str, title: str = "") -> None:
        now = _utcnow_iso()
        self.db.con.execute(
            "INSERT INTO ai_chat_sessions(id, title, provider, created_at, updated_at) VALUES(?,?,?,?,?) "
            "ON CONFLICT(id) DO UPDATE SET updated_at=excluded.updated_at, title=CASE WHEN ai_chat_sessions.title='' THEN excluded.title ELSE ai_chat_sessions.title END",
            (session_id, title, provider, now, now))
        self.db.con.commit()

    def _ai_message_append(self, session_id: str, role: str, content: str, meta: dict | None = None) -> None:
        self.db.con.execute(
            "INSERT INTO ai_chat_messages(session_id, role, content, meta, created_at) VALUES(?,?,?,?,?)",
            (session_id, role, str(content or ""),
             json.dumps(meta or {}, ensure_ascii=False, default=str), _utcnow_iso()))
        self._ai_session_get(session_id, str((meta or {}).get("provider") or ""))
        self.db.con.commit()

    @expose
    def ai_chat_send(self, text: str = "", session_id: str | None = None,
                     farm_data: bool = True, provider: str | None = None,
                     lang: str | None = None) -> dict:
        message = str(text or "").strip()
        if not message:
            raise ValueError("Veuillez saisir une question.")
        sid = str(session_id or "default").strip() or "default"
        self._ensure_ai_chat_schema()
        lang_eff = self._ai_lang(lang)

        p = str(provider or ai.active_provider(self.db) or "").strip().lower()
        if p in ai.PROVIDER_CATALOG and ai.load_api_key(self.db, p):
            context = ai.build_farm_context(self.db, self) if farm_data else None
            system_prompt = ai.build_system_prompt(self.db, context, lang_eff, harness_mode=True)
            rows = self.db.con.execute(
                "SELECT role, content FROM ai_chat_messages WHERE session_id=? "
                "ORDER BY id DESC LIMIT 6", (sid,)).fetchall()
            history = [{"role": r["role"], "content": r["content"]} for r in reversed(rows)]
            turn_id = ai_harness.record_turn_start(self.db, sid, p, message)
            executor, tracker = ai_harness.make_harness_executor(
                self.db, self, session_id=sid, turn_id=turn_id,
            )
            tools = ai_harness.harness_tool_definitions()
            try:
                res = ai.chat(self.db, p, message, system_prompt=system_prompt,
                              history=history, max_rounds=8,
                              tool_executor=executor, tools=tools)
            except ai.ProviderError as err:
                ai_harness.record_turn_finish(self.db, turn_id, "error", err.message, [])
                return {
                    "engine": "ai", "provider": p, "error": err.message, "reason": err.reason,
                    "session_id": sid,
                    "fallback": self.assistant_ask(message, session_id=sid, client_type="web"),
                }
            except Exception as exc:  # noqa: BLE001
                ai_harness.record_turn_finish(self.db, turn_id, "error", str(exc), [])
                raise
            finally:
                ai_harness.clear_build_state(turn_id)
            ai_harness.record_turn_finish(
                self.db, turn_id, "completed", res.get("reply") or "", res.get("datasets_used") or [],
            )
            harness_meta = {
                "turn_id": turn_id,
                "steps": tracker["steps"],
                "office_files": list(dict.fromkeys(tracker["office_files"])),
                "addons_touched": list(dict.fromkeys(tracker["addons_touched"])),
                "pending_approvals": tracker["pending_approvals"],
            }
            self._ai_message_append(sid, "user", message, {"provider": p})
            self._ai_message_append(sid, "assistant", res.get("reply") or "",
                                    {"provider": p, "rounds": res.get("rounds"),
                                     "datasets_used": res.get("datasets_used") or [],
                                     "model": ai.effective_model(self.db, p),
                                     "harness": harness_meta})
            session_row = self.db.con.execute(
                "SELECT title FROM ai_chat_sessions WHERE id=?", (sid,)).fetchone()
            if not (session_row and session_row["title"]):
                first_user = self.db.con.execute(
                    "SELECT content FROM ai_chat_messages WHERE session_id=? AND role='user' "
                    "ORDER BY id ASC LIMIT 1", (sid,)).fetchone()
                base_title = str(first_user["content"] if first_user else message).replace("\n", " ").strip()
                self._ai_session_get(sid, p, base_title[:60])
            return {
                "engine": "ai",
                "provider": p,
                "model": ai.effective_model(self.db, p),
                "reply": res.get("reply") or "",
                "rounds": res.get("rounds"),
                "datasets_used": res.get("datasets_used") or [],
                "harness": harness_meta,
                "session_id": sid,
            }

        # Repli hors ligne (comportement existant, inchangé).
        offline = self.assistant_ask(message, session_id=sid, client_type="web")
        return {**offline, "engine": "offline", "session_id": sid}

    @expose
    def ai_chat_sessions(self, limit: int = 30) -> dict:
        self._ensure_ai_chat_schema()
        lim = max(1, min(int(limit or 30), 200))
        rows = self.db.con.execute(
            "SELECT s.id, s.title, s.provider, s.updated_at, COUNT(m.id) AS n "
            "FROM ai_chat_sessions s LEFT JOIN ai_chat_messages m ON m.session_id=s.id "
            "GROUP BY s.id ORDER BY s.updated_at DESC LIMIT ?", (lim,)).fetchall()
        return {"sessions": [
            {"id": r["id"], "title": r["title"] or "", "provider": r["provider"] or "",
             "updated_at": r["updated_at"], "message_count": int(r["n"] or 0)}
            for r in rows]}

    @expose
    def ai_chat_history(self, session_id: str, limit: int = 100) -> dict:
        sid = str(session_id or "default").strip() or "default"
        self._ensure_ai_chat_schema()
        lim = max(1, min(int(limit or 100), 500))
        session_row = self.db.con.execute(
            "SELECT * FROM ai_chat_sessions WHERE id=?", (sid,)).fetchone()
        rows = self.db.con.execute(
            "SELECT role, content, meta, created_at FROM ai_chat_messages WHERE session_id=? "
            "ORDER BY id DESC LIMIT ?", (sid, lim)).fetchall()
        messages = []
        for r in reversed(rows):
            try:
                meta = json.loads(r["meta"]) if r["meta"] else {}
            except (ValueError, TypeError):
                meta = {}
            messages.append({"role": r["role"], "content": r["content"],
                             "created_at": r["created_at"], **meta})
        return {
            "session": {
                "id": sid,
                "title": session_row["title"] if session_row else "",
                "provider": session_row["provider"] if session_row else "",
                "updated_at": session_row["updated_at"] if session_row else "",
            },
            "messages": messages,
        }

    @expose
    def ai_chat_clear(self, session_id: str) -> dict:
        sid = str(session_id or "default").strip() or "default"
        self._ensure_ai_chat_schema()
        self.db.con.execute("DELETE FROM ai_chat_messages WHERE session_id=?", (sid,))
        self.db.con.execute("DELETE FROM ai_chat_sessions WHERE id=?", (sid,))
        self.db.con.commit()
        return {"cleared": True, "session_id": sid}

    @expose
    def ai_chat_suggestions(self, lang: str | None = None) -> dict:
        lang_eff = self._ai_lang(lang)
        pool = AI_CHAT_SUGGESTIONS.get(lang_eff) or AI_CHAT_SUGGESTIONS.get("fr") or []
        return {"lang": lang_eff, "suggestions": list(pool), "active_provider": ai.active_provider(self.db)}
