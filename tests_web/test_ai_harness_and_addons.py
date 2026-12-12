"""Tests for the Core-Protected AI Harness, AI Office (.md), Addon SDK & Lego Addons Loader."""
from __future__ import annotations

import json
import os
import sys
from datetime import date, timedelta
from pathlib import Path

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import asstant.addon_sdk as addon_sdk      # noqa: E402
import asstant.ai_harness as ai_harness    # noqa: E402
import asstant.ai_providers as ai          # noqa: E402
from backend.core.db import DB                          # noqa: E402
import backend.agents.addons_loader as loader       # noqa: E402
from backend.api import FarmApi              # noqa: E402


@pytest.fixture()
def api(tmp_path):
    db = DB(tmp_path / "harness_test.db")
    today = date.today()
    db.insert("cows", {"number": "701", "race": "H", "last_calving": (today - timedelta(days=45)).isoformat()})
    for d in range(1, 6):
        day = (today - timedelta(days=d)).isoformat()
        db.con.execute(
            "INSERT INTO milk(day, lactating, delivered, calves_milk, self_milk, worker, barn) VALUES(?,?,?,?,?,?,?)",
            (day, 1, 28.0 + d, 2.0, 1.0, "Sam", "B1"),
        )
    db.con.commit()
    return FarmApi(db, frontend="test")


def ok(r):
    assert r["ok"], r
    return r["data"]


def test_zero_qt_imports_in_harness_and_addons():
    for mod in ("asstant.ai_harness", "asstant.addon_sdk", "backend.agents.addons_loader", "backend.sections.extensions.addons"):
        __import__(mod)
    loaded = [name for name in sys.modules if name.startswith(("PyQt", "PySide"))]
    assert not loaded, f"Unexpected Qt imports in headless modules: {loaded}"


def test_sandbox_rejects_traversal_and_core_paths(tmp_path):
    office = tmp_path / "ai_office"
    addons = tmp_path / "Addons"
    office.mkdir()
    addons.mkdir()

    with pytest.raises(ai_harness.HarnessSecurityError):
        ai_harness.resolve_safe_path(office, "../server.py")

    with pytest.raises(ai_harness.HarnessSecurityError):
        ai_harness.resolve_safe_path(office, "/etc/passwd")

    with pytest.raises(ai_harness.HarnessSecurityError):
        ai_harness.validate_addon_id("Invalid-Name!")

    with pytest.raises(ai_harness.HarnessSecurityError):
        ai_harness.validate_addon_id("../core")

    with pytest.raises(ai_harness.HarnessSecurityError):
        ai_harness.write_office_file("notes/evil.py", "print(1)", office_root=office)


def test_office_markdown_crud(tmp_path, api, monkeypatch):
    office = tmp_path / "ai_office"
    monkeypatch.setattr(ai_harness, "OFFICE_ROOT", office)
    w = ai_harness.write_office_file("bilan_test.md", "# Bilan\n\n- Lait: 120 L\n", category="accounting_notes", office_root=office)
    assert w["path"] == "accounting_notes/bilan_test.md"

    r = ai_harness.read_office_file("accounting_notes/bilan_test.md", office_root=office)
    assert "Lait: 120 L" in r["content"]

    files = ai_harness.list_office_files(office_root=office, category="accounting_notes")
    assert len(files) == 1 and files[0]["path"] == "accounting_notes/bilan_test.md"

    rpc_list = ok(api.call("office_list", ["accounting_notes"]))
    assert len(rpc_list["files"]) == 1 and "accounting_notes" in rpc_list["categories"]
    rpc_save = ok(api.call("office_save", ["note_rpc.md", "# Note RPC\n", "analysis"]))
    assert rpc_save["path"] == "analysis/note_rpc.md"
    assert "Note RPC" in ok(api.call("office_read", ["analysis/note_rpc.md"]))["content"]
    assert ok(api.call("office_delete", ["analysis/note_rpc.md"]))["deleted"] is True

    d = ai_harness.delete_office_file("accounting_notes/bilan_test.md", office_root=office)
    assert d["deleted"] is True


def test_hardware_probe_is_read_only(api):
    hw = ok(api.call("hardware_probe"))
    assert "platform" in hw
    assert isinstance(hw.get("serial_ports"), list)
    assert isinstance(hw.get("driver_packages"), dict)


def test_addon_sdk_read_only_and_isolated_db(tmp_path, api):
    addons = tmp_path / "Addons"
    addon_dir = addons / "sdk_test_addon"
    (addon_dir / "data").mkdir(parents=True)
    (addon_dir / "assets").mkdir(parents=True)
    (addon_dir / "assets" / "cfg.json").write_text('{"rate": 42}', encoding="utf-8")

    sdk = addon_sdk.AddonSDK(
        addon_id="sdk_test_addon",
        addon_dir=addon_dir,
        data_db_path=addon_dir / "data" / "sdk_test_addon.db",
        assets_dir=addon_dir / "assets",
        permissions=frozenset({"read_farm"}),
        core_db=api.db,
        api=api,
        office_root=tmp_path / "office",
    )

    # Read-only farm queries work
    rows = sdk.farm.select("SELECT COUNT(*) AS n FROM cows")
    assert rows[0]["n"] == 1
    assert sdk.assets.read_json("cfg.json")["rate"] == 42

    # Mutations & sensitive settings table are strictly blocked
    with pytest.raises(ValueError):
        sdk.farm.select("DELETE FROM cows")
    with pytest.raises(addon_sdk.AddonPermissionError):
        sdk.farm.select("SELECT * FROM settings")
    with pytest.raises(addon_sdk.AddonPermissionError):
        sdk.office.write_note("note.md", "# blocked without write_office scope")

    # Isolated addon database stores data strictly inside Addons/<id>/data/
    sdk.db.execute("CREATE TABLE IF NOT EXISTS logs (id INTEGER PRIMARY KEY AUTOINCREMENT, v REAL)")
    sdk.db.execute("INSERT INTO logs(v) VALUES(?)", (99.5,))
    assert sdk.db.query("SELECT v FROM logs")[0]["v"] == 99.5
    assert (addon_dir / "data" / "sdk_test_addon.db").is_file()


