-- Grain: one synthetic constraint setting crossed with one fixed city pair.
-- Keep each route fixed. The amount left may equal the quoted total.
CREATE TABLE cell AS
 SELECT g.reserve_pct, g.cap_minutes, p.issue,
        a.yuan * 100 <= 4000 * (100 - g.reserve_pct)
          AND a.minutes <= g.cap_minutes AS a_ok,
        b.yuan * 100 <= 4000 * (100 - g.reserve_pct)
          AND b.minutes <= g.cap_minutes AS b_ok
 FROM settings g CROSS JOIN pair p
 JOIN city a ON a.name = p.first_city
 JOIN city b ON b.name = p.second_city;

-- Each character in a layout identifies which original city comes first.
-- Aggregate the signed difference within each setting BEFORE taking its absolute value.
CREATE VIEW per_setting AS
 SELECT layout.code, c.reserve_pct, c.cap_minutes,
        SUM(CASE substr(layout.code, c.issue, 1)
                WHEN 'A' THEN c.a_ok - c.b_ok ELSE c.b_ok - c.a_ok END) AS gap,
        SUM(c.a_ok <> c.b_ok) AS singles
 FROM cell c CROSS JOIN layout
 GROUP BY layout.code, c.reserve_pct, c.cap_minutes;

CREATE VIEW leaderboard AS
 WITH totals AS (
   SELECT code, max(abs(gap)) AS worst, sum(abs(gap)) AS loss,
          abs(sum(gap)) AS pooled_gap,
          length(replace(code, 'A', '')) AS swaps,
          sum(singles + gap) / 2 AS only_a, sum(singles - gap) / 2 AS only_b
   FROM per_setting GROUP BY code
 )
 SELECT row_number() OVER (ORDER BY worst, loss, pooled_gap, swaps, code) AS rank, *
 FROM totals;
