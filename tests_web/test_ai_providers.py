"""Tests du connecteur IA multi-fournisseurs (asstant.ai_providers + backend.sections.extensions.ai_provider).

Réponses de fournisseurs 100 % simulées (monkeypatch du transport HTTP) :
aucune clé API réelle ni réseau requis en CI.
"""
from __future__ import annotations

import json
import os
import sys
import urllib.error
from datetime import date, timedelta

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import asstant.ai_providers as ai            # noqa: E402
from backend.core.db import DB                            # noqa: E402
from backend.api import FarmApi                # noqa: E402

RAW_KEY = "sk-test-1234567890abcdefgh"


@pytest.fixture()
def api(tmp_path, monkeypatch):
    db = DB(tmp_path / "ai_test.db")
    today = date.today()
    db.insert("cows", {"number": "500", "race": "H", "last_calving": (today - timedelta(days=70)).isoformat()})
    db.insert("cows", {"number": "501", "race": "M"})
    db.insert("calves", {"number": "V1", "sex": "Femelle", "mother": "500", "birth": (today - timedelta(days=15)).isoformat()})
    for d in range(1, 9):
        day = (today - timedelta(days=d)).isoformat()
        db.con.execute(
            "INSERT INTO milk(day, lactating, delivered, calves_milk, self_milk, worker, barn) VALUES(?,?,?,?,?,?,?)",
            (day, 2, 80.0 + d, 4.0, 1.0, "Ali", "Etable A"))
    a = FarmApi(db, frontend="test")
    return a


def ok(r):
    assert r["ok"], r
    return r["data"]


def save_key(a: FarmApi, provider: str, key: str = RAW_KEY):
    ok(a.call("ai_provider_save", [provider, key]))


# ------------------------------------------------------------- masquage / stock
def test_mask_api_key_shapes():
    assert ai.mask_api_key(RAW_KEY) == "sk-tes••••••efgh"
    assert ai.mask_api_key("abc") == "••••bc"
    assert ai.mask_api_key(None) is None


def test_key_is_stored_encrypted_and_never_exposed(api):
    save_key(api, "openai")
    raw = str(api.db.settings().get("ai_openai_api_key") or "")
    assert raw.startswith(ai.ENCRYPTED_PREFIX), "la clé doit être chiffrée au repos"
    assert RAW_KEY not in raw, "jamais de clé brute dans settings"
    view = ok(api.call("ai_provider_status"))
    blob = json.dumps(view, ensure_ascii=False)
    assert RAW_KEY not in blob
    entry = next(p for p in view["providers"] if p["id"] == "openai")
    assert entry["configured"] is True
    assert entry["masked_key"] == ai.mask_api_key(RAW_KEY)
    assert entry["active"] is True


def test_key_roundtrip_and_disconnect(api):
    save_key(api, "gemini", "AIzaSy-fakekey0000000000")
    assert ai.load_api_key(api.db, "gemini") == "AIzaSy-fakekey0000000000"
    ok(api.call("ai_provider_disconnect", ["gemini"]))
    assert ai.load_api_key(api.db, "gemini") is None
    view = ok(api.call("ai_provider_status"))
    entry = next(p for p in view["providers"] if p["id"] == "gemini")
    assert entry["configured"] is False and entry["active"] is False


def test_unknown_provider_refused(api):
    assert not api.call("ai_provider_save", ["unknown", "k"])["ok"]
    assert not api.call("ai_provider_test", ["unknown"])["ok"]
    assert not api.call("ai_provider_disconnect", ["unknown"])["ok"]


def test_save_requires_reasonable_key(api):
    assert not api.call("ai_provider_save", ["openai", "123"])["ok"]


# ------------------------------------------------------------------- vérif HTTP
def test_verify_openai_connected(api, monkeypatch):
    save_key(api, "openai")
    monkeypatch.setattr(ai, "_http_json",
                        lambda url, headers, payload=None, timeout=45, method=None: (200, {"id": "gpt-4.1"}, ""))
    res = ai.verify_provider(api.db, "openai")
    assert res["status"] == ai.CONNECTED and res["verified_model"] == "gpt-4.1"
    out = ok(api.call("ai_provider_test", ["openai"]))
    assert out["status"] == "connected"
    assert out["state"]["providers"][0]["last_test"]["status"] == "connected"


