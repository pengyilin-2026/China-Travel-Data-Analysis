"""用 Python 独立核对 SQLite 的分组、城市名和每组数量。"""
import argparse
import csv
import sqlite3
from contextlib import closing
from pathlib import Path


HERE = Path(__file__).resolve().parent
LABELS = ("保留", "退出", "新增")


def load(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        keys = reader.fieldnames or []
        if any(keys.count(k) != 1 for k in ("destination", "total", "hours_display")):
            raise ValueError("请检查 CSV 表头，需有 destination、total、hours_display 各一列")
        rows = {}
        for i, r in enumerate(reader, 2):
            name = (r["destination"] or "").strip()
            if not name or name in rows:
                raise ValueError(f"CSV 第 {i} 行的城市名缺失或重复")
            try:
                cost, hours = int(r["total"]), float(r["hours_display"])
            except (TypeError, ValueError):
                raise ValueError(f"CSV 第 {i} 行的费用或小时数无法读取") from None
            if cost < 0 or hours <= 0 or not (hours * 4).is_integer():
                raise ValueError(f"CSV 第 {i} 行应使用非负整元费用和正数的 15 分钟档")
            rows[name] = (cost, hours)
    if len(rows) != 105:
        raise ValueError(f"本题需要 105 个异地目的地，当前读到 {len(rows)} 个")
    return rows


def verify(sql, rows):
    # 独立逐行判断，避免答案与校验复用同一套 SQL。
    groups = {label: set() for label in LABELS}
    for city, (cost, hours) in rows.items():
        a = cost <= 3200 and hours <= 7.5
        b = cost <= 3600 and hours <= 3
        if a or b:
            groups["保留" if a and b else "退出" if a else "新增"].add(city)

    with closing(sqlite3.connect(":memory:")) as db:
        db.execute("CREATE TABLE routes(destination TEXT PRIMARY KEY, total INTEGER, hours_display REAL)")
        db.executemany("INSERT INTO routes VALUES (?,?,?)", [(k, *v) for k, v in rows.items()])
        allowed = {sqlite3.SQLITE_SELECT, sqlite3.SQLITE_READ, sqlite3.SQLITE_FUNCTION}
        db.set_authorizer(lambda action, *_: sqlite3.SQLITE_OK if action in allowed else sqlite3.SQLITE_DENY)
        db.set_progress_handler(lambda: 1, 2000000)
        result = db.execute(sql)
        columns = tuple(col[0] for col in result.description or ())
        if columns != ("status", "destination", "group_count"):
            raise ValueError("请按顺序输出 status、destination、group_count 三列")
        seen = set()
        for label, city, n in result:
            if city in seen:
                raise ValueError(f"{city} 出现多次，每座城市只保留一行")
            if label not in groups or city not in groups[label]:
                raise ValueError(f"请复查 {city} 的「{label}」分类，注意差集方向和等号")
            if type(n) is not int or n != len(groups[label]):
                raise ValueError(f"「{label}」的组内计数有误，请按标签分别计数并返回整数")
            seen.add(city)
        missing = set.union(*groups.values()) - seen
        if missing:
            raise ValueError(f"漏掉 {len(missing)} 个城市，请先核对 {min(missing)}")
    return groups


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("query", nargs="?", type=Path, default=HERE / "reference.sql", help="单条只读 SQL 文件")
    cli.add_argument("--data", type=Path, default=HERE.parent / "data" / "routes.csv", help="公开 routes.csv")
    args = cli.parse_args()
    try:
        sql = args.query.read_text(encoding="utf-8-sig")
        groups = verify(sql, load(args.data))
        # 小样本包含刚好达标、只超一项和两边都不通过。三组数量与原题不同。
        verify(sql, {"甲": (3200, 3), "乙": (3200, 7.5), "丙": (3600, 3),
                     "丁": (3201, 3.25), "戊": (3601, 3), "己": (3200, 7.75),
                     "庚": (3201, 2.5)})
    except FileNotFoundError as exc:
        cli.error(f"找不到 {Path(exc.filename).name}，请检查查询路径或用 --data 指定 routes.csv")
    except (sqlite3.Error, sqlite3.Warning) as exc:
        cli.error(f"请提交一条只读查询，检查语法和运算量。SQLite 提示 {exc}")
    except (OSError, ValueError, csv.Error, OverflowError) as exc:
        cli.error(str(exc))
    kept, lost, gained = (len(groups[k]) for k in LABELS)
    print("原始名单和边界样本均通过")
    print(f"A {kept + lost} 城，B {kept + gained} 城，共同保留 {kept} 城")
    for label in ("退出", "新增"):
        print(f"{label} {len(groups[label])} 城　" + "、".join(sorted(groups[label])))
    print(f"两份名单去重后 {kept + lost + gained} 城，净变化 {gained - lost} 城，入选状态改变 {lost + gained} 城")


if __name__ == "__main__":
    main()
