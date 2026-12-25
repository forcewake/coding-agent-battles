WITH RECURSIVE
days(day) AS (
    SELECT 0
    UNION ALL
    SELECT day + 1 FROM days WHERE day + 1 < :end_day
),
latest AS (
    SELECT j.job_id, j.project_id, j.start_s, j.end_s, j.cents_per_hour, j.voided
    FROM jobs AS j
    WHERE j.batch <= :as_of
      AND NOT EXISTS (
          SELECT 1 FROM jobs AS j2
          WHERE j2.job_id = j.job_id
            AND j2.batch <= :as_of
            AND (j2.batch > j.batch
                 OR (j2.batch = j.batch AND j2.revision > j.revision))
      )
),
seg AS (
    SELECT d.day, a.project_id,
           MIN(COALESCE(a.end_s, :end_day * 86400), (d.day + 1) * 86400)
             - MAX(a.start_s, d.day * 86400) AS secs,
           a.cents_per_hour
    FROM latest AS a
    JOIN days AS d
      ON a.voided = 0
     AND a.start_s < (d.day + 1) * 86400
     AND COALESCE(a.end_s, :end_day * 86400) > d.day * 86400
),
gross AS (
    SELECT s.day, s.project_id, p.account_id,
           (SUM(s.secs * s.cents_per_hour) + 1800) / 3600 AS gross_cents
    FROM seg AS s
    JOIN projects AS p ON p.project_id = s.project_id
    GROUP BY s.day, s.project_id
    HAVING (SUM(s.secs * s.cents_per_hour) + 1800) / 3600 > 0
),
acct_day AS (
    SELECT day, account_id, SUM(gross_cents) AS ag
    FROM gross
    GROUP BY day, account_id
),
alloc AS (
    SELECT g.day, g.project_id, g.account_id, g.gross_cents,
           CASE WHEN ad.ag > acc.daily_cap
                THEN (acc.daily_cap * g.gross_cents) / ad.ag
                ELSE g.gross_cents END AS base_charge,
           CASE WHEN ad.ag > acc.daily_cap
                THEN (acc.daily_cap * g.gross_cents) % ad.ag
                ELSE 0 END AS rem_num,
           CASE WHEN ad.ag > acc.daily_cap THEN acc.daily_cap END AS cap_pool
    FROM gross AS g
    JOIN acct_day AS ad ON ad.day = g.day AND ad.account_id = g.account_id
    JOIN accounts AS acc ON acc.account_id = g.account_id
),
ranked AS (
    SELECT a.*,
           CASE WHEN a.cap_pool IS NOT NULL
                THEN MAX(a.cap_pool) OVER (PARTITION BY a.day, a.account_id)
                   - SUM(a.base_charge) OVER (PARTITION BY a.day, a.account_id)
                ELSE 0 END AS extra,
           CASE WHEN a.cap_pool IS NOT NULL
                THEN ROW_NUMBER() OVER (PARTITION BY a.day, a.account_id
                                        ORDER BY a.rem_num DESC, a.project_id)
                ELSE 0 END AS rn
    FROM alloc AS a
),
charge AS (
    SELECT day, account_id, project_id, gross_cents,
           base_charge + CASE WHEN rn > 0 AND rn <= extra THEN 1 ELSE 0 END AS charge_cents
    FROM ranked
),
day_totals AS (
    SELECT day, account_id, SUM(charge_cents) AS charge_sum
    FROM charge
    GROUP BY day, account_id
),
grant_avail AS (
    SELECT d.day, c.account_id, SUM(c.cents) AS raw_avail
    FROM days AS d
    JOIN credits AS c ON c.day BETWEEN d.day - 2 AND d.day
    GROUP BY d.day, c.account_id
),
credit_seq(account_id, day, prev_spent, last_spent, spent) AS (
    SELECT a.account_id, 0, 0, 0,
           MIN(COALESCE(dt.charge_sum, 0), COALESCE(ga.raw_avail, 0))
    FROM accounts AS a
    LEFT JOIN day_totals AS dt ON dt.account_id = a.account_id AND dt.day = 0
    LEFT JOIN grant_avail AS ga ON ga.account_id = a.account_id AND ga.day = 0
    UNION ALL
    SELECT cs.account_id, cs.day + 1, cs.last_spent, cs.spent,
           MIN(COALESCE(dt.charge_sum, 0),
               MAX(0, COALESCE(ga.raw_avail, 0) - cs.last_spent - cs.spent))
    FROM credit_seq AS cs
    JOIN days AS d ON d.day = cs.day + 1
    LEFT JOIN day_totals AS dt ON dt.account_id = cs.account_id AND dt.day = cs.day + 1
    LEFT JOIN grant_avail AS ga ON ga.account_id = cs.account_id AND ga.day = cs.day + 1
    WHERE cs.day + 1 < :end_day
),
credit_alloc AS (
    SELECT c.day, c.account_id, c.project_id, c.gross_cents, c.charge_cents,
           cs.spent AS acct_spent,
           COALESCE(SUM(c.charge_cents) OVER (
               PARTITION BY c.account_id, c.day ORDER BY c.project_id
               ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING), 0) AS prior_charge
    FROM charge AS c
    JOIN credit_seq AS cs ON cs.account_id = c.account_id AND cs.day = c.day
),
project_day AS (
    SELECT day, project_id, gross_cents,
           gross_cents - charge_cents AS waived_cents,
           MAX(0, MIN(charge_cents, acct_spent - prior_charge)) AS credit_cents,
           charge_cents - MAX(0, MIN(charge_cents, acct_spent - prior_charge)) AS due_cents
    FROM credit_alloc
),
totals AS (
    SELECT project_id,
           SUM(gross_cents) AS g, SUM(waived_cents) AS w,
           SUM(credit_cents) AS cr, SUM(due_cents) AS d
    FROM project_day
    WHERE day >= :first_day
    GROUP BY project_id
)
SELECT p.project_id,
       COALESCE(t.g, 0) AS gross_cents,
       COALESCE(t.w, 0) AS waived_cents,
       COALESCE(t.cr, 0) AS credit_cents,
       COALESCE(t.d, 0) AS due_cents
FROM projects AS p
LEFT JOIN totals AS t ON t.project_id = p.project_id
ORDER BY p.project_id;
