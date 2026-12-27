"""不读取站点或真实账单，独立展开两张人工输入表复核。"""
import csv
import io
import sqlite3
import tempfile
import unittest
from contextlib import redirect_stdout
from decimal import Decimal
from pathlib import Path

from calibration import ROOT, ITEMS, PLANS, cents, prepare, records, reveal, run


class CalibrationTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(':memory:')
        self.addCleanup(self.db.close)
        prepare(self.db)

    def test_zero_blank_and_no_lookahead(self):
        sql = 'SELECT * FROM bill_bounds ORDER BY trip'
        blind = records(self.db, sql)
        by_id = {r['trip']: r for r in blind}
        self.assertEqual(len(by_id), 12)
        self.assertEqual([sum(r['decision']==s for r in blind) for s in ('within','over','pending')], [5,2,5])
        self.assertEqual(by_id['S04']['known'], by_id['S07']['known'])
        self.assertEqual(by_id['S04']['zero_count'], 1)
        self.assertEqual(by_id['S04']['decision'], 'within')
        self.assertEqual(by_id['S07']['decision'], 'pending')
        self.assertIsNone(by_id['S07']['upper_error'])
        self.assertEqual(by_id['S11']['decision'], 'over')
        self.assertEqual(by_id['S02']['decision'], 'within')
        self.assertEqual(by_id['S03']['known'], 400001)
        self.assertEqual(by_id['S03']['decision'], 'over')
        observed = records(self.db, 'SELECT * FROM item_observed ORDER BY item')
        with self.assertRaises(sqlite3.OperationalError):
            self.db.execute('SELECT * FROM revealed')
        reveal(self.db)
        self.db.execute('UPDATE hidden SET amount=999900')
        self.assertEqual(records(self.db, sql), blind)
        self.assertEqual(records(self.db, 'SELECT * FROM item_observed ORDER BY item'), observed)

    def test_all_hidden_and_no_reported_category(self):
        self.db.execute('UPDATE receipts SET paid=NULL')
        for r in records(self.db, 'SELECT * FROM bill_bounds'):
            self.assertEqual((r['missing'],r['zero_count'],r['decision']), (4,0,'pending'))
        for r in records(self.db, 'SELECT * FROM item_observed'):
            self.assertEqual((r['reported'],r['abs_sum']), (0,None))

    def test_every_case_and_item(self):
        reveal(self.db)
        with (ROOT/'data/calibration_key.csv').open(encoding='utf-8') as f:
            key = {(r['trip'],r['item']): r['hidden_yuan'] for r in csv.DictReader(f)}
        with (ROOT/'data/calibration.csv').open(encoding='utf-8') as f:
            raw = {r['trip']:r for r in csv.DictReader(f)}
        bills = records(self.db, 'SELECT * FROM bill_scores ORDER BY trip')
        self.assertEqual([sum(b['outcome']==s for b in bills) for s in ('kept','used','over')], [4,3,5])
        errors = {k:[] for k in ITEMS}
        for b in bills:
            trip = b['trip']
            r = raw[trip]
            plan = [100*x for x in PLANS[r['plan']]]
            actual = [int(Decimal(r[k] or key[trip,k])*100) for k in ITEMS]
            diffs = [a-p for a,p in zip(actual,plan)]
            total = sum(actual)
            self.assertEqual((b['actual'],b['error'],b['component_abs']),
                             (total,total-sum(plan),sum(map(abs,diffs))))
            self.assertLessEqual(b['lower_error'], b['error'])
            self.assertEqual(b['upper_error'], None if b['missing'] else b['error'])
            self.assertEqual(b['outcome'], 'kept' if total<=360000 else 'used' if total<=400000 else 'over')
            for k, diff in zip(ITEMS,diffs):
                errors[k].append((diff,(trip,k) not in key))
        self.assertEqual((bills[0]['error'],bills[0]['component_abs']), (0,80000))
        for r in records(self.db, 'SELECT * FROM item_scores'):
            self.assertEqual(r['resolves'], {'stay':3,'activities':1}.get(r['item'],0))
            for prefix in ('','full_'):
                group = [v for v,seen in errors[r['item']] if seen or prefix]
                self.assertEqual(r[prefix+'bias_sum'], sum(group))
                self.assertEqual(r[prefix+'abs_sum'], sum(map(abs,group)))
        checks = {r['method']:(r['pending'],r['false_within'],r['false_over'])
                  for r in records(self.db,'SELECT * FROM decision_check')}
        self.assertEqual(checks, {'bounds':(5,0,0),'fill_zero':(0,3,0),'fill_plan':(0,3,1)})

    def test_input_guards(self):
        self.assertEqual(cents('0.01'), 1)
        for value in ('-1','0.001','1e3','NaN',' ', '1,000','10.','免费','999999.01'):
            with self.assertRaises(ValueError):
                cents(value)
        with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
            f = Path(tmp)/'input.csv'
            head = 'trip,item,hidden_yuan\n'
            for rows in ('S04,activities,100\n','S07,activities,40\n','S07,activities,0\n'*2):
                f.write_text(head+rows,encoding='utf-8')
                with self.assertRaises(ValueError):
                    reveal(self.db,f)
            f.write_text('trip,plan,transport,stay,daily,activities\n'+('S01,T,1,2,3,4\n'*2),encoding='utf-8')
            db = sqlite3.connect(':memory:')
            self.addCleanup(db.close)
            with self.assertRaises(sqlite3.IntegrityError):
                prepare(db,f)

    def test_reproducible(self):
        with tempfile.TemporaryDirectory(dir=ROOT) as tmp, redirect_stdout(io.StringIO()):
            out = Path(tmp)
            run(out)
            self.assertEqual(len(list(out.glob('*.csv'))), 3)
            self.assertTrue((out/'calibration.html').exists())
            for f in out.iterdir():
                self.assertEqual(f.read_text(encoding='utf-8'),(ROOT/'reports'/f.name).read_text(encoding='utf-8'))


if __name__ == '__main__':
    unittest.main()
