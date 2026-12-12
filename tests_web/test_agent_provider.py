"""Tests for Section B Agent Mode Raw Farm Data Provider (/api/mobile/agent/*)."""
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
from services import farm_expansion as fe        # noqa: E402
from backend.api import FarmApi                    # noqa: E402
from backend.servers.mobile_server import (                # noqa: E402
    MobileBridgeManager,
    _AgentRateLimiter,
    make_mobile_handler,
    _DaemonHTTPServer,
)
import threading


@pytest.fixture()
def ctx(tmp_path):
    db = DB(tmp_path / "agent_test.db")
    fe.apply_expansion_migration(db)
    today = date.today()
    cow_id = db.insert(
        "cows",
        {"number": "402", "race": "H", "lactation_no": 2, "last_calving": (today - timedelta(days=65)).isoformat()},
    )
    db.insert("cows", {"number": "405", "race": "M"})
    db.insert("heifers", {"number": "G1", "birth": (today - timedelta(days=360)).isoformat()})
    db.insert("calves", {"number": "V1", "sex": "Femelle", "mother": "402", "birth": (today - timedelta(days=20)).isoformat()})

    for d in range(1, 16):
        day = (today - timedelta(days=d)).isoformat()
        db.con.execute(
            "INSERT INTO milk(day, lactating, delivered, calves_milk, self_milk, worker, barn) VALUES(?,?,?,?,?,?,?)",
            (day, 20, 410.0 + d * 3, 18.0, 4.0, "Karim", "Etable A"),
        )
        db.con.execute(
            "INSERT INTO cow_milk(cow_number, day, liters, fat, protein) VALUES(?,?,?,?,?)",
            ("402", day, 25.0 + d * 0.5, 3.8, 3.2),
        )

    # Seed warehouse items (one low-stock feed, one healthy)
    db.con.execute(
        "INSERT INTO warehouse_items(batch_id, name, category, crop_type_code, quantity, unit, min_stock_threshold, unit_cost) "
        "VALUES(?,?,?,?,?,?,?,?)",
        ("b-corn-1", "Maïs concassé", "feed", "corn", 120.0, "kg", 300.0, 45.0),
    )
    db.con.execute(
        "INSERT INTO warehouse_items(batch_id, name, category, crop_type_code, quantity, unit, min_stock_threshold, unit_cost) "
        "VALUES(?,?,?,?,?,?,?,?)",
        ("b-alf-1", "Foin Luzerne", "feed", "alfalfa", 900.0, "kg", 200.0, 32.0),
    )

    # Seed financial + personnel + worker rows (sensitive tables)
    db.con.execute(
        "INSERT INTO transactions(day, category, amount, cow_number, description) VALUES(?,?,?,?,?)",
        (today.isoformat(), "Aliment", 25000.0, None, "Achat concentré"),
    )
    db.con.execute(
        "INSERT INTO farm_personnel(full_name, role, phone, daily_wage, hire_date, status) VALUES(?,?,?,?,?,?)",
        ("Omar Benali", "Vacher", "0555000111", 2500.0, "2024-03-01", "active"),
    )
    db.upsert_worker(
        device_id="tab-1",
        device_name="Tablette Etable",
        user_name="Nabil",
        platform="tablet",
        pairing_mode="lan",
        last_ip="192.168.1.50",
    )

    # Seed secrets inside settings to test strict scrubbing
    db.set_setting("dev_mode_pin", "9999")
    db.set_setting("mobile_hotspot_password", "SuperSecretWifiPass!")
    db.set_mobile_access_password("AdminSecretPass123")
    db.con.commit()

    api = FarmApi(db, frontend="test")
    mgr = MobileBridgeManager(db, api)
    api.hooks["mobile_bridge_status"] = mgr.status
    api.hooks["mobile_bridge_sync"] = mgr.sync_from_settings
    assert mgr.start("127.0.0.1", 0)
    base = f"http://127.0.0.1:{mgr.port}"

    pairing = db.create_mobile_pairing_session()
    st, _, paired = _http_json(
        f"{base}/api/mobile/pair",
        method="POST",
        body={
            "mode": "code",
            "code": pairing["code"],
            "device_id": "agent-phone-1",
            "device_name": "Pixel 9 Agent",
            "user_name": "Admin",
            "platform": "android",
        },
    )
    assert st == 200 and paired["ok"]

    yield {
        "db": db,
        "api": api,
        "mgr": mgr,
        "base": base,
        "cow_id": cow_id,
        "client_id": paired["data"]["client_id"],
        "farm_id": paired["data"]["farm_id"],
        "token": paired["data"]["token"],
        "api_key": paired["data"]["api_key"],
    }
    mgr.stop()


