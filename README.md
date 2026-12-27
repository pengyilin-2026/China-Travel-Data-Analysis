# 留出 400 元备用金，周末还能去哪儿？

**旅行预算敏感性分析**　·　Python 数据校验　/　SQLite 窗口函数　/　交互式看板

两人出发，三天两晚，总预算 4,000 元。旅行推荐里的一张「预算内」标签，可能意味着还有 1,400 元富余，也可能只剩 10 元。这个项目比较七档备用金，找出哪些选择容易受到费用波动影响。

![不同备用金比例下，上饶与全国模拟样本的原方案保留率](reports/budget.svg)

| 决策时点 | 需要回答的问题 | 离线演示 |
| --- | --- | --- |
| 设预算 | [留出 10% 后，还有多少城市可选？](reports/findings.md) | [备用金曲线](reports/dashboard.html) |
| 调行程 | [多花 100 元与多坐半小时，哪项更有用？](reports/tradeoffs.md) | [双门槛矩阵](reports/tradeoffs.html) |
| 选目的地 | [只看前四张卡片，会漏掉哪种风景？](reports/ranking.md) | [换城前后](reports/ranking.html) |
| 和朋友商量 | [合计够用，平摊后谁会超支？](reports/meet.md) | [双人试算](reports/meet.html) |
| 旅行后对账 | [一项没报，能否判断整趟超支？](reports/calibration.md) | [逐笔揭晓](reports/calibration.html) |
| 再看假期长短 | [多住一晚，怎样保住一半目的地？](night-notes.md) | [逐元试算与误差](reports/night.html) |
| 改总预算 | [多加 1 元，怎么少了一个选择？](switches/README.md) | [自动换线实验](reports/switches.html) |

[数据字典](data/README.md)记录城市分析的输入与适用范围。所有数据均为模拟样例。

**先看口径。** 城市预算与假期分析固定总预算 4,000 元生成方案，改变可用额度只重筛这批方案。若直接改总预算，系统可能换一种玩法。最后的[独立实验](switches/README.md)用 4 条虚构报价展示这种差别。预算从 119 元加到 120 元时，系统自动换快线，留足两成备用金的候选从 3 个降到 2 个。

## 三个发现

- **上饶出发有 9 个临界选择。** 在 105 个异地目的地中，101 个通过时间限制，55 个满足原预算，留出 400 元后仍有 46 个。上海的估算总额为 3,640 元，只差 40 元就能保留全额备用金。
- **全国样本对备用金更敏感。** 同样留出 10%，原本可选的 25,743 组里保留 17,646 组，保留率约 68.5%。上饶的保留率为 83.6%。若先计算每个出发地区的保留率，再对 31 个地区取平均，得到 66.32%。[两种权重的计算结果](reports/reserve_weights.csv)均基于模拟估价。
- **上饶 9 个临界选择全部使用距离粗估。** 建议单列「需再省一点」，按整团差额排序，允许旅行者录入查到的票价再做决定。

## 再问一步，先放宽金额还是路程？

上饶出发，可用 3,600 元、单程不超过 3 小时，能选 34 座城市。单独放宽 100 元，新增 0 座。单程多留半小时，新增 6 座。两项一起放宽，除了这 6 座，还能去上海。它刚好差 40 元和 15 分钟。

**计数单位一变，结论就反转。** [逐格统计](reports/tradeoffs.md)的 500 组门槛里，加钱比加时多解锁城市的有 310 组。然而，合并四份候选名单都相同的组合后，130 种不同结果里有 80 种是加时占优。[在矩阵中查看重复名单](reports/tradeoffs.html)，可以看到一组结果重复了 24 次。两种权重都无法代替真实搜索频率。

## 只看前四张卡片，会漏掉哪种风景？

在同样的 34 座城市里，按整团费用从低到高排，前四张看不到海岸。最便宜的海岸城市宁德排在第 18。让宁德换下南平，能把三种主题扩到四种，但选这张卡片的代价是多花 580 元、单程多 30 分钟。

[排序研究](reports/ranking.md)用 189 组门槛，对比低价、省时和分主题排序。合并重复名单后，43 个候选集合里有 33 个通过分主题排序多看到一种风景。**拿掉宁德再试，改善数降到零。** 因此更适合将换城做成可选项，直接展示差额。研究中的容许增量是在观察样本后选定的，实际意愿仍需单独验证。

## 合计够钱，是否每个人都能去？

甲从上饶出发，乙从上海出发，各有 2,000 元，各留一成备用金。按总价筛过的 41 座城市里，平摊后两人都能负担的有 32 座。**只看总额会多算 9 座，占 41 座的 22.0%。** 当两人的单程都不超过 3 小时，这个差距又降为 0。

[双人研究](reports/meet.md)把每个人的往返费和共同费用分开。打开[双人看板](reports/meet.html)，先把两人的自愿多付上限都调到 200 元，再把乙调回 0 元，可另商议的城市会从 9 座减少到 7 座。协商方案不代表任何一方同意。

## 一样只报了 3,000 元，就能放心结账吗？

S04 的门票已确认免费，S07 的门票还没报。两张模拟账单目前都只看到 3,000 元。补齐 S07 的门票后，整趟花费达到 4,100 元，超过预算 100 元。

[对账研究](reports/calibration.md)先用可见金额划分「已超支、未超支、待核」，再用单独保存的模拟答案评估判断。12 张人工账单中，把 7 个缺报金额填成零会漏掉 3 张超支。保留空栏会暂缓判断 5 张，其中 3 张只差住宿。这些缺项是刻意设计的，不能由此推断真实漏报率。

