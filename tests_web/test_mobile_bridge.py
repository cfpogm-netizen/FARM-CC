"""Tests du pont compagnon mobile, de l'appairage, de la sécurité HTTP et de l'adaptateur mobile."""
from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request
from datetime import date, timedelta

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from backend.core.db import DB                                # noqa: E402
from backend.api import FarmApi                    # noqa: E402
from backend.servers.mobile_server import MobileBridgeManager  # noqa: E402
from backend.servers import hotspot, qr_svg                # noqa: E402


@pytest.fixture()
def ctx(tmp_path):
    db = DB(tmp_path / "mobile_test.db")
    today = date.today()
    cow_id = db.insert(
        "cows",
        {"number": "402", "race": "H", "lactation_no": 2, "last_calving": (today - timedelta(days=65)).isoformat()},
    )
    db.insert("cows", {"number": "405", "race": "M"})
    db.insert("heifers", {"number": "G1", "birth": (today - timedelta(days=360)).isoformat()})
    db.insert("calves", {"number": "V1", "sex": "Femelle", "mother": "402", "birth": (today - timedelta(days=20)).isoformat()})
    for d in range(1, 5):
        day = (today - timedelta(days=d)).isoformat()
        db.con.execute(
            "INSERT INTO milk(day, lactating, delivered, calves_milk, self_milk) VALUES(?,?,?,?,?)",
            (day, 20, 420.0 + d * 5, 18.0, 4.0),
        )
        db.con.execute(
            "INSERT INTO cow_milk(cow_number, day, liters) VALUES(?,?,?)",
            ("402", day, 26.5 + d),
        )
    db.con.commit()

    # frontend="test" : pas de thread de heartbeat en arrière-plan, donc pas
    # de 2e connexion qui réécrit le schéma et provoque "database is locked".
    api = FarmApi(db, frontend="test")
    mgr = MobileBridgeManager(db, api)
    api.hooks["mobile_bridge_status"] = mgr.status
    api.hooks["mobile_bridge_sync"] = mgr.sync_from_settings
    yield {"db": db, "api": api, "mgr": mgr, "cow_id": cow_id}
    mgr.stop()


def _http_json(url: str, *, method: str = "GET", body: dict | None = None,
               headers: dict[str, str] | None = None) -> tuple[int, dict, dict]:
    raw = json.dumps(body).encode("utf-8") if body is not None else None
    req_headers = dict(headers or {})
    if raw is not None:
        req_headers.setdefault("Content-Type", "application/json")
    req = urllib.request.Request(url, data=raw, method=method, headers=req_headers)
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            return resp.status, dict(resp.headers.items()), json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as err:
        return err.code, dict(err.headers.items()), json.loads(err.read().decode("utf-8"))


def test_qr_svg_and_hotspot_validation():
    payload = json.dumps({"v": 1, "app": "gestion_troupeau", "code": "123456", "urls": ["http://192.168.137.1:8766"]})
    svg = qr_svg.make_qr_svg(payload, size=180)
    assert svg.startswith('<svg xmlns="http://www.w3.org/2000/svg"')
    assert '<path d="M' in svg
    assert hotspot.validate_ssid("Troupeau_Ferme") == "Troupeau_Ferme"
    with pytest.raises(ValueError):
        hotspot.validate_hotspot_password("short")
    assert len(hotspot.generate_random_hotspot_password(12)) == 12
    eps = hotspot.discover_network_endpoints(8766, bind_mode="localhost", public_url="https://ferme.example.com/")
    assert eps["all"] == ["http://127.0.0.1:8766", "https://ferme.example.com"]


def test_internet_url_auto_from_modem_gateway(monkeypatch):
    monkeypatch.setattr(hotspot, "_collect_local_ipv4s", lambda: ["192.168.8.1"])
    monkeypatch.setattr(hotspot, "get_default_gateway", lambda: "")
    assert hotspot.suggest_internet_url(8766, "lan", "") == "http://192.168.8.1:8766"
    assert hotspot.suggest_internet_url(8766, "lan", "https://ferme.example.com") == "https://ferme.example.com"
    assert hotspot.suggest_internet_url(8766, "localhost", "") == ""


def test_connectivity_state_uses_auto_modem_gateway(ctx, monkeypatch):
    monkeypatch.setattr(hotspot, "_collect_local_ipv4s", lambda: ["192.168.8.1"])
    monkeypatch.setattr(hotspot, "get_default_gateway", lambda: "")
    api = ctx["api"]
    state = api.mobile_connectivity_state()
    assert state["auto_gateway_url"] == "http://192.168.8.1:8766"
    assert state["gateway_url"] == "http://192.168.8.1:8766"

    generated = api.mobile_generate_pairing(300, "internet")
    assert generated["gateway_url"] == "http://192.168.8.1:8766"
    assert generated["urls"] == ["http://192.168.8.1:8766"]


