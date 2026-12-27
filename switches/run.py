"""将人工报价载入内存，在 SQLite 中比较三种选择规则。"""

import csv
import json
import sqlite3
from contextlib import closing
from pathlib import Path


def load_quotes():
    with Path(__file__).with_name("quotes.csv").open(encoding="utf-8-sig", newline="") as f:
        rows = csv.reader(f)
        if next(rows, None) != ["candidate", "route", "price_yuan", "minutes"]:
            raise ValueError("报价表头不匹配")
        return [(c, route, int(price), int(minutes)) for c, route, price, minutes in rows]


def analyse(quotes, *, low=100, high=180, reserve=20, cap=90):
    if (any(type(x) is not int for x in (low, high, reserve, cap))
            or not 0 <= low <= high <= 10**9 or not 0 <= reserve < 100 or cap <= 0):
        raise ValueError("请检查整元预算范围、备用金百分比和单程分钟数")
    if not quotes:
        raise ValueError("至少需要一条报价")
    sql = Path(__file__).with_name("switch.sql").read_text(encoding="utf-8")
    with closing(sqlite3.connect(":memory:")) as db:
        db.row_factory = sqlite3.Row
        db.execute("""
            CREATE TABLE quotes (
                candidate TEXT NOT NULL CHECK (trim(candidate) <> ''),
                route TEXT NOT NULL CHECK (trim(route) <> ''),
                price_yuan INTEGER NOT NULL CHECK (
                    typeof(price_yuan) = 'integer' AND price_yuan BETWEEN 1 AND 1000000000
                ),
                minutes INTEGER NOT NULL CHECK (typeof(minutes) = 'integer' AND minutes > 0),
                PRIMARY KEY (candidate, route)
            )
        """)
        db.executemany("INSERT INTO quotes VALUES (?, ?, ?, ?)", quotes)
        params = dict(low=low, high=high, keep=100 - reserve, cap=cap)
        return [dict(row) for row in db.execute(sql, params)]


def full_ranges(rows, rule):
    """仅合并相邻且全部通过的区间，保留中间的缺口。"""
    result = []
    for row in rows:
        if row[rule] != row["total"]:
            continue
        if result and result[-1][1] + 1 == row["lo"]:
            result[-1] = (result[-1][0], row["hi"])
        else:
            result.append((row["lo"], row["hi"]))
    return result


def render():
    """演示只使用给定的四条模拟报价。SQL 计算每个可交互场景。"""
    base = load_quotes()
    expected = [("A", "普通线", 80, 90), ("A", "快线", 120, 60),
                ("B", "常规线", 88, 75), ("C", "常规线", 72, 85)]
    if sorted(base) != sorted(expected):
        raise ValueError("请同时更新看板的手算示例与输入校验，或恢复随附报价")
    data = {}
    for price in (88, 100):
        quotes = [(c, r, price if c == "B" else p, t) for c, r, p, t in base]
        for reserve in (0, 10, 20, 25, 30):
            rows = analyse(quotes, reserve=reserve)
            data[f"{price}-{reserve}"] = rows
    template = Path(__file__).with_name("chart.template.html").read_text(encoding="utf-8")
    if template.count("__SWITCH_DATA__") != 1:
        raise ValueError("看板模板应有且只有一个数据占位符")
    encoded = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    return template.replace("__SWITCH_DATA__", encoded.replace("<", "\\u003c"))


def main():
    report = Path(__file__).resolve().parents[1] / "reports" / "switches.html"
    report.parent.mkdir(exist_ok=True)
    report.write_bytes(render().encode("utf-8"))
    rows = analyse(load_quotes())
    print("整元预算｜固定线路｜自动换线｜自动变化｜先预留｜A 的自动选择")
    for r in rows:
        delta = "—" if r["change"] is None else f"{r['change']:+d}"
        print(f"{r['lo']}–{r['hi']}｜{r['fixed']}｜{r['reselected']}｜"
              f"{delta}｜{r['reserve_first']}｜{r['a_route']}")
    for rule, label in [("fixed", "固定线路"), ("reselected", "自动换线"),
                        ("reserve_first", "先预留")]:
        ranges = full_ranges(rows, rule)
        text = "、".join(f"{lo}–{hi} 元" for lo, hi in ranges)
        print(f"{label}全部入选区间　{text or '无'}")


if __name__ == "__main__":
    main()
