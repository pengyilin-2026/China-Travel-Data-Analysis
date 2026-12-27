"""两人结伴的预算判断。仅依赖两份匿名模拟汇总和 Python 标准库。"""
import csv
import json
import sqlite3
from contextlib import closing
from pathlib import Path

ROOT = Path(__file__).resolve().parent
FIELDS = ('time_band', 'stage', 'more_by', 'extra_yuan', 'cities')
CHECKS = ('scenario', 'checked', 'within_time', 'pooled', 'equal_split',
          'cap100', 'cap200', 'uncapped')


def minimum_shift(cash_a, cash_b, fare_a, fare_b, shared):
    """两人各付往返，共同费用按分平分。返回多承担的一方和金额，无法解决时金额为空。"""
    amounts = (cash_a, cash_b, fare_a, fare_b, shared)
    if any(type(x) is not int or x < 0 for x in amounts) or shared % 2:
        raise ValueError('金额需为非负整数分，共同费用需能整分平分')
    if cash_a + cash_b < fare_a + fare_b + shared:
        return 'over_total', None
    if cash_a < fare_a or cash_b < fare_b:
        return 'own_fare', None
    left_a = cash_a - fare_a - shared // 2
    left_b = cash_b - fare_b - shared // 2
    if left_a < 0:
        return 'B', -left_a
    if left_b < 0:
        return 'A', -left_b
    return 'equal', 0


def read_table(name, fields):
    with (ROOT / 'data' / (name + '.csv')).open(encoding='utf-8-sig', newline='') as source:
        table = csv.DictReader(source)
        if tuple(table.fieldnames or ()) != fields:
            raise ValueError('列名或顺序不符')
        for row in table:
            if None in row or any(v is None or not v for v in row.values()):
                raise ValueError('缺列、空值或多余字段')
            yield tuple(row[k] for k in fields)


def prepare(db):
    db.executescript("""
        CREATE TABLE meet_groups(
            time_band INTEGER NOT NULL CHECK(time_band IN (0,180,240,450)),
            stage TEXT NOT NULL CHECK(stage IN ('late','over_total','own_fare','equal','shift')),
            more_by TEXT NOT NULL CHECK(more_by IN ('none','A','B')),
            extra_yuan INTEGER NOT NULL CHECK(typeof(extra_yuan)='integer' AND extra_yuan>=0),
            cities INTEGER NOT NULL CHECK(typeof(cities)='integer' AND cities>0),
            CHECK((time_band=0)=(stage='late')),
            CHECK((stage='shift')=(more_by<>'none') AND (stage='shift')=(extra_yuan>0)),
            PRIMARY KEY(time_band,stage,more_by,extra_yuan)
        );
    """)
    db.executemany('INSERT INTO meet_groups VALUES (?,?,?,?,?)', read_table('meet_groups', FIELDS))
    db.executescript((ROOT / 'meet.sql').read_text(encoding='utf-8'))


def read_checks():
    result = {}
    for name, *values in read_table('meet_checks', CHECKS):
        n, t, p, e, s, h, u = map(int, values)
        if name in result or not 0 <= e <= s <= h <= u <= p <= t <= n:
            raise ValueError('对照场景重复或各档城市计数不一致')
        result[name] = (n, t, p, e, s, h, u)
    if set(result) != {'base','fare90','fare110','separate','same','limited_a'}:
        raise ValueError('对照场景不完整')
    return result


def analyze():
    controls = read_checks()
    with closing(sqlite3.connect(':memory:')) as db:
        db.row_factory = sqlite3.Row
        prepare(db)
        rows = [dict(r) for r in db.execute('SELECT * FROM meet_grid ORDER BY minutes,extra_cap_yuan')]
        unlimited = db.execute("SELECT sum(cities) FROM meet_groups WHERE stage IN ('equal','shift')").fetchone()[0]
    main = {r['extra_cap_yuan']: r for r in rows if r['minutes'] == 450}
    checks = tuple(main[0][k] for k in ('checked','within_time','pooled','equal_split')) + (
        main[100]['possible_if_agreed'], main[200]['possible_if_agreed'], unlimited)
    if checks != controls['base'] or len(rows) != 15:
        raise ValueError('主场景与对照表不一致')
    return rows


def render_dashboard(out):
    # 从 SQL 约束核验后的分组取值。对不同意愿上限分别试算。
    with closing(sqlite3.connect(':memory:')) as db:
        prepare(db)
        groups = db.execute("""
            SELECT time_band,stage,more_by,extra_yuan,cities FROM meet_groups
            ORDER BY time_band,stage,more_by,extra_yuan
        """).fetchall()
    json_text = json.dumps(groups, separators=(',', ':')).replace('<', r'\u003c')
    template = (ROOT / 'meet.template.html').read_text(encoding='utf-8')
    if template.count('__GROUPS__') != 1:
        raise ValueError('看板模板缺少数据位置')
    (out / 'meet.html').write_text(template.replace('__GROUPS__', json_text), encoding='utf-8')


def run(out=ROOT / 'reports'):
    rows = analyze()
    out.mkdir(parents=True, exist_ok=True)
    with (out / 'meet_grid.csv').open('w', encoding='utf-8', newline='') as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]), lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)
    render_dashboard(out)
    for r in rows:
        if r['extra_cap_yuan'] == 0:
            print(f"单程 ≤ {r['minutes']} 分，合计够 {r['pooled']} 城，平摊后都够 {r['equal_split']} 城")
    print('匿名演算，甲乙各有 1,800 元，共同费用 1,780 元，往返分别 500、1,040 元')
    who, amount = minimum_shift(180000, 180000, 50000, 104000, 178000)
    print('协商的最低差额为', '甲' if who == 'A' else '乙', '多承担', amount / 100, '元')


if __name__ == '__main__':
    run()
