"""以原始 CSV 和卡片组合穷举独立复核 SQL 结果。"""
import csv
import json
import sqlite3
import tempfile
import unittest
from collections import Counter, defaultdict, namedtuple
from contextlib import closing
from functools import lru_cache
from itertools import combinations
from pathlib import Path

from analysis import ROOT, records
from ranking import prepare, run


Route = namedtuple("Route", "total minutes city theme basis")
MARGINS = {"低价优先": (None, None), "省时优先": (None, None),
           "分主题": (600, 30), "收紧费用": (400, 30), "收紧时间": (600, 15)}


def coverage(routes):
    return len({r.theme for r in routes})


@lru_cache(maxsize=None)
def exhaustive_pick(routes, yuan, minutes):
    """在允许范围内枚举所有组合。先最大化主题数，再最小化合计费用和原排名。"""
    base = routes[:4]
    highest = max(r.total for r in base)
    longest = max(r.minutes for r in base)
    allowed = [r for r in routes if r.total<=highest+yuan and r.minutes<=longest+minutes]
    return min(combinations(allowed, len(base)),
               key=lambda group: (-coverage(group), sum(r.total for r in group), group))


class RankingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with (ROOT / "data/routes.csv").open(encoding="utf-8-sig", newline="") as handle:
            cls.routes = sorted(
                Route(sum(int(r[col]) for col in ("transport", "stay", "daily", "activities")),
                      int(float(r["hours_display"])*60), r["destination"], r["scene"], r["basis"])
                for r in csv.DictReader(handle)
            )
        with closing(sqlite3.connect(":memory:")) as db:
            prepare(db)
            cls.metrics = {(r["budget_yuan"], r["max_minutes"], r["strategy"]): r
                           for r in records(db, "SELECT * FROM ranking_summary")}
            cls.cards = defaultdict(list)
            for r in records(db, "SELECT * FROM ranking_cards ORDER BY position"):
                cls.cards[r["budget_yuan"], r["max_minutes"], r["strategy"]].append(r)

    def test_every_list_against_exhaustive_search(self):
        self.assertEqual(len(self.routes), 105)
        self.assertEqual(len(self.metrics), 189*5)
        self.assertEqual(set(self.metrics), set(self.cards))
        sets = defaultdict(set)
        for budget in range(2800, 4001, 200):
            for duration in range(60, 451, 15):
                by_price = tuple(r for r in self.routes if r.total<=budget and r.minutes<=duration)
                by_time = tuple(sorted(by_price, key=lambda r: (r.minutes, r.total, r.city)))
                base = by_price[:4]
                for method, margins in MARGINS.items():
                    key = budget, duration, method
                    with self.subTest(key=key):
                        if method == "低价优先":
                            winners = base
                        elif method == "省时优先":
                            winners = by_time[:4]
                        else:
                            winners = exhaustive_pick(by_price, *margins)
                            if coverage(winners) == coverage(base):
                                self.assertEqual(winners, base)
                        m, cards = self.metrics[key], self.cards[key]
                        sets[frozenset(r.city for r in by_price)].add(m["pool_id"])
                        self.assertEqual((m["yuan_margin"], m["minute_margin"]), margins)
                        self.assertEqual((m["candidates"], m["available_themes"]),
                                         (len(by_price), coverage(by_price)))
                        self.assertEqual((m["shown"], m["shown_themes"], m["repeat_cards"],
                                          m["missed_themes"]),
                                         (len(winners), coverage(winners), len(winners)-coverage(winners),
                                          coverage(by_price)-coverage(winners)))
                        self.assertEqual(len(cards), len(winners))
                        for i, (card, r) in enumerate(zip(cards, winners), 1):
                            self.assertEqual((card["pool_id"], card["position"]), (m["pool_id"], i))
                            self.assertEqual((card["destination"], card["scene"], card["basis"],
                                              card["total"], card["minutes"]),
                                             (r.city, r.theme, r.basis, r.total, r.minutes))
                            self.assertEqual((card["price_rank"], card["time_rank"]),
                                             (by_price.index(r)+1, by_time.index(r)+1))
                        for attr, suffix, maximum in (("total", "yuan", "highest_yuan"),
                                                      ("minutes", "minutes", "longest_minutes")):
                            values = [getattr(r, attr) for r in winners]
                            average = sum(values)/len(values)
                            self.assertEqual(m[maximum], max(values))
                            self.assertEqual(m["avg_"+suffix], average)
                            self.assertEqual(m["delta_"+suffix],
                                             average-sum(getattr(r, attr) for r in base)/len(base))
        self.assertEqual(len(sets), 43)
        self.assertTrue(all(len(ids)==1 for ids in sets.values()))
        self.assertEqual(len(set.union(*sets.values())), 43)

    def test_published_cases_and_repeated_pools(self):
        expected = {
            "低价优先": (["衢州", "鹰潭", "南昌", "南平"], 2220, 86.25),
            "省时优先": (["景德镇", "黄山", "衢州", "鹰潭"], 2412.5, 67.5),
            "分主题": (["衢州", "鹰潭", "南昌", "宁德"], 2365, 93.75),
        }
        for method, (cities, price, time) in expected.items():
            key = 3600, 180, method
            m = self.metrics[key]
            self.assertEqual((m["candidates"], m["avg_yuan"], m["avg_minutes"]), (34, price, time))
            self.assertEqual([r["destination"] for r in self.cards[key]], cities)
        self.assertEqual(self.cards[3600, 180, "分主题"][-1]["price_rank"], 18)
        self.assertEqual(self.metrics[3600, 120, "分主题"]["candidates"], 14)
        self.assertEqual(self.metrics[3600, 60, "低价优先"]["shown"], 2)
        for method, counts in (("低价优先", [10, 33, 0]), ("省时优先", [2, 8, 33]),
                               ("分主题", [43, 0, 0]), ("收紧费用", [10, 33, 0]),
                               ("收紧时间", [10, 33, 0])):
            by_pool = {r["pool_id"]: r for r in self.metrics.values() if r["strategy"]==method}
            missed = Counter(r["missed_themes"] for r in by_pool.values())
            self.assertEqual([missed[i] for i in range(3)], counts)
        for (b, t, method), row in self.metrics.items():
            if method != "分主题":
                continue
            a = [r["destination"] for r in self.cards[b, t, "低价优先"]]
            z = [r["destination"] for r in self.cards[b, t, "分主题"]]
            if a != z:
                self.assertEqual((a, z), (expected["低价优先"][0], expected["分主题"][0]))
                self.assertEqual((row["delta_yuan"], row["delta_minutes"]), (145, 7.5))

    def test_without_ningde(self):
        with closing(sqlite3.connect(":memory:")) as db:
            prepare(db)
            db.execute("DELETE FROM routes WHERE destination='宁德'")
            rows = records(db, """
                SELECT pool_id,max(CASE WHEN strategy='低价优先' THEN shown_themes END) AS cheap,
                       max(CASE WHEN strategy='分主题' THEN shown_themes END) AS varied
                FROM ranking_summary GROUP BY pool_id
            """)
        self.assertEqual(len(rows), 43)
        self.assertTrue(all(r["cheap"]==r["varied"] for r in rows))

    def test_empty_ties_and_inclusive_limits(self):
        with closing(sqlite3.connect(":memory:")) as db:
            prepare(db)
            db.execute("DELETE FROM routes")
            # 最贵和最久分属两张卡。五城恰好满足两项增量限制，八城恰好满足硬条件。
            fixture = [("一城", "山", 2000, 75), ("二城", "山", 2000, 75),
                       ("三城", "湖", 2100, 120), ("四城", "山", 2200, 75),
                       ("五城", "海", 2800, 150), ("六城", "河", 2801, 135),
                       ("七城", "雪", 2290, 165), ("八城", "林", 3600, 180),
                       ("九城", "草", 3601, 180), ("十城", "原", 3599, 195)]
            db.executemany("""INSERT INTO routes VALUES
                (?,'示例',?,'直线距离粗估',?,1,?,0,0,0,?)""",
                [(name, theme, mins/60, cost, cost) for name, theme, cost, mins in fixture])
            rows = records(db, "SELECT * FROM ranking_summary WHERE max_minutes=60")
            self.assertEqual(len(rows), 35)
            self.assertTrue(all((r["candidates"], r["shown"], r["avg_yuan"], r["delta_minutes"])
                                == (0, 0, None, None) for r in rows))
            rows = records(db, """SELECT * FROM ranking_candidates
                                WHERE budget_yuan=3600 AND max_minutes=180""")
            self.assertEqual({r["destination"] for r in rows}, {r[0] for r in fixture[:8]})
            rows = records(db, """SELECT * FROM ranking_cards WHERE budget_yuan=3600
                                AND max_minutes=180 AND strategy='分主题' ORDER BY position""")
            self.assertEqual([r["destination"] for r in rows], ["一城", "二城", "三城", "五城"])

    def test_reproducible_reports_and_dashboard(self):
        with tempfile.TemporaryDirectory(dir=ROOT) as folder:
            out = Path(folder)
            run(out)
            self.assertEqual({f.name for f in out.iterdir()},
                             {"ranking.html", "ranking_cards.csv", "ranking_summary.csv"})
            for file in out.iterdir():
                self.assertEqual(file.read_bytes(), (ROOT / "reports" / file.name).read_bytes())
            page = (out / "ranking.html").read_text(encoding="utf-8")
            self.assertNotRegex(page, r"\b(?:src|href)\s*=|@import|url\(")
            data = json.loads(page.split('id="data">')[1].split('</script>')[0])
        self.assertEqual(len(data["pools"]), 43)
        for key, row in self.metrics.items():
            b, t, method = key
            pool_id = data["grid"][str(b)][str(t)]
            self.assertEqual(pool_id, row["pool_id"])
            pool = data["pools"][str(pool_id)]
            metric = pool["methods"][method]
            self.assertEqual(metric["cities"], [r["destination"] for r in self.cards[key]])
            for field, value in metric.items():
                if field != "cities":
                    self.assertEqual(value, row[field])
            for r in self.cards[key]:
                for field, value in pool["routes"][r["destination"]].items():
                    self.assertEqual(value, r[field])


if __name__ == "__main__":
    unittest.main()
