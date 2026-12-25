WITH RECURSIVE
days(day) AS (
    SELECT 0
    UNION ALL
    SELECT day + 1 FROM days WHERE day + 1 < :end_day
),
retained_jobs AS (
    SELECT job_id, project_id, start_s, end_s, cents_per_hour
    FROM (
        SELECT j.job_id, j.project_id, j.start_s, j.end_s, j.cents_per_hour, j.voided,
               ROW_NUMBER() OVER (
                   PARTITION BY j.job_id
                   ORDER BY j.batch DESC, j.revision DESC
               ) AS rn
        FROM jobs AS j
        WHERE j.batch <= :as_of
    )
    WHERE rn = 1 AND voided = 0
),
job_day AS (
    SELECT j.project_id, d.day,
           SUM(
               (MIN(COALESCE(j.end_s, (d.day + 1) * 86400), (d.day + 1) * 86400)
                - MAX(j.start_s, d.day * 86400)) * j.cents_per_hour
           ) AS weighted
    FROM retained_jobs AS j
    JOIN days AS d
      ON j.start_s < (d.day + 1) * 86400
     AND (j.end_s IS NULL OR j.end_s > d.day * 86400)
    GROUP BY j.project_id, d.day
),
gross_pd AS (
    SELECT p.project_id, p.account_id, d.day,
           COALESCE((jd.weighted + 1800) / 3600, 0) AS gross
    FROM projects AS p
    CROSS JOIN days AS d
    LEFT JOIN job_day AS jd
      ON jd.project_id = p.project_id AND jd.day = d.day
),
acct_day AS (
    SELECT account_id, day, SUM(gross) AS acct_gross
    FROM gross_pd
    GROUP BY account_id, day
),
cap_alloc AS (
    SELECT g.project_id, g.account_id, g.day, g.gross,
           a.daily_cap,
           (a.daily_cap * g.gross) / ad.acct_gross AS base,
           (a.daily_cap * g.gross) % ad.acct_gross AS rem
    FROM gross_pd AS g
    JOIN accounts AS a ON a.account_id = g.account_id
    JOIN acct_day AS ad ON ad.account_id = g.account_id AND ad.day = g.day
    WHERE ad.acct_gross > a.daily_cap
),
alloc_ranked AS (
    SELECT c.*,
           SUM(c.base) OVER (PARTITION BY c.account_id, c.day) AS base_sum,
           ROW_NUMBER() OVER (
               PARTITION BY c.account_id, c.day
               ORDER BY c.rem DESC, c.project_id ASC
           ) AS rn
    FROM cap_alloc AS c
),
charges AS (
    SELECT g.project_id, g.account_id, g.day, g.gross,
           CASE
               WHEN ad.acct_gross > a.daily_cap THEN
                   ar.base + CASE WHEN ar.rn <= a.daily_cap - ar.base_sum THEN 1 ELSE 0 END
               ELSE g.gross
           END AS charge
    FROM gross_pd AS g
    JOIN accounts AS a ON a.account_id = g.account_id
    JOIN acct_day AS ad ON ad.account_id = g.account_id AND ad.day = g.day
    LEFT JOIN alloc_ranked AS ar
      ON ar.project_id = g.project_id AND ar.day = g.day
),
grant_day AS (
    SELECT account_id, day, SUM(cents) AS cents
    FROM credits
    GROUP BY account_id, day
),
acct_charge AS (
    SELECT account_id, day, SUM(charge) AS total_charge
    FROM charges
    GROUP BY account_id, day
),
credit_walk(account_id, day, available, older_rem, cur_rem) AS (
    SELECT a.account_id, 0,
           COALESCE(g.cents, 0),
           0,
           COALESCE(g.cents, 0) - MIN(COALESCE(c.total_charge, 0), COALESCE(g.cents, 0))
    FROM accounts AS a
    LEFT JOIN grant_day AS g ON g.account_id = a.account_id AND g.day = 0
    LEFT JOIN acct_charge AS c ON c.account_id = a.account_id AND c.day = 0
    UNION ALL
    SELECT w.account_id,
           w.day + 1,
           w.older_rem + w.cur_rem + COALESCE(g.cents, 0),
           w.cur_rem - MAX(0, MIN(
               MIN(COALESCE(c.total_charge, 0), w.older_rem + w.cur_rem + COALESCE(g.cents, 0)) - w.older_rem,
               w.cur_rem
           )),
           COALESCE(g.cents, 0) - MAX(0,
               MIN(COALESCE(c.total_charge, 0), w.older_rem + w.cur_rem + COALESCE(g.cents, 0))
               - w.older_rem - w.cur_rem
           )
    FROM credit_walk AS w
    LEFT JOIN grant_day AS g ON g.account_id = w.account_id AND g.day = w.day + 1
    LEFT JOIN acct_charge AS c ON c.account_id = w.account_id AND c.day = w.day + 1
    WHERE w.day + 1 < :end_day
),
project_day AS (
    SELECT c.project_id, c.account_id, c.day, c.gross, c.charge,
           c.gross - c.charge AS waived,
           MIN(c.charge,
               MAX(0, w.available - COALESCE(
                   SUM(c.charge) OVER (
                       PARTITION BY c.account_id, c.day
                       ORDER BY c.project_id
                       ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING
                   ), 0)
               )
           ) AS credit_spent
    FROM charges AS c
    JOIN credit_walk AS w
      ON w.account_id = c.account_id AND w.day = c.day
)
SELECT p.project_id,
       COALESCE(SUM(CASE WHEN pd.day >= :first_day THEN pd.gross ELSE 0 END), 0) AS gross_cents,
       COALESCE(SUM(CASE WHEN pd.day >= :first_day THEN pd.waived ELSE 0 END), 0) AS waived_cents,
       COALESCE(SUM(CASE WHEN pd.day >= :first_day THEN pd.credit_spent ELSE 0 END), 0) AS credit_cents,
       COALESCE(SUM(CASE WHEN pd.day >= :first_day THEN pd.charge - pd.credit_spent ELSE 0 END), 0) AS due_cents
FROM projects AS p
LEFT JOIN project_day AS pd ON pd.project_id = p.project_id
GROUP BY p.project_id
ORDER BY p.project_id;
