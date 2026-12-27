-- 上饶出发，双人三天两晚，硬上限 4,000 元、单程 450 分钟。
-- hours_display 已通过 15 分钟粒度校验。用整数分钟防止把 3.25 小时看成 3 小时 25 分。
CREATE VIEW feasible_routes AS
SELECT destination, scene, basis, total, CAST(hours_display * 60 AS INTEGER) AS minutes
FROM routes WHERE time_ok = 1 AND total <= 4000;

-- 20 档金额 × 25 档时长，所有情形都能再放宽 100 元、30 分钟且不越过硬上限。
CREATE VIEW scenarios AS
WITH RECURSIVE
    cash(yuan) AS (VALUES(2000) UNION ALL SELECT yuan+100 FROM cash WHERE yuan<3900),
    duration(mins) AS (VALUES(60) UNION ALL SELECT mins+15 FROM duration WHERE mins<420)
SELECT yuan AS budget_yuan, mins AS max_minutes, yuan+100 AS relaxed_yuan, mins+30 AS relaxed_minutes
FROM cash CROSS JOIN duration;

-- 展开联合上限以内的候选。比较每一座城市与两个基准门槛，四类互斥。
CREATE VIEW scenario_choices AS
SELECT s.budget_yuan, s.max_minutes, r.destination,
       max(0, r.total-s.budget_yuan) AS extra_yuan,
       max(0, r.minutes-s.max_minutes) AS extra_minutes,
       CASE WHEN r.total<=s.budget_yuan AND r.minutes<=s.max_minutes THEN 'base'
            WHEN r.minutes<=s.max_minutes THEN 'budget'
            WHEN r.total<=s.budget_yuan THEN 'time'
            ELSE 'both' END AS required_change
FROM scenarios s JOIN feasible_routes r
  ON r.total<=s.relaxed_yuan AND r.minutes<=s.relaxed_minutes;

-- 左连接保留零结果，不能用 count(*) 把没有候选的情形误计成 1。
CREATE VIEW tradeoff_grid AS
SELECT s.budget_yuan, s.max_minutes,
       count(CASE WHEN c.required_change='base' THEN 1 END) AS base_count,
       count(CASE WHEN c.required_change='budget' THEN 1 END) AS budget_only,
       count(CASE WHEN c.required_change='time' THEN 1 END) AS time_only,
       count(CASE WHEN c.required_change='both' THEN 1 END) AS both_needed,
       count(c.destination) AS expanded_count
FROM scenarios s LEFT JOIN scenario_choices c USING(budget_yuan,max_minutes)
GROUP BY s.budget_yuan, s.max_minutes;

-- 标识的是四组城市的完整归属。相同数量不保证名单相同，故不以四个计数分组。
-- 用十六进制编码地名，分隔符不会和名字冲突。顺序固定，空格子也有同一个空名单。
CREATE VIEW tradeoff_patterns AS
WITH membership AS (
    SELECT budget_yuan, max_minutes,
           group_concat(required_change || ':' || hex(destination), '|') OVER (
               PARTITION BY budget_yuan, max_minutes ORDER BY destination
               ROWS BETWEEN UNBOUNDED PRECEDING AND UNBOUNDED FOLLOWING
           ) AS signature,
           row_number() OVER (PARTITION BY budget_yuan, max_minutes ORDER BY destination) AS seq
    FROM scenario_choices
),
patterns AS (
    SELECT s.budget_yuan, s.max_minutes, coalesce(m.signature,'') AS signature
    FROM scenarios s LEFT JOIN membership m
      ON s.budget_yuan=m.budget_yuan AND s.max_minutes=m.max_minutes AND m.seq=1
)
SELECT budget_yuan, max_minutes,
       dense_rank() OVER (ORDER BY signature) AS outcome_id,
       count(*) OVER (PARTITION BY signature) AS repeats
FROM patterns;

-- 两项单独放宽的候选数分别比较，须同时改变的城市不计作任何一方的胜出。
CREATE VIEW tradeoff_weights AS
WITH scored AS (
    SELECT g.budget_yuan, g.max_minutes, p.outcome_id,
           g.budget_only-g.time_only AS difference
    FROM tradeoff_grid g JOIN tradeoff_patterns p USING(budget_yuan,max_minutes)
),
units AS (
    SELECT 'grid' AS scope, difference FROM scored
    UNION ALL
    SELECT 'outcomes', difference FROM (SELECT DISTINCT outcome_id,difference FROM scored)
    UNION ALL
    SELECT 'short_grid', difference FROM scored WHERE max_minutes<=180
)
SELECT scope, count(*) AS units, sum(difference>0) AS more_budget,
       sum(difference<0) AS more_time, sum(difference=0) AS equal_gain
FROM units GROUP BY scope;

-- b 支配 a 需要两项都不差，且至少一项严格更好。同费同时的城市都保留。
-- 改变比较组，观察只按省钱、省时筛选会漏掉哪些主题。
CREATE VIEW route_frontiers AS
WITH dominated AS (
    SELECT a.destination,
           count(*) AS overall,
           sum(a.scene=b.scene) AS same_scene,
           sum(a.scene=b.scene AND a.basis=b.basis) AS same_scene_and_basis
    FROM feasible_routes a JOIN feasible_routes b
      ON b.total<=a.total AND b.minutes<=a.minutes
     AND (b.total<a.total OR b.minutes<a.minutes)
    GROUP BY a.destination
)
SELECT r.*,
       coalesce(d.overall,0)=0 AS on_global_front,
       coalesce(d.same_scene,0)=0 AS on_scene_front,
       coalesce(d.same_scene_and_basis,0)=0 AS on_scene_basis_front
FROM feasible_routes r LEFT JOIN dominated d USING(destination);