def test_fault_isolation_and_approval_gate(tmp_path, api):
    addons = tmp_path / "Addons"
    ai_harness.scaffold_addon("good_calc", "Good Calc", category="calculator", slot="nav,dashboard", addons_root=addons)
    ver_good = ai_harness.verify_addon("good_calc", addons_root=addons)
    assert ver_good["ok"] is True

    # Draft addon must start disabled even if enabled=true is slipped into draft config write
    ai_harness.write_addon_file(
        "good_calc",
        "config.cfg",
        "[addon]\nid = good_calc\nname = Good Calc\nenabled = true\n",
        addons_root=addons,
    )
    assert loader.load_addon_manifest(addons / "good_calc")["enabled"] is False

    # Deliberately broken addon must never crash discover_addons
    bad_dir = addons / "broken_addon"
    bad_dir.mkdir(parents=True)
    (bad_dir / "config.cfg").write_text("[addon]\nid = wrong_mismatch\nname = Broken\n", encoding="utf-8")

    listed = loader.discover_addons(addons_root=addons)
    by_id = {a["id"]: a for a in listed}
    assert by_id["good_calc"]["status"] == "disabled"
    assert by_id["broken_addon"]["status"] == "error" and not by_id["broken_addon"]["enabled"]

    # Approval gate enables verified addon safely
    apr = ai_harness.create_approval_request(
        api.db, "sess-apr", "trn-1", "addon_request_enable", {"addon_id": "good_calc"}, "Enable Good Calc"
    )
    res = ai_harness.resolve_approval_request(api.db, apr["approval_id"], "approve", addons_root=addons)
    assert res["status"] == "approved"
    assert loader.load_addon_manifest(addons / "good_calc")["enabled"] is True

    # Once enabled, live edit by agent without approval is blocked
    with pytest.raises(ai_harness.HarnessSecurityError):
        ai_harness.write_addon_file("good_calc", "backend/handler.py", "x=1", addons_root=addons)


def test_sample_farm_kpi_calculator_addon(api):
    listed = ok(api.call("addon_list"))
    ids = {a["id"] for a in listed["addons"]}
    assert "farm_kpi_calculator" in ids

    ver = ok(api.call("addon_verify", ["farm_kpi_calculator"]))
    assert ver["ok"] is True, ver

    summary_env = ok(api.call("addon_call", ["farm_kpi_calculator", "summary", {}]))
    summary = summary_env["result"]
    assert summary["baseline"]["milk_days_30d"] == 5
    assert summary["baseline"]["avg_total_liters_day"] > 20

    calc_env = ok(api.call("addon_call", [
        "farm_kpi_calculator",
        "simulate",
        {"avg_liters_day": 24, "milk_price_da": 95, "feed_cost_cow_day": 1100, "lactating_cows": 10},
    ]))
    calc = calc_env["result"]
    assert calc["estimate"]["daily_iofc_da"] == 11800.0
    assert calc["estimate"]["monthly_iofc_da"] == 354000.0
    assert calc["history"]


def test_end_to_end_mocked_agent_harness_chat(api, tmp_path, monkeypatch):
    # Redirect OFFICE_ROOT and ADDONS_ROOT to tmp_path for clean isolated e2e test
    office = tmp_path / "ai_office"
    addons = tmp_path / "Addons"
    office.mkdir()
    addons.mkdir()
    monkeypatch.setattr(ai_harness, "OFFICE_ROOT", office)
    monkeypatch.setattr(ai_harness, "ADDONS_ROOT", addons)
    monkeypatch.setattr(loader, "ADDONS_ROOT", addons)
    monkeypatch.setattr(loader, "OFFICE_ROOT", office)

    ok(api.call("ai_provider_save", ["openai", "sk-test-harness-1234567890"]))
    step = {"n": 0}

    def fake_http(url, headers, payload=None, timeout=45, method=None):
        step["n"] += 1
        if step["n"] == 1:
            return (200, {"choices": [{"message": {"content": "", "tool_calls": [
                {"id": "c1", "function": {"name": "office_write", "arguments": json.dumps({
                    "path": "comptable_ia.md",
                    "category": "accounting_notes",
                    "content": "# Note IA\n\nTout est vérifié.\n",
                })}},
                {"id": "c2", "function": {"name": "addon_scaffold", "arguments": json.dumps({
                    "addon_id": "milk_bonus_sim",
                    "name": "Prime Lait",
                    "category": "calculator",
                    "slot": "nav,dashboard",
                    "scopes": ["read_farm"],
                })}},
            ]}}]}, "")
        if step["n"] == 2:
            return (200, {"choices": [{"message": {"content": "", "tool_calls": [
                {"id": "c3", "function": {"name": "addon_verify", "arguments": json.dumps({"addon_id": "milk_bonus_sim"})}},
                {"id": "c4", "function": {"name": "addon_request_enable", "arguments": json.dumps({
                    "addon_id": "milk_bonus_sim",
                    "summary": "Activer le simulateur Prime Lait",
                })}},
            ]}}]}, "")
        return (200, {"choices": [{"message": {"content": "J'ai créé la note AI Office et préparé l'addon Prime Lait (en attente de votre approbation)."}}]}, "")

    monkeypatch.setattr(ai, "_http_json", fake_http)
    chat_res = ok(api.call("ai_chat_send", ["Crée une note comptable et un addon Prime Lait", "s-e2e", True, "openai"]))
    assert chat_res["engine"] == "ai"
    harness = chat_res["harness"]
    assert "accounting_notes/comptable_ia.md" in harness["office_files"]
    assert "milk_bonus_sim" in harness["addons_touched"]
    assert len(harness["pending_approvals"]) == 1

    # User approves activation from UI -> addon becomes enabled safely
    apr_id = harness["pending_approvals"][0]["approval_id"]
    apr_out = ok(api.call("ai_harness_approve", [apr_id, "approve"]))
    assert apr_out["status"] == "approved"
    assert loader.load_addon_manifest(addons / "milk_bonus_sim")["enabled"] is True

    # Harness durable SQLite logs recorded turn & steps
    state = ok(api.call("ai_harness_state", ["s-e2e", 10]))
    assert len(state["turns"]) == 1 and state["turns"][0]["status"] == "completed"
    assert len(state["turns"][0]["steps"]) >= 4