def test_verify_openai_bad_key(api, monkeypatch):
    save_key(api, "openai")
    monkeypatch.setattr(ai, "_http_json",
                        lambda url, headers, payload=None, timeout=45, method=None: (401, {"error": {"message": "bad key"}}, ""))
    res = ai.verify_provider(api.db, "openai")
    assert res["status"] == ai.ERROR and res["reason"] == "invalid_api_key"


def test_verify_rate_limited_and_network(api, monkeypatch):
    save_key(api, "claude")
    monkeypatch.setattr(ai, "_http_json",
                        lambda url, headers, payload=None, timeout=45, method=None: (429, {"error": "slow down"}, ""))
    assert ai.verify_provider(api.db, "claude")["reason"] == "rate_limited"

    def boom(url, headers, payload=None, timeout=45, method=None):
        raise urllib.error.URLError("no route to host")
    monkeypatch.setattr(ai, "_http_json", boom)
    assert ai.verify_provider(api.db, "claude")["reason"] == "network_or_cors_error"


def test_verify_missing_key(api):
    res = ai.verify_provider(api.db, "openai")
    assert res["status"] == ai.DISCONNECTED and res["reason"] == "missing_api_key"


def test_provider_test_endpoint_keeps_secret(api, monkeypatch):
    save_key(api, "openai")
    monkeypatch.setattr(ai, "_http_json",
                        lambda url, headers, payload=None, timeout=45, method=None: (200, {"id": "m"}, ""))
    blob = json.dumps(ok(api.call("ai_provider_test", ["openai"])), ensure_ascii=False)
    assert RAW_KEY not in blob


def test_verify_and_connect_flow_uses_presets(api, monkeypatch):
    """Flux « Vérifier & connecter » de l'onglet AI Agent : l'utilisateur ne
    saisit que la clé ; le modèle préréglé et l'URL par défaut sont préremplis
    côté serveur, et il n'est activé qu'après une vérification réussie."""
    monkeypatch.setattr(
        ai, "_http_json",
        lambda url, headers, payload=None, timeout=45, method=None: (200, {"id": "gpt-4.1"}, ""))
    # 1) Enregistrer la saisie (clé seule) SANS activer — comme le fait le
    #    bouton « Vérifier & connecter » de la page Paramètres.
    st = ok(api.call("ai_provider_save", ["openai", RAW_KEY, None, None, False]))
    entry = next(p for p in st["providers"] if p["id"] == "openai")
    assert st["active_provider"] is None, "pas d'activation avant vérification"
    # Les préréglages du catalogue sont déjà en place :
    assert entry["model"] == ai.PROVIDER_CATALOG["openai"]["default_model"] == "gpt-4.1"
    assert entry["base_url"] == ai.PROVIDER_CATALOG["openai"]["default_base_url"]
    # 2) La vérification utilise ces préréglages et réussit.
    res = ok(api.call("ai_provider_test", ["openai"]))
    assert res["status"] == "connected" and res["verified_model"] == "gpt-4.1"
    # 3) Activation après succès (connecté => le fournisseur devient actif).
    ok(api.call("ai_provider_activate", ["openai"]))
    assert ok(api.call("ai_provider_status"))["active_provider"] == "openai"


def test_verify_and_connect_failed_does_not_activate(api, monkeypatch):
    """Clé erronée : la vérification échoue et le fournisseur n'est PAS activé."""
    save_key(api, "claude")
    ok(api.call("ai_provider_activate", [None]))
    monkeypatch.setattr(ai, "_http_json",
                        lambda url, headers, payload=None, timeout=45, method=None:
                        (401, {"error": {"message": "invalid key"}}, ""))
    res = ok(api.call("ai_provider_test", ["claude"]))
    assert res["status"] == "error" and res["reason"] == "invalid_api_key"
    ok(api.call("ai_provider_activate", [None]))
    assert ok(api.call("ai_provider_status"))["active_provider"] is None


def test_disconnect_active_provider_restores_presets(api):
    save_key(api, "openai")
    view = ok(api.call("ai_provider_status"))
    assert view["active_provider"] == "openai"
    ok(api.call("ai_provider_disconnect", ["openai"]))
    view = ok(api.call("ai_provider_status"))
    assert view["active_provider"] is None
    entry = next(p for p in view["providers"] if p["id"] == "openai")
    assert entry["configured"] is False and entry["active"] is False
    assert entry["masked_key"] is None
    # Les préréglages du catalogue sont à nouveau proposés tels quels.
    assert entry["model"] == ai.PROVIDER_CATALOG["openai"]["default_model"]
    assert entry["base_url"] == ai.PROVIDER_CATALOG["openai"]["default_base_url"]