def _http_json(
    url: str,
    *,
    method: str = "GET",
    body: dict | None = None,
    headers: dict[str, str] | None = None,
) -> tuple[int, dict, dict]:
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


def test_zero_qt_imports_in_agent_modules():
    import backend.agents.agent_catalog  # noqa: F401
    import backend.agents.agent_provider  # noqa: F401

    qt_modules = [m for m in sys.modules if m.startswith(("PyQt", "PySide"))]
    # Note: test harness itself has no Qt; ensure importing agent modules did not trigger Qt.
    assert qt_modules == []


def test_mode_isolation_and_cors_headers(ctx, monkeypatch):
    base, api = ctx["base"], ctx["api"]
    hdr = {"X-API-Key": ctx["api_key"]}

    # Track calls to assistant_ask to prove Agent Mode NEVER triggers farm_bot
    ask_calls = []
    orig_ask = api.assistant_ask

    def spy_ask(*args, **kwargs):
        ask_calls.append((args, kwargs))
        return orig_ask(*args, **kwargs)

    monkeypatch.setattr(api, "assistant_ask", spy_ask)

    # 1. Calling /agent/* in normal_mode or omitted mode -> 409 mode_mismatch_normal_mode
    st, _, res = _http_json(f"{base}/api/mobile/agent/catalog", headers=hdr)
    assert st == 409 and res["error_code"] == "mode_mismatch_normal_mode"

    st, _, res = _http_json(f"{base}/api/mobile/agent/catalog?app_mode=normal_mode", headers=hdr)
    assert st == 409 and res["error_code"] == "mode_mismatch_normal_mode"

    st, _, res = _http_json(
        f"{base}/api/mobile/agent/query",
        method="POST",
        body={"app_mode": "normal_mode", "requests": [{"dataset_id": "milk"}]},
        headers=hdr,
    )
    assert st == 409 and res["error_code"] == "mode_mismatch_normal_mode"

    st, _, res = _http_json(
        f"{base}/api/mobile/agent/snapshot",
        method="POST",
        body={"agent_mode": False},
        headers=hdr,
    )
    assert st == 409 and res["error_code"] == "mode_mismatch_normal_mode"

    # 2. HTTP method enforcement (405)
    st, hdrs, _ = _http_json(f"{base}/api/mobile/agent/query?app_mode=agent_mode", method="GET", headers=hdr)
    assert st == 405 and hdrs.get("Allow") == "POST"
    st, hdrs, _ = _http_json(f"{base}/api/mobile/agent/catalog?app_mode=agent_mode", method="POST", body={}, headers=hdr)
    assert st == 405 and hdrs.get("Allow") == "GET"

    # 3. Normal Mode /assistant/ask still works when normal_mode
    st, _, res = _http_json(
        f"{base}/api/mobile/assistant/ask",
        method="POST",
        body={"message": "rapport du troupeau", "language": "fr"},
        headers=hdr,
    )
    assert st == 200 and res["ok"] and len(ask_calls) == 1

    # 4. /assistant/ask & /report blocked when app_mode=agent_mode -> 409
    st, _, res = _http_json(
        f"{base}/api/mobile/assistant/ask",
        method="POST",
        body={"message": "rapport du troupeau", "app_mode": "agent_mode", "agent_mode": True},
        headers=hdr,
    )
    assert st == 409 and res["error_code"] == "agent_mode_active_use_raw_provider"
    assert len(ask_calls) == 1  # unchanged!

    # 5. Agent catalog + X-App-Mode header + CORS allow header check
    st, resp_hdrs, cat = _http_json(
        f"{base}/api/mobile/agent/catalog",
        headers={**hdr, "X-App-Mode": "agent_mode", "Origin": "capacitor://localhost"},
    )
    assert st == 200 and cat["ok"]
    assert "X-App-Mode" in (resp_hdrs.get("Access-Control-Allow-Headers") or "")
    assert len(ask_calls) == 1  # ZERO farm_bot invocation during agent requests

    # 6. /status reports agent capabilities and received_app_mode
    st, _, status_res = _http_json(
        f"{base}/api/mobile/status?app_mode=agent_mode",
        headers=hdr,
    )
    assert st == 200 and status_res["ok"]
    sdata = status_res["data"]
    assert sdata["agent_mode_supported"] is True
    assert sdata["agent_enabled"] is True
    assert sdata["received_app_mode"] == "agent_mode"
    assert sdata["catalog_version"] == cat["data"]["catalog_version"]
    assert sdata["agent_permissions"]["granted_scopes"] == ["full"]