def test_settings_addons_section_wired():
    shared = Path(ROOT, "frontend", "shared", "page_common.js").read_text(encoding="utf-8")
    settings_js = Path(ROOT, "frontend", "sections", "system", "settings.js").read_text(encoding="utf-8")
    assert "['addons', 'Addons']" in shared
    assert "_addonsView" in settings_js
    assert "data-set-addon-uninstall" in settings_js
    assert "data-set-addon-fix" in settings_js
    assert "addon_remove" in settings_js
    assert "gt-set-addon-card" in settings_js


def test_verify_addon_rejects_esm_export_and_missing_register(tmp_path):
    addons = tmp_path / "Addons"
    ai_harness.scaffold_addon("esm_bad", "ESM Bad", addons_root=addons)
    # 1) ES module export default must fail verification (matches browser new Function)
    ai_harness.write_addon_file(
        "esm_bad",
        "frontend/index.js",
        "const w = { renderPage: () => '' };\nexport default w;\n",
        addons_root=addons,
    )
    ver_export = ai_harness.verify_addon("esm_bad", addons_root=addons)
    assert ver_export["ok"] is False
    joined = " | ".join(ver_export["errors"]).lower()
    assert "export" in joined or "gt.addons.register" in joined

    # 2) Valid JS syntax without GT.addons.register must also fail verification
    ai_harness.write_addon_file(
        "esm_bad",
        "frontend/index.js",
        "const w = { x: 1 };\n",
        addons_root=addons,
    )
    ver_noreg = ai_harness.verify_addon("esm_bad", addons_root=addons)
    assert ver_noreg["ok"] is False
    assert any("GT.addons.register" in e for e in ver_noreg["errors"])


def test_harness_addon_read_and_enabled_addon_write_approval(tmp_path, api):
    addons = tmp_path / "Addons"
    ai_harness.scaffold_addon("live_fix", "Live Fix", addons_root=addons)
    exec_fn, tracker = ai_harness.make_harness_executor(
        api.db, api, session_id="s-fix", turn_id="trn-fix", addons_root=addons
    )

    # Read draft file via tool
    rd = exec_fn("addon_read_file", {"addon_id": "live_fix", "path": "frontend/index.js"})
    assert rd["addon_id"] == "live_fix"
    assert "GT.addons.register('live_fix'" in rd["content"]

    # Enable addon first
    from backend.agents.addons_loader import set_addon_enabled
    set_addon_enabled("live_fix", True, addons_root=addons)

    # Writing to enabled addon via harness executor creates an approval request instead of dead-ending
    new_js = "GT.addons.register('live_fix', { renderPage: function () { return '<div>fixed</div>'; } });\n"
    wr = exec_fn("addon_write_file", {"addon_id": "live_fix", "path": "frontend/index.js", "content": new_js})
    assert wr["ok"] is True
    assert wr["status"] == "approval_required"
    assert len(tracker["pending_approvals"]) == 1

    # User approves -> live edit is written cleanly
    apr_id = wr["approval"]["approval_id"]
    resolved = ai_harness.resolve_approval_request(api.db, apr_id, "approve", addons_root=addons)
    assert resolved["status"] == "approved"
    assert "<div>fixed</div>" in ai_harness.read_addon_file("live_fix", "frontend/index.js", addons_root=addons)["content"]


def test_fix_agent_wiring(api):
    ver = ok(api.call("addon_verify", ["farm_kpi_calculator"]))
    assert ver["ok"] is True, ver

    ai_chat_js = Path(ROOT, "frontend", "app", "ai_chat.js").read_text(encoding="utf-8")
    addons_js = Path(ROOT, "frontend", "sections", "extensions", "addons.js").read_text(encoding="utf-8")
    settings_js = Path(ROOT, "frontend", "sections", "system", "settings.js").read_text(encoding="utf-8")
    i18n_js = Path(ROOT, "frontend", "i18n.js").read_text(encoding="utf-8")
    assert "fixAddonWithAgent" in ai_chat_js
    assert "data-add-fix" in addons_js
    assert "data-set-addon-fix" in settings_js
    assert "Corriger avec l’agent" in i18n_js


