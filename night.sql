-- routes 为三日公开表，night4 为四日快照。两表各一城一行，金额均为两人合计。
CREATE TEMP VIEW night_pair AS
SELECT a.destination, a.stay AS stay3, a.daily AS daily3, a.activities AS activities3,
       a.hours_display AS hours, a.time_ok AS ok3, a.hours_display <= 10 AS ok4,
       a.transport, a.total AS cost3,
       a.transport + b.stay + b.daily + b.activities AS cost4,
       b.stay - a.stay AS extra_stay,
       b.daily - a.daily AS extra_daily,
       b.activities - a.activities AS extra_activities,
       -- 均价外推按两晚、三天各加一份均价，冻结活动费。全式乘六避免小数舍入。
       6 * a.total + 3 * a.stay + 2 * a.daily AS forecast6
FROM routes AS a JOIN night4 AS b USING (destination);

-- 不同可用额度只改变筛选条件。每档独立比较，不能将各档加总。
CREATE TEMP VIEW night_choices AS
WITH RECURSIVE limits(limit3, limit4) AS (
    SELECT 3600, 3600
    UNION ALL
    SELECT 3600, limit4 + 1 FROM limits WHERE limit4 < 4000
), scenarios(limit3, limit4) AS (
    SELECT * FROM limits UNION ALL SELECT 4000, 4000
)
SELECT limit3, limit4, destination,
       ok3 AND cost3 <= limit3 AS before_ok,
       ok4 AND cost4 <= limit4 AS after_ok,
       ok4 AND forecast6 <= 6 * limit4 AS forecast_ok,
       ok4 AND cost4 - extra_activities <= limit4 AS frozen_ok
FROM scenarios CROSS JOIN night_pair;

CREATE TEMP VIEW night_summary AS
SELECT limit3, limit4,
       SUM(before_ok) AS n3, SUM(after_ok) AS n4,
       SUM(before_ok AND after_ok) AS kept,
       SUM(NOT before_ok AND after_ok) AS gained,
       SUM(before_ok AND NOT after_ok) AS lost,
       SUM(forecast_ok) AS projected,
       SUM(forecast_ok AND NOT after_ok) AS extra,
       SUM(NOT forecast_ok AND after_ok) AS missed,
       SUM(forecast_ok <> frozen_ok) AS freeze_mismatch
FROM night_choices GROUP BY limit3, limit4;

-- 费用拆分始终追踪三日可用 3600 元的同一批城市，避免样本随筛选改变。
CREATE TEMP VIEW night_change AS
SELECT COUNT(*) AS base_n,
       ROUND(AVG(extra_stay), 2) AS stay,
       ROUND(AVG(extra_daily), 2) AS daily,
       ROUND(AVG(extra_activities), 2) AS activities,
       AVG(cost4 - cost3) AS total,
       SUM(extra_activities > 0) AS activity_up,
       SUM(extra_activities < 0) AS activity_down
FROM night_pair WHERE ok3 AND cost3 <= 3600;

-- 固定同一个三日基数。只研究升级后仍能承担的城市会怎样改变均值？
CREATE TEMP VIEW night_cohorts AS
SELECT (ok4 AND cost4 <= 3600) AS retained,
       COUNT(*) AS cities, SUM(cost4 - cost3) AS change_sum,
       ROUND(AVG(cost4 - cost3), 2) AS increase,
       ROUND(AVG(3600 - cost3), 2) AS starting_margin
FROM night_pair
WHERE ok3 AND cost3 <= 3600
GROUP BY retained;
