import sqlite3
import unittest
from fractions import Fraction

from pathlib import Path
import shutil
import subprocess

from switches.run import analyse, full_ranges, load_quotes, render


def by_hand(quotes, start, budget, reserve, cap):
    """逐元独立试算。用精确分数表示可花的钱，完全不计算分段临界点。"""
    available = budget - Fraction(budget * reserve, 100)
    fixed = auto = first = 0
    for candidate in sorted({q[0] for q in quotes}):
        lines = sorted((m, p, name) for c, name, p, m in quotes if c == candidate)

        def passes(gross):
            for minutes, price, _ in lines:
                if price <= gross:
                    return minutes <= cap and price <= available
            return False

        fixed += passes(start)
        auto += passes(budget)
        first += any(m <= cap and p <= available for m, p, _ in lines)
    return fixed, auto, first


class SwitchLab(unittest.TestCase):
    def setUp(self):
        self.quotes = load_quotes()

    def test_hand_calculated_bands(self):
        rows = analyse(self.quotes)
        keys = ("lo", "hi", "total", "fixed", "reselected", "reserve_first", "a_route", "change")
        self.assertEqual([tuple(r[k] for k in keys) for r in rows], [
            (100, 109, 3, 2, 2, 2, "普通线", None),
            (110, 119, 3, 3, 3, 3, "普通线", 1),
            (120, 149, 3, 3, 2, 3, "快线", -1),
            (150, 180, 3, 3, 3, 3, "快线", 1),
        ])
        self.assertEqual(full_ranges(rows, "fixed"), [(110, 180)])
        self.assertEqual(full_ranges(rows, "reselected"), [(110, 119), (150, 180)])
        self.assertEqual(full_ranges(rows, "reserve_first"), [(110, 180)])

    def test_every_yuan(self):
        # 涵盖无可选线路、分钟数刚好达标、非整元门槛、起点已经换线等情况。
        for low in (50, 100, 120):
            for cap in (89, 90):
                for reserve in (0, 20, 21, 99):
                    with self.subTest(low=low, cap=cap, reserve=reserve):
                        rows = analyse(self.quotes, low=low, cap=cap, reserve=reserve)
                        budgets = []
                        for r in rows:
                            self.assertEqual(r["total"], 3)
                            self.assertLessEqual(r["lo"], r["hi"])
                            for b in range(r["lo"], r["hi"] + 1):
                                budgets.append(b)
                                self.assertEqual(
                                    (r["fixed"], r["reselected"], r["reserve_first"]),
                                    by_hand(self.quotes, low, b, reserve, cap), b)
                        self.assertEqual(budgets, list(range(low, 181)))

    def test_naive_first_threshold_can_be_wrong(self):
        # 只将 B 的报价调为 100 元。固定算法首次全留的 125 元落在换线缺口里。
        quotes = [(c, name, 100 if c == "B" else p, t) for c, name, p, t in self.quotes]
        rows = analyse(quotes)
        self.assertEqual(full_ranges(rows, "fixed"), [(125, 180)])
        self.assertEqual(full_ranges(rows, "reselected"), [(150, 180)])
        self.assertEqual(full_ranges(rows, "reserve_first"), [(125, 180)])

    def test_endpoints_and_scale(self):
        for b, expected in [(109, 2), (110, 3), (119, 3), (120, 2), (149, 2), (150, 3)]:
            row, = analyse(self.quotes, low=b, high=b)
            self.assertEqual((row["lo"], row["hi"], row["reselected"]), (b, b, expected))
        self.assertEqual(len(analyse(self.quotes, high=10**9)), 4)

    def test_tie_and_row_order(self):
        quotes = self.quotes + [("A", "另一条快线", 100, 60)]
        rows = analyse(quotes)
        self.assertEqual(rows, analyse(quotes[::-1]))
        self.assertEqual(full_ranges(rows, "reselected"), [(125, 180)])

    def test_report(self):
        file = Path(__file__).with_name("reports") / "switches.html"
        self.assertEqual(render().splitlines(), file.read_text(encoding="utf-8").splitlines())
        self.assertNotIn("__SWITCH_DATA__", render())

    @unittest.skipUnless(shutil.which("node"), "需要 Node.js 才能运行页面交互测试")
    def test_interactions(self):
        file = Path(__file__).with_name("test_switches_page.cjs")
        subprocess.run(["node", str(file)], check=True, timeout=20)

    def test_reject_bad_inputs(self):
        for args in [dict(low=181), dict(cap=0), dict(reserve=100), dict(reserve=0.2)]:
            with self.assertRaises(ValueError):
                analyse(self.quotes, **args)
        for row in [self.quotes[0], ("D", "普通线", -1, 60), ("D", "快线", 1.5, 60)]:
            with self.assertRaises(sqlite3.IntegrityError):
                analyse(self.quotes + [row])


if __name__ == "__main__":
    unittest.main()