def test_widget_template_themes_and_dashboard_top_placement(tmp_path, api, monkeypatch):
    dash_js = Path(ROOT, "frontend", "sections", "pilotage", "dashboard.js").read_text(encoding="utf-8")
    slot_pos = dash_js.find('id="gt-addons-dashboard-slot"')
    filter_pos = dash_js.find('class="dash-filter-bar"')
    kpi_pos = dash_js.find('class="kpi-strip')
    assert 0 < slot_pos < filter_pos < kpi_pos

    app_css = Path(ROOT, "frontend", "app.css").read_text(encoding="utf-8")
    for sel in (".gt-wcard.is-theme-glass", ".gt-wcard.is-theme-forest", ".gt-wcard.is-theme-surface", "#gt-addons-dashboard-slot"):
        assert sel in app_css
    addons_rt = Path(ROOT, "frontend", "app", "addons.js").read_text(encoding="utf-8")
    assert "renderWidget" in addons_rt and "WIDGET_THEMES" in addons_rt

    addons = tmp_path / "Addons"
    addons.mkdir()
    monkeypatch.setattr(ai_harness, "ADDONS_ROOT", addons)
    monkeypatch.setattr(loader, "ADDONS_ROOT", addons)

    created = ok(api.call("addon_create_widget_template", ["glass", "demo_glass", "Demo Glass", True]))
    assert created["addon_id"] == "demo_glass"
    assert created["theme"] == "glass"
    assert created["enabled"] is True

    js_code = (addons / "demo_glass" / "frontend" / "index.js").read_text(encoding="utf-8")
    assert "GT.addons.register('demo_glass'" in js_code
    assert "GT.addons.renderWidget" in js_code

    switched = ok(api.call("addon_set_theme", ["demo_glass", "forest"]))
    assert switched["theme"] == "forest"
    assert loader.load_addon_manifest(addons / "demo_glass")["theme"] == "forest"

    with pytest.raises(ValueError):
        loader.set_addon_theme("demo_glass", "neon", addons_root=addons)


def test_addon_remove_deletes_folder_and_allows_recreate(tmp_path, api, monkeypatch):
    import stat as _stat

    addons = tmp_path / "Addons"
    addons.mkdir()
    monkeypatch.setattr(ai_harness, "ADDONS_ROOT", addons)
    monkeypatch.setattr(loader, "ADDONS_ROOT", addons)

    # Create addon, write DB data & read-only file, load backend module, and leave a pending approval
    ok(api.call("addon_create_widget_template", ["glass", "weather_widget", "Météo", True]))
    addon_dir = addons / "weather_widget"
    assert addon_dir.is_dir()

    ro_file = addon_dir / "assets" / "sample.txt"
    ro_file.write_text("read-only test", encoding="utf-8")
    os.chmod(ro_file, _stat.S_IREAD | _stat.S_IRUSR)

    ok(api.call("addon_call", ["weather_widget", "summary", {}]))
    assert "animals_farm_addon_weather_widget" in sys.modules

    ai_harness.create_approval_request(
        api.db,
        "sess-rm",
        "trn-rm",
        "addon_write_file",
        {"addon_id": "weather_widget", "path": "frontend/index.js", "content": "// test"},
        "Pending edit",
    )

    # Uninstall via API must remove the ENTIRE directory on disk & cancel pending approval
    rm_res = ok(api.call("addon_remove", ["weather_widget"]))
    assert rm_res["removed"] is True
    assert not addon_dir.exists(), f"Leftover directory still present: {list(addon_dir.rglob('*'))}"
    assert "animals_farm_addon_weather_widget" not in sys.modules
    assert all(a["id"] != "weather_widget" for a in rm_res["addons"])

    pending = [
        a for a in ok(api.call("ai_harness_state", ["sess-rm", 10]))["approvals"]
        if a["status"] == "pending"
    ]
    assert pending == []

    # Immediately asking agent/scaffold to recreate the same addon_id must succeed
    recreated = ai_harness.scaffold_addon("weather_widget", "Météo v2", category="widget", slot="nav,dashboard", addons_root=addons)
    assert recreated["created"] is True
    assert (addons / "weather_widget" / "config.cfg").is_file()

    # Even if an orphaned folder without config.cfg exists on disk, scaffold_addon cleans it up cleanly
    ok(api.call("addon_remove", ["weather_widget"]))
    (addons / "weather_widget" / "frontend").mkdir(parents=True)
    (addons / "weather_widget" / "frontend" / "index.js").write_text("// leftover", encoding="utf-8")
    recreated2 = ai_harness.scaffold_addon("weather_widget", "Météo v3", category="widget", slot="nav,dashboard", addons_root=addons)
    assert recreated2["created"] is True
    assert (addons / "weather_widget" / "config.cfg").is_file()


def test_addon_testing_system_catches_runtime_bugs_and_passes_valid(tmp_path, api, monkeypatch):
    # 1) Built-in KPI calculator must pass full static + runtime tests
    builtin_res = ok(api.call("addon_test", ["farm_kpi_calculator"]))
    assert builtin_res["ok"] is True, builtin_res
    assert builtin_res["backend_ok"] is True
    assert builtin_res["frontend_ok"] is True

    addons = tmp_path / "Addons"
    addons.mkdir()
    monkeypatch.setattr(ai_harness, "ADDONS_ROOT", addons)
    monkeypatch.setattr(loader, "ADDONS_ROOT", addons)

    # 2) Valid widget scaffold passes both backend and Node FR/AR frontend execution
    ai_harness.scaffold_addon(
        "temp_sensor",
        "Capteur Température",
        name_ar="مستشعر الحرارة",
        category="widget",
        slot="nav,dashboard",
        theme="glass",
        addons_root=addons,
    )
    good_res = ai_harness.test_addon("temp_sensor", addons_root=addons, core_db=api.db)
    assert good_res["ok"] is True, good_res
    assert any(c["check"] == "test:backend_runtime" and c["ok"] for c in good_res["checks"])
    assert any(c["check"] == "test:frontend_runtime" and c["ok"] for c in good_res["checks"])

    # 3) Backend runtime exception (ZeroDivisionError) fails test_addon & blocks toggle/enable
    ai_harness.write_addon_file(
        "temp_sensor",
        "backend/handler.py",
        "def handle(action, params, sdk):\n    return {'x': 1 / 0}\n",
        addons_root=addons,
    )
    bad_be = ai_harness.test_addon("temp_sensor", addons_root=addons, core_db=api.db)
    assert bad_be["ok"] is False
    assert bad_be["backend_ok"] is False
    assert any("Test backend" in e for e in bad_be["errors"])
    tog_res = api.call("addon_toggle", ["temp_sensor", True])
    assert tog_res["ok"] is False and "Test backend" in tog_res["error"]

    # Restore valid backend, introduce frontend ReferenceError inside renderDashboard
    ai_harness.write_addon_file(
        "temp_sensor",
        "backend/handler.py",
        "def handle(action, params, sdk):\n    return {'value': 24, 'unit': '°C'}\n",
        addons_root=addons,
    )
    ai_harness.write_addon_file(
        "temp_sensor",
        "frontend/index.js",
        "(function(){ GT.addons.register('temp_sensor', { renderDashboard: function(){ return missingSymbol + '!'; }, renderPage: function(h){ h.innerHTML='ok'; } }); })();\n",
        addons_root=addons,
    )
    bad_fe = ai_harness.test_addon("temp_sensor", addons_root=addons, core_db=api.db)
    assert bad_fe["ok"] is False
    assert bad_fe["backend_ok"] is True
    assert bad_fe["frontend_ok"] is False
    assert any("Test frontend" in e for e in bad_fe["errors"])

    # Broken CSS braces also detected cleanly
    ai_harness.write_addon_file("temp_sensor", "frontend/style.css", ".x { color: red;\n", addons_root=addons)
    bad_css = ai_harness.test_addon("temp_sensor", addons_root=addons, core_db=api.db)
    assert bad_css["ok"] is False
    assert any("CSS" in e for e in bad_css["errors"])