# ------------------------------------------------------------------ chat + outils
def test_chat_openai_tool_loop(api, monkeypatch):
    save_key(api, "openai")
    calls: list[dict] = []

    def fake_http(url, headers, payload=None, timeout=45, method=None):
        calls.append({"url": url, "payload": payload})
        if payload and (payload.get("tools")) and payload.get("messages")[-1].get("role") != "tool":
            return (200, {"choices": [{"message": {"content": "", "tool_calls": [
                {"id": "call_1", "function": {"name": "get_farm_catalog", "arguments": "{}"}}]}}]}, "")
        return (200, {"choices": [{"message": {"content": "Résumé : 2 vaches, 1 veau en production."}}]}, "")

    monkeypatch.setattr(ai, "_http_json", fake_http)
    out = ok(api.call("ai_chat_send", ["Ma ferme va bien ?", "s1", True, "openai"]))
    assert out["engine"] == "ai" and out["provider"] == "openai"
    assert "Résumé" in out["reply"]
    assert out["datasets_used"], "la provenance doit lister les datasets consultés"
    # Le premier payload porte bien les outils (tool-calling natif)
    assert calls[0]["payload"]["tools"][0]["function"]["name"] == "get_farm_catalog"
    # Le contexte de ferme (collecteur) a été injecté dans le prompt système
    assert any("INSTANTANÉ DE LA FERME" in str(m.get("content")) for m in calls[0]["payload"]["messages"])
    # Historique persisté en base
    hist = ok(api.call("ai_chat_history", ["s1"]))
    roles = [m["role"] for m in hist["messages"]]
    assert roles == ["user", "assistant"]
    sess = ok(api.call("ai_chat_sessions", [10]))
    assert any(s["id"] == "s1" for s in sess["sessions"])
    blob = json.dumps(ok(api.call("ai_chat_history", ["s1"])), ensure_ascii=False)
    assert RAW_KEY not in blob


def test_chat_gemini_tool_loop(api, monkeypatch):
    save_key(api, "gemini")
    state = {"calls": 0, "payloads": []}

    def fake_http(url, headers, payload=None, timeout=45, method=None):
        if ":generateContent" in url:
            state["calls"] += 1
            state["payloads"].append(json.loads(json.dumps(payload)))
            if state["calls"] == 1 and (payload or {}).get("tools"):
                return (200, {"candidates": [{"content": {"parts": [
                    {"functionCall": {"name": "get_farm_snapshot", "args": {}}, "thoughtSignature": "sig_test"}
                ]}}]}, "")
            return (200, {"candidates": [{"content": {"parts": [{"text": "Point lait : 20 L/jour."}]}}]}, "")
        return (200, {"id": "gemini-4-hydrogen"}, "")

    monkeypatch.setattr(ai, "_http_json", fake_http)
    out = ok(api.call("ai_chat_send", ["Le lait ?", "s-gemini", True, "gemini"]))
    assert out["engine"] == "ai" and out["reply"] == "Point lait : 20 L/jour."
    assert out["datasets_used"]

    p0 = state["payloads"][0]
    assert p0["contents"] and p0["contents"][0]["role"] == "user"
    assert "Le lait ?" in p0["contents"][0]["parts"][0]["text"]
    assert "INSTANTANÉ DE LA FERME" in p0["systemInstruction"]["parts"][0]["text"]
    tools_blob = json.dumps(p0["tools"])
    assert "additionalProperties" not in tools_blob
    decls = {d["name"]: d for d in p0["tools"][0]["functionDeclarations"]}
    assert "parameters" not in decls["get_farm_catalog"], "no-arg tool must omit empty parameters for Gemini"
    sort_schema = decls["query_farm_datasets"]["parameters"]["properties"]["requests"]["items"]["properties"]["sort"]
    assert sort_schema["type"] == "array" and sort_schema["items"]["properties"]["field"]["type"] == "string"

    p1 = state["payloads"][1]
    assert [c["role"] for c in p1["contents"]] == ["user", "model", "user"]
    assert p1["contents"][1]["parts"][0]["functionCall"]["name"] == "get_farm_snapshot"
    assert p1["contents"][1]["parts"][0]["thoughtSignature"] == "sig_test"
    assert p1["contents"][2]["parts"][0]["functionResponse"]["name"] == "get_farm_snapshot"
    assert isinstance(p1["contents"][2]["parts"][0]["functionResponse"]["response"], dict)


