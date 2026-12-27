"""离线运行手写案例。所有金额以分核对，仅打印时转成元。"""
import sqlite3
import sys
from contextlib import closing
from fractions import Fraction
from pathlib import Path


def money(cents):
    yuan, rest = divmod(abs(cents), 100)
    return ("-" if cents < 0 else "") + f"{yuan:,}.{rest:02d}"


def check(got, expected):
    if got != expected:
        raise ValueError(f"核对未通过，得到 {got}，应为 {expected}")


SOURCE = Path(__file__).with_name("lab.sql").read_text(encoding="utf-8")


def evaluate(db, sql):
    """每个样例只读三张表，作答必须是一条有五列的查询。"""
    # 仅准许读表、表达式、聚合及递归查询，限制无意的无限递归。
    read_actions = {sqlite3.SQLITE_SELECT, sqlite3.SQLITE_READ, sqlite3.SQLITE_FUNCTION,
                    sqlite3.SQLITE_RECURSIVE}
    def allow(action, *_):
        return sqlite3.SQLITE_OK if action in read_actions else sqlite3.SQLITE_DENY

    calls = 0
    def interrupt():
        nonlocal calls
        calls += 1
        return int(calls > 3000)

    db.set_authorizer(allow)
    db.set_progress_handler(interrupt, 1000)
    try:
        result = db.execute(sql)
        if result.description is None or len(result.description) != 5:
            raise SystemExit("请依次给出旅行编号、估价、待核项数、已记净额和结清实付。")
        rows = result.fetchmany(7)
        if len(rows) != 6:
            raise SystemExit("应返回 6 趟，每趟恰好一行。请检查连接方式和分组字段。")
        for trip, quote, pending, observed, paid in rows:
            if (not isinstance(trip, str) or
                    not all(type(v) is int for v in (quote, pending, observed)) or
                    (paid is not None and type(paid) is not int)):
                raise SystemExit("金额用整数分，待核项数用整数，尚未结清的最终实付填 NULL。")
        return sorted(rows, key=lambda row: row[0])
    except sqlite3.Error as err:
        raise SystemExit(f"请检查查询语法、只读要求或递归次数。SQLite 提示 {err}") from None
    finally:
        db.set_progress_handler(None, 0)
        # Python 3.10 尚不支持用 None 移除授权回调。继续执行程序内置的样本变动。
        db.set_authorizer(lambda *_: sqlite3.SQLITE_OK)


def practice(sql):
    # 练习只提供三张基础表。逐趟比较，顺序不作要求。
    with closing(sqlite3.connect(":memory:")) as source, closing(sqlite3.connect(":memory:")) as ref:
        source.executescript(SOURCE.split("-- ANSWERS")[0])
        ref.executescript(SOURCE)
        for label, change in [
            ("原始样本", ""),
            ("去掉内部还款", "DELETE FROM flow WHERE kind='settle';"),
            ("合并同额车票", "UPDATE flow SET cents=10000 WHERE id=4; DELETE FROM flow WHERE id=5;"),
            ("确认免费", "INSERT INTO flow VALUES(21,'E','play','buy',0); "
                         "UPDATE plan SET closed=1 WHERE trip='E' AND item='play';"),
            ("追加未结订金", "INSERT INTO flow VALUES(22,'F','room','buy',20000);"),
            ("确认结清", "UPDATE plan SET closed=1 WHERE trip='F' AND item='room';")
        ]:
            for db in (source, ref):
                db.executescript(change)
            got = evaluate(source, sql)
            expected = ref.execute("SELECT * FROM audit ORDER BY trip").fetchall()
            if got != expected:
                raise SystemExit(f"未通过“{label}”。请检查每趟的五个输出字段。你的结果为 {got}")
    print("逐趟查询通过原始样本与五步连续变动测试。")