def test_dynamic_catalog_discovery_and_secret_exclusions(ctx):
    db, base = ctx["db"], ctx["base"]
    hdr = {"X-API-Key": ctx["api_key"], "X-App-Mode": "agent_mode"}

    st, _, cat1 = _http_json(f"{base}/api/mobile/agent/catalog", headers=hdr)
    assert st == 200 and cat1["ok"]
    d1 = cat1["data"]
    v1 = d1["catalog_version"]

    ds_map = {d["dataset_id"]: d for d in d1["datasets"]}
    # Never-cataloged secret/internal tables excluded
    for forbidden_tbl in ("mobile_clients", "mobile_pairing_sessions", "assistant_training", "settings"):
        assert forbidden_tbl not in ds_map

    # Operational and computed datasets discovered dynamically
    assert "milk" in ds_map and ds_map["milk"]["scope"] == "operational"
    assert "warehouse_items" in ds_map and ds_map["warehouse_items"]["row_count"] == 2
    assert "farm_settings_public" in ds_map
    assert "farm_overview_computed" in ds_map
    assert "fodder_balance_computed" in ds_map
    assert "finance_summary_computed" in ds_map

    # Default full scope permits financial/personnel/audit datasets immediately
    assert ds_map["farm_personnel"]["restricted"] is False
    assert ds_map["transactions"]["restricted"] is False

    # When narrowed to operational-only, restricted tables hide fields cleanly
    ctx["api"].mobile_set_client_agent_permissions(ctx["client_id"], True, ["operational"])
    st, _, cat_restricted = _http_json(f"{base}/api/mobile/agent/catalog", headers=hdr)
    assert st == 200
    ds_restricted = {d["dataset_id"]: d for d in cat_restricted["data"]["datasets"]}
    assert ds_restricted["farm_personnel"]["restricted"] is True
    assert ds_restricted["farm_personnel"]["restriction_reason"] == "scope_personnel_required"
    assert ds_restricted["farm_personnel"]["fields"] == []
    assert ds_restricted["transactions"]["restricted"] is True
    assert ds_restricted["transactions"]["restriction_reason"] == "scope_financial_required"
    # Restore full scope for remaining assertions
    ctx["api"].mobile_set_client_agent_permissions(ctx["client_id"], True, ["full"])

    # Public settings never leak sensitive keys
    st, _, sres = _http_json(
        f"{base}/api/mobile/agent/query",
        method="POST",
        body={"app_mode": "agent_mode", "requests": [{"dataset_id": "farm_settings_public", "limit": 500}]},
        headers=hdr,
    )
    assert st == 200
    s_keys = {r["key"] for r in sres["data"]["results"]["farm_settings_public"]["records"]}
    assert "milk_price" in s_keys
    assert "dev_mode_pin" not in s_keys
    assert "mobile_hotspot_password" not in s_keys
    assert "mobile_access_password_hash" not in s_keys

    # Toggling a species (chicken) & crop (oats) updates enabled_modules + catalog_version
    assert "chicken" not in d1["enabled_modules"]["animal_types"]
    assert "oats" not in d1["enabled_modules"]["crop_types"]
    db.con.execute("UPDATE animal_types SET enabled=1 WHERE code='chicken'")
    db.con.execute("UPDATE crop_types SET enabled=1 WHERE code='oats'")
    db.con.commit()

    st, _, cat2 = _http_json(f"{base}/api/mobile/agent/catalog", headers=hdr)
    assert st == 200
    d2 = cat2["data"]
    assert d2["catalog_version"] != v1
    assert "chicken" in d2["enabled_modules"]["animal_types"]
    assert "oats" in d2["enabled_modules"]["crop_types"]

    # Dynamically created table appears automatically in catalog without code changes
    db.con.execute("CREATE TABLE custom_barn_sensors(id INTEGER PRIMARY KEY AUTOINCREMENT, barn TEXT, temp_c REAL, reading_at TEXT)")
    db.con.commit()
    st, _, cat3 = _http_json(f"{base}/api/mobile/agent/catalog", headers=hdr)
    assert st == 200
    d3 = cat3["data"]
    assert d3["catalog_version"] != d2["catalog_version"]
    assert any(d["dataset_id"] == "custom_barn_sensors" for d in d3["datasets"])

    # Disabling all crops marks crop datasets module_disabled -> unavailable in query
    db.con.execute("UPDATE crop_types SET enabled=0")
    db.con.commit()
    st, _, cat4 = _http_json(f"{base}/api/mobile/agent/catalog", headers=hdr)
    ds4 = {d["dataset_id"]: d for d in cat4["data"]["datasets"]}
    assert ds4["crop_cultivations"]["enabled"] is False
    st, _, q_disabled = _http_json(
        f"{base}/api/mobile/agent/query",
        method="POST",
        body={"app_mode": "agent_mode", "requests": [{"dataset_id": "crop_cultivations"}]},
        headers=hdr,
    )
    assert st == 200
    assert q_disabled["data"]["results"]["crop_cultivations"]["status"] == "unavailable"
    assert q_disabled["data"]["results"]["crop_cultivations"]["reason"] == "module_disabled"


