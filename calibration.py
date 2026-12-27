"""合成账单的两阶段复核。先看可见金额，再用单独的模拟答案检验判断。"""
import csv
import json
import re
import sqlite3
from contextlib import closing
from decimal import Decimal, ROUND_HALF_UP
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parent
ITEMS = ('transport', 'stay', 'daily', 'activities')
# 整团元。双人三天两晚，顺序为往返、住宿、餐饮市内、门票体验。
PLANS = {'T': (960, 1080, 960, 600), 'L': (800, 960, 900, 540)}


def cents(value):
    if not re.fullmatch(r'(?:0|[1-9][0-9]{0,5})(?:\.[0-9]{1,2})?', value):
        raise ValueError('需填写非负金额，最多两位小数')
    amount = int(Decimal(value) * 100)
    if amount > 99999900:
        raise ValueError('每项金额上限为 999999 元')
    return amount


def yuan(amount, count=1):
    if amount is None or not count:
        return ''
    return str((Decimal(amount) / (100 * count)).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP))


def read_rows(path, fields):
    with path.open(encoding='utf-8-sig', newline='') as source:
        rows = csv.reader(source)
        if tuple(next(rows, ())) != fields:
            raise ValueError('请核对字段及顺序')
        for row in rows:
            if len(row) != len(fields):
                raise ValueError('缺报请保留空栏，不能增删列')
            yield row


def prepare(db, source=ROOT / 'data/calibration.csv'):
    db.row_factory = sqlite3.Row
    db.executescript("""
        PRAGMA foreign_keys=ON;
        CREATE TABLE trips(trip TEXT PRIMARY KEY,plan TEXT NOT NULL,budget INTEGER,reserved INTEGER);
        CREATE TABLE receipts(trip TEXT REFERENCES trips,item TEXT,estimate INTEGER NOT NULL,
                              paid INTEGER,PRIMARY KEY(trip,item));
    """)
    for trip, plan, *paid in read_rows(source, ('trip','plan',*ITEMS)):
        if not re.fullmatch('S[0-9]{2}', trip) or plan not in PLANS:
            raise ValueError('未知的模拟编号或估价方案')
        db.execute('INSERT INTO trips VALUES (?,?,400000,40000)', (trip,plan))
        for item, estimate, value in zip(ITEMS, PLANS[plan], paid):
            amount = cents(value) if value != '' else None
            db.execute('INSERT INTO receipts VALUES (?,?,?,?)', (trip,item,estimate*100,amount))
    if not db.execute('SELECT count(*) FROM trips').fetchone()[0]:
        raise ValueError('没有账单')
    db.executescript((ROOT / 'calibration.sql').read_text(encoding='utf-8'))


def reveal(db, key=ROOT / 'data/calibration_key.csv'):
    # 先核对答案的键集合。缺项、重复项、改写已报金额或引入新账单都会被拒绝。
    expected = {tuple(r) for r in db.execute('SELECT trip,item FROM receipts WHERE paid IS NULL')}
    values = []
    for trip, item, value in read_rows(key, ('trip','item','hidden_yuan')):
        if (trip,item) not in expected:
            raise ValueError('重复答案或已知金额被覆盖')
        expected.remove((trip,item))
        values.append((trip,item,cents(value)))
    if expected:
        raise ValueError('模拟答案没有覆盖全部缺项')
    db.execute('CREATE TABLE hidden(trip TEXT,item TEXT,amount INTEGER NOT NULL,PRIMARY KEY(trip,item))')
    db.executemany('INSERT INTO hidden VALUES (?,?,?)', values)


def records(db, query):
    return [dict(row) for row in db.execute(query)]


def write_csv(path, rows):
    with path.open('w', encoding='utf-8', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)


def dashboard(db, blind):
    """向看板分别提供可见分项与合成答案。无脚本表只用揭晓前的金额。"""
    data, answers, fallback = [], {}, []
    states = {'pending':'待核', 'over':'超支', 'within':'预算内'}
    reserve = {'pending':'待核', 'kept':'留足', 'used':'已动用'}
    for r in blind:
        name = r['trip']
        items = {m['item']: m for m in db.execute('SELECT * FROM receipts WHERE trip=?', (name,))}
        data.append({'id':name, 'budget':r['budget'], 'reserve':r['reserved'],
                     'estimate':[items[k]['estimate'] for k in ITEMS],
                     'reported':[items[k]['paid'] for k in ITEMS]})
        fields = [name, yuan(r['known']), str(r['missing']), states[r['decision']], reserve[r['reserve_state']]]
        fallback.append('<tr>' + ''.join('<td>'+escape(x)+'</td>' for x in fields) + '</tr>')
    for trip, item, amount in db.execute('SELECT trip,item,amount FROM hidden ORDER BY trip,item'):
        answers[f'{trip}-{ITEMS.index(item)}'] = amount
    if len(data) != 12 or len(answers) != 7:
        raise ValueError('请核对看板使用的 12 张账单和 7 项遮挡')
    def encode(obj):
        return json.dumps(obj, ensure_ascii=False, separators=(',', ':')).replace('<', '\\u003c')
    source = (ROOT / 'calibration.template.html').read_text(encoding='utf-8')
    return (source.replace('__LEDGER__', encode(data)).replace('__KEY__', encode(answers))
            .replace('__FALLBACK__', '\n'.join(fallback)))


def run(out=ROOT / 'reports'):
    with closing(sqlite3.connect(':memory:')) as db:
        prepare(db)
        blind = records(db, 'SELECT * FROM bill_bounds ORDER BY trip')
        n_over = sum(r['decision']=='over' for r in blind)
        pending = sum(r['decision']=='pending' for r in blind)
        print(f'遮住部分金额后，{len(blind)} 张账单中至少 {n_over} 张超支，最多 {n_over + pending} 张超支')
        reveal(db)
        page = dashboard(db, blind)
        bills = records(db, 'SELECT * FROM bill_scores ORDER BY trip')
        items = records(db, 'SELECT * FROM item_scores ORDER BY resolves DESC,item')
        checks = records(db, 'SELECT * FROM decision_check ORDER BY method')
        leaders = records(db, """
            WITH ranked AS (
                SELECT t.trip AS omitted, r.item,
                       dense_rank() OVER (PARTITION BY t.trip ORDER BY sum(abs(r.actual-r.estimate)) DESC) AS pos
                FROM trips t JOIN revealed r ON r.trip<>t.trip GROUP BY t.trip,r.item
            )
            SELECT item,count(*) AS firsts FROM ranked WHERE pos=1 GROUP BY item ORDER BY firsts DESC
        """)
    print('补全后超预算', sum(r['outcome']=='over' for r in bills), '张，留足备用金',
          sum(r['outcome']=='kept' for r in bills), '张')
    print('每次拿掉一张完整账单，各项平均绝对误差排第一的次数', leaders)
    for row in bills:
        for field in ('budget','reserved','estimated','known','filled','lower_error','upper_error',
                      'actual','error','component_abs'):
            row[field + '_yuan'] = yuan(row.pop(field))
    for row in items:
        for prefix, count in [('',row['reported']),('full_',row['n'])]:
            row[prefix + 'bias_yuan'] = yuan(row.pop(prefix+'bias_sum'),count)
            row[prefix + 'mae_yuan'] = yuan(row.pop(prefix+'abs_sum'),count)
    out.mkdir(exist_ok=True,parents=True)
    (out / 'calibration.html').write_text(page, encoding='utf-8', newline='\n')
    for table, rows in [('bills',bills),('items',items),('policies',checks)]:
        write_csv(out / f'calibration_{table}.csv', rows)


if __name__ == '__main__':
    run()
