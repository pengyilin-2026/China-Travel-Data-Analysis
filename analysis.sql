-- 输入是两份公开 CSV 经 analysis.py 清洗和检查后的表。
-- 固定路线后改变备用金，避免切换玩法同时改变分项。
CREATE VIEW reserve_grid AS
WITH RECURSIVE percentages(pct) AS (
   VALUES(0)
   UNION ALL SELECT pct+5 FROM percentages WHERE pct<30
)
SELECT pct, 4000*(100-pct)/100 AS available FROM percentages;

-- 每个目的地在每档备用金下只留一个互斥的状态，先判时间再判金额。
CREATE VIEW classification AS
SELECT r.*,g.pct,g.available, r.total-g.available AS gap,
       CASE WHEN time_ok=0 THEN '时间不足'
            WHEN total>4000 THEN '总额超支'
            WHEN total>available THEN '占用备用金'
            ELSE '可选' END AS stage
FROM routes r CROSS JOIN reserve_grid g;

CREATE VIEW local_curve AS
SELECT pct,available,count(*) AS pairs,
       sum(time_ok) AS within_time,
       sum(stage='可选') AS qualified,
       sum(stage='占用备用金') AS squeezed,
       sum(stage='总额超支') AS over_budget,
       sum(stage='时间不足') AS too_far
FROM classification GROUP BY pct,available;

-- 同一档位内先求和，再相除。不同省份的样本量差异很大。
CREATE VIEW national_curve AS
WITH totals AS (
  SELECT reserve_pct AS pct, sum(origins) AS origins, sum(pairs) AS pairs,
         sum(within_time) AS within_time, sum(qualified) AS qualified
  FROM coverage GROUP BY reserve_pct
)
SELECT pct,origins,pairs,within_time,qualified,
       round(100.0*qualified/nullif(pairs,0),2) AS eligible_pct,
       round(100.0*qualified/nullif(first_value(qualified) OVER(ORDER BY pct),0),2) AS retained_pct,
       lag(qualified) OVER (ORDER BY pct)-qualified AS lost_vs_previous
FROM totals;

-- 用出发地区等权作为敏感性对照。原本无合格组合的地区没有保留率，不当成 0。
CREATE VIEW reserve_weights AS
WITH regional AS (
    SELECT province, reserve_pct AS pct, qualified,
           max(CASE WHEN reserve_pct=0 THEN qualified END) OVER(PARTITION BY province) AS baseline
    FROM coverage
), rates AS (
    SELECT pct, count(*) AS regions, sum(baseline>0) AS defined_regions,
           100.0*sum(qualified)/nullif(sum(baseline),0) AS by_pair,
           avg(100.0*qualified/nullif(baseline,0)) AS by_region
    FROM regional GROUP BY pct
)
SELECT pct, regions, defined_regions, round(by_pair,2) AS pair_pct,
       round(by_region,2) AS region_pct, round(by_pair-by_region,2) AS difference_pp
FROM rates;

-- 只看原本可行、现在会用到备用金的旅行。差额按整团计算。
CREATE VIEW near_misses AS
SELECT pct,destination,province,total,gap,basis,transport,stay,daily,activities,
       row_number() OVER(PARTITION BY pct ORDER BY gap,destination) AS priority
FROM classification WHERE stage='占用备用金';

-- 交通历史样本是否影响主结论？分层后重算 0% 和 10% 的候选数量。
CREATE VIEW evidence_check AS
SELECT basis,count(*) AS pairs,
       sum(time_ok=1 AND total<=4000) AS baseline,
       sum(time_ok=1 AND total<=3600) AS kept,
       sum(time_ok=1 AND total>3600 AND total<=4000) AS lost
FROM routes GROUP BY basis;