def test_batch_query_filters_projection_and_mixed_statuses(ctx):
    base, farm_id, api = ctx["base"], ctx["farm_id"], ctx["api"]
    api.mobile_set_client_agent_permissions(ctx["client_id"], True, ["operational"])
    hdr = {"X-API-Key": ctx["api_key"], "X-App-Mode": "agent_mode"}
    today = date.today()
    date_from = (today - timedelta(days=5)).isoformat()
    date_to = today.isoformat()

    st, _, resp = _http_json(
        f"{base}/api/mobile/agent/query",
        method="POST",
        body={
            "app_mode": "agent_mode",
            "farm_id": farm_id,
            "requests": [
                {
                    "dataset_id": "milk",
                    "filters": {"date_from": date_from, "date_to": date_to},
                    "fields": ["id", "day", "delivered", "evil_sql_col; DROP TABLE milk"],
                    "sort": [{"field": "day", "dir": "desc"}],
                    "limit": 10,
                },
                {
                    "dataset_id": "warehouse_items",
                    "filters": {"category": "feed", "low_stock_only": True},
                    "limit": 10,
                },
                {
                    "dataset_id": "farm_personnel",
                    "limit": 10,
                },
                {
                    "dataset_id": "nonexistent_table_xyz",
                    "limit": 10,
                },
            ],
        },
        headers=hdr,
    )
    assert st == 200 and resp["ok"]
    data = resp["data"]
    assert data["farm_id"] == farm_id
    results = data["results"]

    # 1. milk succeeded with projected fields and date filter
    milk_res = results["milk"]
    assert milk_res["status"] == "ok"
    assert milk_res["pagination"]["total_count"] == 5
    assert milk_res["pagination"]["returned_count"] == 5
    assert milk_res["applied_filters"] == {"date_from": date_from, "date_to": date_to}
    for rec in milk_res["records"]:
        assert set(rec.keys()) == {"id", "day", "delivered"}
    days = [r["day"] for r in milk_res["records"]]
    assert days == sorted(days, reverse=True)

    # 2. warehouse_items low_stock_only returned only Maïs concassé (120 <= 300)
    wh_res = results["warehouse_items"]
    assert wh_res["status"] == "ok"
    assert len(wh_res["records"]) == 1
    assert wh_res["records"][0]["name"] == "Maïs concassé"

    # 3. farm_personnel rejected per-dataset cleanly without breaking batch
    pers_res = results["farm_personnel"]
    assert pers_res["status"] == "forbidden"
    assert pers_res["error_code"] == "insufficient_agent_scope"
    assert pers_res["required_scope"] == "personnel"
    assert pers_res["records"] == []

    # 4. unknown dataset reported unavailable cleanly
    unk_res = results["nonexistent_table_xyz"]
    assert unk_res["status"] == "unavailable"
    assert unk_res["records"] == []


