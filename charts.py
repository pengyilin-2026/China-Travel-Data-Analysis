"""Draw a stand-alone README chart. Both curves use their own 0% baseline."""
from pathlib import Path


def render_chart(local, nationwide, target: Path):
    ink, green, red, grey = "#183c34", "#10664e", "#b4472f", "#53685e"
    items = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 960 470" width="960" height="470" role="img" aria-labelledby="chart-title">',
             '<title id="chart-title">备用金占比与原可选方案保留率</title>',
             '<rect width="960" height="470" rx="20" fill="#faf8f0"/>',
             '<g font-family="Microsoft YaHei,PingFang SC,Noto Sans CJK SC,Arial,sans-serif">']

    def label(x, y, value, size=15, color=ink, anchor="start", bold=False):
        weight = 700 if bold else 400
        items.append(f'<text x="{x}" y="{y}" font-size="{size}" text-anchor="{anchor}" '
                     f'font-weight="{weight}" fill="{color}">{value}</text>')

    def line(x1, y1, x2, y2, color, width=1):
        items.append(f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{color}" stroke-width="{width}"/>')

    label(38, 40, "山河有约   /   旅行预算研究", 15, green, bold=True)
    label(38, 82, "留出备用金，还有多少选择？", 30, ink, bold=True)
    label(922, 79, "2 人   ·   3 天 2 晚   ·   总额 ¥4,000", 16, grey, "end")
    line(38, 106, 922, 106, "#d5dbd1")
    label(40, 138, "原可选方案保留率", 15, grey)
    for xpos, col, title in [(315, green, "上饶出发"), (461, red, "全国样本")]:
        line(xpos, 132, xpos+26, 132, col, 3)
        label(xpos+35, 138, title, 15, col, bold=True)
    x = lambda pct: 94 + pct * 17
    y = lambda share: round(377 - share * 200, 2)
    items.append(f'<rect x="{x(10)-24}" y="158" width="48" height="225" rx="8" fill="#e5ede2"/>')
    for k in range(0, 101, 25):
        line(92, y(k/100), 616, y(k/100), "#cdd8ce")
        label(81, y(k/100)+5, f"{k}%", 13, grey, "end")
    for row in local:
        pct = row["pct"]
        label(x(pct), 402, f"{pct}%", 14, green if pct==10 else grey, "middle", pct==10)
    label(351, 440, "备用金占总预算比例", 15, grey, "middle")
    for curve, color in ((nationwide, red), (local, green)):
        base = curve[0]["qualified"]
        coords = [(x(row["pct"]),y(row["qualified"]/base)) for row in curve]
        pts = " ".join(f"{a},{b}" for a,b in coords)
        dash = ' stroke-dasharray="8 5"' if color==red else ''
        items.append(f'<polyline points="{pts}" stroke="{color}" fill="none" stroke-linejoin="round" stroke-width="3.2"{dash}/>')
        for (px,py), row in zip(coords,curve):
            rad = 6 if row["pct"]==10 else 4
            items.append(f'<circle cx="{px}" cy="{py}" r="{rad}" stroke="{color}" stroke-width="2.6" fill="#faf8f0"/>')
    items.append('<rect x="654" y="128" width="267" height="276" rx="16" fill="#123e36"/>')
    label(678, 166, "留出 ¥400 后", 19, "#fff8de", bold=True)
    for yy, rows, unit in [(223,local,"个目的地"),(324,nationwide,"组方案")]:
        n0=rows[0]["qualified"]
        n1=next(r["qualified"] for r in rows if r["pct"]==10)
        label(678, yy, f"{n1/n0:.1%}", 35, "#fff9e6", bold=True)
        label(678, yy+28, ("上饶" if rows is local else "全样本")+f"   {n1:,} / {n0:,} {unit}", 15, "#d3e6dc")
    line(678, 272, 895, 272, "#527c71")
    label(921, 440, "固定路线模拟  ·  仅供情景分析", 13, grey, "end")
    items.append("</g></svg>")
    target.write_text("\n".join(items)+"\n", encoding="utf-8", newline="\n")
