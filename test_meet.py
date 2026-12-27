"""用穷举分摊、分组展开和边界样例独立复核。"""
from contextlib import closing, redirect_stdout
from io import StringIO
from itertools import product
from pathlib import Path
import sqlite3
import tempfile
import unittest

from meet import FIELDS, ROOT, analyze, minimum_shift, prepare, read_checks, read_table, run


class MeetTests(unittest.TestCase):
    def test_all_small_splits(self):
        # 12,005 组小额假设，每组遍历所有整分分摊，以距平分最近的可行分摊作答案。
        for a, b, fa, fb in product(range(7), repeat=4):
            for shared in range(0, 9, 2):
                valid = [i for i in range(shared + 1) if fa + i <= a and fb + shared - i <= b]
                if not valid:
                    expected = ('over_total' if a + b < fa + fb + shared else 'own_fare', None)
                else:
                    x = min(valid, key=lambda i: abs(i - shared // 2)) - shared // 2
                    expected = ('A' if x > 0 else 'B' if x < 0 else 'equal', abs(x))
                self.assertEqual(minimum_shift(a, b, fa, fb, shared), expected)

    def test_examples(self):
        self.assertEqual(minimum_shift(180000, 180000, 50000, 104000, 178000), ('A', 13000))
        self.assertEqual(minimum_shift(180000, 180000, 104000, 50000, 178000), ('B', 13000))
        self.assertEqual(minimum_shift(180000, 180000, 82000, 50000, 228000), ('B', 16000))
        self.assertEqual(minimum_shift(81000, 279000, 82000, 50000, 228000), ('own_fare', None))
        self.assertEqual(minimum_shift(180000, 180000, 82001, 50000, 228000), ('over_total', None))
        self.assertEqual(minimum_shift(3, 4, 1, 2, 4), ('equal', 0))
        for invalid in (1, -2, 2.0, True):
            with self.assertRaises(ValueError):
                minimum_shift(1, 1, 0, 0, invalid)

    def test_every_threshold(self):
        expanded = [(int(b), st, who, int(need))
                    for b, st, who, need, n in read_table('meet_groups', FIELDS) for _ in range(int(n))]
        grid = analyze()
        self.assertEqual(len(expanded), 104)
        self.assertEqual({(r['minutes'], r['extra_cap_yuan']) for r in grid},
                         set(product((180, 240, 450), (0, 50, 100, 150, 200))))
        for r in grid:
            time = [x for x in expanded if 0 < x[0] <= r['minutes']]
            pooled = [x for x in time if x[1] != 'over_total']
            even = [x for x in pooled if x[1] == 'equal']
            extra = [x[2] for x in pooled if x[1] == 'shift' and x[3] <= r['extra_cap_yuan']]
            self.assertEqual((r['checked'], r['within_time'], r['pooled'], r['equal_split']),
                             (104, len(time), len(pooled), len(even)))
            self.assertEqual((r['more_by_a'], r['more_by_b']), (extra.count('A'), extra.count('B')))
            self.assertEqual(r['possible_if_agreed'], len(even) + len(extra))
            self.assertEqual(r['pool_only'], len(pooled) - len(even))
            self.assertEqual(r['still_out'], len(pooled) - len(even) - len(extra))
        long = [r for r in grid if r['minutes'] == 450]
        self.assertEqual([r['possible_if_agreed'] for r in long], [32, 32, 34, 36, 41])
        self.assertEqual([r['pool_only_pct'] for r in grid if r['extra_cap_yuan'] == 0], [0, 3.2, 22])
        self.assertEqual(read_checks()['fare110'], (104, 100, 37, 29, 32, 34, 37))
        self.assertEqual(read_checks()['limited_a'][-1], 40)

    def test_validation_and_empty_pool(self):
        with closing(sqlite3.connect(':memory:')) as db:
            prepare(db)
            for bad in [(180, 'equal', 'none', 0, 10), (180, 'shift', 'none', 20, 1),
                        (240, 'late', 'none', 0, 1), (450, 'shift', 'B', 5, 0)]:
                with self.assertRaises(sqlite3.IntegrityError):
                    db.execute('INSERT INTO meet_groups VALUES (?,?,?,?,?)', bad)
            db.execute("DELETE FROM meet_groups WHERE stage!='late'")
            result = db.execute('SELECT pooled,pool_only_pct FROM meet_grid').fetchall()
            self.assertEqual(result, [(0, None)] * 15)

    def test_dashboard_and_direction(self):
        import json
        page = (ROOT / 'reports' / 'meet.html').read_text(encoding='utf-8')
        groups = json.loads(page.split('type="application/json">')[1].split('</script>')[0])
        self.assertEqual(len(groups), 13)
        self.assertEqual(sum(row[-1] for row in groups), 104)
        self.assertIn([450, 'shift', 'A', 130, 1], groups)

        def added(minutes, a, b):
            return sum(count for band, stage, who, need, count in groups
                       if 0 < band <= minutes and stage == 'shift' and need <= {'A':a, 'B':b}[who])
        for row in analyze():
            cap = row['extra_cap_yuan']
            self.assertEqual(row['more_by_a'], added(row['minutes'], cap, 0))
            self.assertEqual(row['more_by_b'], added(row['minutes'], 0, cap))
        self.assertEqual(added(450, 129, 0), 3)
        self.assertEqual(added(450, 130, 0), 4)
        self.assertEqual(added(450, 200, 0), 7)
        self.assertEqual(added(450, 0, 200), 2)
        self.assertEqual(added(240, 200, 0), 0)

    def test_reproducibility(self):
        with tempfile.TemporaryDirectory(dir=ROOT) as folder, redirect_stdout(StringIO()):
            run(Path(folder))
            for name in ('meet_grid.csv', 'meet.html'):
                result = Path(folder, name)
                self.assertEqual(result.read_text(encoding='utf-8'),
                                 (ROOT / 'reports' / name).read_text(encoding='utf-8'))


if __name__ == '__main__':
    unittest.main()
