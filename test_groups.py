"""Validate the set-difference exercise with independent examples."""
import sqlite3
import tempfile
import unittest
from pathlib import Path

from groups import check


SQL = (check.HERE / "reference.sql").read_text(encoding="utf-8")


class GroupExerciseTests(unittest.TestCase):
    def test_full_sample(self):
        groups = check.verify(SQL, check.load(check.HERE.parent / "data" / "routes.csv"))
        self.assertEqual(len(groups["保留"]), 31)
        self.assertEqual(groups["退出"], {"岳阳", "漳州", "镇江"})
        self.assertEqual(groups["新增"], {"南京", "无锡", "萍乡"})

    def test_boundaries_and_both_rejected(self):
        data = {"甲": (3200, 3), "乙": (3200, 7.5), "丙": (3600, 3),
                "丁": (3201, 3.25), "戊": (3601, 3), "己": (3200, 7.75),
                "庚": (3201, 2.5)}
        groups = {"保留": {"甲"}, "退出": {"乙"}, "新增": {"丙", "庚"}}
        self.assertEqual(check.verify(SQL, data), groups)
        self.assertEqual(check.verify(SQL, {"甲": (4000, 9)}), {k: set() for k in groups})
        for wrong in (SQL.replace("<= 3200", "< 3200"),
                      SQL.replace("<= 3\n", "< 3\n"),
                      SQL.replace("PARTITION BY status", ""),
                      SQL.replace("SELECT '退出'", "SELECT '新增'"),
                      SQL.replace("FROM changes", "FROM changes WHERE 0"),
                      SQL.replace("AS group_count", "AS count_all")):
            with self.subTest(sql=wrong), self.assertRaises(ValueError):
                check.verify(wrong, data)

    def test_one_read_only_query(self):
        for query in ("DELETE FROM routes", "SELECT 1; SELECT 2"):
            with self.assertRaises((sqlite3.Error, sqlite3.Warning)):
                check.verify(query, {"甲": (1234, 2.5)})

    def test_invalid_source(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "example.csv"
            for bad in ("A,30,1.75", ",10,2", "B,-1,2", "B,10,1.2", "B,10,nan", "B,10,inf"):
                path.write_text("destination,total,hours_display\nA,20,2\n" + bad, encoding="utf-8")
                with self.subTest(row=bad), self.assertRaisesRegex(ValueError, "第 3 行"):
                    check.load(path)


if __name__ == "__main__":
    unittest.main()
