-- 第一阶段只能看到报账表。金额均以分存储。缺项保持 NULL，已确认免费按 0 参与统计。
CREATE VIEW bill_bounds AS
WITH totals AS (
    SELECT trip, plan, budget, reserved,
           sum(estimate) AS estimated, coalesce(sum(paid),0) AS known,
           count(*) - count(paid) AS missing,
           count(CASE WHEN paid=0 THEN 1 END) AS zero_count,
           sum(coalesce(paid,estimate)) AS filled
    FROM receipts JOIN trips USING(trip)
    GROUP BY trip,plan,budget,reserved
)
SELECT *, known-estimated AS lower_error,
       CASE WHEN missing=0 THEN known-estimated END AS upper_error,
       CASE WHEN known>budget THEN 'over' WHEN missing=0 THEN 'within' ELSE 'pending' END AS decision,
       CASE WHEN known>budget-reserved THEN 'used' WHEN missing=0 THEN 'kept' ELSE 'pending' END AS reserve_state
FROM totals;

-- 只补一项就能确定是否超总预算的账单数。不按模拟答案挑选补报顺序。
CREATE VIEW item_observed AS
SELECT item, count(paid) AS reported, count(*) - count(paid) AS missing,
       count(CASE WHEN paid=0 THEN 1 END) AS zero_count,
       count(CASE WHEN paid IS NULL AND b.missing=1 AND b.decision='pending' THEN 1 END) AS resolves,
       sum(paid-estimate) AS bias_sum, sum(abs(paid-estimate)) AS abs_sum
FROM receipts JOIN bill_bounds AS b USING(trip)
GROUP BY item;

-- 以下视图仅在 Python 核对答案覆盖范围并装入 hidden 后查询。
CREATE VIEW revealed AS
SELECT trip,item,estimate,coalesce(paid,hidden.amount) AS actual
FROM receipts LEFT JOIN hidden USING(trip,item);

CREATE VIEW bill_scores AS
WITH totals AS (
    SELECT trip,sum(actual) AS actual,sum(abs(actual-estimate)) AS component_abs
    FROM revealed GROUP BY trip
)
SELECT b.*, t.actual, t.actual-estimated AS error, t.component_abs,
       CASE WHEN t.actual>budget THEN 'over'
            WHEN t.actual>budget-reserved THEN 'used' ELSE 'kept' END AS outcome
FROM bill_bounds AS b JOIN totals AS t USING(trip);

CREATE VIEW item_scores AS
WITH truth AS (
    SELECT item, count(*) AS n, sum(actual-estimate) AS full_bias_sum,
           sum(abs(actual-estimate)) AS full_abs_sum
    FROM revealed GROUP BY item
)
SELECT * FROM item_observed JOIN truth USING(item);

-- 三种规则在同一批账单上比较。暂缓判断要单列，不能算进答对的数量。
CREATE VIEW decision_check AS
WITH policies(method) AS (VALUES ('bounds'),('fill_zero'),('fill_plan')),
labels AS (
    SELECT trip, method, outcome,
           CASE WHEN method='bounds' THEN decision
                WHEN (CASE WHEN method='fill_zero' THEN known ELSE filled END)>budget THEN 'over'
                ELSE 'within' END AS verdict
    FROM bill_scores CROSS JOIN policies
)
SELECT method,count(*) AS trips,
       sum(verdict='pending') AS pending,
       sum(verdict='within' AND outcome='over') AS false_within,
       sum(verdict='over' AND outcome<>'over') AS false_over
FROM labels GROUP BY method;
