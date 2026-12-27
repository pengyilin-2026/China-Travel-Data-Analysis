-- 输入 routes 为原始报价，每城一行，金额均为整数分。先定名单，再调整价格。
CREATE VIEW shocks AS
WITH base AS (
    SELECT destination, total, transport, stay, 360000 - total AS margin
    FROM routes
    WHERE time_ok = 1 AND total <= 360000
),
rates(pct) AS (VALUES (0), (10), (20), (30)),
adds AS (
    SELECT t.pct AS transport_pct, s.pct AS stay_pct, b.*,
           -- 两笔涨额分别四舍五入至分，SQLite 的非负整数相除舍去小数部分。
           (b.transport * t.pct + 50) / 100 AS transport_add,
           (b.stay * s.pct + 50) / 100 AS stay_add
    FROM base b CROSS JOIN rates t CROSS JOIN rates s
)
SELECT *,
       transport_add > margin AS hit_t,
       stay_add > margin AS hit_s,
       transport_add + stay_add > margin AS hit_combined
FROM adds;

-- 前两项单涨统计允许重叠，接下来四组互斥。净退出数另按合涨后的总额计算。
CREATE VIEW shock_grid AS
SELECT transport_pct, stay_pct, COUNT(*) AS original,
       SUM(hit_t) AS transport_alone,
       SUM(hit_s) AS stay_alone,
       SUM(hit_t AND NOT hit_s) AS transport_only,
       SUM(hit_s AND NOT hit_t) AS stay_only,
       SUM(hit_t AND hit_s) AS overlap,
       SUM(hit_combined AND NOT hit_t AND NOT hit_s) AS joint_only,
       SUM(total + transport_add + stay_add > 360000) AS net_lost,
       SUM(NOT hit_combined) AS retained,
       SUM(total + transport_add + stay_add > 400000) AS over_total_budget
FROM shocks
GROUP BY transport_pct, stay_pct;

CREATE VIEW shock_losses AS
SELECT transport_pct, stay_pct, destination,
       CASE WHEN hit_t AND hit_s THEN '任一单涨即超'
            WHEN hit_t THEN '仅车费单涨即超'
            WHEN hit_s THEN '仅房费单涨即超'
            ELSE '合涨才超' END AS reason,
       total AS before, margin, transport_add, stay_add,
       total + transport_add + stay_add AS after,
       transport_add + stay_add - margin AS excess
FROM shocks
WHERE hit_combined;
