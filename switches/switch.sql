-- 整元预算。只有首次买得起、首次能留足备用金这两类金额可能改变结果。
WITH cuts(lo) AS (
    SELECT :low
    UNION SELECT :high + 1
    UNION SELECT price_yuan FROM quotes
    UNION SELECT (price_yuan * 100 + :keep - 1) / :keep FROM quotes
),
bands AS (
    SELECT lo, LEAD(lo) OVER (ORDER BY lo) - 1 AS hi
    FROM cuts
    WHERE lo BETWEEN :low AND :high + 1
),
-- 每个区间只算左端点。即使某候选买不起任何线路，也要留在分母中。
options AS (
    SELECT b.lo, b.hi, c.candidate, q.route, q.price_yuan, q.minutes,
           CASE WHEN q.price_yuan * 100 <= b.lo * :keep
                     AND q.minutes <= :cap THEN 1 ELSE 0 END AS ok
    FROM bands b
    CROSS JOIN (SELECT DISTINCT candidate FROM quotes) c
    LEFT JOIN quotes q ON q.candidate = c.candidate AND q.price_yuan <= b.lo
    WHERE b.hi IS NOT NULL
),
ranked AS (
    SELECT *,
           ROW_NUMBER() OVER (
               PARTITION BY lo, candidate ORDER BY minutes, price_yuan, route
           ) AS speed_rank,
           MAX(ok) OVER (PARTITION BY lo, candidate) AS any_ok
    FROM options
),
-- 现规则只检查当前最快线路。朴素算法固定起始预算选中的线路。
picked AS (
    SELECT *,
           FIRST_VALUE(price_yuan) OVER w AS initial_price,
           FIRST_VALUE(minutes) OVER w AS initial_minutes
    FROM ranked
    WHERE speed_rank = 1
    WINDOW w AS (PARTITION BY candidate ORDER BY lo)
),
counts AS (
    SELECT lo, hi, COUNT(*) AS total,
           SUM(CASE WHEN initial_price * 100 <= lo * :keep
                         AND initial_minutes <= :cap THEN 1 ELSE 0 END) AS fixed,
           SUM(ok) AS reselected, SUM(any_ok) AS reserve_first,
           MAX(CASE WHEN candidate = 'A' THEN route END) AS a_route
    FROM picked
    GROUP BY lo, hi
)
SELECT *, reselected - LAG(reselected) OVER (ORDER BY lo) AS change
FROM counts
ORDER BY lo;
