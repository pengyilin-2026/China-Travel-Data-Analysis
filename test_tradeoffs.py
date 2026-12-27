"""Verify the two-threshold study with an independent set-based calculation."""
import json
import sqlite3
import tempfile
import unittest
from collections import defaultdict
from pathlib import Path
from xml.etree import ElementTree

from analysis import ROOT, records
from tradeoffs import prepare, run


class TradeoffTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        prepare(self.db)

    def test_all_500_scenarios_against_route_sets(self):
        routes = {r["destination"]: (r["total"], int(r["hours_display"]*60))
                  for r in self.db.execute("SELECT * FROM routes")}
        self.assertEqual(len(routes), 105)

        def feasible(budget, minutes):
            return {name for name, (cost, time) in routes.items()
                    if cost <= budget and time <= minutes}

        choices = defaultdict(dict)
        for r in self.db.execute("SELECT * FROM scenario_choices"):
            pair = r["budget_yuan"], r["max_minutes"]
            choices[pair][r["destination"]] = (
                r["required_change"], r["extra_yuan"], r["extra_minutes"]
            )

        rows = records(self.db, "SELECT * FROM tradeoff_grid")
        self.assertEqual({(r["budget_yuan"], r["max_minutes"]) for r in rows},
                         {(b, t) for b in range(2000, 4000, 100) for t in range(60, 421, 15)})
        for row in rows:
            b, t = row["budget_yuan"], row["max_minutes"]
            with self.subTest(budget=b, minutes=t):
                base = feasible(b, t)
                budget = feasible(b+100, t)
                time = feasible(b, t+30)
                expanded = feasible(b+100, t+30)
                only_joint = expanded - (budget | time)
                self.assertEqual((row["base_count"], row["budget_only"], row["time_only"],
                                  row["both_needed"], row["expanded_count"]),
                                 (len(base), len(budget-base), len(time-base),
                                  len(only_joint), len(expanded)))
                self.assertEqual(set(choices[b, t]), expanded)
                for label, group in (("base", base), ("budget", budget-base),
                                     ("time", time-base), ("both", only_joint)):
                    for name in group:
                        cost, minutes = routes[name]
                        self.assertEqual(choices[b, t][name],
                                         (label, max(0, cost-b), max(0, minutes-t)))
        self.assertEqual(sum(r["budget_only"] > r["time_only"] for r in rows), 310)
        self.assertEqual(sum(r["budget_only"] < r["time_only"] for r in rows), 147)
        self.assertEqual(sum(r["budget_only"] == r["time_only"] for r in rows), 43)
        self.assertEqual(sum(r["both_needed"] > 0 for r in rows), 64)

    def test_weights_use_identity_and_group_not_just_counts(self):
        """Recompute every outcome directly from prices and minutes with Python sets."""
        source = [(r["destination"], r["total"], int(60*r["hours_display"]))
                  for r in self.db.execute("SELECT * FROM routes")]
        signatures = {}
        for b in range(2000, 4000, 100):
            for t in range(60, 421, 15):
                groups = [set() for _ in range(4)]
                for name, cost, minutes in source:
                    if cost <= b+100 and minutes <= t+30:
                        groups[int(cost > b) + 2*int(minutes > t)].add(name)
                signatures[b, t] = tuple(map(frozenset, groups))

        patterns = records(self.db, "SELECT * FROM tradeoff_patterns")
        self.assertEqual(len(patterns), 500)
        ids, members = {}, {}
        for p in patterns:
            key, group = (p["budget_yuan"], p["max_minutes"]), p["outcome_id"]
            signature = signatures[key]
            self.assertEqual(ids.setdefault(signature, group), group)
            self.assertEqual(members.setdefault(group, signature), signature)
            self.assertEqual(p["repeats"], sum(s == signature for s in signatures.values()))
        self.assertEqual(len(ids), 130)
        self.assertLess(len({tuple(map(len, s)) for s in ids}), len(ids))
        repeated = signatures[2000, 75]
        self.assertEqual(repeated, (set(), {"衢州"}, set(), set()))
        self.assertEqual([key for key, s in signatures.items() if s == repeated],
                         [(2000, t) for t in range(75, 421, 15)])

        def tally(values):
            more = sum(len(s[1]) > len(s[2]) for s in values)
            longer = sum(len(s[1]) < len(s[2]) for s in values)
            return len(values), more, longer, len(values)-more-longer

        expected = {"grid": tally(list(signatures.values())), "outcomes": tally(set(signatures.values())),
                    "short_grid": tally([s for (_, t), s in signatures.items() if t <= 180])}
        self.assertEqual(expected, {"grid": (500, 310, 147, 43), "outcomes": (130, 41, 80, 9),
                                    "short_grid": (180, 47, 120, 13)})
        actual = {row[0]: tuple(row)[1:] for row in self.db.execute("SELECT * FROM tradeoff_weights")}
        self.assertEqual(actual, expected)

    def test_published_examples(self):
        for case, expected in [
            ((3600, 180), (34, 0, 6, 1, 41)),
            ((2900, 150), (16, 6, 1, 3, 26)),
            ((3400, 240), (43, 0, 0, 2, 45)),
            ((2000, 60), (0, 0, 0, 1, 1))
        ]:
            r = self.db.execute("SELECT * FROM tradeoff_grid WHERE budget_yuan=? AND max_minutes=?",
                                case).fetchone()
            self.assertEqual(tuple(r)[2:], expected)
        query = """SELECT destination,extra_yuan,extra_minutes FROM scenario_choices
                   WHERE budget_yuan=? AND max_minutes=? AND required_change='both'
                   ORDER BY extra_yuan"""
        self.assertEqual(list(map(tuple, self.db.execute(query, (3600, 180)))), [("上海", 40, 15)])
        self.assertEqual(list(map(tuple, self.db.execute(query, (3400, 240)))),
                         [("徐州", 60, 15), ("襄阳", 90, 30)])
        self.assertEqual(list(map(tuple, self.db.execute(query, (2000, 60)))), [("衢州", 60, 15)])

    def test_frontier_membership_by_scope(self):
        rows = records(self.db, "SELECT * FROM route_frontiers")
        self.assertEqual(len(rows), 55)
        for key, dimensions, expected in [
            ("on_global_front", (), 2),
            ("on_scene_front", ("scene",), 6),
            ("on_scene_basis_front", ("scene", "basis"), 9)
        ]:
            self.assertEqual(sum(r[key] for r in rows), expected)
            for a in rows:
                peers = [b for b in rows if all(b[col] == a[col] for col in dimensions)]
                cheapest = min(b["total"] for b in peers if b["minutes"] <= a["minutes"])
                fastest = min(b["minutes"] for b in peers if b["total"] <= a["total"])
                self.assertEqual(a[key], (a["total"], a["minutes"]) == (cheapest, fastest),
                                 (key, a["destination"]))
        self.assertEqual({r["destination"] for r in rows if r["on_scene_front"]},
                         {"衢州", "景德镇", "鹰潭", "黄山", "南昌", "宁德"})

    def test_tied_routes_and_empty_expansions(self):
        self.db.execute("""
            INSERT INTO routes SELECT '同价同时',province,scene,basis,hours_display,time_ok,
                transport,stay,daily,activities,total FROM routes WHERE destination='衢州'
        """)
        tied = self.db.execute("SELECT * FROM route_frontiers WHERE total=2060 AND minutes=75")
        self.assertEqual([r["on_global_front"] for r in tied], [1, 1])
        # Only this in-memory database is changed. A zero-candidate cell must not disappear.
        self.db.execute("UPDATE routes SET transport=transport+5000, total=total+5000")
        empty = self.db.execute("SELECT count(*) FROM tradeoff_grid WHERE expanded_count=0")
        self.assertEqual(empty.fetchone()[0], 500)
        grouped = self.db.execute("SELECT * FROM tradeoff_weights WHERE scope='outcomes'").fetchone()
        self.assertEqual(tuple(grouped), ("outcomes", 1, 0, 0, 1))

    def test_reproducible_outputs_and_data(self):
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder)
            run(out)
            for file in out.iterdir():
                self.assertEqual(file.read_bytes(), (ROOT / "reports" / file.name).read_bytes())
            svg = (out / "tradeoffs.svg").read_text(encoding="utf-8")
            root = ElementTree.fromstring(svg)
            cells = root.findall(".//{*}rect[@data-cash]")
            self.assertEqual(len({(c.get("data-cash"), c.get("data-mins")) for c in cells}), 500)
            self.assertEqual(len({c.get("data-outcome") for c in cells}), 130)
            for cell in cells:
                copies = sum(other.get("data-outcome") == cell.get("data-outcome") for other in cells)
                self.assertEqual(int(cell.get("data-repeats")), copies)
            self.assertEqual(len(root.findall(".//{*}circle")), 64+1)  # Includes the legend.
            html = (out / "tradeoffs.html").read_text(encoding="utf-8")
            self.assertIn(svg, html)
            self.assertIn("共 130 组", html)
            self.assertIn("加时 <b>80</b>", html)
            self.assertNotIn("__WEIGHTS__", html)
            data = json.loads(html.split('id="routes">')[1].split('</script>')[0])
            self.assertEqual(data, records(self.db, """
                SELECT * FROM route_frontiers ORDER BY total,minutes,destination
            """))


if __name__ == "__main__":
    unittest.main()
