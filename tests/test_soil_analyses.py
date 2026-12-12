from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

SERVER_DIR = Path(__file__).resolve().parent.parent
if str(SERVER_DIR) not in sys.path:
    sys.path.insert(0, str(SERVER_DIR))

from asstant import ai_harness, farm_bot
from backend.core.db import DB
from services import farm_expansion as fe
from backend.api import FarmApi


class TestSoilAnalyses(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory(prefix="test_soil_")
        self.tmp_path = Path(self.tmp.name)
        self.db_path = self.tmp_path / "animals_farm.db"
        self.db = DB(self.db_path)
        self.api = FarmApi(self.db, frontend="test")

    def tearDown(self) -> None:
        try:
            self.db.con.close()
        except Exception:
            pass
        try:
            self.tmp.cleanup()
        except Exception:
            pass

    def _ok(self, res: dict):
        self.assertTrue(res.get("ok"), msg=f"Expected ok=True, got: {res}")
        return res.get("data")

    def test_schema_and_existing_tables_intact(self):
        tables = {
            r[0]
            for r in self.db.con.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
        }
        self.assertIn("soil_analyses", tables)
        self.assertIn("cows", tables)
        self.assertIn("crop_types", tables)

        # Ensure existing tables work untouched
        cow_id = self.db.insert("cows", {"number": "COW-SOIL-1", "race": "Holstein"})
        self.assertGreater(cow_id, 0)

    def test_crud_tds_fallback_and_validation(self):
        # Validation: requires at least one metric
        with self.assertRaises(ValueError):
            fe.save_soil_analysis(self.db, {"zone_code": "PLOT-A"})

        saved = fe.save_soil_analysis(self.db, {
            "zone_code": "PLOT-A",
            "sensor_id": "SENS-01",
            "reading_at": "2026-11-20T08:00",
            "event_tag": "before",
            "intervention_ref": "FERT-01",
            "nitrogen_ppm": 20.0,
            "phosphorus_ppm": 15.0,
            "potassium_ppm": 100.0,
            "ph": 5.5,
            "tds_ppm": 1920.0,  # 1920 / 640 = 3.0 dS/m
            "vwc_pct": 14.0,
            "matric_potential_kpa": 65.0,  # positive tension treated as -65 kPa suction
            "soil_temp_c": 21.5,
            "notes": "Baseline deficient sample",
        })
        self.assertEqual(saved["zone_code"], "PLOT-A")
        self.assertAlmostEqual(saved["ec_ds_m"], 3.0, places=2)
        self.assertEqual(saved["tds_ppm_est"], 1920.0)

        diag = fe.diagnose_soil_reading(saved, lang="fr")
        self.assertTrue(diag["has_data"])
        self.assertEqual(diag["by_key"]["matric_potential_kpa"]["effective_value"], -65.0)
        self.assertTrue(len(diag["needs"]) >= 4)
        self.assertTrue(any("luzerne" in x.lower() or "légumineuses" in x.lower() for x in diag["bad_for"]))

        diag_ar = fe.diagnose_soil_reading(saved, lang="ar")
        self.assertTrue(diag_ar["has_data"])
        self.assertTrue(len(diag_ar["good_for"]) >= 1)
        self.assertTrue(len(diag_ar["bad_for"]) >= 1)

        # Update & delete
        upd = fe.save_soil_analysis(self.db, {
            "id": saved["id"],
            "zone_code": "PLOT-A",
            "nitrogen_ppm": 45.0,
            "reading_at": "2026-11-20T08:30",
        })
        self.assertEqual(upd["id"], saved["id"])
        self.assertEqual(upd["nitrogen_ppm"], 45.0)
        self.assertTrue(fe.delete_soil_analysis(self.db, saved["id"]))
        self.assertEqual(fe.list_soil_analyses(self.db), [])

    def test_sensor_batch_ingestion_and_before_after_comparison(self):
        csv_payload = "\n".join([
            "zone,sensor,reading_at,event_tag,intervention,n,p,k,ph,ec,vwc,tension,temp,notes",
            "PLOT-N1,SENS-10,2026-11-20T07:00,before,IRR-1,19,14,105,6.0,0.35,14.5,-64,20.0,Avant intervention",
            "PLOT-N1,SENS-10,2026-11-25T07:00,after,IRR-1,48,34,195,6.7,1.05,29.5,-22,20.5,Apres fertigation",
        ])
        res = fe.ingest_soil_readings(self.db, csv_payload)
        self.assertTrue(res["ok"])
        self.assertEqual(res["imported"], 2)
        self.assertEqual(res["inserted"], 2)

        # Also test JSON list ingestion with a second zone
        json_res = fe.ingest_soil_readings(self.db, [
            {"zone_code": "PLOT-S2", "sensor_id": "SENS-20", "reading_at": "2026-11-21T09:00", "event_tag": "baseline", "nitrogen_ppm": 40, "ph": 6.8, "vwc_pct": 28, "soil_temp_c": 19},
            {"zone_code": "PLOT-S2", "sensor_id": "SENS-20", "reading_at": "2026-11-26T09:00", "event_tag": "after", "nitrogen_ppm": 52, "ph": 6.9, "vwc_pct": 31, "soil_temp_c": 19.5},
        ])
        self.assertEqual(json_res["imported"], 2)

        ov = fe.soil_overview(self.db, zone_code="PLOT-N1", lang="fr")
        self.assertEqual(ov["summary"]["zones_count"], 2)
        self.assertEqual(ov["summary"]["filtered_readings"], 2)
        self.assertEqual(ov["latest"]["event_tag"], "after")
        self.assertEqual(ov["diagnostics"]["grade"], "optimal")

        comp = ov["default_compare"]
        self.assertTrue(comp["ok"])
        self.assertEqual(comp["verdict"], "improved")
        self.assertGreater(comp["score_after"], comp["score_before"])
        self.assertGreater(comp["score_delta"], 0)
        self.assertGreaterEqual(comp["improved_count"], 5)

        # Explicit comparison by dates
        comp_dates = fe.compare_soil_readings(
            self.db,
            zone_code="PLOT-N1",
            before_date="2026-11-21",
            after_date="2026-11-26",
            lang="en",
        )
        self.assertTrue(comp_dates["ok"])
        self.assertEqual(comp_dates["before"]["id"], res["ids"][0])
        self.assertEqual(comp_dates["after"]["id"], res["ids"][1])

    def test_rpc_api_and_ai_office_report_and_assistant(self):
        # Create sample records via RPC @expose dispatch
        r1 = self._ok(self.api.call("save_soil_analysis", [{
            "zone_code": "PARCEL-LAB",
            "sensor_id": "CAP-01",
            "reading_at": "2026-11-18T08:00",
            "event_tag": "before",
            "nitrogen_ppm": 22.0,
            "phosphorus_ppm": 15.0,
            "potassium_ppm": 115.0,
            "ph": 5.7,
            "ec_ds_m": 0.45,
            "vwc_pct": 16.0,
            "matric_potential_kpa": -58.0,
            "soil_temp_c": 19.5,
        }]))
        r2 = self._ok(self.api.call("save_soil_analysis", [{
            "zone_code": "PARCEL-LAB",
            "sensor_id": "CAP-01",
            "reading_at": "2026-11-24T08:00",
            "event_tag": "after",
            "nitrogen_ppm": 50.0,
            "phosphorus_ppm": 35.0,
            "potassium_ppm": 190.0,
            "ph": 6.6,
            "ec_ds_m": 1.1,
            "vwc_pct": 28.0,
            "matric_potential_kpa": -24.0,
            "soil_temp_c": 20.0,
        }]))

        ov_rpc = self._ok(self.api.call("soil_overview", ["PARCEL-LAB"]))
        self.assertEqual(len(ov_rpc["readings"]), 2)
        comp_rpc = self._ok(self.api.call("compare_soil_readings", [r1["id"], r2["id"], "PARCEL-LAB"]))
        self.assertTrue(comp_rpc["ok"])
        self.assertEqual(comp_rpc["verdict"], "improved")

        # Generate AI Office report into temporary office root via ai_harness & service
        office_dir = self.tmp_path / "ai_office"
        rep = fe.generate_soil_lab_report(
            self.db,
            zone_code="PARCEL-LAB",
            before_id=r1["id"],
            after_id=r2["id"],
            lang="fr",
            save_to_office=True,
            office_root=office_dir,
        )
        self.assertTrue(rep["ok"])
        self.assertIn("PARCEL-LAB", rep["markdown"])
        self.assertIn("Comparaison Avant / Après", rep["markdown"])
        md_path = office_dir / "analysis" / rep["filename"]
        self.assertTrue(md_path.is_file())

        # External AI harness tools
        tool_names = {(t.get("function") or {}).get("name") or t.get("name") for t in ai_harness.harness_tool_definitions()}
        self.assertTrue({"soil_lab_overview", "soil_compare_periods", "soil_generate_lab_report"}.issubset(tool_names))

        executor, _tracker = ai_harness.make_harness_executor(self.db, self.api, office_root=office_dir)
        tool_ov = executor("soil_lab_overview", {"zone_code": "PARCEL-LAB", "lang": "en"})
        self.assertEqual(tool_ov["summary"]["filtered_readings"], 2)
        self.assertTrue(tool_ov["diagnostics"]["has_data"])

        tool_cmp = executor("soil_compare_periods", {"zone_code": "PARCEL-LAB", "lang": "en"})
        self.assertTrue(tool_cmp["ok"])
        self.assertEqual(tool_cmp["verdict"], "improved")

        tool_rep = executor("soil_generate_lab_report", {"zone_code": "PARCEL-LAB", "lang": "ar"})
        self.assertTrue(tool_rep["ok"])
        self.assertTrue((office_dir / "analysis" / tool_rep["filename"]).is_file())

        # Local assistant query engine (overview, before/after compare, Arabic suitability)
        from asstant import farm_query_engine
        ans_ov = farm_query_engine.execute_query(
            {"domain": "soil", "raw": "analyse du sol PARCEL-LAB", "filters": {}},
            db=self.db,
            lang="fr",
        )
        self.assertIsNotNone(ans_ov)
        self.assertIn("PARCEL-LAB", ans_ov.get("reply", ""))
        self.assertTrue(any("Azote" in str(tbl) or "N" in str(tbl) for tbl in (ans_ov["data"].get("tables") or [])))
        self.assertEqual((ans_ov["data"].get("chart") or {}).get("kind"), "line")

        ans_cmp = farm_query_engine.execute_query(
            {"domain": "soil", "operation": "compare", "raw": "comparer avant et après analyse du sol PARCEL-LAB", "filters": {}},
            db=self.db,
            lang="fr",
        )
        self.assertIsNotNone(ans_cmp)
        cmp_chart = ans_cmp["data"].get("chart") or {}
        self.assertEqual(cmp_chart.get("kind"), "bars")
        self.assertEqual(cmp_chart.get("mode"), "grouped")

        ans_ar = farm_query_engine.execute_query(
            {"domain": "soil", "raw": "تحليل التربة للمنطقة PARCEL-LAB وما هي المحاصيل المناسبة", "filters": {}},
            db=self.db,
            lang="ar",
        )
        self.assertIsNotNone(ans_ar)
        self.assertIn("PARCEL-LAB", ans_ar.get("reply", ""))

        # Delete via RPC
        self.assertTrue(self._ok(self.api.call("delete_soil_analysis", [r1["id"]])))

    def test_http_soil_collector_endpoints(self):
        import threading
        import urllib.request
        from http.server import ThreadingHTTPServer
        from backend.servers import preview_server

        handler_cls = preview_server._make_threaded_handler(self.api, threading.RLock())
        srv = ThreadingHTTPServer(("127.0.0.1", 0), handler_cls)
        port = srv.server_address[1]
        th = threading.Thread(target=srv.serve_forever, daemon=True)
        th.start()
        try:
            body = json.dumps({
                "zone_code": "SENSOR-HTTP",
                "sensor_id": "SENS-HTTP-9",
                "reading_at": "2026-11-28T09:15",
                "event_tag": "irrigation",
                "nitrogen_ppm": 44,
                "phosphorus_ppm": 30,
                "potassium_ppm": 185,
                "ph": 6.8,
                "ec_ds_m": 0.95,
                "vwc_pct": 29.0,
                "matric_potential_kpa": -20.0,
                "soil_temp_c": 19.0,
            }).encode("utf-8")
            req = urllib.request.Request(
                f"http://127.0.0.1:{port}/api/soil/ingest",
                data=body,
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=5) as resp:
                post_res = json.loads(resp.read().decode("utf-8"))
            self.assertTrue(post_res["ok"])
            self.assertEqual(post_res["data"]["imported"], 1)

            with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/soil/overview?zone_code=SENSOR-HTTP&lang=fr", timeout=5) as resp:
                get_res = json.loads(resp.read().decode("utf-8"))
            self.assertTrue(get_res["ok"])
            self.assertEqual(get_res["data"]["summary"]["filtered_readings"], 1)
            self.assertEqual(get_res["data"]["latest"]["sensor_id"], "SENS-HTTP-9")

            # POST /api/soil/detect
            det_req = urllib.request.Request(
                f"http://127.0.0.1:{port}/api/soil/detect",
                data=json.dumps({
                    "protocols": ["wifi", "lora", "cable"],
                    "probes": {"skip_network": True, "lora": [{"sensor_id": "LORA-HTTP-1", "node_id": "DEV-99"}]},
                }).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(det_req, timeout=5) as resp:
                det_res = json.loads(resp.read().decode("utf-8"))
            self.assertTrue(det_res["ok"])
            self.assertGreaterEqual(det_res["data"]["counts"]["lora"], 1)

            # POST /api/soil/elements
            el_req = urllib.request.Request(
                f"http://127.0.0.1:{port}/api/soil/elements",
                data=json.dumps({
                    "action": "add",
                    "element_key": "http_vwc_card",
                    "element_type": "kpi_card",
                    "title": "Humidité VWC",
                    "config": {"metric_key": "vwc_pct"},
                }).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(el_req, timeout=5) as resp:
                el_res = json.loads(resp.read().decode("utf-8"))
            self.assertTrue(el_res["ok"])
            self.assertEqual(el_res["data"]["element"]["element_key"], "http_vwc_card")
        finally:
            srv.shutdown()
            srv.server_close()

    def test_detect_material_and_server_sensor_control(self):
        import threading
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

        class FakeWifiSensorHandler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):
                body = json.dumps({
                    "sensor_id": "WIFI-SOIL-LIVE1",
                    "name": "ESP32 Soil Probe",
                    "nitrogen_ppm": 40.0,
                    "phosphorus_ppm": 30.0,
                    "potassium_ppm": 180.0,
                    "ph": 6.5,
                    "ec_ds_m": 1.0,
                    "vwc_pct": 25.0,
                    "matric_potential_kpa": -20.0,
                    "soil_temp_c": 21.0,
                }).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        srv = ThreadingHTTPServer(("127.0.0.1", 0), FakeWifiSensorHandler)
        port = srv.server_address[1]
        th = threading.Thread(target=srv.serve_forever, daemon=True)
        th.start()
        try:
            addons_dir = self.tmp_path / "Addons"
            addons_dir.mkdir(parents=True, exist_ok=True)
            scan = fe.detect_soil_materials(
                self.db,
                protocols=["wifi", "lora", "cable"],
                probes={
                    "skip_network": True,
                    "wifi": [f"http://127.0.0.1:{port}/read"],
                    "lora": [{"sensor_id": "LORA-NODE-07", "address": "127.0.0.1:1700", "node_id": "NODE-07"}],
                    "cable": [{"sensor_id": "RS485-PROBE-3", "address": "/dev/ttyUSB99", "node_id": "MODBUS-1"}],
                },
                addons_root=addons_dir,
            )
            self.assertTrue(scan["ok"])
            self.assertEqual(scan["counts"]["wifi"], 1)
            self.assertEqual(scan["counts"]["lora"], 1)
            self.assertEqual(scan["counts"]["cable"], 1)
            self.assertEqual(scan["counts"]["missing"], 3)

            # Register live Wi-Fi sensor & control via server actions
            reg = fe.register_soil_sensor(self.db, {
                "sensor_id": "WIFI-SOIL-LIVE1",
                "name": "ESP32 Soil Probe",
                "protocol": "wifi",
                "address": f"http://127.0.0.1:{port}",
                "port": port,
                "zone_code": "PLOT-LIVE",
            })
            self.assertEqual(reg["sensor_id"], "WIFI-SOIL-LIVE1")

            chk = fe.control_soil_sensor(self.db, "WIFI-SOIL-LIVE1", "test_connection")
            self.assertTrue(chk["reachable"])

            iv = fe.control_soil_sensor(self.db, "WIFI-SOIL-LIVE1", "set_interval", {"sampling_interval_sec": 300})
            self.assertEqual(iv["sensor"]["sampling_interval_sec"], 300)

            cal = fe.control_soil_sensor(self.db, "WIFI-SOIL-LIVE1", "set_calibration", {
                "calibration": {"nitrogen_ppm": {"scale": 1.1, "offset": 2.0}}
            })
            self.assertEqual(cal["sensor"]["calibration"]["nitrogen_ppm"]["offset"], 2.0)

            polled = fe.control_soil_sensor(self.db, "WIFI-SOIL-LIVE1", "trigger_read")
            self.assertTrue(polled["ok"])
            # 40.0 * 1.1 + 2.0 = 46.0
            self.assertAlmostEqual(polled["reading"]["nitrogen_ppm"], 46.0, places=2)
            self.assertEqual(polled["reading"]["zone_code"], "PLOT-LIVE")

            # Disable blocks unforced polling, enable restores
            dis = fe.control_soil_sensor(self.db, "WIFI-SOIL-LIVE1", "disable")
            self.assertFalse(dis["sensor"]["enabled"])
            with self.assertRaises(ValueError):
                fe.control_soil_sensor(self.db, "WIFI-SOIL-LIVE1", "trigger_read")
            en = fe.control_soil_sensor(self.db, "WIFI-SOIL-LIVE1", "enable")
            self.assertTrue(en["sensor"]["enabled"])

            # Verify audit logs recorded
            audits = fe.list_soil_audit_logs(self.db, limit=20)
            self.assertGreaterEqual(len(audits), 5)

            # Local assistant material detect & sensor control
            from asstant import farm_query_engine
            ans_det = farm_query_engine.execute_query(
                {"domain": "soil", "raw": "détecter matériel capteurs wifi lora cable", "filters": {}},
                db=self.db,
                lang="fr",
            )
            self.assertEqual(ans_det["data"]["operation"], "detect")
        finally:
            srv.shutdown()
            srv.server_close()

    def test_resumable_driver_download_and_safe_install(self):
        import hashlib
        import io
        import threading
        import zipfile
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

        # Build a valid driver zip package in memory
        zip_buf = io.BytesIO()
        with zipfile.ZipFile(zip_buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("config.cfg", "[addon]\nid = lora_soil_drv\nname = LoRa Soil Driver\ncategory = driver\nenabled = false\nprotocol = lora\n[backend]\nentry = backend/handler.py\n[frontend]\nslot = page:soil\nentry_js = frontend/index.js\n")
            zf.writestr("backend/handler.py", "def handle(action, params, sdk):\n    return {'addon_id': 'lora_soil_drv', 'nitrogen_ppm': 44.0, 'vwc_pct': 27.5}\n")
            zf.writestr("frontend/index.js", "(function(){ if(window.GT && GT.addons){ GT.addons.register('lora_soil_drv', { load(c){ return c.call('summary',{}); }, renderPanel(slot, ctx){ return GT.addons.renderFunctionPanel({ addon: ctx.addon, body: 'LoRa Driver Ready' }); } }); } })();\n")
        payload_bytes = zip_buf.getvalue()
        payload_sha = hashlib.sha256(payload_bytes).hexdigest()

        state_srv = {"drop_first": True, "saw_range": False}

        class RangeDriverHandler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):
                rng = self.headers.get("Range")
                if rng and rng.startswith("bytes="):
                    state_srv["saw_range"] = True
                    start = int(rng[6:].split("-", 1)[0] or 0)
                    chunk = payload_bytes[start:]
                    self.send_response(206)
                    self.send_header("Content-Range", f"bytes {start}-{len(payload_bytes)-1}/{len(payload_bytes)}")
                    self.send_header("Content-Length", str(len(chunk)))
                    self.send_header("ETag", '"drv-v1"')
                    self.end_headers()
                    self.wfile.write(chunk)
                    return

                # First attempt drops halfway to test partial .part preservation + Range resume
                if state_srv["drop_first"]:
                    state_srv["drop_first"] = False
                    half = len(payload_bytes) // 2
                    self.send_response(200)
                    self.send_header("Content-Length", str(len(payload_bytes)))
                    self.send_header("ETag", '"drv-v1"')
                    self.end_headers()
                    self.wfile.write(payload_bytes[:half])
                    return

                self.send_response(200)
                self.send_header("Content-Length", str(len(payload_bytes)))
                self.end_headers()
                self.wfile.write(payload_bytes)

        srv = ThreadingHTTPServer(("127.0.0.1", 0), RangeDriverHandler)
        port = srv.server_address[1]
        th = threading.Thread(target=srv.serve_forever, daemon=True)
        th.start()
        try:
            dl_dir = self.tmp_path / "downloads"
            addons_dir = self.tmp_path / "Addons"
            office_dir = self.tmp_path / "ai_office"

            # SSRF guard: private blocked by default, metadata blocked always
            with self.assertRaises(ai_harness.HarnessSecurityError):
                ai_harness.resumable_download_driver(f"http://127.0.0.1:{port}/lora_soil_drv.zip", downloads_root=dl_dir, allow_private=False)
            with self.assertRaises(ai_harness.HarnessSecurityError):
                ai_harness.resumable_download_driver("http://169.254.169.254/latest/meta-data.zip", downloads_root=dl_dir, allow_private=True)

            # 1st attempt intentionally drops after 1st try (max_retries=1) -> leaves .part file
            res1 = ai_harness.resumable_download_driver(
                f"http://127.0.0.1:{port}/lora_soil_drv.zip",
                expected_sha256=payload_sha,
                max_retries=1,
                downloads_root=dl_dir,
                allow_private=True,
            )
            self.assertFalse(res1["ok"])
            self.assertTrue(res1["resumable"])
            self.assertTrue((dl_dir / "lora_soil_drv.zip.part").is_file())
            self.assertEqual(res1["bytes_downloaded"], len(payload_bytes) // 2)

            listed = ai_harness.list_downloaded_drivers(downloads_root=dl_dir)
            self.assertEqual(len(listed), 1)
            self.assertTrue(listed[0]["resumable"])

            # 2nd attempt resumes from .part via HTTP Range: bytes=... and completes with SHA-256 verification
            res2 = ai_harness.resumable_download_driver(
                f"http://127.0.0.1:{port}/lora_soil_drv.zip",
                expected_sha256=payload_sha,
                max_retries=2,
                downloads_root=dl_dir,
                allow_private=True,
            )
            self.assertTrue(res2["ok"])
            self.assertTrue(res2["resumed"])
            self.assertTrue(state_srv["saw_range"])
            self.assertEqual(res2["sha256"], payload_sha)
            self.assertTrue((dl_dir / "lora_soil_drv.zip").is_file())
            self.assertFalse((dl_dir / "lora_soil_drv.zip.part").exists())

            # Bad SHA-256 rejection
            with self.assertRaises(ai_harness.HarnessSecurityError):
                ai_harness.resumable_download_driver(
                    f"http://127.0.0.1:{port}/lora_soil_drv.zip",
                    filename="bad_sha.zip",
                    expected_sha256="0" * 64,
                    downloads_root=dl_dir,
                    allow_private=True,
                    force_restart=True,
                )

            # Zip-Slip archive rejection
            evil_zip = dl_dir / "evil_slip.zip"
            with zipfile.ZipFile(evil_zip, "w") as zf:
                zf.writestr("../../outside.py", "print('pwn')")
            with self.assertRaises(ai_harness.HarnessSecurityError):
                ai_harness.install_driver_package("evil_slip.zip", addon_id="evil_drv", downloads_root=dl_dir, addons_root=addons_dir, office_root=office_dir)

            # Register matching LoRa sensor & install valid downloaded driver package
            fe.register_soil_sensor(self.db, {
                "sensor_id": "LORA-SOIL-1",
                "protocol": "lora",
                "node_id": "NODE-1",
                "zone_code": "PLOT-L1",
            })
            inst = ai_harness.install_driver_package(
                "lora_soil_drv.zip",
                addon_id="lora_soil_drv",
                sensor_id="LORA-SOIL-1",
                db=self.db,
                downloads_root=dl_dir,
                addons_root=addons_dir,
                office_root=office_dir,
            )
            self.assertTrue(inst["ok"], msg=f"Install failed: {inst}")
            self.assertEqual(inst["sensors_updated"], 1)

            # Trigger read via installed driver addon handler
            read_res = fe.control_soil_sensor(self.db, "LORA-SOIL-1", "trigger_read", addons_root=addons_dir)
            self.assertTrue(read_res["ok"])
            self.assertAlmostEqual(read_res["reading"]["nitrogen_ppm"], 44.0, places=2)
        finally:
            srv.shutdown()
            srv.server_close()

    def test_soil_page_elements_ai_and_assistant(self):
        # Service + RPC + Harness + Local Assistant page customization
        el1 = self._ok(self.api.call("soil_manage_page_element", ["add", {
            "element_key": "custom_vwc_trend",
            "element_type": "trend_chart",
            "title": "Courbe VWC parcelle",
            "config": {"metric_key": "vwc_pct"},
        }]))["element"]
        self.assertEqual(el1["element_key"], "custom_vwc_trend")

        executor, _tracker = ai_harness.make_harness_executor(self.db, self.api, office_root=self.tmp_path / "ai_office")
        el2_res = executor("soil_manage_page_element", {
            "action": "add",
            "element_key": "ai_npk_calc",
            "element_type": "calc_panel",
            "title": "Calculateur NPK IA",
            "config": {"formula": "npk_deficit", "area_ha": 2.5},
        })
        self.assertTrue(el2_res["ok"])

        reordered = self._ok(self.api.call("soil_manage_page_element", ["reorder", {"order": ["ai_npk_calc", "custom_vwc_trend"]}]))
        self.assertEqual([e["element_key"] for e in reordered["elements"]], ["ai_npk_calc", "custom_vwc_trend"])

        toggled = self._ok(self.api.call("soil_manage_page_element", ["toggle", {"element_key": "ai_npk_calc"}]))
        self.assertFalse(toggled["element"]["visible"])

        # Local assistant adds a chart via natural language
        from asstant import farm_query_engine
        ans_add = farm_query_engine.execute_query(
            {"domain": "soil", "raw": "ajouter un graphe humidité VWC sur la page sol", "filters": {}},
            db=self.db,
            lang="fr",
        )
        self.assertEqual(ans_add["data"]["operation"], "page_element")
        all_els = fe.list_soil_page_elements(self.db)
        self.assertEqual(len(all_els), 3)

        # AI harness soil_control_sensor regression check
        fe.register_soil_sensor(self.db, {
            "sensor_id": "AI-CTL-S1",
            "protocol": "wifi",
            "address": "http://127.0.0.1:9",
            "zone_code": "PLOT-1",
        })
        ai_iv = executor("soil_control_sensor", {
            "sensor_id": "AI-CTL-S1",
            "action": "set_interval",
            "params": {"sampling_interval_sec": 300},
        })
        self.assertTrue(ai_iv["ok"])
        self.assertEqual(ai_iv["sensor"]["sampling_interval_sec"], 300)


if __name__ == "__main__":
    unittest.main()
