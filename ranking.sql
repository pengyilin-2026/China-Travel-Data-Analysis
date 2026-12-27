-- 上饶出发，原有七档备用金 × 27 档单程上限。所有方案都先过相同的硬条件。
CREATE VIEW ranking_scenarios AS
WITH RECURSIVE duration(mins) AS (
    VALUES(60) UNION ALL SELECT mins+15 FROM duration WHERE mins<450
)
SELECT available AS budget_yuan, mins AS max_minutes
FROM reserve_grid CROSS JOIN duration;

CREATE VIEW ranking_candidates AS
WITH eligible AS (
    SELECT s.*, r.destination, r.scene, r.basis, r.total,
           CAST(r.hours_display*60 AS INTEGER) AS minutes
    FROM ranking_scenarios s JOIN routes r
      ON r.time_ok=1 AND r.total<=s.budget_yuan AND r.hours_display*60<=s.max_minutes
)
SELECT *,
       row_number() OVER (PARTITION BY budget_yuan,max_minutes
                          ORDER BY total,minutes,destination) AS price_rank,
       row_number() OVER (PARTITION BY budget_yuan,max_minutes
                          ORDER BY minutes,total,destination) AS time_rank
FROM eligible;

-- 用整个候选集合去重。名称转为十六进制，避免分隔符混入城市名。
-- 窗口须包括全部行，否则每行会拿到不同长度的前缀。空集合也保留一组。
CREATE VIEW ranking_pools AS
WITH keyed AS (
    SELECT *, group_concat(hex(destination)) OVER (
        PARTITION BY budget_yuan,max_minutes ORDER BY destination
        ROWS BETWEEN UNBOUNDED PRECEDING AND UNBOUNDED FOLLOWING
    ) AS members
    FROM ranking_candidates
)
SELECT s.budget_yuan, s.max_minutes,
       dense_rank() OVER (ORDER BY coalesce(max(k.members),'')) AS pool_id,
       count(k.destination) AS candidates, count(DISTINCT k.scene) AS available_themes,
       max(CASE WHEN price_rank<=4 THEN total END) AS price_peak,
       max(CASE WHEN price_rank<=4 THEN minutes END) AS duration_peak
FROM ranking_scenarios s LEFT JOIN keyed k USING(budget_yuan,max_minutes)
GROUP BY s.budget_yuan,s.max_minutes;

-- 观察样本后选的探索性阈值。两项增量分别相对低价前四中最贵、最久的一张。
CREATE VIEW ranking_methods AS
WITH options(strategy,yuan_margin,minute_margin) AS (
    VALUES ('低价优先',NULL,NULL), ('省时优先',NULL,NULL),
           ('分主题',600,30), ('收紧费用',400,30), ('收紧时间',600,15)
)
SELECT * FROM options;

-- 先套用两个增量限制，再在各主题内找最便宜的一座。低价前四始终在池中。
-- 同等覆盖下优先保留便宜的城市，空位继续按低价补足。最后按原顺序展示入选项。
CREATE VIEW ranking_cards AS
WITH filtered AS (
    SELECT c.*, p.pool_id, m.strategy, m.yuan_margin,
           row_number() OVER (
               PARTITION BY c.budget_yuan,c.max_minutes,m.strategy,c.scene ORDER BY c.price_rank
           ) AS theme_rank
    FROM ranking_candidates c JOIN ranking_pools p USING(budget_yuan,max_minutes)
    CROSS JOIN ranking_methods m
    WHERE m.yuan_margin IS NULL
       OR (c.total<=p.price_peak+m.yuan_margin AND c.minutes<=p.duration_peak+m.minute_margin)
), picks AS (
    SELECT *, row_number() OVER (
        PARTITION BY budget_yuan,max_minutes,strategy
        ORDER BY CASE WHEN yuan_margin IS NOT NULL AND theme_rank=1 THEN 0 ELSE 1 END,
                 CASE WHEN strategy='省时优先' THEN time_rank ELSE price_rank END
    ) AS selection_order
    FROM filtered
)
SELECT budget_yuan,max_minutes,pool_id,strategy,
       row_number() OVER (
           PARTITION BY budget_yuan,max_minutes,strategy
           ORDER BY CASE WHEN strategy='省时优先' THEN time_rank ELSE price_rank END
       ) AS position,
       destination,scene,total,minutes,basis,price_rank,time_rank
FROM picks WHERE selection_order<=4;

-- 差值是卡片均值相对低价优先的变化，负数代表节省。没有城市时保留空均值。
CREATE VIEW ranking_summary AS
WITH metrics AS (
    SELECT p.budget_yuan,p.max_minutes,p.pool_id,p.candidates,p.available_themes,
           m.strategy,m.yuan_margin,m.minute_margin,
           count(c.destination) AS shown, count(DISTINCT c.scene) AS shown_themes,
           avg(c.total) AS avg_yuan, avg(c.minutes) AS avg_minutes,
           max(c.total) AS highest_yuan, max(c.minutes) AS longest_minutes
    FROM ranking_pools p CROSS JOIN ranking_methods m
    LEFT JOIN ranking_cards c USING(budget_yuan,max_minutes,strategy)
    GROUP BY p.budget_yuan,p.max_minutes,p.pool_id,p.candidates,p.available_themes,
             m.strategy,m.yuan_margin,m.minute_margin
)
SELECT *, shown-shown_themes AS repeat_cards, available_themes-shown_themes AS missed_themes,
       avg_yuan-max(CASE WHEN strategy='低价优先' THEN avg_yuan END)
           OVER (PARTITION BY budget_yuan,max_minutes) AS delta_yuan,
       avg_minutes-max(CASE WHEN strategy='低价优先' THEN avg_minutes END)
           OVER (PARTITION BY budget_yuan,max_minutes) AS delta_minutes
FROM metrics;