def test_pairing_code_single_use_password_and_rate_limit(ctx):
    db, api, mgr = ctx["db"], ctx["api"], ctx["mgr"]
    assert mgr.start("127.0.0.1", 0)
    base = f"http://127.0.0.1:{mgr.port}"

    code_res = api.mobile_generate_pairing()
    code = code_res["code"]
    assert len(code) == 6 and code_res["qr_svg"].startswith("<svg ")

    st, _, health = _http_json(f"{base}/api/mobile/health")
    assert st == 200 and health["ok"] and health["pairing_active"] is True

    # Appairage PIN réussi
    st, _, paired = _http_json(
        f"{base}/api/mobile/pair",
        method="POST",
        body={"mode": "code", "code": code, "device_id": "phone-1", "device_name": "Samsung A54", "platform": "android", "user_name": "Jean Dupont"},
    )
    assert st == 200 and paired["ok"]
    token = paired["data"]["token"]
    assert paired["data"]["user_name"] == "Jean Dupont"
    assert token
    assert paired["data"]["api_key"].startswith("gt_live_")
    assert paired["data"]["api_key_prefix"]

    # Code à usage unique : refusé une 2e fois
    st, _, reused = _http_json(
        f"{base}/api/mobile/pair",
        method="POST",
        body={"mode": "code", "code": code, "device_id": "phone-2"},
    )
    assert st == 401 and reused["error"] == "invalid_or_expired_code"

    # Configuration du mot de passe manuel
    api.mobile_save_connectivity({
        "enabled": True,
        "port": mgr.port,
        "bind_mode": "localhost",
        "hotspot_ssid": "FermeNet",
        "new_access_password": "FermePassword2026",
    })
    st, _, paired_pwd = _http_json(
        f"{base}/api/mobile/pair",
        method="POST",
        body={"mode": "password", "password": "FermePassword2026", "device_id": "phone-2", "device_name": "Pixel 8", "user_name": "Amina Benali"},
    )
    assert st == 200 and paired_pwd["ok"]
    assert paired_pwd["data"]["user_name"] == "Amina Benali"

    # Blocage anti brute-force après 5 échecs consécutifs
    for _ in range(5):
        st, _, _ = _http_json(
            f"{base}/api/mobile/pair",
            method="POST",
            body={"mode": "password", "password": "wrong", "device_id": "bad"},
        )
        assert st == 401
    st, hdrs, limited = _http_json(
        f"{base}/api/mobile/pair",
        method="POST",
        body={"mode": "password", "password": "wrong", "device_id": "bad"},
    )
    assert st == 429 and limited["error"] == "too_many_attempts" and "Retry-After" in hdrs


def test_bearer_auth_cors_and_revocation(ctx):
    db, api, mgr = ctx["db"], ctx["api"], ctx["mgr"]
    assert mgr.start("127.0.0.1", 0)
    base = f"http://127.0.0.1:{mgr.port}"

    pairing = db.create_mobile_pairing_session()
    st, _, paired = _http_json(
        f"{base}/api/mobile/pair",
        method="POST",
        body={"mode": "code", "code": pairing["code"], "device_id": "mob-1", "device_name": "Redmi Note", "user_name": "Yacine"},
    )
    assert st == 200
    tok = paired["data"]["token"]
    assert paired["data"]["user_name"] == "Yacine"

    # Accès sans jeton -> 401
    st, _, no_auth = _http_json(f"{base}/api/mobile/status")
    assert st == 401 and no_auth["error_code"] == "missing_token"

    # CORS strict : origine inconnue non reflétée, capacitor://localhost autorisée
    st, hdr_evil, _ = _http_json(
        f"{base}/api/mobile/status",
        headers={"Authorization": f"Bearer {tok}", "Origin": "https://evil.example"},
    )
    assert st == 200 and "Access-Control-Allow-Origin" not in hdr_evil

    st, hdr_cap, status_res = _http_json(
        f"{base}/api/mobile/status",
        headers={"Authorization": f"Bearer {tok}", "Origin": "capacitor://localhost"},
    )
    assert st == 200 and hdr_cap.get("Access-Control-Allow-Origin") == "capacitor://localhost"
    assert status_res["data"]["client"]["device_name"] == "Redmi Note"
    assert status_res["data"]["client"]["user_name"] == "Yacine"

    # Android WebView file:// origin must be allowed (companion app assets).
    st, hdr_file, _ = _http_json(
        f"{base}/api/mobile/status",
        headers={"Authorization": f"Bearer {tok}", "Origin": "file://"},
    )
    assert st == 200 and hdr_file.get("Access-Control-Allow-Origin") == "file://"

    # Révocation côté desktop -> 401 token_revoked
    client_id = status_res["data"]["client"]["id"]
    api.mobile_revoke_client(client_id, delete=False)
    st, _, rev = _http_json(
        f"{base}/api/mobile/status",
        headers={"Authorization": f"Bearer {tok}"},
    )
    assert st == 401 and rev["error_code"] == "token_revoked"


