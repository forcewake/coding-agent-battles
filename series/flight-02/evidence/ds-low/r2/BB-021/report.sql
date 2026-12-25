WITH RECURSIVE
days(d) AS (
    SELECT 0
    UNION ALL
    SELECT d + 1 FROM days WHERE d + 1 < :end_day
),
ranked_jobs AS (
    SELECT j.*,
           ROW_NUMBER() OVER (PARTITION BY job_id
                              ORDER BY batch DESC, revision DESC) AS rn
    FROM jobs AS j
    WHERE batch <= :as_of
),
retained AS (
    SELECT * FROM ranked_jobs WHERE rn = 1 AND voided = 0
),
job_days AS (
    SELECT r.project_id, d.d AS day,
           MIN(COALESCE(r.end_s, 2764800), (d.d + 1) * 86400)
             - MAX(r.start_s, d.d * 86400) AS secs,
           r.cents_per_hour
    FROM retained AS r
    JOIN days AS d
      ON r.start_s < (d.d + 1) * 86400
     AND COALESCE(r.end_s, 2764800) > d.d * 86400
),
proj_day_raw AS (
    SELECT project_id, day,
           (SUM(secs * cents_per_hour) + 1800) / 3600 AS gross
    FROM job_days
    GROUP BY project_id, day
),
gross_days AS (
    SELECT project_id, day, gross
    FROM proj_day_raw
    WHERE gross > 0
),
acct_gross AS (
    SELECT p.account_id, g.day, SUM(g.gross) AS account_gross
    FROM gross_days AS g
    JOIN projects AS p ON p.project_id = g.project_id
    GROUP BY p.account_id, g.day
),
allocation AS (
    SELECT g.project_id, g.day, g.gross, a.account_id, a.daily_cap,
           ag.account_gross,
           CASE WHEN ag.account_gross > a.daily_cap
                THEN (a.daily_cap * g.gross) / ag.account_gross
                ELSE g.gross END AS base_charge,
           CASE WHEN ag.account_gross > a.daily_cap
                THEN (a.daily_cap * g.gross) % ag.account_gross
                ELSE 0 END AS rem
    FROM gross_days AS g
    JOIN projects AS p ON p.project_id = g.project_id
    JOIN accounts AS a ON a.account_id = p.account_id
    JOIN acct_gross AS ag
      ON ag.account_id = a.account_id AND ag.day = g.day
),
allocation_ranked AS (
    SELECT a.*,
           SUM(base_charge) OVER (PARTITION BY account_id, day) AS sum_base,
           ROW_NUMBER() OVER (PARTITION BY account_id, day
                              ORDER BY rem DESC, project_id ASC) AS rn
    FROM allocation AS a
),
charge_days AS (
    SELECT project_id, day, gross,
           CASE WHEN account_gross > daily_cap
                THEN base_charge
                     + CASE WHEN rn <= daily_cap - sum_base THEN 1 ELSE 0 END
                ELSE base_charge END AS charge
    FROM allocation_ranked
),
account_day AS (
    SELECT a.account_id, d.d AS day,
           COALESCE((SELECT SUM(cd.charge)
                     FROM charge_days AS cd
                     JOIN projects AS p2 ON p2.project_id = cd.project_id
                     WHERE p2.account_id = a.account_id AND cd.day = d.d), 0) AS charge,
           COALESCE((SELECT SUM(cr.cents)
                     FROM credits AS cr
                     WHERE cr.account_id = a.account_id AND cr.day = d.d), 0) AS grant
    FROM accounts AS a
    CROSS JOIN days AS d
),
credit_state(account_id, day, old_rem, mid_rem) AS (
    SELECT account_id, 0, 0, 0 FROM accounts
    UNION ALL
    SELECT s.account_id, s.day + 1,
           s.mid_rem - MIN(
               MIN(ad.charge, s.old_rem + s.mid_rem + ad.grant)
                 - MIN(MIN(ad.charge, s.old_rem + s.mid_rem + ad.grant), s.old_rem),
               s.mid_rem),
           ad.grant - (
               MIN(ad.charge, s.old_rem + s.mid_rem + ad.grant)
                 - MIN(MIN(ad.charge, s.old_rem + s.mid_rem + ad.grant), s.old_rem)
                 - MIN(MIN(ad.charge, s.old_rem + s.mid_rem + ad.grant)
                       - MIN(MIN(ad.charge, s.old_rem + s.mid_rem + ad.grant), s.old_rem),
                       s.mid_rem)
           )
    FROM credit_state AS s
    JOIN account_day AS ad
      ON ad.account_id = s.account_id AND ad.day = s.day
    WHERE s.day < :end_day - 1
),
credit_use AS (
    SELECT s.account_id, s.day,
           MIN(ad.charge, s.old_rem + s.mid_rem + ad.grant) AS credit_spent
    FROM credit_state AS s
    JOIN account_day AS ad
      ON ad.account_id = s.account_id AND ad.day = s.day
),
charged AS (
    SELECT cd.project_id, cd.day, cd.gross, cd.charge, p.account_id,
           SUM(cd.charge) OVER (PARTITION BY p.account_id, cd.day
                                ORDER BY cd.project_id ASC
                                ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW)
             - cd.charge AS prior_charge
    FROM charge_days AS cd
    JOIN projects AS p ON p.project_id = cd.project_id
),
settled AS (
    SELECT c.project_id, c.day, c.gross, c.charge,
           MIN(c.charge,
               CASE WHEN cu.credit_spent > c.prior_charge
                    THEN cu.credit_spent - c.prior_charge
                    ELSE 0 END) AS credit_applied
    FROM charged AS c
    JOIN credit_use AS cu
      ON cu.account_id = c.account_id AND cu.day = c.day
),
project_totals AS (
    SELECT project_id,
           SUM(CASE WHEN day >= :first_day AND day < :end_day
                    THEN gross ELSE 0 END) AS gross_cents,
           SUM(CASE WHEN day >= :first_day AND day < :end_day
                    THEN gross - charge ELSE 0 END) AS waived_cents,
           SUM(CASE WHEN day >= :first_day AND day < :end_day
                    THEN credit_applied ELSE 0 END) AS credit_cents,
           SUM(CASE WHEN day >= :first_day AND day < :end_day
                    THEN charge - credit_applied ELSE 0 END) AS due_cents
    FROM settled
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