def test_cursor_pagination_and_byte_budget_truncation(ctx):
    base = ctx["base"]
    hdr = {"X-API-Key": ctx["api_key"], "X-App-Mode": "agent_mode"}

    # Walk all 15 milk rows via cursor pages of 4
    seen_ids = []
    cursor = None
    pages = 0
    while True:
        st, _, res = _http_json(
            f"{base}/api/mobile/agent/query",
            method="POST",
            body={
                "app_mode": "agent_mode",
                "requests": [{"dataset_id": "milk", "limit": 4, "cursor": cursor, "sort": "day DESC"}],
            },
            headers=hdr,
        )
        assert st == 200
        mres = res["data"]["results"]["milk"]
        pages += 1
        for row in mres["records"]:
            seen_ids.append(row["id"])
        if not mres["pagination"]["has_more"]:
            assert mres["pagination"]["next_cursor"] is None
            break
        cursor = mres["pagination"]["next_cursor"]
        assert cursor
        assert pages < 10

    assert pages == 4
    assert len(seen_ids) == 15
    assert len(set(seen_ids)) == 15  # zero duplicates, zero skips

    # Byte budget cap forces clean partial truncation with valid JSON + next_cursor
    st, _, bres = _http_json(
        f"{base}/api/mobile/agent/query",
        method="POST",
        body={
            "app_mode": "agent_mode",
            "max_total_bytes": 1500,
            "requests": [
                {"dataset_id": "milk", "limit": 50},
                {"dataset_id": "cow_milk", "limit": 50},
            ],
        },
        headers=hdr,
    )
    assert st == 200 and bres["ok"]
    bdata = bres["data"]
    assert bdata["truncated_by_budget"] is True
    assert bdata["total_bytes"] <= 2000
    assert any(r["status"] == "partial" and r["truncated"] is True for r in bdata["results"].values())


def test_snapshot_filtering_and_sensitivity_defaults(ctx):
    base, db = ctx["base"], ctx["db"]
    hdr = {"X-API-Key": ctx["api_key"], "X-App-Mode": "agent_mode"}

    # Seed >90-day-old milk row and non-default column (notes) to verify full-history + full-column delivery
    old_day = (date.today() - timedelta(days=180)).isoformat()
    db.con.execute(
        "INSERT INTO milk(day, lactating, delivered, calves_milk, self_milk, worker, barn) VALUES(?,?,?,?,?,?,?)",
        (old_day, 18, 390.0, 12.0, 3.0, "Karim", "Etable B"),
    )
    db.con.execute("UPDATE cows SET notes='Mastitis check clear' WHERE id=?", (ctx["cow_id"],))
    db.con.commit()

    # Category-filtered snapshot excludes unrequested categories
    st, _, snap = _http_json(
        f"{base}/api/mobile/agent/snapshot",
        method="POST",
        body={
            "app_mode": "agent_mode",
            "categories": ["herd", "dairy", "warehouse"],
            "per_dataset_limit": 5,
        },
        headers=hdr,
    )
    assert st == 200 and snap["ok"]
    sdata = snap["data"]
    assert "milk" in sdata["included_datasets"]
    assert "cows" in sdata["included_datasets"]
    assert "warehouse_items" in sdata["included_datasets"]
    assert "transactions" not in sdata["datasets"]
    assert "farm_personnel" not in sdata["datasets"]
    assert sdata["datasets"]["milk"]["pagination"]["returned_count"] == 5
    assert sdata["datasets"]["milk"]["pagination"]["has_more"] is True
    assert sdata["datasets"]["milk"]["pagination"]["next_cursor"] is not None

    # Full default snapshot (no categories / no include_sensitive flag) delivers ALL permitted tables,
    # including sensitive finance/personnel, computed overview/fodder/finance, full columns, and >90d rows!
    st, _, full_snap = _http_json(
        f"{base}/api/mobile/agent/snapshot",
        method="POST",
        body={"app_mode": "agent_mode"},
        headers=hdr,
    )
    assert st == 200 and full_snap["ok"]
    fdata = full_snap["data"]
    assert "transactions" in fdata["datasets"] and len(fdata["datasets"]["transactions"]["records"]) == 1
    assert "farm_personnel" in fdata["datasets"] and len(fdata["datasets"]["farm_personnel"]["records"]) == 1
    assert "workers" in fdata["datasets"] and "token_hash" not in fdata["datasets"]["workers"]["records"][0]
    assert "farm_overview_computed" in fdata["datasets"] and len(fdata["datasets"]["farm_overview_computed"]["records"]) >= 10
    assert "fodder_balance_computed" in fdata["datasets"] and len(fdata["datasets"]["fodder_balance_computed"]["records"]) >= 1
    assert "finance_summary_computed" in fdata["datasets"] and len(fdata["datasets"]["finance_summary_computed"]["records"]) >= 1
    cow_recs = fdata["datasets"]["cows"]["records"]
    assert any(r.get("notes") == "Mastitis check clear" for r in cow_recs)
    milk_days = {r["day"] for r in fdata["datasets"]["milk"]["records"]}
    assert old_day in milk_days


