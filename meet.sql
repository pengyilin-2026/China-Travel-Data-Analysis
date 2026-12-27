-- 一行代表若干目的地。时间分档只支持这里列出的三个上限。
-- 只把 shift 计为协商方案。哪怕合计够用，自己的交通费付不起时也不能调整共同费用来解决。
CREATE VIEW meet_grid AS
WITH limits(minutes) AS (VALUES (180),(240),(450)),
caps(yuan) AS (VALUES (0),(50),(100),(150),(200)),
counts AS (
    SELECT minutes, yuan, sum(cities) AS checked,
           sum(CASE WHEN time_band BETWEEN 1 AND minutes THEN cities ELSE 0 END) AS within_time,
           sum(CASE WHEN time_band BETWEEN 1 AND minutes
                    AND stage IN ('equal','shift','own_fare') THEN cities ELSE 0 END) AS pooled,
           sum(CASE WHEN time_band BETWEEN 1 AND minutes
                    AND stage='equal' THEN cities ELSE 0 END) AS equal_split,
           sum(CASE WHEN time_band BETWEEN 1 AND minutes
                    AND stage='shift' AND more_by='A' AND extra_yuan<=yuan THEN cities ELSE 0 END) AS more_by_a,
           sum(CASE WHEN time_band BETWEEN 1 AND minutes
                    AND stage='shift' AND more_by='B' AND extra_yuan<=yuan THEN cities ELSE 0 END) AS more_by_b
    FROM meet_groups CROSS JOIN limits CROSS JOIN caps
    GROUP BY minutes,yuan
)
SELECT minutes, yuan AS extra_cap_yuan, checked, within_time, pooled, equal_split,
       pooled-equal_split AS pool_only,
       round(100.0*(pooled-equal_split)/nullif(pooled,0),1) AS pool_only_pct,
       more_by_a, more_by_b,
       equal_split+more_by_a+more_by_b AS possible_if_agreed,
       pooled-equal_split-more_by_a-more_by_b AS still_out
FROM counts;
