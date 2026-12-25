WITH RECURSIVE
days(day) AS (
    SELECT 0
    UNION ALL
    SELECT day + 1 FROM days WHERE day + 1 < :end_day
),
retained AS (
    SELECT job_id, project_id, start_s,
           COALESCE(end_s, :end_day * 86400) AS end_s,
           cents_per_hour
    FROM (
        SELECT j.*,
               ROW_NUMBER() OVER (
                   PARTITION BY job_id
                   ORDER BY batch DESC, revision DESC
               ) AS rn
        FROM jobs AS j
        WHERE batch <= :as_of
    )
    WHERE rn = 1 AND voided = 0
),
job_days AS (
    SELECT r.project_id, d.day,
           MIN(r.end_s, (d.day + 1) * 86400) - MAX(r.start_s, d.day * 86400) AS seconds,
           r.cents_per_hour
    FROM retained AS r
    JOIN days AS d
      ON r.start_s < (d.day + 1) * 86400
     AND r.end_s > d.day * 86400
),
gross AS (
    SELECT project_id, day,
           (SUM(seconds * cents_per_hour) + 1800) / 3600 AS gross
    FROM job_days
    GROUP BY project_id, day
),
gross_acct AS (
    SELECT p.account_id, g.day, SUM(g.gross) AS account_gross
    FROM gross AS g
    JOIN projects AS p ON p.project_id = g.project_id
    GROUP BY p.account_id, g.day
),
day_cap AS (
    SELECT ga.account_id, ga.day, ga.account_gross, a.daily_cap,
           CASE WHEN ga.account_gross > a.daily_cap
                THEN a.daily_cap ELSE ga.account_gross END AS capped_total,
           CASE WHEN ga.account_gross > a.daily_cap
                THEN 1 ELSE 0 END AS is_capped
    FROM gross_acct AS ga
    JOIN accounts AS a ON a.account_id = ga.account_id
),
charge_parts AS (
    SELECT g.project_id, g.day, p.account_id, g.gross,
           dc.daily_cap, dc.account_gross, dc.capped_total, dc.is_capped,
           CASE WHEN dc.is_capped = 1
                THEN (dc.daily_cap * g.gross) / dc.account_gross
                ELSE g.gross END AS base,
           CASE WHEN dc.is_capped = 1
                THEN (dc.daily_cap * g.gross) % dc.account_gross
                ELSE 0 END AS rem
    FROM gross AS g
    JOIN projects AS p ON p.project_id = g.project_id
    JOIN day_cap AS dc ON dc.account_id = p.account_id AND dc.day = g.day
),
charge_ranked AS (
    SELECT cp.*,
           cp.capped_total - SUM(cp.base) OVER (
               PARTITION BY cp.account_id, cp.day
           ) AS leftover,
           ROW_NUMBER() OVER (
               PARTITION BY cp.account_id, cp.day
               ORDER BY cp.rem DESC, cp.project_id ASC
           ) AS rn
    FROM charge_parts AS cp
),
charges AS (
    SELECT project_id, day, account_id, gross,
           base + CASE WHEN rn <= leftover THEN 1 ELSE 0 END AS charge
    FROM charge_ranked
),
acct_day AS (
    SELECT a.account_id, d.day
    FROM accounts AS a
    CROSS JOIN days AS d
),
grant_day AS (
    SELECT ad.account_id, ad.day, COALESCE(SUM(cr.cents), 0) AS cents
    FROM acct_day AS ad
    LEFT JOIN credits AS cr
      ON cr.account_id = ad.account_id AND cr.day = ad.day
    GROUP BY ad.account_id, ad.day
),
charge_day AS (
    SELECT ad.account_id, ad.day, COALESCE(SUM(ch.charge), 0) AS total_charge
    FROM acct_day AS ad
    LEFT JOIN charges AS ch
      ON ch.account_id = ad.account_id AND ch.day = ad.day
    GROUP BY ad.account_id, ad.day
),
walk(account_id, day, r_prev, r_cur, spent) AS (
    SELECT g.account_id, 0, 0,
           g.cents - MIN(c.total_charge, g.cents),
           MIN(c.total_charge, g.cents)
    FROM grant_day AS g
    JOIN charge_day AS c
      ON c.account_id = g.account_id AND c.day = g.day
    WHERE g.day = 0
    UNION ALL
    SELECT w.account_id,
           w.day + 1,
           MAX(w.r_cur - MAX(MIN(c.total_charge, w.r_prev + w.r_cur + g.cents) - w.r_prev, 0), 0),
           g.cents - MAX(MIN(c.total_charge, w.r_prev + w.r_cur + g.cents) - w.r_prev - w.r_cur, 0),
           MIN(c.total_charge, w.r_prev + w.r_cur + g.cents)
    FROM walk AS w
    JOIN grant_day AS g
      ON g.account_id = w.account_id AND g.day = w.day + 1
    JOIN charge_day AS c
      ON c.account_id = w.account_id AND c.day = w.day + 1
    WHERE w.day + 1 < :end_day
),
credit_spend AS (
    SELECT account_id, day, spent FROM walk
),
charged AS (
    SELECT ch.project_id, ch.day, ch.account_id, ch.gross, ch.charge,
           cs.spent AS pool
    FROM charges AS ch
    JOIN credit_spend AS cs
      ON cs.account_id = ch.account_id AND cs.day = ch.day
),
charged_prefix AS (
    SELECT project_id, day, gross, charge, pool,
           COALESCE(SUM(charge) OVER (
               PARTITION BY account_id, day
               ORDER BY project_id
               ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING
           ), 0) AS prefix_charge
    FROM charged
),
paid AS (
    SELECT project_id, day, gross, charge,
           CASE WHEN pool > prefix_charge
                THEN MIN(charge, pool - prefix_charge)
                ELSE 0 END AS credit_used
    FROM charged_prefix
),
project_totals AS (
    SELECT project_id,
           SUM(gross) AS gross_cents,
           SUM(gross - charge) AS waived_cents,
           SUM(credit_used) AS credit_cents,
           SUM(charge - credit_used) AS due_cents
    FROM paid
    WHERE day >= :first_day AND day < :end_day
    GROUP BY project_id
)
SELECT p.project_id,
       COALESCE(t.gross_cents, 0) AS gross_cents,
       COALESCE(t.waived_cents, 0) AS waived_cents,
       COALESCE(t.credit_cents, 0) AS credit_cents,
       COALESCE(t.due_cents, 0) AS due_cents
FROM projects AS p
LEFT JOIN project_totals AS t ON t.project_id = p.project_id
ORDER BY p.project_id;
