WITH RECURSIVE
days(day) AS (
    VALUES (0),(1),(2),(3),(4),(5),(6),(7),(8),(9),(10),(11),(12),(13),(14),(15),
           (16),(17),(18),(19),(20),(21),(22),(23),(24),(25),(26),(27),(28),(29),
           (30),(31)
),
latest AS (
    SELECT job_id, batch, revision, project_id, start_s, end_s, cents_per_hour, voided,
           ROW_NUMBER() OVER (PARTITION BY job_id ORDER BY batch DESC, revision DESC) AS rn
    FROM jobs
    WHERE batch <= :as_of
),
active_jobs AS (
    SELECT job_id, project_id, start_s, end_s, cents_per_hour
    FROM latest
    WHERE rn = 1 AND voided = 0
),
job_day AS (
    SELECT j.project_id, d.day,
           MIN(COALESCE(j.end_s, 86400 * :end_day), 86400 * (d.day + 1))
             - MAX(j.start_s, 86400 * d.day) AS seconds,
           j.cents_per_hour
    FROM active_jobs j
    JOIN days d
      ON d.day < :end_day
     AND j.start_s < 86400 * (d.day + 1)
     AND COALESCE(j.end_s, 86400 * :end_day) > 86400 * d.day
),
project_day_gross AS (
    SELECT project_id, day,
           (SUM(seconds * cents_per_hour) + 1800) / 3600 AS gross
    FROM job_day
    GROUP BY project_id, day
),
dated AS (
    SELECT g.project_id, p.account_id, g.day, g.gross, a.daily_cap,
           SUM(g.gross) OVER (PARTITION BY p.account_id, g.day) AS acct_gross
    FROM project_day_gross g
    JOIN projects p ON p.project_id = g.project_id
    JOIN accounts a ON a.account_id = p.account_id
),
alloc AS (
    SELECT project_id, account_id, day, gross, daily_cap, acct_gross,
           CASE WHEN acct_gross > daily_cap
                THEN (daily_cap * gross) / acct_gross
                ELSE gross END AS base_charge,
           CASE WHEN acct_gross > daily_cap
                THEN (daily_cap * gross) % acct_gross
                ELSE 0 END AS remainder
    FROM dated
),
ranked AS (
    SELECT project_id, account_id, day, gross, daily_cap, acct_gross, base_charge, remainder,
           CASE WHEN acct_gross > daily_cap
                THEN daily_cap - SUM(base_charge) OVER (PARTITION BY account_id, day)
                ELSE 0 END AS leftover,
           ROW_NUMBER() OVER (PARTITION BY account_id, day
                              ORDER BY remainder DESC, project_id ASC) AS rn
    FROM alloc
),
charged AS (
    SELECT project_id, account_id, day, gross,
           base_charge + CASE WHEN acct_gross > daily_cap AND rn <= leftover THEN 1 ELSE 0 END AS charge,
           gross - (base_charge + CASE WHEN acct_gross > daily_cap AND rn <= leftover THEN 1 ELSE 0 END) AS waived
    FROM ranked
),
acct_day_charge AS (
    SELECT account_id, day, SUM(charge) AS total_charge
    FROM charged
    GROUP BY account_id, day
),
grant_buckets AS (
    SELECT account_id, day, SUM(cents) AS cents
    FROM credits
    GROUP BY account_id, day
),
credit_rec(account_id, day, older, prev, spent) AS (
    SELECT a.account_id, 0, 0, 0,
           CASE WHEN COALESCE(tc.total_charge, 0) < COALESCE(g0.cents, 0)
                THEN COALESCE(tc.total_charge, 0)
                ELSE COALESCE(g0.cents, 0) END
    FROM accounts a
    LEFT JOIN acct_day_charge tc ON tc.account_id = a.account_id AND tc.day = 0
    LEFT JOIN grant_buckets g0 ON g0.account_id = a.account_id AND g0.day = 0
    UNION ALL
    SELECT cr.account_id,
           cr.day + 1,
           MIN(cr.prev, MAX(cr.older + cr.prev - cr.spent, 0)),
           MIN(COALESCE(gcur.cents, 0),
               MAX(cr.older + cr.prev + COALESCE(gcur.cents, 0) - cr.spent, 0)),
           CASE WHEN COALESCE(tc.total_charge, 0) <
                     MIN(cr.prev, MAX(cr.older + cr.prev - cr.spent, 0))
                   + MIN(COALESCE(gcur.cents, 0),
                         MAX(cr.older + cr.prev + COALESCE(gcur.cents, 0) - cr.spent, 0))
                   + COALESCE(gnext.cents, 0)
                THEN COALESCE(tc.total_charge, 0)
                ELSE MIN(cr.prev, MAX(cr.older + cr.prev - cr.spent, 0))
                   + MIN(COALESCE(gcur.cents, 0),
                         MAX(cr.older + cr.prev + COALESCE(gcur.cents, 0) - cr.spent, 0))
                   + COALESCE(gnext.cents, 0) END
    FROM credit_rec cr
    LEFT JOIN grant_buckets gcur ON gcur.account_id = cr.account_id AND gcur.day = cr.day
    LEFT JOIN grant_buckets gnext ON gnext.account_id = cr.account_id AND gnext.day = cr.day + 1
    LEFT JOIN acct_day_charge tc ON tc.account_id = cr.account_id AND tc.day = cr.day + 1
    WHERE cr.day + 1 < :end_day
),
credit_day AS (
    SELECT account_id, day, spent FROM credit_rec
),
charged_pref AS (
    SELECT c.project_id, c.account_id, c.day, c.gross, c.charge, c.waived,
           SUM(c.charge) OVER (PARTITION BY c.account_id, c.day
                               ORDER BY c.project_id
                               ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW) AS pref_incl
    FROM charged c
),
day_alloc AS (
    SELECT cp.project_id, cp.day, cp.gross, cp.waived,
           (CASE WHEN cd.spent < cp.pref_incl THEN cd.spent ELSE cp.pref_incl END
            - CASE WHEN cd.spent < cp.pref_incl - cp.charge THEN cd.spent ELSE cp.pref_incl - cp.charge END) AS credit,
           cp.charge,
           cp.charge -
           (CASE WHEN cd.spent < cp.pref_incl THEN cd.spent ELSE cp.pref_incl END
            - CASE WHEN cd.spent < cp.pref_incl - cp.charge THEN cd.spent ELSE cp.pref_incl - cp.charge END) AS due
    FROM charged_pref cp
    JOIN credit_day cd ON cd.account_id = cp.account_id AND cd.day = cp.day
)
SELECT p.project_id,
       COALESCE(SUM(a.gross), 0) AS gross_cents,
       COALESCE(SUM(a.waived), 0) AS waived_cents,
       COALESCE(SUM(a.credit), 0) AS credit_cents,
       COALESCE(SUM(a.due), 0) AS due_cents
FROM projects p
LEFT JOIN day_alloc a
  ON a.project_id = p.project_id
 AND a.day >= :first_day
 AND a.day < :end_day
GROUP BY p.project_id
ORDER BY p.project_id;
