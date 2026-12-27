"""独立按应记项目汇总，再对照账单练习的 SQL 和样本变动。"""
from contextlib import closing, redirect_stdout
from io import StringIO
import sqlite3
import unittest

from receipts import check


# 每趟每项各一行，用有无买单记录区分免费和未报。
ANSWER = """
WITH per_item AS (
  SELECT p.trip, p.item, p.quote,
         CASE WHEN p.closed=0 OR COUNT(CASE WHEN f.kind='buy' THEN 1 END)=0
              THEN 1 ELSE 0 END AS wait,
         COALESCE(SUM(CASE f.kind WHEN 'buy' THEN f.cents WHEN 'refund' THEN -f.cents END),0) AS spent
  FROM plan p LEFT JOIN flow f ON f.trip=p.trip AND f.item=p.item
  GROUP BY p.trip, p.item, p.quote, p.closed
)
SELECT trip, SUM(quote), SUM(wait), SUM(spent),
       CASE WHEN SUM(wait)=0 THEN SUM(spent) END
FROM per_item GROUP BY trip ORDER BY trip DESC
"""


class ReceiptTest(unittest.TestCase):
    def test_example(self):
        with closing(sqlite3.connect(":memory:")) as db, redirect_stdout(StringIO()):
            check.run(db)
            self.assertEqual(db.execute("SELECT * FROM absolute_gaps").fetchone(), (4, 8500, 31, 15.45))

    def test_independent_query(self):
        with redirect_stdout(StringIO()):
            check.practice(ANSWER)

    def test_stale_samples(self):
        # 把未结清小计当实付、错误消掉同额车票，以及写死待核名单都应失败。
        for sql in (
            ANSWER.replace("CASE WHEN SUM(wait)=0 THEN SUM(spent) END", "SUM(spent)"),
            ANSWER.replace("SUM(CASE f.kind", "SUM(DISTINCT CASE f.kind"),
            ANSWER.replace("p.closed=0", "p.closed=0 OR (p.trip='F' AND p.item='room')"),
        ):
            with self.subTest(sql=sql), self.assertRaisesRegex(SystemExit, "未通过"):
                check.practice(sql)

    def test_query_shape(self):
        for sql in ("SELECT * FROM plan", ANSWER.replace("SUM(quote)", "SUM(quote)*1.0"),
                    ANSWER.replace("GROUP BY trip ORDER BY", "GROUP BY trip HAVING trip != 'E' ORDER BY"),
                    "UPDATE plan SET closed=1"):
            with self.subTest(sql=sql), self.assertRaises(SystemExit):
                check.practice(sql)


if __name__ == "__main__":
    unittest.main()
