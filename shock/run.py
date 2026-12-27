"""对固定的双人三日方案做交通、住宿联合涨价试算。只需 Python 标准库。"""
import argparse
import csv
import re
import sqlite3
from contextlib import closing
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROUTES = HERE.parent / "data" / "routes.csv"
MONEY = ("transport", "stay", "daily", "activities", "total")


def cents(value):
    if not re.fullmatch(r"[0-9]{1,9}(?:\.[0-9]{1,2})?", value or ""):
        raise ValueError("金额须为非负元数，最多两位小数")
    yuan, _, part = value.partition(".")
    return int(yuan) * 100 + int(part.ljust(2, "0"))


def load(path):
    rows, seen = [], set()
    with path.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        fields = reader.fieldnames or []
        if any(fields.count(k) != 1 for k in ("destination", "hours_display", "time_ok", *MONEY)):
            raise ValueError("公开报价表缺列或列名重复")
        for i, r in enumerate(reader, 2):
            name = (r["destination"] or "").strip()
            if not name or name == "上饶" or name in seen:
                raise ValueError(f"第 {i} 行目的地缺失、同城或重复")
            seen.add(name)
            hours = float(r["hours_display"] or "nan")
            if not (hours > 0 and (hours * 4).is_integer() and r["time_ok"] == str(int(hours <= 7.5))):
                raise ValueError(f"第 {i} 行时间或通过标记有误")
            t, s, daily, activity, total = (cents(r[k]) for k in MONEY)
            if t + s + daily + activity != total:
                raise ValueError(f"第 {i} 行分项与总额不符")
            rows.append((name, int(r["time_ok"]), total, t, s))
    if len(rows) != 105:
        raise ValueError("本案例需使用公开的 105 行上饶异地报价")
    return rows


def analyze(rows):
    with closing(sqlite3.connect(":memory:")) as db:
        db.row_factory = sqlite3.Row
        db.execute("""CREATE TABLE routes(destination TEXT PRIMARY KEY, time_ok INTEGER,
                                         total INTEGER, transport INTEGER, stay INTEGER)""")
        db.executemany("INSERT INTO routes VALUES (?,?,?,?,?)", rows)
        db.executescript((HERE / "shock.sql").read_text(encoding="utf-8"))
        grid = [dict(r) for r in db.execute("SELECT * FROM shock_grid ORDER BY transport_pct, stay_pct")]
        losses = [dict(r) for r in db.execute(
            "SELECT * FROM shock_losses ORDER BY transport_pct, stay_pct, excess, destination")]
    if len(grid) != 16:
        raise ValueError("请核对原名单和 16 组涨幅")
    for r in grid:
        n = r["transport_alone"] + r["stay_alone"] - r["overlap"] + r["joint_only"]
        if n != r["net_lost"] or n + r["retained"] != r["original"]:
            raise ValueError("退出数和保留数未能对上原名单")
    return grid, losses


def save(path, fields, rows):
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(fields)
        writer.writerows(rows)


def run(data=ROUTES, out=HERE):
    grid, losses = analyze(load(data))
    out.mkdir(parents=True, exist_ok=True)
    save(out / "grid.csv", grid[0].keys(), (r.values() for r in grid))
    names = ("transport_pct", "stay_pct", "destination", "reason")
    amounts = ("before", "margin", "transport_add", "stay_add", "after", "excess")
    def line(r):
        return [r[k] for k in names] + [f"{r[k] // 100}.{r[k] % 100:02d}" for k in amounts]
    save(out / "losses.csv", [*names, *(k + "_yuan" for k in amounts)], map(line, losses))
    return grid, losses


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--data", type=Path, default=ROUTES, help="公开 routes.csv 路径")
    args = cli.parse_args()
    try:
        grid, losses = run(args.data)
    except (ValueError, OSError, sqlite3.Error, csv.Error) as exc:
        cli.error(str(exc))
    print("车费涨幅  房费涨幅  车单涨  房单涨  重叠  合涨才超  净退出  保留")
    for r in grid:
        print(f"{r['transport_pct']:5}%  {r['stay_pct']:6}%  {r['transport_alone']:6}"
              f"  {r['stay_alone']:6}  {r['overlap']:4}  {r['joint_only']:8}"
              f"  {r['net_lost']:6}  {r['retained']:4}")
