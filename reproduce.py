"""在临时目录重建公开结果，逐个对照随附文件，不覆盖原结果。"""
from collections import Counter
from contextlib import redirect_stdout
from importlib import import_module
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory


ROOT = Path(__file__).resolve().parent

# 固定清单能发现原文件缺失或某一步漏生成。手写目录页和 Markdown 不在清单里。
OUTPUTS = {
    "analysis": (
        "local_curve.csv", "national_curve.csv", "reserve_weights.csv",
        "near_misses.csv", "evidence_check.csv", "budget.svg", "dashboard.html",
    ),
    "tradeoffs": (
        "tradeoff_grid.csv", "route_frontiers.csv", "tradeoff_patterns.csv",
        "tradeoff_weights.csv", "tradeoffs.svg", "tradeoffs.html",
    ),
    "ranking": ("ranking_cards.csv", "ranking_summary.csv", "ranking.html"),
    "meet": ("meet_grid.csv", "meet.html"),
    "calibration": (
        "calibration_bills.csv", "calibration_items.csv", "calibration_policies.csv",
        "calibration.html",
    ),
    "night": ("night_grid.csv", "night.html"),
    "switches.run": ("switches.html",),
    "shock.run": ("grid.csv", "losses.csv"),
    "balance": ("balance_grid.csv", "balance_orders.csv", "balance.svg", "balance.html"),
}


def rebuild(name, folder):
    folder.mkdir(exist_ok=True)
    module = import_module(name)
    with redirect_stdout(StringIO()):
        if name == "switches.run":
            # 这里只调用渲染函数，命令行入口会写回原看板。
            (folder / "switches.html").write_text(module.render(), encoding="utf-8", newline="\n")
        else:
            module.run(out=folder)


def compare(original, rebuilt):
    for path, label in [(original, "随附文件"), (rebuilt, "重建文件")]:
        if path.resolve() != path:
            return label + "路径经过链接"
        if not path.is_file():
            return label + "缺失"
    # read_text 将 CRLF 和 LF 统一为换行。保留空格、空行和末尾换行。
    if original.read_text(encoding="utf-8") != rebuilt.read_text(encoding="utf-8"):
        return "内容不一致"
    return ""


def main():
    passed = Counter()
    issues = []
    expected = set()
    with TemporaryDirectory(prefix="travel-check-") as folder:
        temp = Path(folder).resolve()
        for name, files in OUTPUTS.items():
            subdir = "shock" if name == "shock.run" else "reports"
            paths = [Path(subdir) / file for file in files]
            expected.update(paths)
            try:
                rebuild(name, temp / subdir)
            except Exception as exc:
                detail = Path(exc.filename).name if isinstance(exc, OSError) and exc.filename else str(exc)
                issues.append(f"{name.replace('.', '/')}.py 重建失败（{type(exc).__name__} {detail}）")
                continue
            for relative in paths:
                try:
                    reason = compare(ROOT / relative, temp / relative)
                except (OSError, UnicodeError, RuntimeError) as exc:
                    reason = "无法读取 " + type(exc).__name__
                if reason:
                    issues.append(f"{relative.as_posix()}  {reason}")
                else:
                    passed[relative.suffix] += 1
        for path in sorted(temp.rglob("*")):
            if path.is_file() and path.relative_to(temp) not in expected:
                issues.append(f"{path.relative_to(temp).as_posix()}  新产物未列入清单")

    print(f"一致 {sum(passed.values())}/{len(expected)}  "
          f"CSV {passed['.csv']}  SVG {passed['.svg']}  HTML {passed['.html']}")
    for issue in issues:
        print("未通过", issue)
    return 1 if issues else 0


if __name__ == "__main__":
    raise SystemExit(main())