def test_api_key_auth_and_revocation(ctx):
    db, api, mgr = ctx["db"], ctx["api"], ctx["mgr"]
    assert mgr.start("127.0.0.1", 0)
    base = f"http://127.0.0.1:{mgr.port}"

    pairing = db.create_mobile_pairing_session()
    st, _, paired = _http_json(
        f"{base}/api/mobile/pair",
        method="POST",
        body={"mode": "code", "code": pairing["code"], "device_id": "key-1", "device_name": "Pixel 10", "user_name": "Sara"},
    )
    assert st == 200
    key = paired["data"]["api_key"]
    assert key.startswith("gt_live_")
    assert paired["data"]["user_name"] == "Sara"

    st, _, status = _http_json(f"{base}/api/mobile/status", headers={"X-API-Key": key})
    assert st == 200 and status["ok"]
    assert status["data"]["client"]["device_name"] == "Pixel 10"
    assert status["data"]["client"]["user_name"] == "Sara"

    st, _, missing = _http_json(f"{base}/api/mobile/status")
    assert st == 401 and missing["error_code"] == "missing_token"

    client_id = status["data"]["client"]["id"]
    state = api.mobile_connectivity_state()
    listed = next(c for c in state["clients"] if int(c["id"]) == client_id)
    assert listed["device_name"] == "Pixel 10"
    assert listed["user_name"] == "Sara"
    assert listed["has_api_key"] is True
    assert listed["api_key_prefix"].startswith("gt_live_")
    assert "api_key_hash" not in listed

    # Le téléphone peut se désappairer avec sa clé API.
    st, _, unpaired = _http_json(f"{base}/api/mobile/unpair", method="POST", headers={"X-API-Key": key})
    assert st == 200 and unpaired["ok"]

    st, _, revoked = _http_json(f"{base}/api/mobile/status", headers={"X-API-Key": key})
    assert st == 403 and revoked["error_code"] == "api_key_revoked"


def test_mobile_assistant_strips_nav_and_returns_self_contained_reports(ctx):
    api, mgr = ctx["api"], ctx["mgr"]
    assert mgr.start("127.0.0.1", 0)
    base = f"http://127.0.0.1:{mgr.port}"

    pairing = ctx["db"].create_mobile_pairing_session()
    _, _, paired = _http_json(
        f"{base}/api/mobile/pair",
        method="POST",
        body={"mode": "code", "code": pairing["code"], "device_id": "mob-qa", "device_name": "iPhone"},
    )
    tok = paired["data"]["token"]
    auth_hdr = {"Authorization": f"Bearer {tok}"}

    # 1. Desktop conserve la navigation ; mobile la convertit en rapport/actions autonomes
    desktop_res = api.assistant_ask("ouvrir stock fourrages", client_type="desktop")
    assert desktop_res["data"].get("navigate") or any(
        q.get("kind") == "nav" for q in (desktop_res["data"].get("quick_actions") or [])
    )

    for query in (
        "ouvrir stock fourrages",
        "vache 402",
        "rapport du troupeau",
        "moyenne du lait sur 7 jours",
    ):
        st, _, res = _http_json(
            f"{base}/api/mobile/assistant/ask",
            method="POST",
            body={"message": query, "language": "fr", "session_id": "chat-1"},
            headers=auth_hdr,
        )
        assert st == 200 and res["ok"]
        data = res["data"]["data"]
        assert "navigate" not in data
        for qa in data.get("quick_actions") or []:
            assert qa.get("kind") not in {"nav", "qr"}

    # 2. Endpoint de rapport complet autonome (/api/mobile/assistant/report)
    for rtype in ("milk", "alerts", "herd", "cow", "health", "overview"):
        st, _, rep = _http_json(
            f"{base}/api/mobile/assistant/report",
            method="POST",
            body={"report_type": rtype, "params": {"number": "402"}, "language": "fr"},
            headers=auth_hdr,
        )
        assert st == 200 and rep["ok"]
        rdata = rep["data"]
        assert rdata["title"] and isinstance(rdata["tables"], list)
        assert rdata["print_doc"] and "<table" in rdata["print_doc"]["body_html"]

    # 3. Alertes synchronisées sans navigate_to bureau
    st, _, alerts = _http_json(f"{base}/api/mobile/alerts?force=1", headers=auth_hdr)
    assert st == 200 and alerts["ok"]
    for al in alerts["data"].get("recent") or []:
        assert "navigate_to" not in al
        assert al.get("report_type")