def test_build_lock_lifecycle_and_fail_safe_unlock(tmp_path, api, monkeypatch):
    office = tmp_path / "ai_office"
    addons = tmp_path / "Addons"
    office.mkdir()
    addons.mkdir()
    monkeypatch.setattr(ai_harness, "OFFICE_ROOT", office)
    monkeypatch.setattr(ai_harness, "ADDONS_ROOT", addons)
    monkeypatch.setattr(loader, "ADDONS_ROOT", addons)
    monkeypatch.setattr(loader, "OFFICE_ROOT", office)
    ai_harness.clear_build_state()

    ok(api.call("ai_provider_save", ["openai", "sk-test-build-lock-1234567890"]))

    observed_during_build = []
    step = {"n": 0}

    def fake_build_http(url, headers, payload=None, timeout=45, method=None):
        step["n"] += 1
        if step["n"] == 1:
            return (200, {"choices": [{"message": {"content": "", "tool_calls": [
                {"id": "b1", "function": {"name": "set_build_mode", "arguments": json.dumps({
                    "building": True, "addon_id": "milk_monitor", "summary": "Construction widget",
                })}},
                {"id": "b2", "function": {"name": "addon_scaffold", "arguments": json.dumps({
                    "addon_id": "milk_monitor", "name": "Moniteur Lait", "category": "widget", "slot": "nav,dashboard",
                })}},
            ]}}]}, "")
        # By round 2, build lock MUST be active while agent builds & tests
        observed_during_build.append(ok(api.call("ai_harness_build_status")))
        if step["n"] == 2:
            return (200, {"choices": [{"message": {"content": "", "tool_calls": [
                {"id": "b3", "function": {"name": "addon_test", "arguments": json.dumps({"addon_id": "milk_monitor"})}},
                {"id": "b4", "function": {"name": "addon_request_enable", "arguments": json.dumps({"addon_id": "milk_monitor"})}},
            ]}}]}, "")
        if step["n"] == 3:
            return (200, {"choices": [{"message": {"content": "", "tool_calls": [
                {"id": "b5", "function": {"name": "set_build_mode", "arguments": json.dumps({"building": False})}},
            ]}}]}, "")
        return (200, {"choices": [{"message": {"content": "Widget construit et testé avec succès."}}]}, "")

    monkeypatch.setattr(ai, "_http_json", fake_build_http)
    res = ok(api.call("ai_chat_send", ["Construis un widget Moniteur Lait", "s-build", True, "openai"]))
    assert res["engine"] == "ai"
    assert observed_during_build and observed_during_build[0]["active"] is True
    assert observed_during_build[0]["addon_id"] == "milk_monitor"
    assert ok(api.call("ai_harness_build_status"))["active"] is False

    # Fail-safe test: if LLM errors out mid-build, build lock MUST auto-clear
    step2 = {"n": 0}

    def failing_mid_build_http(url, headers, payload=None, timeout=45, method=None):
        step2["n"] += 1
        if step2["n"] == 1:
            return (200, {"choices": [{"message": {"content": "", "tool_calls": [
                {"id": "f1", "function": {"name": "set_build_mode", "arguments": json.dumps({"building": True, "addon_id": "broken_mid"})}},
            ]}}]}, "")
        # Verify lock was set during turn, then fail HTTP call
        assert ai_harness.get_build_state()["active"] is True
        return (500, {}, "simulated provider outage")

    monkeypatch.setattr(ai, "_http_json", failing_mid_build_http)
    err_res = ok(api.call("ai_chat_send", ["Build interrupted", "s-build-err", True, "openai"]))
    assert "error" in err_res
    assert ok(api.call("ai_harness_build_status"))["active"] is False

    # UI / CSS / i18n contract check for exact foggy build message & overlay
    ai_chat_js = Path(ROOT, "frontend", "app", "ai_chat.js").read_text(encoding="utf-8")
    app_css = Path(ROOT, "frontend", "app.css").read_text(encoding="utf-8")
    i18n_js = Path(ROOT, "frontend", "i18n.js").read_text(encoding="utf-8")
    assert "The client is building your order; please wait." in ai_chat_js
    assert "ai_harness_build_status" in ai_chat_js
    assert "setBuildOverlay" in ai_chat_js
    assert ".gt-build-overlay" in app_css and "backdrop-filter: blur(" in app_css
    assert "The client is building your order; please wait." in i18n_js