[用 15 分钟核对两份城市名单](groups/README.md)。两套规则都筛出 34 座城市，名单要不要刷新？用 SQL 找两组差集，再用 Python 逐城核对。

[试着核对 20 笔流水](receipts/README.md)。这个独立 SQL 练习另用六趟手工构造的旅行。把旅伴还款算进消费，四趟结清旅行会从低于估价 140 元变成高于估价 449.99 元。按项目核对拆单和退款后，每趟平均相差 85 元。

## 多住一晚，怎样保住一半目的地？

同一批城市改成四天三晚，仍留 400 元备用金时，原来的 46 城只剩 15 城。四日可用额从 3,689 增加到 3,690 元，湖州、绍兴同时入选，恰好保留 23 城。用三日均价外推会得到 29 城。[配对研究](night-notes.md)逐城拆解了住宿、吃行与活动费变化，另检查了均价外推在 401 档额度上的误差。

## 复现

只看结果可以下载仓库，双击 `reports/dashboard.html`、`reports/tradeoffs.html`、`reports/ranking.html`、`reports/meet.html`、`reports/calibration.html` 或 `reports/night.html`，无需联网。GitHub 代码页仅显示文件内容。

使用 Python 3.10+ 和自带的 SQLite 3.25+。在仓库根目录执行以下命令，无需安装第三方库。

```sh
python analysis.py
python tradeoffs.py
python ranking.py
python meet.py
python calibration.py
python night.py
python groups/check.py
python receipts/check.py
python switches/run.py
python -m unittest -v
```

前三项的输入是 [105 条上饶出发明细](data/routes.csv) 和 [217 条省级汇总](data/coverage.csv)。分析程序校验数据、建立内存数据库，计算费用缺口、保留率和不同门槛下的新增选项，生成 CSV、SVG 与单文件交互看板。前三项研究共用输入校验，金额与时间取舍、前四张卡片的比较只用上饶明细。第四项改用独立的 [13 行模拟分组与 6 行对照](meet-notes.md)，按两位旅伴的条件分别核算。第五项使用独立的 [12 张人工账单与 7 个隐藏金额](calibration-notes.md)。第六项将三日明细与同一批城市的[四日快照](data/night4.csv)逐城配对。有 Node.js 时会额外执行对账页和假期试算页的交互测试，核对 128 种揭晓状态、3 种缺报处理方法和 401 档可用额度。数据快照和生成结果都放在仓库里，方便逐项核对。

| 分析问题 | 实现与产出 |
| --- | --- |
| 怎样避免重复计算和不合法费用？ | [清洗与校验](analysis.py) · [SQL](analysis.sql) · [自动化测试](test_analysis.py) |
| 哪个环节减少了旅行选择？ | [本地筛选过程](reports/local_curve.csv) |
| 全国各档备用金影响多大？ | [样本曲线与相邻档差值](reports/national_curve.csv) |
| 哪些城市只需稍微节省开支？ | [各档费用缺口与排名](reports/near_misses.csv) |
| 交通估算方式有何影响？ | [分层对照](reports/evidence_check.csv) |
| 同时改变金额和时间会漏算哪些城市？ | [双门槛 SQL](tradeoffs.sql) · [500 组结果](reports/tradeoff_grid.csv) · [交互图生成](tradeoffs.py) |
| 相同城市名单被反复计数会怎样？ | [每格所属组](reports/tradeoff_patterns.csv) · [三种口径](reports/tradeoff_weights.csv) · [复核计算](test_tradeoffs.py) |
| 怎样减少只推同类目的地的风险？ | [分主题前沿](reports/route_frontiers.csv) · [逐格和逐城校验](test_tradeoffs.py) |
| 只展示四张卡片，增加风景种类要付出什么代价？ | [排序 SQL](ranking.sql) · [逐张卡的取舍](reports/ranking_cards.csv) · [独立校验](test_ranking.py) |
| 平摊后仍有人超支怎么办？ | [约束与分组](meet-notes.md) · [15 组决策条件](reports/meet_grid.csv) · [独立穷举](test_meet.py) |
| 未报金额与零支出混淆会漏掉几次超支？ | [判断 SQL](calibration.sql) · [逐单复核](reports/calibration_bills.csv) · [误判对照](reports/calibration_policies.csv) |
| 多住一晚能用三日均价直接外推吗？ | [配对 SQL](night.sql) · [额度对照](reports/night_grid.csv) · [看板生成](night.py) · [逐城校验](test_night.py) |
| 预算升高，候选数一定增加吗？ | [虚构报价](switches/quotes.csv) · [分段 SQL](switches/switch.sql) · [复算与看板](switches/run.py) · [逐元核对](test_switches.py) · [810 种页面组合](test_switches_page.cjs) |

## 范围与来源

前三项研究使用「山河有约」的固定条件模拟方案。样本涉及 831 个出发地和 106 个目的地，剔除 106 个本地组合后共有 87,980 个异地组合。公开数据限于分析需要的节选和汇总。未采集个人信息或实际订单，不能用于推断市场需求、实际票价或真实转化率。

部分地名和坐标参考 [GeoNames](https://www.geonames.org/)（[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)），经过筛选、名称简化、参考点取整和省级聚合。说明见[数据字典](data/README.md)。本项目在代码编写、图表设计、分析说明及测试整理中使用了 AI 辅助。
