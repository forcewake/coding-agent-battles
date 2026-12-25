-- Reconciled invoice report: job retention, daily caps and expiring credits.
WITH retained AS (
    SELECT project_id, start_s, end_s, cents_per_hour
    FROM (
        SELECT project_id, start_s, end_s, cents_per_hour, voided,
               ROW_NUMBER() OVER (PARTITION BY job_id
                                  ORDER BY batch DESC, revision DESC) AS rn
        FROM jobs
        WHERE batch <= :as_of
    )
    WHERE rn = 1 AND voided = 0
),
days(day) AS (
    SELECT column1
    FROM (VALUES (0),(1),(2),(3),(4),(5),(6),(7),(8),(9),(10),(11),(12),(13),
                 (14),(15),(16),(17),(18),(19),(20),(21),(22),(23),(24),(25),
                 (26),(27),(28),(29),(30),(31))
    WHERE column1 < :end_day
),
day_gross AS (
    SELECT r.project_id AS project_id, days.day AS day,
           (SUM((MIN(COALESCE(r.end_s, 2764800), (days.day + 1) * 86400)
                - MAX(r.start_s, days.day * 86400)) * r.cents_per_hour) + 1800) / 3600 AS gross
    FROM retained r
    JOIN days ON r.start_s < (days.day + 1) * 86400
             AND (r.end_s IS NULL OR r.end_s > days.day * 86400)
    GROUP BY r.project_id, days.day
),
acct_gross AS (
    SELECT p.account_id AS account_id, g.day AS day, SUM(g.gross) AS acc_gross
    FROM day_gross g
    JOIN projects p ON p.project_id = g.project_id
    GROUP BY p.account_id, g.day
),
base_charge AS (
    SELECT g.project_id AS project_id, p.account_id AS account_id, g.day AS day,
           g.gross AS gross, a.daily_cap AS daily_cap,
           CASE WHEN ag.acc_gross > a.daily_cap THEN 1 ELSE 0 END AS capped,
           CASE WHEN ag.acc_gross > a.daily_cap
                THEN (a.daily_cap * g.gross) / ag.acc_gross
                ELSE g.gross END AS floor_charge,
           CASE WHEN ag.acc_gross > a.daily_cap
                THEN (a.daily_cap * g.gross) % ag.acc_gross
                ELSE 0 END AS rem
    FROM day_gross g
    JOIN projects p ON p.project_id = g.project_id
    JOIN accounts a ON a.account_id = p.account_id
    JOIN acct_gross ag ON ag.account_id = p.account_id AND ag.day = g.day
),
charge AS (
    SELECT b.project_id AS project_id, b.account_id AS account_id, b.day AS day,
           b.gross AS gross,
           b.floor_charge + CASE WHEN b.capped = 1 AND
                ROW_NUMBER() OVER (PARTITION BY b.account_id, b.day
                                   ORDER BY b.rem DESC, b.project_id ASC)
                <= b.daily_cap - SUM(b.floor_charge) OVER (PARTITION BY b.account_id, b.day)
                THEN 1 ELSE 0 END AS charge
    FROM base_charge b
),
acct_charge AS (
    SELECT account_id AS account_id, day AS day, SUM(charge) AS total_charge
    FROM charge
    GROUP BY account_id, day
),
grant_day AS (
    SELECT account_id AS account_id, day AS day, SUM(cents) AS granted
    FROM credits
    WHERE day < :end_day
    GROUP BY account_id, day
),
sim(account_id, day, r2, r1) AS (
    SELECT account_id, 0, 0, 0 FROM accounts
    UNION ALL
    SELECT s.account_id, s.day + 1,
           s.r1 - MIN(s.r1, MAX(0, MIN(s.r2 + s.r1 + COALESCE(gr.granted, 0),
                                       COALESCE(ch.total_charge, 0)) - s.r2)),
           COALESCE(gr.granted, 0) - MIN(COALESCE(gr.granted, 0),
                MAX(0, MIN(s.r2 + s.r1 + COALESCE(gr.granted, 0),
                           COALESCE(ch.total_charge, 0)) - s.r2 - s.r1))
    FROM sim s
    LEFT JOIN grant_day gr ON gr.account_id = s.account_id AND gr.day = s.day
    LEFT JOIN acct_charge ch ON ch.account_id = s.account_id AND ch.day = s.day
    WHERE s.day + 1 < :end_day
),
pool_day AS (
    SELECT s.account_id AS account_id, s.day AS day,
           s.r2 + s.r1 + COALESCE(gr.granted, 0) AS pool
    FROM sim s
    LEFT JOIN grant_day gr ON gr.account_id = s.account_id AND gr.day = s.day
),
prefixed AS (
    SELECT project_id AS project_id, account_id AS account_id, day AS day,
           charge AS charge,
           SUM(charge) OVER (PARTITION BY account_id, day ORDER BY project_id
                             ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING) AS prefix
    FROM charge
),
paid AS (
    SELECT pf.project_id AS project_id, pf.day AS day,
           MIN(pf.charge, MAX(0, pd.pool - COALESCE(pf.prefix, 0))) AS paid
    FROM prefixed pf
    JOIN pool_day pd ON pd.account_id = pf.account_id AND pd.day = pf.day
)
SELECT p.project_id AS project_id,
       COALESCE(SUM(t.gross), 0) AS gross_cents,
       COALESCE(SUM(t.gross - t.charge), 0) AS waived_cents,
       COALESCE(SUM(t.paid), 0) AS credit_cents,
       COALESCE(SUM(t.charge - t.paid), 0) AS due_cents
FROM projects p
LEFT JOIN (
    SELECT c.project_id AS project_id, c.day AS day,
           c.gross AS gross, c.charge AS charge, pd.paid AS paid
    FROM charge c
    JOIN paid pd ON pd.project_id = c.project_id AND pd.day = c.day
    WHERE c.day >= :first_day
) t ON t.project_id = p.project_id
GROUP BY p.project_id
ORDER BY p.project_id;