def test_security_scopes_workers_redaction_and_client_policy(ctx):
    base, api, db = ctx["base"], ctx["api"], ctx["db"]
    client_id = ctx["client_id"]
    hdr = {"X-API-Key": ctx["api_key"], "X-App-Mode": "agent_mode"}

    # 1. Wrong farm_id -> 409 farm_id_mismatch (never 401/403)
    st, _, mismatch = _http_json(
        f"{base}/api/mobile/agent/query",
        method="POST",
        body={"app_mode": "agent_mode", "farm_id": "farm_other_9999", "requests": [{"dataset_id": "milk"}]},
        headers=hdr,
    )
    assert st == 409 and mismatch["error_code"] == "farm_id_mismatch"

    # 2. Grant financial scope via desktop API -> transactions succeeds, personnel still forbidden
    cat_before = _http_json(f"{base}/api/mobile/agent/catalog", headers=hdr)[2]["data"]["catalog_version"]
    pol = api.mobile_set_client_agent_permissions(client_id, True, ["operational", "financial"])
    assert pol["client"]["agent_scopes"] == ["operational", "financial"]

    cat_after = _http_json(f"{base}/api/mobile/agent/catalog", headers=hdr)[2]["data"]["catalog_version"]
    assert cat_after != cat_before

    st, _, qfin = _http_json(
        f"{base}/api/mobile/agent/query",
        method="POST",
        body={
            "app_mode": "agent_mode",
            "requests": [{"dataset_id": "transactions"}, {"dataset_id": "farm_personnel"}],
        },
        headers=hdr,
    )
    assert st == 200
    assert qfin["data"]["results"]["transactions"]["status"] == "ok"
    assert len(qfin["data"]["results"]["transactions"]["records"]) == 1
    assert qfin["data"]["results"]["farm_personnel"]["status"] == "forbidden"

    # 3. Grant personnel scope -> workers records strictly omit token_hash & api_key_hash
    api.mobile_set_client_agent_permissions(client_id, True, ["operational", "personnel"])
    st, _, qwork = _http_json(
        f"{base}/api/mobile/agent/query",
        method="POST",
        body={"app_mode": "agent_mode", "requests": [{"dataset_id": "workers"}]},
        headers=hdr,
    )
    assert st == 200
    w_res = qwork["data"]["results"]["workers"]
    assert w_res["status"] == "ok" and len(w_res["records"]) == 1
    assert "token_hash" not in w_res["records"][0]
    assert "api_key_hash" not in w_res["records"][0]
    assert w_res["records"][0]["user_name"] == "Nabil"

    # 4. Disable Agent Mode for this client -> /query & /snapshot return 409 agent_disabled_for_client,
    #    /catalog reports agent_enabled=False, while Normal Mode keeps working!
    api.mobile_set_client_agent_permissions(client_id, False, None)
    st, _, qdis = _http_json(
        f"{base}/api/mobile/agent/query",
        method="POST",
        body={"app_mode": "agent_mode", "requests": [{"dataset_id": "milk"}]},
        headers=hdr,
    )
    assert st == 409 and qdis["error_code"] == "agent_disabled_for_client"

    st, _, cdis = _http_json(f"{base}/api/mobile/agent/catalog", headers=hdr)
    assert st == 200 and cdis["data"]["client_permissions"]["agent_enabled"] is False
    assert all(d["restricted"] is True and d["fields"] == [] for d in cdis["data"]["datasets"])

    st, _, norm = _http_json(
        f"{base}/api/mobile/assistant/ask",
        method="POST",
        body={"message": "moyenne du lait", "language": "fr"},
        headers={"X-API-Key": ctx["api_key"]},
    )
    assert st == 200 and norm["ok"]

    # Re-enable client, then disable globally via mobile_save_connectivity
    api.mobile_set_client_agent_permissions(client_id, True, ["operational"])
    state = api.mobile_save_connectivity({
        "enabled": True,
        "agent_enabled": False,
        "port": ctx["mgr"].port,
        "bind_mode": "localhost",
        "hotspot_ssid": "FermeNet",
    })
    assert state["agent_enabled"] is False
    st, _, qgdis = _http_json(
        f"{base}/api/mobile/agent/snapshot",
        method="POST",
        body={"app_mode": "agent_mode"},
        headers=hdr,
    )
    assert st == 409 and qgdis["error_code"] == "agent_disabled_for_client"

    # Invalid scope rejected by desktop API
    with pytest.raises(ValueError):
        api.mobile_set_client_agent_permissions(client_id, True, ["superuser_root"])

    # Unauthenticated -> 401; Revoked -> 403 api_key_revoked / 401 token_revoked
    st, _, unauth = _http_json(f"{base}/api/mobile/agent/catalog?app_mode=agent_mode")
    assert st == 401 and unauth["error_code"] == "missing_token"

    api.mobile_revoke_client(client_id, delete=False)
    st, _, rev_key = _http_json(f"{base}/api/mobile/agent/catalog?app_mode=agent_mode", headers=hdr)
    assert st == 403 and rev_key["error_code"] == "api_key_revoked"
    st, _, rev_tok = _http_json(
        f"{base}/api/mobile/agent/catalog?app_mode=agent_mode",
        headers={"Authorization": f"Bearer {ctx['token']}"},
    )
    assert st == 401 and rev_tok["error_code"] == "token_revoked"


