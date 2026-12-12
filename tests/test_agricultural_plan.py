from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from backend.api import FarmApi
from backend.core.db import DB


class AgriculturalPlanTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory(prefix="agricultural_plan_")
        self.db_path = Path(self.tmp.name) / "farm.db"
        self.db = DB(self.db_path)
        self.api = FarmApi(self.db, frontend="test")

    def tearDown(self) -> None:
        self.api.heartbeat.stop()
        self.db.con.close()
        self.tmp.cleanup()

    def _ok(self, method: str, args=None):
        response = self.api.call(method, args or [])
        self.assertTrue(response["ok"], response.get("error"))
        return response["data"]

    def test_save_list_update_and_delete_plan(self) -> None:
        plan_id = self._ok("save_agricultural_plan", [{
            "owner_name": "Ahmed Benali",
            "plot_number": "P-104",
            "coordinates": "36.753800, 3.058800",
            "map_url": "https://www.google.com/maps/@36.7538,3.0588,16z",
            "area_ha": "12.5",
            "season": "Automne-Hiver 2026",
            "current_status": "planned",
            "target_crop": "Blé dur",
            "previous_crop": "Orge",
        }])

        plans = self._ok("agricultural_plans")
        self.assertEqual(len(plans), 1)
        self.assertEqual(plans[0]["plot_number"], "P-104")
        self.assertEqual(plans[0]["area_ha"], 12.5)

        updated_id = self._ok("save_agricultural_plan", [{
            "id": plan_id,
            "owner_name": "Ahmed Benali",
            "plot_number": "P-104",
            "coordinates": "36.7538;3.0588",
            "area_ha": "13",
            "season": "Printemps 2027",
            "current_status": "in_progress",
            "target_crop": "Maïs",
            "previous_crop": "Blé dur",
        }])
        self.assertEqual(updated_id, plan_id)
        updated = self._ok("agricultural_plans")[0]
        self.assertEqual(updated["coordinates"], "36.753800, 3.058800")
        self.assertEqual(updated["current_status"], "in_progress")
        self.assertIsNone(updated["map_url"])

        self.assertTrue(self._ok("delete_agricultural_plan", [plan_id]))
        self.assertEqual(self._ok("agricultural_plans"), [])

    def test_validation_rejects_invalid_coordinates_area_and_status(self) -> None:
        base = {
            "owner_name": "Owner",
            "plot_number": "P-1",
            "coordinates": "36.75, 3.05",
            "area_ha": "1",
            "season": "2026",
            "current_status": "planned",
            "target_crop": "Wheat",
            "previous_crop": "Barley",
        }
        for field, value in (
            ("coordinates", "36.75"),
            ("coordinates", "95, 3"),
            ("area_ha", "0"),
            ("current_status", "unknown"),
        ):
            payload = {**base, field: value}
            response = self.api.call("save_agricultural_plan", [payload])
            self.assertFalse(response["ok"], (field, value))
            self.assertEqual(response["code"], "invalid")

        invalid_map = {**base, "map_url": "https://example.com/map"}
        response = self.api.call("save_agricultural_plan", [invalid_map])
        self.assertFalse(response["ok"])
        self.assertEqual(response["code"], "invalid")

    def test_schema_is_persistent_across_reopen(self) -> None:
        self._ok("save_agricultural_plan", [{
            "owner_name": "Owner",
            "plot_number": "P-9",
            "coordinates": "35.0, 2.0",
            "area_ha": "4",
            "season": "2026",
            "current_status": "completed",
            "target_crop": "Céréales",
            "previous_crop": "Jachère",
        }])
        self.db.con.close()
        reopened = DB(self.db_path)
        try:
            reopened_api = FarmApi(reopened, frontend="test")
            try:
                plans = reopened_api.call("agricultural_plans", [])["data"]
                self.assertEqual(plans[0]["plot_number"], "P-9")
            finally:
                reopened_api.heartbeat.stop()
        finally:
            reopened.con.close()

    def test_boundary_coords_persistence_and_validation(self) -> None:
        polygon = [
            {"lat": 36.7538, "lng": 3.0588},
            {"lat": 36.7545, "lng": 3.0598},
            {"lat": 36.7532, "lng": 3.0602},
        ]
        plan_id = self._ok("save_agricultural_plan", [{
            "owner_name": "Karim",
            "plot_number": "P-20",
            "coordinates": "36.753833, 3.059600",
            "boundary_coords": polygon,
            "area_ha": "2.45",
            "season": "2026",
            "current_status": "planned",
            "target_crop": "Blé",
            "previous_crop": "Orge",
        }])
        saved = self._ok("agricultural_plans")
        self.assertEqual(saved[0]["id"], plan_id)
        self.assertIsNotNone(saved[0]["boundary_coords"])

        bad = self.api.call("save_agricultural_plan", [{
            "owner_name": "Karim",
            "plot_number": "P-21",
            "coordinates": "36.75, 3.05",
            "boundary_coords": [{"lat": 36.75, "lng": 3.05}],
            "area_ha": "1",
            "season": "2026",
            "current_status": "planned",
            "target_crop": "Blé",
            "previous_crop": "Orge",
        }])
        self.assertFalse(bad["ok"])
        self.assertEqual(bad["code"], "invalid")


if __name__ == "__main__":
    unittest.main()