def test_gateway_url_and_bridge_start_stop(ctx):
    db, api, mgr = ctx["db"], ctx["api"], ctx["mgr"]
    assert mgr.start("127.0.0.1", 0)
    base = f"http://127.0.0.1:{mgr.port}"

    api.mobile_save_connectivity({
        "enabled": True,
        "port": mgr.port,
        "bind_mode": "localhost",
        "gateway_url": "https://ferme.example.com",
        "hotspot_ssid": "FermeNet",
    })
    state = api.mobile_connectivity_state()
    assert state["gateway_url"] == "https://ferme.example.com"
    assert state["server"]["running"] is True

    pairing = db.create_mobile_pairing_session()
    st, _, paired = _http_json(
        f"{base}/api/mobile/pair",
        method="POST",
        body={"mode": "code", "code": pairing["code"], "device_id": "gw-1", "device_name": "Pixel 9"},
    )
    assert st == 200 and paired["ok"]
    assert paired["data"]["gateway_url"] == "https://ferme.example.com"
    assert paired["data"]["farm_id"].startswith("farm_")
    assert paired["data"]["farm_name"] == "Animals farm"
    assert paired["data"]["endpoints"]["all"]

    state = api.mobile_bridge_action("stop")
    assert state["enabled"] is False
    assert state["server"]["running"] is False

    state = api.mobile_bridge_action("start")
    assert state["enabled"] is True
    assert state["server"]["running"] is True

    with pytest.raises(ValueError):
        api.mobile_bridge_action("invalid")


def test_pairing_connection_type_internet(ctx, monkeypatch):
    db, api, mgr = ctx["db"], ctx["api"], ctx["mgr"]
    assert mgr.start("127.0.0.1", 0)
    base = f"http://127.0.0.1:{mgr.port}"

    # Sans passerelle ni URL publique, le QR Internet est refusé.
    monkeypatch.setattr(hotspot, "_collect_local_ipv4s", lambda: [])
    monkeypatch.setattr(hotspot, "get_default_gateway", lambda: "")
    with pytest.raises(ValueError):
        api.mobile_generate_pairing(300, "internet")

    api.mobile_save_connectivity({
        "enabled": True,
        "port": mgr.port,
        "bind_mode": "localhost",
        "gateway_url": "https://ferme.example.com",
    })
    res = api.mobile_generate_pairing(300, "internet")
    assert res["connection_type"] == "internet"
    assert res["gateway_url"] == "https://ferme.example.com"
    assert res["urls"] == ["https://ferme.example.com"]

    st, _, paired = _http_json(
        f"{base}/api/mobile/pair",
        method="POST",
        body={
            "mode": "code",
            "code": res["code"],
            "device_id": "net-1",
            "device_name": "iPhone 17",
            "connection_type": "internet",
        },
    )
    assert st == 200 and paired["ok"]
    assert paired["data"]["pairing_mode"] == "internet"
    assert paired["data"]["gateway_url"] == "https://ferme.example.com"


def test_mobile_bridge_reports_agent_capabilities_and_mode_boundary(ctx):
    db, api, mgr = ctx["db"], ctx["api"], ctx["mgr"]
    assert mgr.start("127.0.0.1", 0)
    base = f"http://127.0.0.1:{mgr.port}"

    pairing = db.create_mobile_pairing_session()
    st, _, paired = _http_json(
        f"{base}/api/mobile/pair",
        method="POST",
        body={"mode": "code", "code": pairing["code"], "device_id": "bridge-agent-1", "device_name": "Pixel 9"},
    )
    assert st == 200 and paired["ok"]
    assert paired["data"]["agent_mode_supported"] is True
    assert paired["data"]["agent_enabled"] is True

    hdr = {"X-API-Key": paired["data"]["api_key"]}
    st, _, status_res = _http_json(f"{base}/api/mobile/status?app_mode=agent_mode", headers=hdr)
    assert st == 200 and status_res["data"]["agent_mode_supported"] is True
    assert status_res["data"]["received_app_mode"] == "agent_mode"
    assert status_res["data"]["catalog_version"].startswith("cat_v1_")

    st, _, mismatch = _http_json(f"{base}/api/mobile/agent/catalog", headers=hdr)
    assert st == 409 and mismatch["error_code"] == "mode_mismatch_normal_mode"

    st, _, cat = _http_json(f"{base}/api/mobile/agent/catalog?app_mode=agent_mode", headers=hdr)
    assert st == 200 and cat["data"]["farm_id"] == status_res["data"]["farm_id"]

