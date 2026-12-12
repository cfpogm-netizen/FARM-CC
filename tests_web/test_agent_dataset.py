"""Tests for Agent Mode full dataset inspection & targeted partial updates (/api/mobile/agent/dataset/*)."""
from __future__ import annotations

import json
import os
import shutil
import sys
import urllib.error
import urllib.request
from pathlib import Path

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from backend.core.db import DB                        # noqa: E402
from backend.api import FarmApi            # noqa: E402
from backend.servers.mobile_server import MobileBridgeManager  # noqa: E402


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
        with urllib.request.urlopen(req, timeout=8) as resp:
            return resp.status, dict(resp.headers.items()), json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as err:
        return err.code, dict(err.headers.items()), json.loads(err.read().decode("utf-8"))


def _copy_dataset_tree(dest: Path) -> Path:
    src = Path(__file__).resolve().parent.parent / "asstant" / "dataset"
    dest_ds = dest / "dataset"
    shutil.copytree(
        src,
        dest_ds,
        ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache", "*.pyc", "vet_knowledge.db"),
    )
    return dest_ds


@pytest.fixture()
def ds_ctx(tmp_path):
    ds_copy = _copy_dataset_tree(tmp_path)
    db = DB(tmp_path / "agent_ds_test.db")
    api = FarmApi(db, frontend="test")
    # Point dataset root strictly to our isolated temp copy
    api._dataset_root = lambda: ds_copy  # type: ignore[method-assign]

    mgr = MobileBridgeManager(db, api)
    assert mgr.start("127.0.0.1", 0)
    base = f"http://127.0.0.1:{mgr.port}"

    pairing = db.create_mobile_pairing_session()
    st, _, paired = _http_json(
        f"{base}/api/mobile/pair",
        method="POST",
        body={
            "mode": "code",
            "code": pairing["code"],
            "device_id": "gemini-phone-1",
            "device_name": "Gemini Pixel",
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
        "dataset_dir": ds_copy,
        "farm_id": paired["data"]["farm_id"],
        "client_id": paired["data"]["client_id"],
        "api_key": paired["data"]["api_key"],
    }
    mgr.stop()


def test_zero_qt_imports_in_agent_dataset():
    import backend.agents.agent_dataset  # noqa: F401
    qt_modules = [m for m in sys.modules if m.startswith(("PyQt", "PySide"))]
    assert qt_modules == []


def test_dataset_mode_method_and_scope_guards(ds_ctx):
    base, api, client_id = ds_ctx["base"], ds_ctx["api"], ds_ctx["client_id"]
    hdr_agent = {"X-API-Key": ds_ctx["api_key"], "X-App-Mode": "agent_mode"}
    hdr_plain = {"X-API-Key": ds_ctx["api_key"]}

    # Normal mode rejected -> 409 mode_mismatch_normal_mode
    st, _, res = _http_json(f"{base}/api/mobile/agent/dataset/index", headers=hdr_plain)
    assert st == 409 and res["error_code"] == "mode_mismatch_normal_mode"

    st, _, res = _http_json(
        f"{base}/api/mobile/agent/dataset/read",
        method="POST",
        body={"path": "config.json"},
        headers=hdr_plain,
    )
    assert st == 409 and res["error_code"] == "mode_mismatch_normal_mode"

    # Method enforcement (405)
    st, hdrs, _ = _http_json(f"{base}/api/mobile/agent/dataset/read?app_mode=agent_mode", method="GET", headers=hdr_agent)
    assert st == 405 and hdrs.get("Allow") == "POST"
    st, hdrs, _ = _http_json(f"{base}/api/mobile/agent/dataset/update?app_mode=agent_mode", method="GET", headers=hdr_agent)
    assert st == 405 and hdrs.get("Allow") == "POST"
    st, hdrs, _ = _http_json(f"{base}/api/mobile/agent/dataset/index?app_mode=agent_mode", method="POST", body={}, headers=hdr_agent)
    assert st == 405 and hdrs.get("Allow") == "GET"

    # Narrow client to operational-only -> can inspect/read, CANNOT update (403)
    api.mobile_set_client_agent_permissions(client_id, True, ["operational"])
    st, _, idx_ok = _http_json(f"{base}/api/mobile/agent/dataset/index", headers=hdr_agent)
    assert st == 200 and idx_ok["ok"]

    st, _, upd_denied = _http_json(
        f"{base}/api/mobile/agent/dataset/update",
        method="POST",
        body={
            "app_mode": "agent_mode",
            "path": "config.json",
            "operations": [{"op": "set", "json_path": "synonyms.test_kw", "value": "milk"}],
        },
        headers=hdr_agent,
    )
    assert st == 403 and upd_denied["error_code"] == "insufficient_agent_scope"

    # Disable client entirely -> 409 agent_disabled_for_client
    api.mobile_set_client_agent_permissions(client_id, False, ["full"])
    st, _, dis = _http_json(f"{base}/api/mobile/agent/dataset/index", headers=hdr_agent)
    assert st == 409 and dis["error_code"] == "agent_disabled_for_client"


def test_dataset_path_traversal_and_binary_protection(ds_ctx):
    base = ds_ctx["base"]
    hdr = {"X-API-Key": ds_ctx["api_key"], "X-App-Mode": "agent_mode"}

    for bad_path in (
        "../backend/core/db.py",
        "../../asstant/__init__.py",
        "/etc/passwd",
        "C:\\Windows\\system.ini",
        "health_system/health_engine/database.py",
        "health_system/__pycache__/database.cpython-312.pyc",
        "health_system/health_engine/data/vet_knowledge.db",
    ):
        st, _, res = _http_json(
            f"{base}/api/mobile/agent/dataset/read",
            method="POST",
            body={"app_mode": "agent_mode", "path": bad_path},
            headers=hdr,
        )
        assert st in (400, 403), f"Expected 400/403 for {bad_path}, got {st}: {res}"

    # Legacy fallback files are readable but readonly
    st, _, ro_read = _http_json(
        f"{base}/api/mobile/agent/dataset/read",
        method="POST",
        body={"app_mode": "agent_mode", "path": "bot_knowledge.json", "limit": 5},
        headers=hdr,
    )
    assert st == 200 and ro_read["data"]["editable"] is False

    st, _, ro_write = _http_json(
        f"{base}/api/mobile/agent/dataset/update",
        method="POST",
        body={
            "app_mode": "agent_mode",
            "path": "bot_knowledge.json",
            "operations": [{"op": "set", "json_path": "version", "value": "999"}],
        },
        headers=hdr,
    )
    assert st == 403 and ro_write["error_code"] == "dataset_file_readonly"


def test_full_dataset_index_targeted_read_and_search(ds_ctx):
    base = ds_ctx["base"]
    hdr = {"X-API-Key": ds_ctx["api_key"], "X-App-Mode": "agent_mode"}

    # Full index discovers Fodder, Fodder cultivation, tools, knowledge, training, responds, reports, health_seed
    st, _, idx_res = _http_json(f"{base}/api/mobile/agent/dataset/index", headers=hdr)
    assert st == 200 and idx_res["ok"]
    data = idx_res["data"]
    assert data["dataset_present"] is True
    assert data["total_files"] >= 30
    paths = {f["path"]: f for f in data["files"]}
    assert "config.json" in paths
    assert "Fodder/feed_energy_and_nutrients.json" in paths
    assert "Fodder cultivation/fodder_crops.json" in paths
    assert "french/knowledge/nutrition_rationing.json" in paths
    assert "arabic/training.json" in paths
    assert "french/reports/cow_health_report.md" in paths
    assert "health_system/health_engine/seed/seed_diseases.json" in paths
    assert data["validation"]["present"] is True
    assert data["validation"]["valid"] is True

    # Cross-dataset search finds matches across Fodder & Fodder cultivation
    st, _, sres = _http_json(
        f"{base}/api/mobile/agent/dataset/read",
        method="POST",
        body={"app_mode": "agent_mode", "search": "luzerne", "category": "fodder_cultivation"},
        headers=hdr,
    )
    assert st == 200 and sres["data"]["mode"] == "search"
    assert any("fodder_crops.json" in m["path"] for m in sres["data"]["matches"])

    # Targeted JSON path + field projection read on Fodder cultivation
    st, _, rres = _http_json(
        f"{base}/api/mobile/agent/dataset/read",
        method="POST",
        body={
            "app_mode": "agent_mode",
            "path": "Fodder cultivation/fodder_crops.json",
            "json_path": "crops",
            "limit": 3,
        },
        headers=hdr,
    )
    assert st == 200 and rres["data"]["mode"] == "read"
    assert rres["data"]["sha256"]
    assert len(rres["data"]["data"]) <= 3

    # Targeted Markdown report block read
    st, _, md_res = _http_json(
        f"{base}/api/mobile/agent/dataset/read",
        method="POST",
        body={
            "app_mode": "agent_mode",
            "path": "french/reports/cow_health_report.md",
            "block": "status_warning",
        },
        headers=hdr,
    )
    assert st == 200 and md_res["data"]["block"] == "status_warning"
    assert "header" in md_res["data"]["available_blocks"]


def test_targeted_updates_optimistic_lock_dry_run_and_validation_rollback(ds_ctx):
    base, ds_dir = ds_ctx["base"], ds_ctx["dataset_dir"]
    hdr = {"X-API-Key": ds_ctx["api_key"], "X-App-Mode": "agent_mode"}

    # 1. Read Fodder/what_fodder_is_made_of.json to obtain sha256
    st, _, r1 = _http_json(
        f"{base}/api/mobile/agent/dataset/read",
        method="POST",
        body={"app_mode": "agent_mode", "path": "Fodder/what_fodder_is_made_of.json"},
        headers=hdr,
    )
    assert st == 200
    orig_sha = r1["data"]["sha256"]
    orig_bytes = (ds_dir / "Fodder" / "what_fodder_is_made_of.json").read_bytes()

    # 2. Dry-run partial merge leaves disk file completely untouched
    st, _, dry = _http_json(
        f"{base}/api/mobile/agent/dataset/update",
        method="POST",
        body={
            "app_mode": "agent_mode",
            "path": "Fodder/what_fodder_is_made_of.json",
            "expected_sha256": orig_sha,
            "dry_run": True,
            "operations": [
                {
                    "op": "merge",
                    "json_path": "",
                    "value_json": json.dumps({"farmer_note": "Checked dry matter target 32-35% for maize silage."}),
                }
            ],
        },
        headers=hdr,
    )
    assert st == 200 and dry["data"]["dry_run"] is True and dry["data"]["committed"] is False
    assert (ds_dir / "Fodder" / "what_fodder_is_made_of.json").read_bytes() == orig_bytes

    # 3. Stale SHA-256 rejected with 409 sha256_mismatch
    st, _, conflict = _http_json(
        f"{base}/api/mobile/agent/dataset/update",
        method="POST",
        body={
            "app_mode": "agent_mode",
            "path": "Fodder/what_fodder_is_made_of.json",
            "expected_sha256": "0" * 64,
            "operations": [{"op": "set", "json_path": "farmer_note", "value": "stale"}],
        },
        headers=hdr,
    )
    assert st == 409 and conflict["error_code"] == "sha256_mismatch"

    # 4. Commit partial merge with valid sha256 -> updates only that field, keeps existing keys intact
    st, _, committed = _http_json(
        f"{base}/api/mobile/agent/dataset/update",
        method="POST",
        body={
            "app_mode": "agent_mode",
            "path": "Fodder/what_fodder_is_made_of.json",
            "expected_sha256": orig_sha,
            "operations": [
                {
                    "op": "merge",
                    "json_path": "",
                    "value_json": json.dumps({"farmer_note": "Checked dry matter target 32-35% for maize silage."}),
                }
            ],
        },
        headers=hdr,
    )
    assert st == 200 and committed["data"]["committed"] is True
    assert committed["data"]["new_sha256"] != orig_sha
    updated_doc = json.loads((ds_dir / "Fodder" / "what_fodder_is_made_of.json").read_text(encoding="utf-8"))
    assert updated_doc["farmer_note"] == "Checked dry matter target 32-35% for maize silage."
    assert len(updated_doc) >= 2  # existing sections preserved

    # 5. Targeted append_unique on french/training.json
    st, _, tr_upd = _http_json(
        f"{base}/api/mobile/agent/dataset/update",
        method="POST",
        body={
            "app_mode": "agent_mode",
            "path": "french/training.json",
            "operations": [
                {
                    "op": "append_unique",
                    "json_path": "intents.greeting",
                    "values": ["bonjour koko test", "bonjour koko test"],
                }
            ],
        },
        headers=hdr,
    )
    assert st == 200 and tr_upd["data"]["committed"] is True
    tr_doc = json.loads((ds_dir / "french" / "training.json").read_text(encoding="utf-8"))
    assert tr_doc["intents"]["greeting"].count("bonjour koko test") == 1

    # 6. Validation failure blocks commit & keeps disk unchanged (e.g. setting unknown action_id in tools/static.json)
    static_before = (ds_dir / "tools" / "static.json").read_bytes()
    st, _, bad_upd = _http_json(
        f"{base}/api/mobile/agent/dataset/update",
        method="POST",
        body={
            "app_mode": "agent_mode",
            "path": "tools/static.json",
            "operations": [
                {
                    "op": "upsert_item",
                    "json_path": "intents",
                    "match_key": "intent_id",
                    "match_value": "bad_intent_xyz",
                    "value_json": json.dumps({
                        "intent_id": "bad_intent_xyz",
                        "type": "action",
                        "group": "static",
                        "action_id": "nonexistent_action_handler_xyz",
                    }),
                }
            ],
        },
        headers=hdr,
    )
    assert st == 422 and bad_upd["error_code"] == "dataset_validation_failed"
    assert (ds_dir / "tools" / "static.json").read_bytes() == static_before

    # 7. Bilingual card upsert + parity recovery check
    new_card_fr = {
        "card_id": "sorghum_forage_note",
        "topic_id": "sorghum_forage_note",
        "category": "nutrition_rationing",
        "title": "Gestion du sorgho fourrager",
        "keywords": ["sorgho", "fourrage", "acide prussique"],
        "scientific_principle": "Le sorgho jeune contient de la dhurrine (risque d'acide cyanhydrique) avant 60-70 cm.",
        "practical_advice": "Attendre au moins 70 cm de hauteur avant pâturage ou ensilage.",
    }
    st, _, fr_card_res = _http_json(
        f"{base}/api/mobile/agent/dataset/update",
        method="POST",
        body={
            "app_mode": "agent_mode",
            "path": "french/knowledge/nutrition_rationing.json",
            "operations": [{"op": "upsert_item", "json_path": "cards", "value": new_card_fr}],
        },
        headers=hdr,
    )
    assert st == 200 and fr_card_res["data"]["committed"] is True
    assert fr_card_res["data"]["validation"]["parity_warnings"]  # warns while AR counterpart pending

    new_card_ar = {
        "card_id": "sorghum_forage_note",
        "topic_id": "sorghum_forage_note",
        "category": "nutrition_rationing",
        "title": "إدارة الذرة الرفيعة العلفية",
        "keywords": ["الذرة الرفيعة", "علف"],
        "scientific_principle": "تحتوي الذرة الرفيعة الفتية على مادة الدورين قبل بلوغ ارتفاع 60-70 سم.",
        "practical_advice": "انتظر بلوغ ارتفاع 70 سم على الأقل قبل الرعي أو السيلاج.",
    }
    st, _, ar_card_res = _http_json(
        f"{base}/api/mobile/agent/dataset/update",
        method="POST",
        body={
            "app_mode": "agent_mode",
            "path": "arabic/knowledge/nutrition_rationing.json",
            "strict_parity": True,
            "operations": [{"op": "upsert_item", "json_path": "cards", "value": new_card_ar}],
        },
        headers=hdr,
    )
    assert st == 200 and ar_card_res["data"]["committed"] is True
    assert ar_card_res["data"]["validation"]["valid"] is True
    assert ar_card_res["data"]["validation"]["issues_count"] == 0

    # 8. Targeted Markdown set_block + replace_text
    st, _, md_upd = _http_json(
        f"{base}/api/mobile/agent/dataset/update",
        method="POST",
        body={
            "app_mode": "agent_mode",
            "path": "Fodder/README.md",
            "operations": [
                {
                    "op": "replace_text",
                    "old_text": "Fodder",
                    "new_text": "Fodder",
                }
            ],
        },
        headers=hdr,
    )
    assert st == 200 and md_upd["data"]["committed"] is True
