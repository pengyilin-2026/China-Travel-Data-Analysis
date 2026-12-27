-- 第一步只比较城市名。提前加上 A、B 两个不同标签，会让同一城市也对不上。
WITH a AS (
    SELECT destination FROM routes
    WHERE total <= 3200 AND hours_display <= 7.5
),
b AS (
    SELECT destination FROM routes
    WHERE total <= 3600 AND hours_display <= 3
),
kept AS (
    SELECT destination FROM a INTERSECT SELECT destination FROM b
),
lost AS (
    SELECT destination FROM a EXCEPT SELECT destination FROM b
),
gained AS (
    SELECT destination FROM b EXCEPT SELECT destination FROM a
),
changes AS (
    SELECT '保留' AS status, destination FROM kept
    UNION ALL
    SELECT '退出', destination FROM lost
    UNION ALL
    SELECT '新增', destination FROM gained
)
SELECT status, destination, COUNT(*) OVER (PARTITION BY status) AS group_count
FROM changes
ORDER BY status, destination;

-- A 和 B 都有 31 + 3 = 34 城。至少通过一次的有 31 + 3 + 3 = 37 城。
-- 退出的是岳阳、漳州、镇江。岳阳费用两边都够，3.5 小时超过 B 的上限。
-- 新增的是南京、无锡、萍乡。南京 3 小时刚好达标，3,220 元比 A 的上限多 20 元。
-- 建议刷新名单并提示 3 个退出和 3 个新增。净变化为 0，实际有 6 城改变入选状态。
-- 两条规则同时调整了金额与时间。固定估价只能说明筛选结果，旅客偏好还需另行验证。
