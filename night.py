"""Compare matched three-day and four-day plans. Costs are synthetic group totals in yuan."""
from __future__ import annotations

import csv
import json
import sqlite3
from contextlib import closing

from analysis import ROOT, build, load_csv, records

FIELDS = ("destination", "stay", "daily", "activities")


def pair(db, path):
    """Require a one-to-one match before comparing plans. A dropped row is not a rejection."""
    rows = []
    names = set()
    for name, *costs in load_csv(path, FIELDS):
        amounts = [int(s) for s in costs]
        if min(amounts) < 0 or name in names:
            raise ValueError(f"{name}: negative charge or duplicate destination")
        names.add(name)
        rows.append((name, *amounts))
    initial = {row[0] for row in db.execute("SELECT destination FROM routes")}
    if names != initial or len(names) != 105:
        raise ValueError("Unmatched destinations in the two snapshots")
    db.execute("""CREATE TABLE night4(
        destination TEXT PRIMARY KEY, stay INTEGER, daily INTEGER, activities INTEGER
    )""")
    with db:
        db.executemany("INSERT INTO night4 VALUES (?,?,?,?)", rows)
    db.executescript((ROOT / "night.sql").read_text(encoding="utf-8"))


def run(out=ROOT / "reports"):
    out.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(":memory:")) as db:
        build(db)
        pair(db, ROOT / "data/night4.csv")
        grid = records(db, "SELECT * FROM night_summary ORDER BY limit3, limit4")
        plans = records(db, "SELECT * FROM night_pair ORDER BY cost4, destination")
        means = records(db, "SELECT * FROM night_change")[0]
        timing = records(db, """SELECT COUNT(*) AS more, MIN(transport) AS minimum
                               FROM night_pair WHERE NOT ok3 AND ok4""")[0]
    if len(grid) != 402 or any(r["kept"] + r["lost"] != r["n3"]
                              or r["kept"] + r["gained"] != r["n4"]
                              or r["projected"] - r["extra"] + r["missed"] != r["n4"]
                              for r in grid):
        raise ValueError("A scenario lost or double-counted a city")
    with (out / "night_grid.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(grid[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(grid)
    payload = json.dumps(plans, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    page = (ROOT / "night.template.html").read_text(encoding="utf-8")
    if page.count("/*PAIRS*/") != 1:
        raise ValueError("Missing or duplicated dashboard data slot")
    (out / "night.html").write_text(page.replace("/*PAIRS*/", payload), encoding="utf-8", newline="\n")
    return grid, plans, means, timing


if __name__ == "__main__":
    data, plans, means, timing = run()
    first = next(row for row in data if 2 * row["kept"] >= row["n3"])
    print(f"配对 {len(plans)} 城，保留原名单一半需 {first['limit4']} 元可用额度。")
    print("原名单每城增加费用的均值及活动变化", means)
    print("新通过时长限制的城市数及最低往返费", timing)
