"""Compare budget and duration changes using the published Shangrao route snapshot."""
from __future__ import annotations

import csv
import json
import sqlite3
from contextlib import closing
from html import escape

from analysis import ROOT, build, records


def prepare(db):
    """Reuse the original validated CSV import. Only the route table enters this study."""
    build(db)
    db.executescript((ROOT / "tradeoffs.sql").read_text(encoding="utf-8"))


def write_csv(path, rows):
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def weight_panel(rows):
    """Display all denominators together so a changed conclusion is visible."""
    labels = {
        "grid": "门槛逐格计数",
        "outcomes": "相同名单只计一次",
        "short_grid": "仅单程上限 ≤ 3 小时",
    }
    rendered = []
    for row in rows:
        scope, units = row["scope"], row["units"]
        counts = [row[k] for k in ("more_budget", "more_time", "equal_gain")]
        if not units or sum(counts) != units:
            raise ValueError("Inconsistent sensitivity totals")
        bands = "".join(f'<i style="width:{100*n/units:.6f}%"></i>' for n in counts)
        text = "".join(f'<span>{label} <b>{n}</b> 组 <small>{100*n/units:.1f}%</small></span>'
                       for label, n in zip(("加钱", "加时", "持平"), counts))
        rendered.append(
            f'<article class="weight" data-scope="{scope}"><div><h3>{labels[scope]}</h3>'
            f'<small>共 {units} 组</small></div><div><div class="band" aria-hidden="true">{bands}</div>'
            f'<div class="counts">{text}</div></div></article>'
        )
    return "\n".join(rendered)


def matrix_svg(grid, patterns):
    """A cell compares two separate relaxations. A dot marks any joint-only addition."""
    ink, muted, green, rust, neutral = "#163d35", "#50685e", "#105c52", "#df8547", "#dadfd5"
    counts = [sum(r["budget_only"] > r["time_only"] for r in grid),
              sum(r["budget_only"] < r["time_only"] for r in grid),
              sum(r["budget_only"] == r["time_only"] for r in grid),
              sum(r["both_needed"] > 0 for r in grid)]
    parts = [
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 928 612" width="928" '
        'height="612" role="img" aria-labelledby="matrix-title matrix-desc">',
        '<title id="matrix-title">放宽金额与路程限制，各能新增多少目的地</title>',
        f'<desc id="matrix-desc">{len(grid)} 组模拟门槛中，单独多用 100 元新增更多城市的有 '
        f'{counts[0]} 组，单程多留半小时新增更多的有 {counts[1]} 组，二者相同的有 '
        f'{counts[2]} 组。其中 {counts[3]} 组至少含一座需要同时调整的城市。</desc>',
        '<rect width="928" height="612" rx="18" fill="#faf8f0"/>',
        '<g font-family="Microsoft YaHei,PingFang SC,Noto Sans CJK SC,Arial,sans-serif">'
    ]

    def label(x, y, text, size=14, color=ink, anchor="start", weight=400):
        parts.append(f'<text x="{x}" y="{y}" text-anchor="{anchor}" font-size="{size}" '
                     f'font-weight="{weight}" fill="{color}">{escape(str(text))}</text>')

    def dot(x, y):
        parts.append(f'<circle cx="{x}" cy="{y}" r="3.6" fill="white" stroke="{ink}" '
                     'stroke-width="1.6" pointer-events="none"/>')

    label(34, 43, "哪种调整能新增更多目的地？", 26, weight=700)
    label(894, 41, "金额放宽 100 元   /   单程放宽 30 分钟", 16, muted, "end")
    for i, (x, color, text) in enumerate([(34, green, "多 100 元新增更多"), (247, rust, "多 30 分钟新增更多"),
                                          (460, neutral, "两者持平"), (638, None, "有城市需要两项都调整")]):
        if color:
            radius = 7 if color == rust else 2
            parts.append(f'<rect x="{x}" y="64" width="19" height="14" rx="{radius}" fill="{color}"/>')
        else:
            dot(x + 9, 71)
        label(x + 28, 77, f"{text}  {counts[i]} 格", 15)
    label(85, 114, "可用金额 / 元", 13, muted, "end")
    label(102, 114, "每格对应一组起始条件，圆点可以出现在任一颜色上", 13, muted)
    for i, cash in enumerate(range(3900, 1999, -100)):
        label(85, 143 + i * 20, f"{cash:,}", 14, muted, "end")
    for i, mins in enumerate(range(60, 421, 30)):
        label(117.5 + i * 62, 553, f"{mins//60}:{mins%60:02}", 14, muted, "middle")

    lookup = {(p["budget_yuan"], p["max_minutes"]): p for p in patterns}
    for row in grid:
        cash, mins = row["budget_yuan"], row["max_minutes"]
        pattern = lookup[cash, mins]
        x = 102 + (mins-60)//15 * 31
        y = 128 + (3900-cash)//100 * 20
        a, b, c = row["budget_only"], row["time_only"], row["both_needed"]
        color = green if a > b else rust if a < b else neutral
        radius = 9 if color == rust else 2
        parts.append(f'<rect data-cash="{cash}" data-mins="{mins}" data-outcome="{pattern["outcome_id"]}" '
                     f'data-repeats="{pattern["repeats"]}" x="{x}" y="{y}" width="29" '
                     f'height="18" fill="{color}" rx="{radius}"><title>¥{cash:,} · 单程 {mins} 分钟　'
                     f'原有 {row["base_count"]}，单放宽金额 +{a}，单放宽时间 +{b}，'
                     f'两者都需放宽 +{c}</title></rect>')
        if c:
            dot(x + 14.5, y + 9)
    label(102, 588, "单程上限（小时与分钟）", 14, muted)
    label(875, 588, "上饶出发   ·   2 人 3 天   ·   固定路线模拟", 14, muted, "end")
    parts.append("</g></svg>")
    return "\n".join(parts) + "\n"


def run(out=ROOT / "reports"):
    out.mkdir(exist_ok=True, parents=True)
    with closing(sqlite3.connect(":memory:")) as db:
        prepare(db)
        grid = records(db, "SELECT * FROM tradeoff_grid ORDER BY budget_yuan,max_minutes")
        patterns = records(db, "SELECT * FROM tradeoff_patterns ORDER BY budget_yuan,max_minutes")
        weights = records(db, "SELECT * FROM tradeoff_weights ORDER BY scope")
        routes = records(db, "SELECT * FROM route_frontiers ORDER BY total,minutes,destination")
    if len(grid) != 500 or not routes:
        raise ValueError("Expected 500 combinations and at least one feasible route")
    write_csv(out / "tradeoff_grid.csv", grid)
    write_csv(out / "route_frontiers.csv", routes)
    write_csv(out / "tradeoff_patterns.csv", patterns)
    write_csv(out / "tradeoff_weights.csv", weights)
    svg = matrix_svg(grid, patterns)
    (out / "tradeoffs.svg").write_text(svg, encoding="utf-8", newline="\n")
    payload = json.dumps(routes, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    template = (ROOT / "tradeoffs.template.html").read_text(encoding="utf-8")
    page = template.replace("__MATRIX__", svg).replace("__ROUTES__", payload)
    page = page.replace("__WEIGHTS__", weight_panel(weights))
    (out / "tradeoffs.html").write_text(page, encoding="utf-8", newline="\n")
    print(f"{len(grid)} scenarios, {len(routes)} feasible destinations, "
          f"{sum(r['on_scene_front'] for r in routes)} on theme frontiers")


if __name__ == "__main__":
    run()