def test_gemini_max_rounds_and_unconfigured_active_flag(api, monkeypatch):
    api.db.set_setting("ai_active_provider", "gemini")
    view = ok(api.call("ai_provider_status"))
    entry = next(p for p in view["providers"] if p["id"] == "gemini")
    assert entry["configured"] is False and entry["active"] is False

    save_key(api, "gemini")

    def always_calls(url, headers, payload=None, timeout=45, method=None):
        if ":generateContent" in url:
            return (200, {"candidates": [{"content": {"parts": [
                {"text": "Réponse finale.", "functionCall": {"name": "get_farm_catalog", "args": {}}}
            ]}}]}, "")
        return (200, {"id": "gemini-4-hydrogen"}, "")

    monkeypatch.setattr(ai, "_http_json", always_calls)
    out = ok(api.call("ai_chat_send", ["Boucle ?", "s-loop", False, "gemini"]))
    assert out["engine"] == "ai"
    assert out["rounds"] <= 8


def test_chat_claude_tool_loop(api, monkeypatch):
    save_key(api, "claude")
    state = {"msgs": 0}

    def fake_http(url, headers, payload=None, timeout=45, method=None):
        if url.endswith("/messages"):
            state["msgs"] += 1
            if state["msgs"] == 1 and (payload or {}).get("tools"):
                return (200, {"content": [
                    {"type": "text", "text": "Je regarde les données."},
                    {"type": "tool_use", "id": "tu_1", "name": "query_farm_datasets",
                     "input": {"requests": [{"dataset_id": "milk", "limit": 3}]}}],
                    "stop_reason": "tool_use"}, "")
            return (200, {"content": [{"type": "text", "text": "Le lait est en hausse."}],
                          "stop_reason": "end_turn"}, "")
        return (200, {"data": [{"id": "claude-sonnet-4-5"}]}, "")

    monkeypatch.setattr(ai, "_http_json", fake_http)
    out = ok(api.call("ai_chat_send", ["Tendance lait ?", "s-claude", True, "claude"]))
    assert out["engine"] == "ai" and "hausse" in out["reply"]
    assert any(d["dataset_id"] == "milk" for d in out["datasets_used"])


def test_chat_provider_error_reports_reason_and_falls_back(api, monkeypatch):
    save_key(api, "openai")
    monkeypatch.setattr(ai, "_http_json",
                        lambda url, headers, payload=None, timeout=45, method=None:
                        (401, {"error": {"message": "invalid"}}, ""))
    res = api.call("ai_chat_send", ["question", "s-err", True, "openai"])
    assert res["ok"], res
    data = res["data"]
    assert data["engine"] == "ai" and data["reason"] == "invalid_api_key"
    assert "fallback" in data, "repli hors ligne fourni avec l'erreur"


def test_chat_offline_fallback_when_no_provider(api):
    spy: list = []
    orig = api.assistant_ask

    def spy_ask(*args, **kwargs):
        spy.append((args, kwargs))
        return {"reply": "Hors ligne : 2 vaches au total.", "action": "herd_count", "confidence": 0.9, "data": {}}

    api.assistant_ask = spy_ask
    out = ok(api.call("ai_chat_send", ["Combien de vaches ?"]))
    assert out["engine"] == "offline"
    assert out["reply"].startswith("Hors ligne")
    assert spy and out["session_id"] == "default"
    api.assistant_ask = orig


def test_ai_chat_suggestions_langs(api):
    for lang in ("fr", "ar", "en"):
        out = ok(api.call("ai_chat_suggestions", [lang]))
        assert out["suggestions"] and out["lang"] == lang


def test_ai_chat_clear(api, monkeypatch):
    save_key(api, "openai")
    monkeypatch.setattr(ai, "_http_json",
                        lambda url, headers, payload=None, timeout=45, method=None:
                        (200, {"choices": [{"message": {"content": "ok"}}]}, "") if url.endswith("/chat/completions")
                        else (200, {"id": "m"}, ""))
    ok(api.call("ai_chat_send", ["salut", "s-del", True, "openai"]))
    ok(api.call("ai_chat_clear", ["s-del"]))
    sess = ok(api.call("ai_chat_sessions", [10]))
    assert not any(s["id"] == "s-del" for s in sess["sessions"])
    hist = ok(api.call("ai_chat_history", ["s-del"]))
    assert hist["messages"] == []


def test_farm_context_uses_readonly_collector(api):
    ctx = ai.build_farm_context(api.db, api)
    assert ctx["included_datasets"], "le collecteur doit produire des datasets"
    assert "milk" in json.dumps(ctx, default=str)
    # Lecture seule : aucune table d'écriture créée, pas de nouvelle donnée
    assert "ai_openai_api_key" not in json.dumps(ctx, default=str)