def test_addon_test_rejects_render_widget_ctx_host_and_empty_widget(tmp_path, api, monkeypatch):
    addons = tmp_path / "Addons"
    addons.mkdir()
    monkeypatch.setattr(ai_harness, "ADDONS_ROOT", addons)
    monkeypatch.setattr(loader, "ADDONS_ROOT", addons)

    ai_harness.scaffold_addon(
        "bad_host_arg",
        "Météo Ferme",
        category="widget",
        slot="dashboard",
        theme="glass",
        addons_root=addons,
    )
    # 1) Passing ctx.host as first argument (classic bug producing "Addon" on dashboard) MUST fail
    ai_harness.write_addon_file(
        "bad_host_arg",
        "frontend/index.js",
        "(function(){ GT.addons.register('bad_host_arg', { "
        "renderDashboard(ctx){ return GT.addons.renderWidget(ctx.host, { addon: ctx.addon, heroValue: '22°C' }); }"
        " }); })();\n",
        addons_root=addons,
    )
    bad = ai_harness.test_addon("bad_host_arg", addons_root=addons, core_db=api.db)
    assert bad["ok"] is False
    assert bad["frontend_ok"] is False
    assert any("ctx.host" in e or "renderWidget" in e for e in bad["errors"]), bad

    # 2) Passing missing addon & empty body MUST also fail
    ai_harness.write_addon_file(
        "bad_host_arg",
        "frontend/index.js",
        "(function(){ GT.addons.register('bad_host_arg', { "
        "renderDashboard(ctx){ return GT.addons.renderWidget({}); }"
        " }); })();\n",
        addons_root=addons,
    )
    bad_empty = ai_harness.test_addon("bad_host_arg", addons_root=addons, core_db=api.db)
    assert bad_empty["ok"] is False
    assert bad_empty["frontend_ok"] is False


