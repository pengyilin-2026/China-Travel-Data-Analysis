"""Public-only checks of eligible cities, changing order and reproducible artifacts."""
import csv
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
import unittest
import xml.etree.ElementTree as ET

import balance as b


class EditorialBalance(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cells, cls.orders, cls.stats = b.calculate()
        cls.pairs, cls.cities = b.load(b.ROOT / "data")

    def test_grid_is_complete_and_every_city_stays(self):
        self.assertEqual(len(self.cells), 560)
        self.assertEqual(len({(r["reserve_pct"], r["cap_minutes"], r["issue"])
                              for r in self.cells}), 560)
        for r in self.cells:
            pct, minutes, i = r["reserve_pct"], r["cap_minutes"], r["issue"]
            x, y = self.pairs[i-1][1:]
            if self.stats["best"][i-1] == "B":
                x, y = y, x
            self.assertEqual(r["after_a"], b.fits(self.cities[x], pct, minutes))
            self.assertEqual(r["after_b"], b.fits(self.cities[y], pct, minutes))
            self.assertEqual(r["a_ok"] + r["b_ok"], r["after_a"] + r["after_b"])
        self.assertEqual(sum(r["a_ok"] + r["b_ok"] == 2 for r in self.cells), 204)
        self.assertEqual(sum(r["a_ok"] + r["b_ok"] == 0 for r in self.cells), 133)

    def test_orientations_and_parity_bound(self):
        self.assertEqual({r["code"] for r in self.orders}, set(b.CODES))
        self.assertEqual(len(self.orders), 128)
        self.assertEqual(self.orders[0], dict(rank=1, code="ABBABBBB", worst=1,
                         loss=35, pooled_gap=9, swaps=6, only_a=116, only_b=107))
        self.assertEqual(self.stats["odd"], self.orders[0]["loss"])
        self.assertEqual(sum(r["worst"] == 1 for r in self.orders), 4)
        self.assertTrue(all(r["only_a"] + r["only_b"] == 223 for r in self.orders))
        key = lambda v: (v["worst"], v["loss"], v["pooled_gap"], v["swaps"], v["code"])
        self.assertEqual(self.orders, sorted(self.orders, key=key))
        self.assertEqual(min(r["pooled_gap"] for r in self.orders), 5)
        self.assertEqual(next(r for r in self.orders if r["code"] == "AABABBBA")["loss"], 45)
        self.assertEqual(self.stats["extra_n"], 705)
        self.assertEqual([v["worst"] for v in self.stats["extra"].values()], [5, 3, 2])

    def test_symmetric_mirror_and_exact_limits(self):
        self.assertTrue(b.fits((3600, 180), 10, 180))
        self.assertFalse(b.fits((3601, 180), 10, 180))
        self.assertFalse(b.fits((3600, 181), 10, 180))
        for code in (b.BASE, b.EVEN, self.stats["best"]):
            normal = b.evaluate(self.pairs, self.cities, code, b.GRID)
            mirror = b.evaluate(self.pairs, self.cities, code.translate(str.maketrans("AB", "BA")), b.GRID)
            self.assertEqual((normal["only_a"], normal["only_b"]), (mirror["only_b"], mirror["only_a"]))
            self.assertEqual(normal["worst"], mirror["worst"])
            self.assertEqual(normal["loss"], mirror["loss"])

    def test_bad_pairs_fail_before_joining(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            shutil.copyfile(b.ROOT / "data/routes.csv", root / "routes.csv")
            for row in [(1, "无此地", "上海"), (1, "上海", "上海"), (2, "景德镇", "上海"),
                        (1, "台州", "上海")]:
                with (root / "editorial_pairs.csv").open("w", encoding="utf8", newline="") as out:
                    w = csv.writer(out)
                    w.writerow(["issue", "first_city", "second_city"])
                    w.writerow(row)
                    w.writerows(self.pairs[1:])
                with self.assertRaises(ValueError):
                    b.load(root)

    def test_report_is_self_contained(self):
        ET.parse(b.ROOT / "reports/balance.svg")
        raw = (b.ROOT / "reports/balance.html").read_text(encoding="utf8")
        self.assertNotRegex(raw, r"(?i)<(?:link|iframe|img|script\s+src)|fetch\(|localStorage|/\*DATA\*/")
        self.assertIn(self.stats["best"], raw)

    @unittest.skipUnless(shutil.which("node"), "Node is optional")
    def test_browser_model(self):
        subprocess.run(["node", "test_balance_page.cjs"], cwd=b.ROOT, check=True, capture_output=True)


if __name__ == "__main__":
    unittest.main()