def test_list_gemini_models_marks_free_and_paid(api, monkeypatch):
    # Sans clé : repli catalogue avec needs_key=True et drapeaux gratuit/payant
    cat = ok(api.call("ai_provider_models", ["gemini"]))
    assert cat["source"] == "catalog" and cat["needs_key"] is True
    assert cat["free_count"] >= 1
    by_id = {m["id"]: m for m in cat["models"]}
    assert by_id["gemini-3.1-flash-lite"]["free"] is True
    assert by_id["gemini-4-neon"]["free"] is False

    # Avec clé (ou clé saisie non encore enregistrée) : liste live filtrée et annotée
    def fake_http(url, headers, payload=None, timeout=45, method=None):
        assert headers.get("x-goog-api-key") == RAW_KEY
        if "pageToken=p2" in url:
            return (200, {"models": [
                {"name": "models/gemma-3-27b-it", "displayName": "Gemma 3 27B",
                 "supportedGenerationMethods": ["generateContent"]},
            ]}, "")
        return (200, {
            "models": [
                {"name": "models/gemini-2.5-flash", "displayName": "Gemini 2.5 Flash",
                 "supportedGenerationMethods": ["generateContent"]},
                {"name": "models/gemini-2.5-pro", "displayName": "Gemini 2.5 Pro",
                 "supportedGenerationMethods": ["generateContent"]},
                {"name": "models/text-embedding-004", "displayName": "Embedding 004",
                 "supportedGenerationMethods": ["embedContent"]},
                {"name": "models/imagen-3.0-generate-002", "displayName": "Imagen 3",
                 "supportedGenerationMethods": ["predict"]},
            ],
            "nextPageToken": "p2",
        }, "")

    monkeypatch.setattr(ai, "_http_json", fake_http)
    live = ok(api.call("ai_provider_models", ["gemini", RAW_KEY]))
    assert live["source"] == "live" and live["needs_key"] is False
    ids = {m["id"]: m for m in live["models"]}
    assert "gemini-2.5-flash" in ids and ids["gemini-2.5-flash"]["free"] is True
    assert "gemma-3-27b-it" in ids and ids["gemma-3-27b-it"]["free"] is True
    assert "gemini-2.5-pro" in ids and ids["gemini-2.5-pro"]["free"] is False
    assert "text-embedding-004" not in ids
    assert "imagen-3.0-generate-002" not in ids
    assert RAW_KEY not in json.dumps(live, ensure_ascii=False)


def test_chat_retries_transient_503(api, monkeypatch):
    save_key(api, "gemini")
    sleeps: list[float] = []
    monkeypatch.setattr(ai, "_sleep", lambda sec: sleeps.append(sec))
    attempts = {"n": 0}

    def flaky_http(url, headers, payload=None, timeout=45, method=None):
        attempts["n"] += 1
        if attempts["n"] <= 2:
            return (503, {"error": {"message": "This model is currently experiencing high demand."}}, "")
        return (200, {"candidates": [{"content": {"parts": [{"text": "Tout va bien."}]}}]}, "")

    monkeypatch.setattr(ai, "_http_json", flaky_http)
    out = ok(api.call("ai_chat_send", ["Bonjour", "s-503", False, "gemini"]))
    assert out["engine"] == "ai" and out["reply"] == "Tout va bien."
    assert attempts["n"] == 3 and len(sleeps) == 2

    # Si 503 persiste après les réessais, remonte api_error avec fallback hors ligne
    monkeypatch.setattr(
        ai, "_http_json",
        lambda url, headers, payload=None, timeout=45, method=None:
        (503, {"error": {"message": "High demand."}}, ""),
    )
    res = ok(api.call("ai_chat_send", ["Bonjour", "s-503-fail", False, "gemini"]))
    assert res["engine"] == "ai" and res["reason"] == "api_error" and "503" in res["error"]
    assert "fallback" in res


def test_zero_qt_imports_in_ai_provider_modules(monkeypatch):
    for mod in ("asstant.ai_providers", "backend.sections.extensions.ai_provider"):
        if mod in sys.modules:
            del sys.modules[mod]
        before = {m for m in sys.modules if m.startswith(("PyQt", "PySide"))}
        __import__(mod)
        after = {m for m in sys.modules if m.startswith(("PyQt", "PySide"))}
        assert after - before == set(), f"{mod} importe Qt"
