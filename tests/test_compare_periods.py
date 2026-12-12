"""Tests for the compare_periods assistant handler (plan 2026-11-28)."""
import shutil
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

from backend.core.db import DB
from asstant import farm_actions
from asstant.farm_actions import compare_periods

TODAY = date(2026, 11, 28)


class ComparePeriodsTests(unittest.TestCase):
    def setUp(self) -> None:
        self.folder = Path(tempfile.mkdtemp(prefix="compare-periods-test-"))
        self.db = DB(self.folder / "herd.db")
        for offset in range(5):
            day = (TODAY - timedelta(days=offset)).isoformat()
            self.db.insert("milk", {"day": day, "lactating": 3, "delivered": 100 + offset,
                                    "calves_milk": 10, "self_milk": 5})
        self.env = {"db": self.db, "today": TODAY, "lang": "ar"}

    def tearDown(self) -> None:
        self.db.con.close()
        shutil.rmtree(self.folder, ignore_errors=True)

    def test_compare_periods_basic(self) -> None:
        reply, data = compare_periods({"message": "تقييم اليوم مقارنة بالبارحة"}, {}, self.env)
        self.assertIn("2026-11-28", reply)
        self.assertIn("2026-11-27", reply)
        self.assertTrue(data.get("card"))
        tbl = data["tables"][0]
        self.assertEqual(len(tbl["columns"]), 4)
        self.assertTrue(tbl["rows"])

    def test_compare_periods_unparseable(self) -> None:
        reply, data = compare_periods({"message": "كيف حال المزرعة"}, {}, self.env)
        self.assertTrue(reply)
        self.assertNotIn("tables", data)

    def test_compare_periods_empty_db(self) -> None:
        empty = Path(tempfile.mkdtemp(prefix="compare-periods-empty-"))
        try:
            db2 = DB(empty / "herd.db")
            reply, data = compare_periods(
                {"message": "مقارنة اليوم بالبارحة"}, {}, {"db": db2, "today": TODAY, "lang": "ar"})
            self.assertTrue(reply)
            self.assertEqual(data["tables"][0]["rows"][0][1:3], [0, 0])
            db2.con.close()
        finally:
            shutil.rmtree(empty, ignore_errors=True)

    def test_compare_periods_glued_and_month_phrasings(self) -> None:
        for msg in ("مقارنة اليوم بليوم السابق", "مقارنة اليوم بتاريخ 2026-11-20",
                    "مقارنة هذا الشهر بالشهر الماضي", "مقارنة نوفمبر بأكتوبر",
                    "مقارنة الشهر الحالي بالشهر السابق"):
            reply, data = compare_periods({"message": msg}, {}, self.env)
            self.assertIn("tables", data, msg)
            self.assertEqual(len(data["tables"][0]["columns"]), 4, msg)

    def test_compare_periods_french(self) -> None:
        reply, data = compare_periods(
            {"message": "comparer aujourd hui a hier"}, {}, {**self.env, "lang": "fr"})
        self.assertIn("tables", data)


if __name__ == "__main__":
    unittest.main()