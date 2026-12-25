WITH
days(d) AS (
    SELECT 0
    UNION ALL
    SELECT d + 1 FROM days WHERE d + 1 < :end_day
),
win_jobs AS (
    SELECT j.*,
           ROW_NUMBER() OVER (PARTITION BY job_id ORDER BY batch DESC, revision DESC) AS rn
    FROM jobs AS j
    WHERE batch <= :as_of
),
retained AS (
    SELECT project_id, start_s, end_s, cents_per_hour
    FROM win_jobs
    WHERE rn = 1 AND voided = 0
),
job_day AS (
    SELECT r.project_id, d.d AS d,
           SUM((MIN(COALESCE(r.end_s, (d.d + 1) * 86400), (d.d + 1) * 86400)
                - MAX(r.start_s, d.d * 86400)) * r.cents_per_hour) AS numer
    FROM retained AS r
    JOIN days AS d
      ON r.start_s < (d.d + 1) * 86400
     AND COALESCE(r.end_s, :end_day * 86400) > d.d * 86400
    GROUP BY r.project_id, d.d
),
proj_usage AS (
    SELECT p.project_id, p.account_id, d.d AS d,
           COALESCE(jd.numer, 0) AS numer
    FROM projects AS p
    CROSS JOIN days AS d
    LEFT JOIN job_day AS jd
      ON jd.project_id = p.project_id AND jd.d = d.d
),
gross AS (
    SELECT project_id, account_id, d, (numer + 1800) / 3600 AS gross
    FROM proj_usage
),
acct_gross AS (
    SELECT account_id, d, SUM(gross) AS acct_gross
    FROM gross
    GROUP BY account_id, d
),
alloc AS (
    SELECT g.project_id, g.account_id, g.d, g.gross,
           CASE WHEN ag.acct_gross > a.daily_cap
                THEN (a.daily_cap * g.gross) / ag.acct_gross
                ELSE g.gross END AS base_charge,
           CASE WHEN ag.acct_gross > a.daily_cap
                THEN (a.daily_cap * g.gross) % ag.acct_gross
                ELSE 0 END AS rem,
           CASE WHEN ag.acct_gross > a.daily_cap THEN 1 ELSE 0 END AS capped,
           a.daily_cap
    FROM gross AS g
    JOIN accounts AS a ON a.account_id = g.account_id
    JOIN acct_gross AS ag ON ag.account_id = g.account_id AND ag.d = g.d
),
ranked_alloc AS (
    SELECT alloc.*,
           SUM(base_charge) OVER (PARTITION BY account_id, d) AS sum_base,
           ROW_NUMBER() OVER (PARTITION BY account_id, d ORDER BY rem DESC, project_id ASC) AS rn
    FROM alloc
),
charges AS (
    SELECT project_id, account_id, d, gross,
           base_charge + CASE WHEN capped = 1 AND rn <= daily_cap - sum_base THEN 1 ELSE 0 END AS charge
    FROM ranked_alloc
),
acct_charge AS (
    SELECT account_id, d, SUM(charge) AS total_charge
    FROM charges
    GROUP BY account_id, d
),
cohort_grants AS (
    SELECT account_id, day, SUM(cents) AS g_cents
    FROM credits
    GROUP BY account_id, day
),
daily_state(account_id, d, pool, end_c_yest, end_c_today) AS (
    SELECT a.account_id, 0,
           COALESCE(cg.g_cents, 0),
           0,
           MAX(0, COALESCE(cg.g_cents, 0) - COALESCE(ac.total_charge, 0))
    FROM accounts AS a
    LEFT JOIN cohort_grants AS cg ON cg.account_id = a.account_id AND cg.day = 0
    LEFT JOIN acct_charge AS ac ON ac.account_id = a.account_id AND ac.d = 0
    WHERE 0 < :end_day
    UNION ALL
    SELECT ds.account_id, ds.d + 1,
           ds.end_c_yest + ds.end_c_today + COALESCE(cg.g_cents, 0),
           MAX(0, ds.end_c_today - MAX(0, COALESCE(ac.total_charge, 0) - ds.end_c_yest)),
           MAX(0, COALESCE(cg.g_cents, 0) - MAX(0, COALESCE(ac.total_charge, 0) - ds.end_c_yest - ds.end_c_today))
    FROM daily_state AS ds
    JOIN accounts AS a ON a.account_id = ds.account_id
    LEFT JOIN cohort_grants AS cg ON cg.account_id = ds.account_id AND cg.day = ds.d + 1
    LEFT JOIN acct_charge AS ac ON ac.account_id = ds.account_id AND ac.d = ds.d + 1
    WHERE ds.d + 1 < :end_day
),
proj_daily AS (
    SELECT c.project_id, c.account_id, c.d, c.gross, c.charge,
           COALESCE(SUM(c.charge) OVER (
               PARTITION BY c.account_id, c.d ORDER BY c.project_id ASC
               ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING
           ), 0) AS cum_before,
           ds.pool
    FROM charges AS c
    JOIN daily_state AS ds ON ds.account_id = c.account_id AND ds.d = c.d
),
per_project AS (
    SELECT project_id,
           SUM(CASE WHEN d >= :first_day THEN gross ELSE 0 END) AS gross_cents,
           SUM(CASE WHEN d >= :first_day THEN gross - charge ELSE 0 END) AS waived_cents,
           SUM(CASE WHEN d >= :first_day THEN MIN(pool, cum_before + charge) - MIN(pool, cum_before) ELSE 0 END) AS credit_cents,
           SUM(CASE WHEN d >= :first_day THEN charge - (MIN(pool, cum_before + charge) - MIN(pool, cum_before)) ELSE 0 END) AS due_cents
    FROM proj_daily
    GROUP BY project_id
)
SELECT p.project_id,
       COALESCE(pp.gross_cents, 0) AS gross_cents,
       COALESCE(pp.waived_cents, 0) AS waived_cents,
       COALESCE(pp.credit_cents, 0) AS credit_cents,
       COALESCE(pp.due_cents, 0) AS due_cents
FROM projects AS p
LEFT JOIN per_project AS pp ON pp.project_id = p.project_id
ORDER BY p.project_id;
