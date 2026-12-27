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