def test_agent_rate_limiter_returns_429(tmp_path):
    db = DB(tmp_path / "rate.db")
    api = FarmApi(db, frontend="test")
    pairing = db.create_mobile_pairing_session()
    assert db.consume_mobile_pairing_code(pairing["code"])
    client = db.upsert_mobile_client("rl-dev", "RL Phone", "android", "lan", "127.0.0.1")

    small_limiter = _AgentRateLimiter(max_requests=3, window_seconds=60)
    handler = make_mobile_handler(db, api, agent_rate_limiter=small_limiter)
    srv = _DaemonHTTPServer(("127.0.0.1", 0), handler)
    port = int(srv.server_address[1])
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    try:
        base = f"http://127.0.0.1:{port}"
        hdr = {"X-API-Key": client["api_key"], "X-App-Mode": "agent_mode"}
        for _ in range(3):
            st, _, _ = _http_json(f"{base}/api/mobile/agent/catalog", headers=hdr)
            assert st == 200
        st, hdrs, limited = _http_json(f"{base}/api/mobile/agent/catalog", headers=hdr)
        assert st == 429 and limited["error_code"] == "agent_rate_limited" and "Retry-After" in hdrs
    finally:
        srv.shutdown()
        srv.server_close()
        t.join(timeout=1.5)
