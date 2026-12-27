import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from xml.etree import ElementTree

from analysis import ROOT, build, run, route_record, coverage_record


class TravelAnalysisTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        build(self.db)

    def test_snapshot_and_denominators(self):
        row = self.db.execute("SELECT * FROM national_curve WHERE pct=10").fetchone()
        self.assertEqual((row["origins"], row["pairs"], row["qualified"]), (831, 87980, 17646))
        self.assertEqual((row["eligible_pct"], row["retained_pct"]), (20.06, 68.55))
        self.assertEqual(self.db.execute("SELECT count(*) FROM coverage").fetchone()[0], 217)

    def test_equal_regions_and_eligible_pairs(self):
        """Both estimands use unrounded rates. Empty baselines have no vote."""
        rows = self.db.execute("SELECT * FROM coverage").fetchall()
        base = {r["province"]: r["qualified"] for r in rows if r["reserve_pct"] == 0}
        checks = list(self.db.execute("SELECT * FROM reserve_weights ORDER BY pct"))
        self.assertEqual(len(checks), 7)
        for w in checks:
            by_name = {r["province"]: r["qualified"] for r in rows if r["reserve_pct"] == w["pct"]}
            pooled = 100 * sum(by_name.values()) / sum(base.values())
            region_rates = [100 * by_name[p] / n for p, n in base.items() if n]
            separate = sum(region_rates) / len(region_rates)
            self.assertEqual((w["regions"], w["defined_regions"]), (31, len(region_rates)))
            self.assertEqual(w["pair_pct"], round(pooled, 2))
            self.assertEqual(w["region_pct"], round(separate, 2))
            self.assertEqual(w["difference_pp"], round(pooled - separate, 2))
        self.assertEqual(tuple(checks[2]), (10, 31, 31, 68.55, 66.32, 2.23))
        self.db.execute("UPDATE coverage SET qualified=0 WHERE province='上海'")
        w = self.db.execute("SELECT * FROM reserve_weights WHERE pct=10").fetchone()
        self.assertEqual((w["regions"], w["defined_regions"]), (31, 30))
        self.db.execute("UPDATE coverage SET qualified=0")
        w = self.db.execute("SELECT * FROM reserve_weights WHERE pct=10").fetchone()
        self.assertEqual(tuple(w), (10, 31, 0, None, None, None))

    def test_report_from_counts(self):
        """Use source counts to avoid double rounding 54.445... via 54.45."""
        findings = (ROOT / "reports" / "findings.md").read_text(encoding="utf-8")
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        local = {row["pct"]: row for row in self.db.execute("SELECT * FROM local_curve")}
        national = list(self.db.execute("SELECT * FROM national_curve ORDER BY pct"))
        base = national[0]["qualified"]
        for row in national:
            pct = row["pct"]
            count = row["qualified"]
            share = f"{count/base:.1%}"
            self.assertIn(f'| {pct}% | {local[pct]["available"]:,} | {local[pct]["qualified"]} '
                          f'| {count:,} | {share} |', findings)
            if pct == 10:
                self.assertIn(f"{base:,} 组里保留 {count:,} 组，保留率约 {share}", readme)
                self.assertIn(f'{row["pairs"]:,} 个异地组合', readme)
                self.assertIn(f'{row["origins"]} 个出发地', readme)

    def test_partition(self):
        for row in self.db.execute("SELECT * FROM local_curve"):
            self.assertEqual(row["pairs"], 105)
            self.assertEqual(sum(row[k] for k in ("qualified","squeezed","over_budget","too_far")), 105)
        counts = [r[0] for r in self.db.execute("SELECT qualified FROM local_curve ORDER BY pct")]
        self.assertEqual(counts, [55,47,46,43,34,28,16])
        self.assertEqual(counts, sorted(counts, reverse=True))

    def test_first_gap(self):
        row = self.db.execute("SELECT * FROM near_misses WHERE pct=10 AND priority=1").fetchone()
        self.assertEqual((row["destination"],row["gap"]),("上海",40))
        self.assertEqual((row["transport"]-row["gap"])//2,520)

    def test_exact_limit_and_time_priority(self):
        self.db.execute("UPDATE routes SET total=3600,time_ok=1 WHERE destination='上海'")
        stage = "SELECT stage FROM classification WHERE pct=10 AND destination='上海'"
        self.assertEqual(self.db.execute(stage).fetchone()[0], "可选")
        self.db.execute("UPDATE routes SET total=4001,time_ok=0 WHERE destination='上海'")
        self.assertEqual(self.db.execute(stage).fetchone()[0], "时间不足")

    def test_time_grid_and_cutoff(self):
        def route(hours, flag):
            return route_record(["示例", "地区", "主题", "直线距离粗估", hours, flag,
                                 "80", "80", "60", "30", "250"])
        self.assertEqual(route("7.5", "1")[4:6], (7.5, 1))
        self.assertEqual(route("7.75", "0")[4:6], (7.75, 0))
        for hours, flag in [("0", "1"), ("3.15", "1"), ("7.5", "0"), ("7.75", "1")]:
            with self.subTest(hours=hours, flag=flag), self.assertRaises(ValueError):
                route(hours, flag)
        self.assertEqual(self.db.execute(
            "SELECT hours_display FROM routes WHERE destination='上海'").fetchone()[0], 3.25)
        groups = self.db.execute("""
            SELECT hours_display<=3, COUNT(*), SUM(stage='可选')
            FROM classification WHERE pct=10 AND stage IN ('可选','占用备用金')
            GROUP BY hours_display<=3 ORDER BY 1
        """)
        self.assertEqual(list(map(tuple, groups)), [(0, 21, 12), (1, 34, 34)])

    def test_malformed_input(self):
        with self.assertRaises(ValueError):
            route_record(["示例", "地区", "主题", "直线距离粗估", "2","1","80","80","60","30","200"])
        with self.assertRaises(ValueError):
            coverage_record(["示例","10","3","7","6","7"])
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.execute("INSERT INTO routes SELECT * FROM routes LIMIT 1")

    def test_portable_outputs(self):
        with tempfile.TemporaryDirectory() as d:
            out = Path(d)
            run(out)
            ElementTree.parse(out / "budget.svg")
            html=(out / "dashboard.html").read_text(encoding="utf-8")
            data=json.loads(html.split('type="application/json">')[1].split('</script>')[0])
            self.assertEqual(data["reserve_weights"][2]["difference_pp"], 2.23)
            for row in data["local_curve"]:
                total = sum(r["total"]<=row["available"] for r in data["routes"])
                self.assertEqual(total, row["qualified"])
            for fresh in out.iterdir():
                self.assertEqual(fresh.read_text(encoding="utf-8"),
                                 (ROOT / "reports" / fresh.name).read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
