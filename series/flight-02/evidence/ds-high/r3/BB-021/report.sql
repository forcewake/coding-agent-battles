WITH RECURSIVE
latest AS (
    SELECT j.job_id, j.batch, j.revision, j.project_id,
           j.start_s, j.end_s, j.cents_per_hour, j.voided,
           ROW_NUMBER() OVER (
               PARTITION BY j.job_id
               ORDER BY j.batch DESC, j.revision DESC
           ) AS rn
    FROM jobs AS j
    WHERE j.batch <= :as_of
),
jobs_live AS (
    SELECT job_id, project_id, start_s, end_s, cents_per_hour
    FROM latest
    WHERE rn = 1 AND voided = 0
),
day_seq(d) AS (
    SELECT 0
    UNION ALL
    SELECT d + 1 FROM day_seq WHERE d + 1 < :end_day
),
job_day AS (
    SELECT j.project_id,
           ds.d AS day,
           MIN(COALESCE(j.end_s, 2764800), (ds.d + 1) * 86400)
             - MAX(j.start_s, ds.d * 86400) AS seconds,
           j.cents_per_hour
    FROM jobs_live AS j
    JOIN day_seq AS ds
      ON j.start_s < (ds.d + 1) * 86400
     AND COALESCE(j.end_s, 2764800) > ds.d * 86400
),
project_gross AS (
    SELECT project_id,
           day,
           (SUM(seconds * cents_per_hour) + 1800) / 3600 AS gross
    FROM job_day
    GROUP BY project_id, day
),
account_gross AS (
    SELECT p.account_id,
           pg.day,
           SUM(pg.gross) AS total_gross
    FROM project_gross AS pg
    JOIN projects AS p ON p.project_id = pg.project_id
    WHERE pg.gross > 0
    GROUP BY p.account_id, pg.day
),
base_charge AS (
    SELECT pg.project_id,
           p.account_id,
           pg.day,
           pg.gross,
           a.daily_cap,
           ag.total_gross,
           CASE
             WHEN ag.total_gross > a.daily_cap
             THEN (a.daily_cap * pg.gross) / ag.total_gross
             ELSE pg.gross
           END AS base,
           CASE
             WHEN ag.total_gross > a.daily_cap
             THEN (a.daily_cap * pg.gross)
                  - ((a.daily_cap * pg.gross) / ag.total_gross) * ag.total_gross
             ELSE 0
           END AS remainder
    FROM project_gross AS pg
    JOIN projects AS p ON p.project_id = pg.project_id
    JOIN accounts AS a ON a.account_id = p.account_id
    JOIN account_gross AS ag
      ON ag.account_id = p.account_id AND ag.day = pg.day
    WHERE pg.gross > 0
),
ranked_charge AS (
    SELECT bc.*,
           ROW_NUMBER() OVER (
               PARTITION BY bc.account_id, bc.day
               ORDER BY bc.remainder DESC, bc.project_id ASC
           ) AS rn,
           SUM(bc.base) OVER (
               PARTITION BY bc.account_id, bc.day
           ) AS base_sum
    FROM base_charge AS bc
),
daily_charge AS (
    SELECT rc.project_id,
           rc.account_id,
           rc.day,
           rc.gross,
           rc.base
             + CASE
                 WHEN rc.total_gross > rc.daily_cap
                      AND rc.rn <= rc.daily_cap - rc.base_sum
                 THEN 1 ELSE 0
               END AS charge,
           rc.gross
             - (rc.base
                + CASE
                    WHEN rc.total_gross > rc.daily_cap
                         AND rc.rn <= rc.daily_cap - rc.base_sum
                    THEN 1 ELSE 0
                  END) AS waived
    FROM ranked_charge AS rc
),
credit_daily AS (
    SELECT account_id, day, SUM(cents) AS cents
    FROM credits
    GROUP BY account_id, day
),
charge_daily AS (
    SELECT account_id, day, SUM(charge) AS charge
    FROM daily_charge
    GROUP BY account_id, day
),
sim(account_id, d, old_avail, mid_avail, new_avail, spent) AS (
    SELECT a.account_id,
           0,
           0,
           0,
           COALESCE(g.cents, 0),
           MIN(COALESCE(c.charge, 0), COALESCE(g.cents, 0))
    FROM accounts AS a
    LEFT JOIN credit_daily AS g
      ON g.account_id = a.account_id AND g.day = 0
    LEFT JOIN charge_daily AS c
      ON c.account_id = a.account_id AND c.day = 0
    UNION ALL
    SELECT s.account_id,
           s.d + 1,
           s.mid_avail
             - MIN(s.mid_avail,
                   s.spent - MIN(s.old_avail, s.spent)),
           s.new_avail
             - (s.spent
                - MIN(s.old_avail, s.spent)
                - MIN(s.mid_avail,
                      s.spent - MIN(s.old_avail, s.spent))),
           COALESCE(g.cents, 0),
           MIN(
             COALESCE(c.charge, 0),
             (s.mid_avail
               - MIN(s.mid_avail,
                     s.spent - MIN(s.old_avail, s.spent)))
             + (s.new_avail
                - (s.spent
                   - MIN(s.old_avail, s.spent)
                   - MIN(s.mid_avail,
                         s.spent - MIN(s.old_avail, s.spent))))
             + COALESCE(g.cents, 0)
           )
    FROM sim AS s
    LEFT JOIN credit_daily AS g
      ON g.account_id = s.account_id AND g.day = s.d + 1
    LEFT JOIN charge_daily AS c
      ON c.account_id = s.account_id AND c.day = s.d + 1
    WHERE s.d + 1 < :end_day
),
charged_ordered AS (
    SELECT dc.project_id,
           dc.account_id,
           dc.day,
           dc.gross,
           dc.waived,
           dc.charge,
           s.spent,
           COALESCE(
             SUM(dc.charge) OVER (
               PARTITION BY dc.account_id, dc.day
               ORDER BY dc.project_id
               ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING
             ), 0
           ) AS prefix_charge
    FROM daily_charge AS dc
    JOIN sim AS s
      ON s.account_id = dc.account_id AND s.d = dc.day
),
project_daily AS (
    SELECT project_id,
           day,
           gross,
           waived,
           CASE
             WHEN spent <= prefix_charge THEN 0
             WHEN spent >= prefix_charge + charge THEN charge
             ELSE spent - prefix_charge
           END AS credit_used,
           charge
             - CASE
                 WHEN spent <= prefix_charge THEN 0
                 WHEN spent >= prefix_charge + charge THEN charge
                 ELSE spent - prefix_charge
               END AS due
    FROM charged_ordered
)
SELECT p.project_id,
       COALESCE(SUM(CASE WHEN pd.day >= :first_day THEN pd.gross ELSE 0 END), 0)
         AS gross_cents,
       COALESCE(SUM(CASE WHEN pd.day >= :first_day THEN pd.waived ELSE 0 END), 0)
         AS waived_cents,
       COALESCE(SUM(CASE WHEN pd.day >= :first_day THEN pd.credit_used ELSE 0 END), 0)
         AS credit_cents,
       COALESCE(SUM(CASE WHEN pd.day >= :first_day THEN pd.due ELSE 0 END), 0)
         AS due_cents
FROM projects AS p
LEFT JOIN project_daily AS pd ON pd.project_id = p.project_id
GROUP BY p.project_id
ORDER BY p.project_id;