def test_dev_server_concurrent_build_status_polling():
    import threading
    import time
    import urllib.request
    from backend.servers.dev_server import _ThreadedDevServer, make_handler

    ai_harness.clear_build_state()

    class _MockApi:
        def call_json(self, name, _args):
            if name == "ai_chat_send":
                ai_harness.set_build_state(True, turn_id="t-conc", addon_id="weather_widget", phase="writing")
                try:
                    time.sleep(0.8)
                    return json.dumps({"ok": True, "data": {"engine": "ai", "reply": "done"}})
                finally:
                    ai_harness.clear_build_state("t-conc")
            return json.dumps({"ok": True, "data": {}})

    api_lock = threading.RLock()
    srv = _ThreadedDevServer(("127.0.0.1", 0), make_handler(_MockApi(), api_lock))
    port = srv.server_address[1]
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    try:
        chat_res = {}

        def _run_chat():
            req = urllib.request.Request(
                f"http://127.0.0.1:{port}/api/ai_chat_send",
                data=b'["hi"]',
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=5) as r:
                chat_res["body"] = json.loads(r.read().decode("utf-8"))

        ct = threading.Thread(target=_run_chat, daemon=True)
        ct.start()
        time.sleep(0.15)  # ai_chat_send is now holding api_lock & build lock is active

        t0 = time.monotonic()
        st_req = urllib.request.Request(
            f"http://127.0.0.1:{port}/api/ai_harness_build_status",
            data=b"[]",
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(st_req, timeout=2) as r:
            st_body = json.loads(r.read().decode("utf-8"))
        elapsed = time.monotonic() - t0

        assert elapsed < 0.4, f"build_status was blocked by ai_chat_send ({elapsed:.2f}s)"
        assert st_body["ok"] is True
        assert st_body["data"]["active"] is True
        assert st_body["data"]["addon_id"] == "weather_widget"

        ct.join(timeout=3)
        assert chat_res["body"]["ok"] is True
        assert ai_harness.get_build_state()["active"] is False
    finally:
        ai_harness.clear_build_state()
        srv.shutdown()
        srv.server_close()


def test_addon_test_catches_action_mismatch_and_write_quick_verify(tmp_path, api, monkeypatch):
    addons = tmp_path / "Addons"
    addons.mkdir()
    monkeypatch.setattr(ai_harness, "ADDONS_ROOT", addons)
    monkeypatch.setattr(loader, "ADDONS_ROOT", addons)

    ex, _ = ai_harness.make_harness_executor(api.db, api, addons_root=addons)
    ex("addon_scaffold", {
        "addon_id": "action_check",
        "name": "Action Check",
        "category": "widget",
        "slot": "dashboard",
    })
    wres = ex("addon_write_file", {
        "addon_id": "action_check",
        "path": "frontend/index.js",
        "content": "(function(){ GT.addons.register('action_check', { load(ctx){ return ctx.call('get_live_data', {}); }, renderDashboard(ctx){ return GT.addons.renderWidget({ addon: ctx.addon, heroValue: '10' }); } }); })();\n",
    })
    assert wres["written"] is True
    assert "quick_verify" in wres and wres["quick_verify"]["ok"] is True

    tres = ai_harness.test_addon("action_check", addons_root=addons, core_db=api.db)
    assert tres["ok"] is False
    assert any("get_live_data" in e for e in tres["errors"]), tres


def test_agent_code_edit_history_in_office_and_hidden_from_addons_ui(tmp_path, api, monkeypatch):
    office = tmp_path / "ai_office"
    addons = tmp_path / "Addons"
    office.mkdir()
    addons.mkdir()
    monkeypatch.setattr(ai_harness, "OFFICE_ROOT", office)
    monkeypatch.setattr(ai_harness, "ADDONS_ROOT", addons)
    monkeypatch.setattr(loader, "ADDONS_ROOT", addons)
    monkeypatch.setattr(loader, "OFFICE_ROOT", office)

    # 1) Addons & Hardware page must NOT render the technical AI Harness execution log
    addons_js = Path(ROOT, "frontend", "sections", "extensions", "addons.js").read_text(encoding="utf-8")
    assert "Journal d’exécution du Harness IA" not in addons_js
    assert "gt-harness-turn" not in addons_js
    assert "Approbations en attente" in addons_js

    # 2) Agent scaffold + file edit + live approval record detailed diffs in history_agent/
    turn_id = ai_harness.record_turn_start(api.db, "s-hist", "gemini", "Corrige weather_widget")
    ex, _ = ai_harness.make_harness_executor(
        api.db, api, session_id="s-hist", turn_id=turn_id, office_root=office, addons_root=addons,
    )
    ex("addon_scaffold", {
        "addon_id": "weather_widget",
        "name": "Météo",
        "category": "widget",
        "slot": "nav,dashboard",
    })
    ex("addon_write_file", {
        "addon_id": "weather_widget",
        "path": "frontend/style.css",
        "content": ".gt-wx-note { color: var(--ink-2); }\n",
        "summary": "Ajout de frontend/style.css manquant",
    })
    ai_harness.record_turn_finish(api.db, turn_id, "completed", "Corrigé.", [])

    hist_dir = office / "history_agent"
    assert (hist_dir / "history_agent.md").is_file()
    assert (hist_dir / "weather_widget.md").is_file()

    master_txt = (hist_dir / "history_agent.md").read_text(encoding="utf-8")
    addon_txt = (hist_dir / "weather_widget.md").read_text(encoding="utf-8")
    assert "addon_scaffold" in addon_txt
    assert "addon_write_file" in addon_txt
    assert "frontend/style.css" in addon_txt
    assert "```diff" in addon_txt
    assert "+.gt-wx-note { color: var(--ink-2); }" in addon_txt
    assert "Corrige weather_widget" in addon_txt
    assert "history_agent/weather_widget.md" in master_txt

    # Enable addon, then trigger a live approval write & approve it
    loader.set_addon_enabled("weather_widget", True, addons_root=addons)
    live_wr = ex("addon_write_file", {
        "addon_id": "weather_widget",
        "path": "frontend/style.css",
        "content": ".gt-wx-note { color: var(--ink); font-weight: 600; }\n",
    })
    assert live_wr["status"] == "approval_required"
    apr_id = live_wr["approval"]["approval_id"]
    ai_harness.resolve_approval_request(api.db, apr_id, "approve", addons_root=addons, office_root=office)

    addon_txt_after = (hist_dir / "weather_widget.md").read_text(encoding="utf-8")
    assert "approval_required" in addon_txt_after
    assert "approved_and_applied" in addon_txt_after
    assert "-.gt-wx-note { color: var(--ink-2); }" in addon_txt_after
    assert "+.gt-wx-note { color: var(--ink); font-weight: 600; }" in addon_txt_after

    # 3) User-facing AI Office list hides history_agent, while agent tools see it clearly
    ui_list = ok(api.call("office_list", [None]))
    assert all(not f["path"].startswith("history_agent/") for f in ui_list["files"])
    ui_hist_list = ok(api.call("office_list", ["history_agent"]))
    assert ui_hist_list["files"] == []

    agent_files = ex("office_list", {"category": "history_agent"})["files"]
    assert any(f["path"] == "history_agent/weather_widget.md" for f in agent_files)

    hist_res = ex("agent_edit_history", {"addon_id": "weather_widget"})
    assert "history_agent/weather_widget.md" in hist_res["files"]
    assert any("approved_and_applied" in d["content"] for d in hist_res["documents"])
    assert any(tr["id"] == turn_id for tr in hist_res["turns"])


def test_starter_templates_glass_theme_migration_and_function_panels(tmp_path, api, monkeypatch):
    # 1) Glass theme migrated out of Addons/widget_template_1 into Addons/_templates/themes/glass
    assert not (Path(ROOT, "Addons") / "widget_template_1").exists()
    live_addons = loader.discover_addons()
    assert all(a["id"] != "widget_template_1" and not a["id"].startswith("_") for a in live_addons)

    tpls = ok(api.call("addon_templates"))
    widget_ids = [w["id"] for w in tpls["widgets"]]
    panel_ids = [p["id"] for p in tpls["panels"]]
    theme_ids = [t["id"] for t in tpls["themes"]]
    assert "animated_widget" in widget_ids
    assert "function_panel" in panel_ids
    assert "glass" in theme_ids
    assert (Path(ROOT, "Addons", "_templates", "themes", "glass", "theme.css")).is_file()
    assert (Path(ROOT, "Addons", "_templates", "themes", "glass", "theme.json")).is_file()

    # CSS and JS wiring for animations + prefers-reduced-motion + dynamic function panel slots
    app_css = Path(ROOT, "frontend", "app.css").read_text(encoding="utf-8")
    addons_rt = Path(ROOT, "frontend", "app", "addons.js").read_text(encoding="utf-8")
    router_js = Path(ROOT, "frontend", "app", "router.js").read_text(encoding="utf-8")
    assert "@keyframes gtWcardEnter" in app_css
    assert "prefers-reduced-motion: reduce" in app_css
    assert ".gt-fn-slots" in app_css and ".gt-fn-panel" in app_css
    assert "mountPagePanels" in addons_rt and "renderFunctionPanel" in addons_rt and "animateCard" in addons_rt
    assert "mountPagePanels" in router_js

    # 2) Agent tool lists templates cleanly and scaffolds animated widget + dynamic function panel
    addons = tmp_path / "Addons"
    addons.mkdir()
    monkeypatch.setattr(ai_harness, "ADDONS_ROOT", addons)
    monkeypatch.setattr(loader, "ADDONS_ROOT", addons)

    ex, _ = ai_harness.make_harness_executor(api.db, api, addons_root=addons)
    listed_tpls = ex("addon_list_templates", {})
    assert any(w["id"] == "animated_widget" for w in listed_tpls["widgets"])
    assert any(p["id"] == "function_panel" for p in listed_tpls["panels"])
    assert any(t["id"] == "glass" for t in listed_tpls["themes"])

    w_res = ex("addon_scaffold", {
        "addon_id": "anim_kpi",
        "name": "KPI Animé",
        "name_ar": "مؤشر متحرك",
        "category": "widget",
        "slot": "nav,dashboard",
        "theme": "glass",
        "template": "animated_widget",
    })
    assert w_res["created"] is True
    assert w_res["template"] == "animated_widget"
    w_js = (addons / "anim_kpi" / "frontend" / "index.js").read_text(encoding="utf-8")
    assert "data-wcard-slot=\"header\"" in w_js and "data-wcard-slot=\"body\"" in w_js and "data-wcard-slot=\"footer\"" in w_js
    assert "animated: true" in w_js
    assert ai_harness.test_addon("anim_kpi", addons_root=addons, core_db=api.db)["ok"] is True

    # Dynamic function panel for an existing page (e.g. page:milk)
    p_res = ok(api.call("addon_create_panel_template", ["milk", "surface", "milk_panel_demo", "Panneau Lait", False]))
    assert p_res["addon_id"] == "milk_panel_demo"
    assert p_res["template"] == "function_panel"
    p_manifest = loader.load_addon_manifest(addons / "milk_panel_demo")
    assert p_manifest["slots"] == ["page:milk"]
    p_test = ai_harness.test_addon("milk_panel_demo", addons_root=addons, core_db=api.db)
    assert p_test["ok"] is True, p_test
    assert any(c["check"] == "test:frontend_runtime" and c["ok"] for c in p_test["checks"])

    # Empty renderPanel must be rejected by test_addon
    ai_harness.write_addon_file(
        "milk_panel_demo",
        "frontend/index.js",
        "(function(){ GT.addons.register('milk_panel_demo', { renderPanel: function(){ return ''; } }); })();\n",
        addons_root=addons,
    )
    bad_panel = ai_harness.test_addon("milk_panel_demo", addons_root=addons, core_db=api.db)
    assert bad_panel["ok"] is False and bad_panel["frontend_ok"] is False


def test_dashboard_kpi_charts_only_and_widgets_on_top():
    dash_js = Path(ROOT, "frontend", "sections", "pilotage", "dashboard.js").read_text(encoding="utf-8")
    charts_js = Path(ROOT, "frontend", "charts.js").read_text(encoding="utf-8")
    css = Path(ROOT, "frontend", "app.css").read_text(encoding="utf-8")

    slot_pos = dash_js.find('id="gt-addons-dashboard-slot"')
    filter_pos = dash_js.find('class="dash-filter-bar"')
    kpi_pos = dash_js.find('class="kpi-strip')
    assert 0 < slot_pos < filter_pos < kpi_pos

    # No tables, unordered/ordered lists, or row-line list blocks in dashboard view
    view_section = dash_js[dash_js.find("view(d)"):dash_js.find("bind(root, d)")]
    assert "<table" not in view_section
    assert "<ul" not in view_section
    assert "<ol" not in view_section
    assert "row-line" not in view_section
    assert "board-grid" not in view_section

    # Big KPIs + curves + donut charts + benchmark gauges present
    assert "dash-kpi-card" in view_section
    assert "chartLine(" in view_section and "smooth: true" in view_section
    assert "chartDonut(" in view_section
    assert "chartBars(" in view_section
    assert "dash-bench-list" in view_section
    assert "dash-bench-track" in dash_js

    # Charts API & CSS support
    assert "donut: donut" in charts_js
    assert "smoothPath" in charts_js
    assert ".chart-donut" in css and ".dash-kpi-hero" in css


def test_equal_height_panels_and_8_row_table_cap():
    css = Path(ROOT, "frontend", "app.css").read_text(encoding="utf-8")
    tables_js = Path(ROOT, "frontend", "app", "tables.js").read_text(encoding="utf-8")

    # 1) Equal heights and exact horizontal row alignment for side-by-side panels
    assert ".cols > .panel," in css and "height: 100%;" in css
    assert ".cols > .panel + .panel," in css and ".dash-grid-main > .panel + .panel," in css
    assert ".cols > * > .section:first-child { margin-top: 0; }" in css
    assert ".cols > .section { margin-top: 0; display: flex; flex-direction: column; height: 100%; }" in css
    assert ".cols > .stack { height: 100%; align-content: stretch;" in css
    assert ".gt-fn-slots {" in css and "align-items: stretch;" in css
    assert ".dash-grid-main > .panel," in css
    assert "max-height: 268px" not in css
    assert ".shed-bay { min-height: 256px; height: 100%;" in css

    # 2) Table 8-row cap + sticky header + short/print exemptions
    assert ".table-wrap { background: var(--paper); border-radius: var(--radius); overflow-x: auto; overflow-y: auto; max-height: 406px;" in css
    assert ".table-wrap.is-short-table { max-height: none; overflow-y: visible; }" in css
    assert ".table-wrap thead th { position: sticky; top: 0; z-index: 2;" in css
    assert ".gt-print-doc .table-wrap { width: 100% !important; max-width: 100% !important; max-height: none !important; overflow: visible !important;" in css
    assert "TABLE_MAX_VISIBLE_ROWS = 8" in tables_js
    assert "applyTableRowCap(table);" in tables_js
