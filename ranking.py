"""比较固定条件下的前四个旅行目的地，生成逐卡明细和离线看板。"""
from __future__ import annotations

import csv
import json
import sqlite3
from contextlib import closing

from analysis import ROOT, build, records


def prepare(db):
    """沿用两份公开表的校验。城市排名只使用上饶明细和备用金档位。"""
    build(db)
    db.executescript((ROOT / "ranking.sql").read_text(encoding="utf-8"))


def dashboard_data(summary, cards):
    """相同候选集合只嵌入一次，避免把重复的门槛组合计为不同样本。"""
    grid, pools = {}, {}
    for r in summary:
        pool_id = r["pool_id"]
        grid.setdefault(r["budget_yuan"], {})[r["max_minutes"]] = pool_id
        pool = pools.setdefault(pool_id, {
            "candidates": r["candidates"], "available_themes": r["available_themes"],
            "methods": {}, "routes": {},
        })
        metric = {k: r[k] for k in ("shown_themes", "repeat_cards", "missed_themes",
                                    "avg_yuan", "avg_minutes", "delta_yuan", "delta_minutes",
                                    "highest_yuan", "longest_minutes", "yuan_margin", "minute_margin")}
        metric["cities"] = []
        pool["methods"].setdefault(r["strategy"], metric)
    for r in cards:
        pool = pools[r["pool_id"]]
        cities = pool["methods"][r["strategy"]]["cities"]
        if r["position"] == len(cities)+1:
            cities.append(r["destination"])
        if cities[r["position"]-1] != r["destination"]:
            raise ValueError("同一候选集合出现不同排名")
        pool["routes"][r["destination"]] = {
            k: r[k] for k in ("total", "minutes", "basis", "scene", "price_rank", "time_rank")
        }
    return {"grid": grid, "pools": pools}


def run(out=ROOT / "reports"):
    out.mkdir(exist_ok=True, parents=True)
    with closing(sqlite3.connect(":memory:")) as db:
        prepare(db)
        summary = records(db, """
            SELECT * FROM ranking_summary ORDER BY budget_yuan DESC,max_minutes,strategy
        """)
        cards = records(db, """
            SELECT * FROM ranking_cards ORDER BY budget_yuan DESC,max_minutes,strategy,position
        """)
    if len(summary) != 7*27*5 or not cards:
        raise ValueError("请核对备用金、单程档位、排序策略和候选数据")
    data = dashboard_data(summary, cards)
    for name, rows in (("ranking_summary", summary), ("ranking_cards", cards)):
        with (out / f"{name}.csv").open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(rows[0]), lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    template = (ROOT / "ranking.template.html").read_text(encoding="utf-8")
    (out / "ranking.html").write_text(template.replace("__RANKING__", payload),
                                      encoding="utf-8", newline="\n")
    pools = list(data["pools"].values())
    gains = sum(p["methods"]["分主题"]["shown_themes"] > p["methods"]["低价优先"]["shown_themes"]
                for p in pools)
    print(f"{sum(map(len, data['grid'].values()))} 组条件，{len(pools)} 个不同候选集合，"
          f"其中 {gains} 组经分主题重排后展示了更多主题")


if __name__ == "__main__":
    run()
