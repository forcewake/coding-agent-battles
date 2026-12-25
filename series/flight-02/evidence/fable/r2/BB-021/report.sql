-- Daily invoice reconciliation: latest job snapshots, per-day gross,
-- proportional cap allocation, then FIFO credit with a three-day lifetime.
WITH RECURSIVE
days(d) AS (
    SELECT 0
    UNION ALL
    SELECT d + 1 FROM days WHERE d + 1 < :end_day
),
ranked AS (
    SELECT project_id, start_s, COALESCE(end_s, 2764800) AS end_s,
           cents_per_hour, voided,
           ROW_NUMBER() OVER (PARTITION BY job_id
                              ORDER BY batch DESC, revision DESC) AS rn
    FROM jobs
    WHERE batch <= :as_of
),
live AS (
    SELECT project_id, start_s, end_s, cents_per_hour
    FROM ranked
    WHERE rn = 1 AND voided = 0
),
pg AS (
    SELECT l.project_id AS project_id, days.d AS d,
           (SUM((MIN(l.end_s, 86400 * (days.d + 1)) - MAX(l.start_s, 86400 * days.d))
                * l.cents_per_hour) + 1800) / 3600 AS gross
    FROM live AS l
    JOIN days ON l.start_s < 86400 * (days.d + 1) AND l.end_s > 86400 * days.d
    GROUP BY l.project_id, days.d
),
pa AS (
    SELECT pg.project_id AS project_id, p.account_id AS account_id, pg.d AS d,
           pg.gross AS gross, a.daily_cap AS cap,
           SUM(pg.gross) OVER (PARTITION BY p.account_id, pg.d) AS ag
    FROM pg
    JOIN projects AS p ON p.project_id = pg.project_id
    JOIN accounts AS a ON a.account_id = p.account_id
),
alloc AS (
    SELECT project_id, account_id, d, gross, cap, ag,
           CASE WHEN ag > cap THEN cap * gross / ag ELSE gross END AS base,
           CASE WHEN ag > cap THEN (cap * gross) % ag ELSE 0 END AS rem
    FROM pa
),
ranked_alloc AS (
    SELECT project_id, account_id, d, gross, cap, ag, base,
           ROW_NUMBER() OVER (PARTITION BY account_id, d
                              ORDER BY rem DESC, project_id ASC) AS pos,
           SUM(base) OVER (PARTITION BY account_id, d) AS base_total
    FROM alloc
),
charged AS (
    SELECT project_id, account_id, d, gross,
           base + CASE WHEN ag > cap AND pos <= cap - base_total THEN 1 ELSE 0 END AS charge
    FROM ranked_alloc
),
ac AS (
    SELECT account_id, d, SUM(charge) AS c
    FROM charged
    GROUP BY account_id, d
),
gr AS (
    SELECT account_id, day AS d, SUM(cents) AS g
    FROM credits
    GROUP BY account_id, day
),
grid AS (
    SELECT a.account_id AS account_id, days.d AS d,
           COALESCE(ac.c, 0) AS c, COALESCE(gr.g, 0) AS g
    FROM accounts AS a
    CROSS JOIN days
    LEFT JOIN ac ON ac.account_id = a.account_id AND ac.d = days.d
    LEFT JOIN gr ON gr.account_id = a.account_id AND gr.d = days.d
),
-- a: cents left from the previous day's grants, b: cents left from today's.
cr(account_id, d, a, b, spent) AS (
    SELECT account_id, -1, 0, 0, 0 FROM accounts
    UNION ALL
    SELECT cr.account_id, g.d,
           cr.b - MIN(MAX(g.c - cr.a, 0), cr.b),
           g.g - MIN(MAX(g.c - cr.a - cr.b, 0), g.g),
           MIN(g.c, cr.a + cr.b + g.g)
    FROM cr
    JOIN grid AS g ON g.account_id = cr.account_id AND g.d = cr.d + 1
),
paid AS (
    SELECT ch.project_id AS project_id, ch.d AS d, ch.gross AS gross, ch.charge AS charge,
           MAX(0, MIN(ch.charge,
                      cr.spent - (SUM(ch.charge) OVER (PARTITION BY ch.account_id, ch.d
                                                       ORDER BY ch.project_id) - ch.charge))) AS credit
    FROM charged AS ch
    JOIN cr ON cr.account_id = ch.account_id AND cr.d = ch.d
)
SELECT p.project_id AS project_id,
       COALESCE(SUM(paid.gross), 0) AS gross_cents,
       COALESCE(SUM(paid.gross - paid.charge), 0) AS waived_cents,
       COALESCE(SUM(paid.credit), 0) AS credit_cents,
       COALESCE(SUM(paid.charge - paid.credit), 0) AS due_cents
FROM projects AS p
LEFT JOIN paid ON paid.project_id = p.project_id AND paid.d >= :first_day
GROUP BY p.project_id
ORDER BY p.project_id;
