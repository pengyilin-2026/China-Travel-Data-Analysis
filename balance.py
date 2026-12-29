"""Audit the order of two options, without collecting or estimating clicks."""
from contextlib import closing
import csv
from itertools import product
import json
from pathlib import Path
import sqlite3

from analysis import PCTS, ROUTE_FIELDS, load_csv, records, route_record

ROOT = Path(__file__).resolve().parent
CAPS = (90, 120, 150, 180, 210, 240, 270, 300, 360, 450)
GRID = tuple(product(PCTS, CAPS))
CODES = tuple("A" + "".join(t) for t in product("AB", repeat=7))
BASE, EVEN = "AAAAAAAA", "ABABABAB"


def load(data):
    cities = {}
    for values in load_csv(data / "routes.csv", ROUTE_FIELDS):
        row = route_record(values)
        name = row[0]
        if name in cities:
            raise ValueError("Duplicate destination")
        cities[name] = (row[-1], int(row[4] * 60))
    pairs = []
    seen = set()
    for index, first, second in load_csv(data / "editorial_pairs.csv",
                                         ("issue", "first_city", "second_city")):
        if index != str(len(pairs) + 1):
            raise ValueError("Expected sequential issue IDs")
        for name in (first, second):
            if not name.isalpha() or name not in cities or name in seen:
                raise ValueError("Unknown or repeated destination")
            seen.add(name)
        pairs.append((int(index), first, second))
    if len(pairs) != 8 or len(cities) != 105:
        raise ValueError("Expected 8 pairs from 105 routes")
    return pairs, cities


def fits(cost_time, pct, cap):
    cost, minutes = cost_time
    return cost * 100 <= 4000 * (100 - pct) and minutes <= cap


def evaluate(pairs, cities, code, settings):
    """Direct Python check, independent from the SQL counts."""
    only_a = only_b = worst = loss = odd = 0
    for pct, cap in settings:
        gap = 0
        for index, x, y in pairs:
            a, b = (x, y) if code[index - 1] == "A" else (y, x)
            u, v = fits(cities[a], pct, cap), fits(cities[b], pct, cap)
            only_a += int(u and not v)
            only_b += int(v and not u)
            gap += int(u) - int(v)
        worst = max(worst, abs(gap))
        loss += abs(gap)
        odd += gap % 2
    return dict(only_a=only_a, only_b=only_b, worst=worst, loss=loss, odd=odd)


def calculate(data=ROOT / "data"):
    pairs, cities = load(data)
    with closing(sqlite3.connect(":memory:")) as db:
        db.row_factory = sqlite3.Row
        db.executescript("""
          CREATE TABLE pair(issue INTEGER PRIMARY KEY, first_city TEXT, second_city TEXT);
          CREATE TABLE city(name TEXT PRIMARY KEY, yuan INT, minutes INT);
          CREATE TABLE settings(reserve_pct INT, cap_minutes INT, PRIMARY KEY(reserve_pct, cap_minutes));
          CREATE TABLE layout(code TEXT PRIMARY KEY);
        """)
        with db:
            db.executemany("INSERT INTO pair VALUES(?,?,?)", pairs)
            db.executemany("INSERT INTO city VALUES(?,?,?)",
                           [(k, *v) for k, v in cities.items()])
            db.executemany("INSERT INTO settings VALUES(?,?)", GRID)
            db.executemany("INSERT INTO layout VALUES(?)", [(s,) for s in CODES])
        db.executescript((ROOT / "balance.sql").read_text(encoding="utf-8"))
        orders = records(db, "SELECT * FROM leaderboard ORDER BY rank")
        cells = records(db, "SELECT * FROM cell ORDER BY reserve_pct,cap_minutes,issue")
    if len(orders) != len(CODES) or len(cells) != len(GRID) * len(pairs):
        raise ValueError("Incomplete layout or setting grid")
    chosen = orders[0]["code"]
    for row in cells:
        bits = row["a_ok"], row["b_ok"]
        row["after_a"], row["after_b"] = bits if chosen[row["issue"]-1] == "A" else bits[::-1]
    for row in orders:
        check = evaluate(pairs, cities, row["code"], GRID)
        if any(check[key] != row[key] for key in ("only_a", "only_b", "worst", "loss")):
            raise ValueError("SQL and direct checks disagree")
    more = sorted(set(product(range(31), range(90, 451, 15))) - set(GRID))
    cases = {name: evaluate(pairs, cities, code, more)
             for name, code in [("before", BASE), ("alternate", EVEN), ("after", chosen)]}
    stats = {"pairs": [[{"city": name, "yuan": cities[name][0], "minutes": cities[name][1]}
                        for name in (a, b)] for _, a, b in pairs],
             "pcts": PCTS, "caps": CAPS, "best": chosen, "extra": cases,
             "extra_n": len(more), "odd": evaluate(pairs, cities, BASE, GRID)["odd"]}
    return cells, orders, stats

