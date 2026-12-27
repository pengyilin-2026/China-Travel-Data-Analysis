"""Reference sets from the two public input files, independent of the SQL joins."""
import csv
import json
import shutil
import sqlite3
import subprocess
import tempfile
import unittest
from collections import defaultdict
from contextlib import closing
from fractions import Fraction
from pathlib import Path

from analysis import ROOT, build
from night import pair, run


def file_rows(name):
    with (ROOT / "data" / name).open(encoding="utf-8-sig", newline="") as stream:
        return {r["destination"]: r for r in csv.DictReader(stream)}


class NightStudy(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.folder = Path(cls.temp.name)
        cls.grid, cls.plans, cls.means, cls.timing = run(cls.folder)
        cls.three = file_rows("routes.csv")
        cls.four = file_rows("night4.csv")

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def test_same_destinations_and_inputs(self):
        self.assertEqual(len(self.four), 105)
        self.assertEqual(self.four.keys(), self.three.keys())
        self.assertEqual(len(self.plans), 105)
        for d in self.plans:
            a, b = self.three[d["destination"]], self.four[d["destination"]]
            self.assertEqual(int(a["total"]), d["cost3"])
            self.assertEqual(int(a["transport"]) + sum(int(b[c]) for c in
                             ("stay", "daily", "activities")), d["cost4"])
            self.assertEqual(d["cost4"] - d["cost3"], sum(d["extra_" + c] for c in
                             ("stay", "daily", "activities")))

    def test_shape_and_keys(self):
        source = (ROOT / "data/night4.csv").read_text(encoding="utf-8").splitlines()
        for change in [source[:-1], source + [source[1]],
                       [source[0], "上饶,10,10,10", *source[2:]],
                       [source[0], "三亚,1,-1,2", *source[2:]],
                       [source[0], "三亚,1,2", *source[2:]]]:
            bad = self.folder / "invalid.csv"
            bad.write_text("\n".join(change), encoding="utf-8")
            with closing(sqlite3.connect(":memory:")) as db:
                build(db)
                with self.assertRaises(ValueError):
                    pair(db, bad)

    def test_every_threshold_and_name(self):
        self.assertEqual(len(self.grid), 402)
        self.assertEqual([(r["limit3"], r["limit4"]) for r in self.grid],
                         [(3600, i) for i in range(3600, 4001)] + [(4000, 4000)])
        check = {}
        for name, a in self.three.items():
            b = self.four[name]
            t, total = Fraction(a["hours_display"]), int(a["total"])
            frozen = int(a["transport"]) + int(b["stay"]) + int(b["daily"]) + int(a["activities"])
            check[name] = (t <= Fraction(15, 2), total, t <= 10,
                           frozen - int(a["activities"]) + int(b["activities"]),
                           total + Fraction(a["stay"])/2 + Fraction(a["daily"])/3, frozen)
        buckets = defaultdict(list)
        with closing(sqlite3.connect(":memory:")) as db:
            build(db)
            pair(db, ROOT / "data/night4.csv")
            for cap3, cap4, name, *flags in db.execute("SELECT * FROM night_choices"):
                t3, total, t4, new, naive, fixed = check[name]
                self.assertEqual(flags, [t3 and total <= cap3, t4 and new <= cap4,
                                         t4 and naive <= cap4, t4 and fixed <= cap4],
                                 (cap3, cap4, name))
                buckets[cap3, cap4].append(name)
        self.assertEqual(len(buckets), 402)
        for d in self.grid:
            a, b = d["limit3"], d["limit4"]
            self.assertCountEqual(buckets[a, b], self.three)
            old = {k for k, r in check.items() if r[0] and r[1] <= a}
            final, guess, frozen = [{k for k, r in check.items() if r[2] and r[i] <= b}
                                    for i in (3, 4, 5)]
            sets = [old, final, old & final, final - old, old - final, guess,
                    guess - final, final - guess, guess ^ frozen]
            self.assertEqual(list(d.values())[2:], [len(s) for s in sets], b)

    def test_fixed_population(self):
        with closing(sqlite3.connect(":memory:")) as db:
            build(db)
            pair(db, ROOT / "data/night4.csv")
            groups = list(db.execute("SELECT * FROM night_cohorts ORDER BY retained"))
        self.assertEqual([tuple(r) for r in groups], [(0, 31, 23520, 758.71, 482.90),
                                                      (1, 15, 10520, 701.33, 1139.33)])
        self.assertEqual(sum(r["change_sum"] for r in groups) / 46, self.means["total"])
        both = {r["destination"]: (r["cost3"], r["cost4"]) for r in self.plans
                if r["destination"] in ("厦门", "吉安")}
        self.assertEqual(both, {"厦门": (3350, 3980), "吉安": (2500, 3130)})

    def test_turning_points(self):
        self.assertEqual(self.means, dict(base_n=46, stay=347.17, daily=288.48,
                         activities=104.35, total=740, activity_up=45, activity_down=1))
        self.assertEqual(self.timing, dict(more=4, minimum=7280))
        self.assertEqual([r["kept"] for r in self.grid[89:91]], [21, 23])
        self.assertEqual([r["kept"] for r in (self.grid[0], self.grid[400])], [15, 36])
        self.assertEqual([r["limit4"] for r in self.grid if r["freeze_mismatch"]],
                         list(range(3904, 3910)))
        end = self.grid[400]
        self.assertEqual([end[k] for k in ("n3","n4","projected","extra","missed")],
                         [46, 36, 40, 5, 1])
        self.assertEqual(self.grid[-1]["n3"], 55)
        first = [r["destination"] for r in self.plans if r["cost4"] == 3690]
        self.assertCountEqual(first, ["绍兴", "湖州"])
        self.assertEqual([r["destination"] for r in self.plans if r["extra_activities"] < 0],
                         ["厦门"])

    def test_outputs_are_reproducible(self):
        for name in ("night.html", "night_grid.csv"):
            self.assertEqual((ROOT / "reports" / name).read_text(encoding="utf-8"),
                             (self.folder / name).read_text(encoding="utf-8"))

    @unittest.skipUnless(shutil.which("node"), "Optional browser-script verification uses Node.js")
    def test_interactions_against_sql(self):
        result = subprocess.run(["node", str(ROOT / "test_night_page.cjs"),
                                 str(self.folder / "night.html")],
                                check=True, capture_output=True, encoding="utf-8", timeout=25)
        browser = json.loads(result.stdout)
        keys = ("limit4", "n4", "kept", "gained", "lost", "projected",
                "extra", "missed", "freeze_mismatch")
        self.assertEqual(browser, [[r[k] for k in keys] for r in self.grid[:401]])


if __name__ == "__main__":
    unittest.main()