def run(db):
    db.executescript(SOURCE)

    def metrics():
        return db.execute("SELECT * FROM metrics").fetchone()

    # 独立手算，不使用 SQL 的中间结果生成预期值。
    quoted = [10000, 10000, 100000, 100000]
    paid = [14999, 5000+5000+5001, 27000+14000+50000-3000, 20000+8000+60000]
    delta = sum(paid) - sum(quoted)
    equal = sum(Fraction(100*(p-q), q) for p, q in zip(paid, quoted)) / len(paid)
    weighted = Fraction(100*delta, sum(quoted))
    baseline = (4, sum(quoted), sum(paid), delta, round(float(equal), 2), round(float(weighted), 2))
    check(metrics(), baseline)
    absolute = sum(abs(p-q) for p,q in zip(paid, quoted))
    relative = sum(Fraction(100*abs(p-q), q) for p,q in zip(paid, quoted)) / len(paid)
    expected = (4, absolute/len(paid), round(float(relative), 2),
                round(float(Fraction(100*absolute, sum(quoted))), 2))
    check(expected, (4, 8500.0, 31.0, 15.45))
    check(db.execute("SELECT * FROM absolute_gaps").fetchone(), expected)
    audit = list(db.execute("SELECT * FROM audit ORDER BY trip"))
    check(audit, [(k, q, 0, p, p) for k, q, p in zip("ABCD", quoted, paid)]
          + [("E",10000,1,6000,None), ("F",100000,1,70000,None)])
    print("旅行  估价元  已记净额元  结清实付元")
    for trip, quote, _, observed, actual in audit:
        print(trip, money(quote), money(observed), money(actual) if actual is not None else "待核")
    checks = {name: (n, q, p, d) for name, n, q, p, d in db.execute("SELECT * FROM comparisons")}
    check(checks, {"clean": (4,220000,206000,-14000),
                   "count_settlements": (4,220000,264999,44999),
                   "join_before_sum": (4,286000,206000,-80000),
                   "close_early": (6,330000,282000,-48000)})
    print("口径  趟数  估价元  计入实付元  实付减估价元")
    for key, label in [("clean","已结清"), ("count_settlements","误加还款"),
                       ("join_before_sum","直接连接明细"), ("close_early","提前结清")]:
        n, q, p, d = checks[key]
        print(label, n, money(q), money(p), money(d))
    print(f"逐趟等权 {baseline[4]:+.2f}%   按估价加权 {baseline[5]:+.2f}%")

    print(f"每趟平均相差 {expected[1]/100:.2f} 元，绝对偏差率均值 {expected[2]:.2f}%，按估价加权 {expected[3]:.2f}%")

    # 一次只改变一项，每次撤销后继续，原始示例始终不变。
    def trial(sql, query, expected):
        db.executescript("SAVEPOINT test;\n" + sql)
        check(db.execute(query).fetchone(), expected)
        db.execute("ROLLBACK TO test")
        db.execute("RELEASE test")

    trial("DELETE FROM flow WHERE kind='settle';", "SELECT * FROM metrics", baseline)
    trial("UPDATE flow SET cents=10000 WHERE id=4; DELETE FROM flow WHERE id=5;",
          "SELECT * FROM metrics", baseline)
    trial("UPDATE flow SET cents=47000 WHERE id=10; DELETE FROM flow WHERE id=11;",
          "SELECT * FROM metrics", baseline)
    trial("DELETE FROM flow WHERE id=2;", "SELECT paid FROM audit WHERE trip='A'", (None,))
    trial("UPDATE flow SET cents=cents+1 WHERE id=1;", "SELECT delta FROM metrics", (-13999,))
    trial("INSERT INTO flow VALUES (21,'F','room','buy',20000);",
          "SELECT observed,paid FROM audit WHERE trip='F'", (90000,None))
    check(metrics(), baseline)
    print("通过逐趟核对、三种错误对照和六项变动测试。")


if __name__ == "__main__":
    if len(sys.argv) == 1:
        with closing(sqlite3.connect(":memory:")) as connection:
            run(connection)
    elif len(sys.argv) == 2:
        practice(Path(sys.argv[1]).read_text(encoding="utf-8-sig"))
    else:
        raise SystemExit("运行 check.py 核对案例，或用 check.py answer.sql 练习逐趟查询。")