def infographic(original, best, single, n):
    def bar(row, label, y):
        width = round(764 * row["only_a"] / single, 2)
        return f"""
 <g transform="translate(60 {y})">
  <text font-size="22" font-weight="600">{label}</text>
  <rect y="18" width="764" height="34" fill="#aa492b"/>
  <rect y="18" width="{width}" height="34" fill="#11645c"/>
  <text y="85" font-size="21" fill="#11645c">仅甲 {row['only_a']}</text>
  <text x="764" y="85" text-anchor="end" font-size="21" fill="#a54027">仅乙 {row['only_b']}</text>
  <text x="908" y="49" text-anchor="middle" font-size="48" font-weight="700">{row['worst']}</text>
 </g>"""
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="1100" height="545" viewBox="0 0 1100 545" role="img" aria-labelledby="title desc">
<title id="title">排版对单边可选位置分布的影响</title>
<desc id="desc">仅甲和仅乙从 {original['only_a']} 比 {original['only_b']} 变为 {best['only_a']} 比 {best['only_b']}。模拟条件，不含点击或订单。</desc>
<rect width="1100" height="545" fill="#fcfaf3"/>
<path d="M0 0H1100V8H0Z" fill="#11645c"/>
<g font-family="Microsoft YaHei, PingFang SC, sans-serif" fill="#103b38">
 <text x="60" y="68" font-size="33" font-weight="700">当两座城里只有一座合适，它总在第一位吗？</text>
 <text x="60" y="113" font-size="20">上饶出发 · 两人三天 · 8 组配对 × {n} 组条件 · 只看单边通过的 {single} 格</text>
 <text x="965" y="162" font-size="18" text-anchor="middle">单组最大差（期）</text>
{bar(original,"原稿顺序",183)}
{bar(best,"调换位置后",335)}
 <path d="M60 462H1040" stroke="#b9c7bf"/>
 <text x="60" y="507" font-size="19">估价、门槛和配对不变。只改变展示位置，未测量读者偏好或转化。</text>
</g>
</svg>
"""


def run(out=ROOT / "reports"):
    out.mkdir(exist_ok=True, parents=True)
    cells, orders, stats = calculate()
    single = sum(row["a_ok"] != row["b_ok"] for row in cells)
    base = next(row for row in orders if row["code"] == BASE)
    for label, records_ in [("balance_grid", cells), ("balance_orders", orders)]:
        with (out / (label + ".csv")).open("w", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(records_[0]), lineterminator="\n")
            writer.writeheader()
            writer.writerows(records_)
    svg = infographic(base, orders[0], single, len(GRID))
    (out / "balance.svg").write_text(svg, encoding="utf-8", newline="\n")
    template = (ROOT / "balance.template.html").read_text(encoding="utf-8")
    safe = json.dumps(stats, ensure_ascii=True, separators=(",", ":")).replace("<", "\\u003c")
    html = template.replace("/*DATA*/null", safe).replace("<!--STATIC-->", svg)
    (out / "balance.html").write_text(html, encoding="utf-8", newline="\n")
    print(f"{len(cells)} 个模拟格，{single} 格只有一城通过。共比较 {len(orders)} 种顺序。")
    print(orders[0])


if __name__ == "__main__":
    run()
