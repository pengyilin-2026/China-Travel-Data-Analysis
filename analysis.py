"""Build a reproducible travel-budget case study from the two published CSV files."""
from __future__ import annotations

import csv
import json
import math
import sqlite3
from contextlib import closing
from pathlib import Path

from charts import render_chart

ROOT = Path(__file__).resolve().parent
PCTS = tuple(range(0, 31, 5))
ROUTE_FIELDS = ("destination", "province", "scene", "basis", "hours_display",
                "time_ok", "transport", "stay", "daily", "activities", "total")
COVERAGE_FIELDS = ("province", "reserve_pct", "origins", "pairs", "within_time", "qualified")


def load_csv(path, expected):
    """Trim surrounding whitespace, accept a BOM, reject silent shape changes."""
    with path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.reader(handle)
        if tuple(next(reader, ())) != expected:
            raise ValueError(f"{path.name}: unexpected header")
        for line, row in enumerate(reader, 2):
            values = [cell.strip() for cell in row]
            if len(values) != len(expected) or not all(values):
                raise ValueError(f"{path.name}:{line} incomplete record")
            yield values


def route_record(row):
    name, province, scene, basis, hours, flag, *money = row
    t = float(hours)
    costs = [int(x) for x in money]
    if name == "上饶" or basis not in ("直线距离粗估", "历史车次参考"):
        raise ValueError(f"{name}: unexpected travel type")
    if not math.isfinite(t) or t <= 0 or flag not in ("0", "1"):
        raise ValueError(f"{name}: invalid time field")
    if not (t * 4).is_integer() or int(flag) != int(t <= 7.5):
        raise ValueError(f"{name}: inconsistent duration or threshold")
    if len(costs) != 5 or min(costs) < 0 or sum(costs[:4]) != costs[4]:
        raise ValueError(f"{name}: inconsistent cost breakdown")
    return name, province, scene, basis, t, int(flag), *costs


def coverage_record(row):
    province, *values = row
    pct, origins, pairs, on_time, qualified = map(int, values)
    if (pct not in PCTS or origins <= 0 or pairs <= 0
            or not 0 <= qualified <= on_time <= pairs):
        raise ValueError(f"{province}: inconsistent coverage counts")
    return province, pct, origins, pairs, on_time, qualified


def build(db, data=ROOT / "data"):
    """Load two different grains into separate tables. Never join them by province."""
    db.row_factory = sqlite3.Row
    db.executescript("""
        CREATE TABLE routes (
           destination TEXT PRIMARY KEY, province TEXT, scene TEXT, basis TEXT,
           hours_display REAL, time_ok INTEGER, transport INTEGER, stay INTEGER,
           daily INTEGER, activities INTEGER, total INTEGER
        );
        CREATE TABLE coverage (
           province TEXT, reserve_pct INTEGER, origins INTEGER, pairs INTEGER,
           within_time INTEGER, qualified INTEGER, PRIMARY KEY (province,reserve_pct)
        );
    """)
    with db:
        db.executemany("INSERT INTO routes VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                       map(route_record, load_csv(data / "routes.csv", ROUTE_FIELDS)))
        db.executemany("INSERT INTO coverage VALUES (?,?,?,?,?,?)",
                       map(coverage_record, load_csv(data / "coverage.csv", COVERAGE_FIELDS)))
    for table in ("routes", "coverage"):
        if not db.execute(f"SELECT 1 FROM {table} LIMIT 1").fetchone():
            raise ValueError(f"{table}: empty input")
    inconsistent = db.execute("""
        WITH ordered AS (
          SELECT *, lag(qualified) OVER(PARTITION BY province ORDER BY reserve_pct) AS prev
          FROM coverage
        )
        SELECT province FROM ordered GROUP BY province
        HAVING count(*)<>? OR min(origins)<>max(origins) OR min(pairs)<>max(pairs)
            OR min(within_time)<>max(within_time) OR max(qualified-prev)>0
    """, (len(PCTS),)).fetchall()
    if inconsistent:
        raise ValueError("Inconsistent or incomplete coverage curve")
    db.executescript((ROOT / "analysis.sql").read_text(encoding="utf-8"))


def records(db, sql):
    return [dict(r) for r in db.execute(sql)]


def run(out=ROOT / "reports"):
    out.mkdir(exist_ok=True, parents=True)
    with closing(sqlite3.connect(":memory:")) as db:
        build(db)
        results = {name: records(db, f"SELECT * FROM {name} ORDER BY {order}")
                   for name, order in [("local_curve", "pct"), ("national_curve", "pct"),
                                       ("reserve_weights", "pct"), ("near_misses", "pct,priority"),
                                       ("evidence_check", "basis")]}
        for name, rows in results.items():
            header = [col[0] for col in db.execute(f"SELECT * FROM {name} LIMIT 0").description]
            with (out / (name + ".csv")).open("w", encoding="utf-8", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=header, lineterminator="\n")
                writer.writeheader()
                writer.writerows(rows)
        local, nation = results["local_curve"], results["national_curve"]
        render_chart(local, nation, out / "budget.svg")
        results["routes"] = records(db, """
            SELECT destination,province,scene,basis,hours_display,total,transport,stay,daily,activities
            FROM routes WHERE time_ok=1 AND total<=4000 ORDER BY total,destination
        """)
    payload = json.dumps(results, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    template = (ROOT / "dashboard.template.html").read_text(encoding="utf-8")
    (out / "dashboard.html").write_text(template.replace("__PAYLOAD__", payload),
                                        encoding="utf-8", newline="\n")
    print("reserve_pct | Shangrao | all qualified pairs")
    for a, b in zip(local, nation):
        print(f"{a['pct']:11} | {a['qualified']:8} | {b['qualified']:19}")


if __name__ == "__main__":
    run()
