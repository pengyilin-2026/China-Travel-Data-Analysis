-- 六趟人工模拟的双人旅行。只核对交通、体验和适用的住宿，全部金额为整数分。
PRAGMA foreign_keys = ON;
CREATE TABLE trips (trip TEXT PRIMARY KEY);
INSERT INTO trips VALUES ('A'), ('B'), ('C'), ('D'), ('E'), ('F');

CREATE TABLE plan (
    trip TEXT NOT NULL REFERENCES trips, item TEXT NOT NULL,
    quote INTEGER NOT NULL CHECK (typeof(quote)='integer' AND quote>0),
    closed INTEGER NOT NULL CHECK (closed IN (0,1)),
    PRIMARY KEY (trip,item)
);
INSERT INTO plan VALUES
    ('A','ride',6000,1), ('A','play',4000,1),
    ('B','ride',6000,1), ('B','play',4000,1),
    ('C','ride',25000,1), ('C','play',15000,1), ('C','room',60000,1),
    ('D','ride',25000,1), ('D','play',15000,1), ('D','room',60000,1),
    ('E','ride',6000,1), ('E','play',4000,0),
    ('F','ride',25000,1), ('F','play',15000,1), ('F','room',60000,0);

-- 退款按正数录入，计算净额时扣减。同行还款只记付款方一行，不归入任何商家项目。
CREATE TABLE flow (
    id INTEGER PRIMARY KEY, trip TEXT NOT NULL REFERENCES trips, item TEXT,
    kind TEXT NOT NULL CHECK (kind IN ('buy','refund','settle')),
    cents INTEGER NOT NULL CHECK (typeof(cents)='integer' AND cents>=0),
    CHECK ((kind='settle') = (item IS NULL)),
    FOREIGN KEY (trip,item) REFERENCES plan (trip,item)
);
INSERT INTO flow VALUES
    (1,'A','ride','buy',14999), (2,'A','play','buy',0), (3,'A',NULL,'settle',7499),
    (4,'B','ride','buy',5000), (5,'B','ride','buy',5000),
    (6,'B','play','buy',5001), (7,'B',NULL,'settle',7500),
    (8,'C','ride','buy',27000), (9,'C','play','buy',14000),
    (10,'C','room','buy',50000), (11,'C','room','refund',3000),
    (12,'C',NULL,'settle',20000), (13,'C',NULL,'settle',24000),
    (14,'D','ride','buy',20000), (15,'D','play','buy',8000), (16,'D','room','buy',60000),
    (17,'E','ride','buy',6000),
    (18,'F','ride','buy',25000), (19,'F','play','buy',15000), (20,'F','room','buy',30000);

-- ANSWERS
-- 先汇总至每趟每项，避免因拆单或退款把同一笔估价重复计入。
CREATE VIEW items AS
WITH merchant AS (
    SELECT trip, item, SUM(kind='buy') AS receipts,
           SUM(CASE WHEN kind='refund' THEN -cents ELSE cents END) AS net
    FROM flow WHERE kind<>'settle' GROUP BY trip,item
)
SELECT p.*, m.net, (p.closed=1 AND COALESCE(m.receipts,0)>0) AS ready
FROM plan p LEFT JOIN merchant m USING (trip,item);

CREATE VIEW audit AS
SELECT trip, SUM(quote) AS quoted, SUM(1-ready) AS pending,
       SUM(COALESCE(net,0)) AS observed,
       CASE WHEN MIN(ready)=1 THEN SUM(net) END AS paid
FROM items GROUP BY trip;

-- 估价均为正数。观察值只作对账，未结清的旅行不参与误差计算。
CREATE VIEW metrics AS
SELECT COUNT(*) AS n, SUM(quoted) AS quote_sum, SUM(paid) AS paid_sum,
       SUM(paid-quoted) AS delta,
       ROUND(AVG(100.0*(paid-quoted)/quoted),2) AS per_trip_pct,
       ROUND(100.0*SUM(paid-quoted)/SUM(quoted),2) AS by_quote_pct
FROM audit WHERE paid IS NOT NULL;

-- 有方向的偏差可相互抵消。另算绝对偏差，按每趟和每元分别观察。
CREATE VIEW absolute_gaps AS
SELECT COUNT(*) AS n, AVG(ABS(paid-quoted)) AS mae_cents,
       ROUND(AVG(100.0*ABS(paid-quoted)/quoted),2) AS mean_abs_relative_pct,
       ROUND(100.0*SUM(ABS(paid-quoted))/SUM(quoted),2) AS weighted_abs_relative_pct
FROM audit WHERE paid IS NOT NULL;

-- 面试找错。每行只改一个统计口径，金额仍为分。
CREATE VIEW comparisons AS
WITH complete AS (SELECT * FROM audit WHERE paid IS NOT NULL),
scenarios(label, n, quoted, paid) AS (
    SELECT 'clean', n, quote_sum, paid_sum FROM metrics
    UNION ALL
    SELECT 'count_settlements', n, quote_sum,
           paid_sum + (SELECT COALESCE(SUM(cents),0) FROM flow JOIN complete USING(trip) WHERE kind='settle')
    FROM metrics
    UNION ALL
    SELECT 'join_before_sum', COUNT(DISTINCT trip), SUM(quote),
           SUM(CASE WHEN kind='refund' THEN -cents ELSE cents END)
    FROM plan JOIN flow USING(trip,item) JOIN complete USING(trip)
    UNION ALL
    SELECT 'close_early', COUNT(*), SUM(quoted), SUM(observed) FROM audit
)
SELECT *, paid-quoted AS delta FROM scenarios;
