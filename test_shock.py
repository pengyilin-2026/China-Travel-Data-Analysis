"""从原始元数独立算出两张单涨名单、合涨名单与逐城差额。"""
import argparse
import csv
import itertools
import sys
import tempfile
import unittest
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

from shock import run as shock

DATA = shock.ROUTES


def read_csv(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def increase(amount, pct):
    return (Decimal(amount) * pct / 100).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


class ShockTest(unittest.TestCase):
    def test_sets_and_files(self):
        base = {r["destination"]: r for r in read_csv(DATA)
                if Decimal(r["hours_display"]) <= Decimal("7.5") and Decimal(r["total"]) <= 3600}
        self.assertEqual(len(base), 46)
        grid, details = shock.analyze(shock.load(DATA))
        published = read_csv(shock.HERE / "grid.csv")
        self.assertEqual(grid, [{k: int(v) for k, v in row.items()} for row in published])
        cases = list(itertools.product(range(0, 31, 10), repeat=2))
        self.assertEqual([(r["transport_pct"], r["stay_pct"]) for r in grid], cases)
        expected = {}
        for (t, s), row in zip(cases, grid):
            with self.subTest(transport=t, stay=s):
                a, b, both = set(), set(), set()
                over = 0
                for city, quote in base.items():
                    cost = Decimal(quote["total"])
                    x = increase(quote["transport"], t)
                    y = increase(quote["stay"], s)
                    if cost + x > 3600:
                        a.add(city)
                    if cost + y > 3600:
                        b.add(city)
                    if cost + x + y > 3600:
                        both.add(city)
                        expected[t, s, city] = (cost, 3600-cost, x, y, cost+x+y, cost+x+y-3600)
                    over += cost + x + y > 4000
                sizes = [len(g) for g in (base, a, b, a-b, b-a, a & b, both-a-b, both)]
                fields = ("original", "transport_alone", "stay_alone", "transport_only",
                          "stay_only", "overlap", "joint_only", "net_lost", "retained", "over_total_budget")
                self.assertEqual([row[k] for k in fields], sizes + [len(base) - len(both), over])
                reasons = {r["destination"]: r["reason"] for r in details
                           if (r["transport_pct"], r["stay_pct"]) == (t, s)}
                for label, cities in [("仅车费单涨即超", a-b), ("仅房费单涨即超", b-a),
                                      ("任一单涨即超", a & b), ("合涨才超", both-a-b)]:
                    self.assertEqual({c for c in reasons if reasons[c] == label}, cities)
        losses = read_csv(shock.HERE / "losses.csv")
        self.assertEqual(len(details), len(expected))
        self.assertEqual(len(losses), len(expected))
        for r, saved in zip(details, losses):
            k = (r["transport_pct"], r["stay_pct"], r["destination"])
            self.assertEqual((int(saved["transport_pct"]), int(saved["stay_pct"]),
                              saved["destination"], saved["reason"]), (*k, r["reason"]))
            amounts = expected.pop(k)
            fields = ("before", "margin", "transport_add", "stay_add", "after", "excess")
            self.assertEqual(tuple(Decimal(r[k]) / 100 for k in fields), amounts)
            self.assertEqual(tuple(Decimal(saved[k + "_yuan"]) for k in fields), amounts)
        self.assertFalse(expected)

    def test_report(self):
        report = (shock.HERE / "README.md").read_text(encoding="utf-8")
        grid, details = shock.analyze(shock.load(DATA))
        for t in range(0, 31, 10):
            row = [str(g["net_lost"]) for g in grid if g["transport_pct"] == t]
            self.assertIn(f"| {t}% | " + " | ".join(row) + " |", report)
        g = next(g for g in grid if g["transport_pct"] == g["stay_pct"] == 20)
        self.assertIn("{transport_alone} + {stay_alone} − {overlap} + {joint_only} = {net_lost} 城，"
                      "保留 {retained} 城".format(**g), report)
        self.assertEqual(g["over_total_budget"], 0)
        city = next(r for r in details if r["transport_pct"] == r["stay_pct"] == 20 and r["destination"] == "厦门")
        self.assertEqual((city["before"], city["after"], city["excess"]), (335000, 372600, 12600))
        self.assertIn("| 两项各涨 20% | 196 | 180 | 3,726 | −126 |", report)

    def test_rounding_and_boundaries(self):
        # 金额单位为分。10% 时，甲的两笔半分钱各进一分，丙的两笔 0.4 分各舍去。
        grid, losses = shock.analyze([
            ("甲", 1, 359999, 5, 5), ("乙", 1, 359998, 5, 5), ("丙", 1, 360000, 4, 4),
            ("超时", 0, 360000, 1000, 1000), ("超额", 1, 360001, 0, 0)])
        r = next(r for r in grid if r["transport_pct"] == r["stay_pct"] == 10)
        self.assertEqual((r["original"], r["joint_only"], r["retained"]), (3, 1, 2))
        self.assertEqual([(x["destination"], x["excess"]) for x in losses
                          if x["transport_pct"] == x["stay_pct"] == 10], [("甲", 1)])
        rows, _ = shock.analyze([("总额边界", 1, 360000, 200000, 0)])
        self.assertEqual([r["over_total_budget"] for r in rows if r["stay_pct"] == 0], [0, 0, 0, 1])

    def test_invalid_source(self):
        rows = read_csv(DATA)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "routes.csv"
            for field, value in (("total", "0.01"), ("destination", rows[1]["destination"]),
                                 ("hours_display", "NaN"), ("hours_display", "1.15"),
                                 ("time_ok", "2"), ("destination", "上饶")):
                with self.subTest(field=field, value=value):
                    with path.open("w", encoding="utf-8", newline="") as stream:
                        writer = csv.DictWriter(stream, fieldnames=rows[0].keys())
                        writer.writeheader()
                        writer.writerow(dict(rows[0], **{field: value}))
                        writer.writerows(rows[1:])
                    with self.assertRaises(ValueError):
                        shock.load(path)

    def test_money_format(self):
        self.assertEqual(shock.cents("3.05"), 305)
        for value in ("-1", "1.999", "NaN", "", "1e3"):
            with self.assertRaises(ValueError):
                shock.cents(value)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--data", type=Path, default=DATA)
    args, other = parser.parse_known_args()
    DATA = args.data
    unittest.main(argv=[sys.argv[0], *other])
