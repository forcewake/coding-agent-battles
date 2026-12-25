WITH RECURSIVE
ranked_jobs AS (
    SELECT j.*,
           ROW_NUMBER() OVER (
               PARTITION BY job_id ORDER BY batch DESC, revision DESC
           ) AS rn
    FROM jobs AS j
    WHERE batch <= :as_of
),
kept_jobs AS (
    SELECT job_id, project_id, start_s, end_s, cents_per_hour
    FROM ranked_jobs
    WHERE rn = 1 AND voided = 0
),
days(day) AS (
    SELECT 0
    UNION ALL
    SELECT day + 1 FROM days WHERE day + 1 < :end_day
),
segments AS (
    SELECT k.project_id, d.day,
           MIN(COALESCE(k.end_s, :end_day * 86400), (d.day + 1) * 86400)
             - MAX(k.start_s, d.day * 86400) AS seconds,
           k.cents_per_hour
    FROM kept_jobs AS k
    JOIN days AS d
      ON k.start_s < (d.day + 1) * 86400
     AND COALESCE(k.end_s, :end_day * 86400) > d.day * 86400
),
gross AS (
    SELECT p.account_id, p.project_id, s.day,
           (SUM(s.seconds * s.cents_per_hour) + 1800) / 3600 AS gross
    FROM segments AS s
    JOIN projects AS p USING (project_id)
    GROUP BY p.account_id, p.project_id, s.day
),
account_gross AS (
    SELECT g.*, SUM(gross) OVER (PARTITION BY account_id, day) AS total_gross
    FROM gross AS g
),
floored AS (
    SELECT g.*, a.daily_cap,
           CASE WHEN g.total_gross > a.daily_cap
                THEN a.daily_cap * g.gross / g.total_gross
                ELSE g.gross END AS base_charge,
           CASE WHEN g.total_gross > a.daily_cap
                THEN a.daily_cap * g.gross % g.total_gross
                ELSE 0 END AS remainder
    FROM account_gross AS g
    JOIN accounts AS a USING (account_id)
),
ranked AS (
    SELECT f.*,
           SUM(base_charge) OVER (PARTITION BY account_id, day) AS base_total,
           ROW_NUMBER() OVER (
               PARTITION BY account_id, day
               ORDER BY remainder DESC, project_id ASC
           ) AS remainder_rank
    FROM floored AS f
),
charges AS (
    SELECT account_id, project_id, day, gross,
           base_charge + CASE
               WHEN total_gross > daily_cap
                AND remainder_rank <= daily_cap - base_total
               THEN 1 ELSE 0 END AS charge
    FROM ranked
),
charge_days AS (
    SELECT account_id, day, SUM(charge) AS charge
    FROM charges
    GROUP BY account_id, day
),
account_flow(account_id, day, spent_before, spent_today) AS (
    SELECT a.account_id, 0, 0,
           MIN(COALESCE((SELECT charge FROM charge_days AS c
                         WHERE c.account_id = a.account_id AND c.day = 0), 0),
               MAX(0,
                   COALESCE((SELECT SUM(cents) FROM credits AS c
                             WHERE c.account_id = a.account_id
                               AND c.day <= 0 AND c.day + 2 >= 0), 0)
                   - MAX(0, 0 - COALESCE((SELECT SUM(cents) FROM credits AS c
                                          WHERE c.account_id = a.account_id
                                            AND c.day + 2 < 0), 0))))
    FROM accounts AS a
    UNION ALL
    SELECT f.account_id, f.day + 1, f.spent_before + f.spent_today,
           MIN(COALESCE((SELECT charge FROM charge_days AS c
                         WHERE c.account_id = f.account_id
                           AND c.day = f.day + 1), 0),
               MAX(0,
                   COALESCE((SELECT SUM(cents) FROM credits AS c
                             WHERE c.account_id = f.account_id
                               AND c.day <= f.day + 1
                               AND c.day + 2 >= f.day + 1), 0)
                   - MAX(0, f.spent_before + f.spent_today
                            - COALESCE((SELECT SUM(cents) FROM credits AS c
                                        WHERE c.account_id = f.account_id
                                          AND c.day + 2 < f.day + 1), 0))))
    FROM account_flow AS f
    WHERE f.day + 1 < :end_day
),
project_payments AS (
    SELECT c.*,
           MAX(0, MIN(c.charge,
                      f.spent_today - COALESCE((
                          SELECT SUM(x.charge) FROM charges AS x
                          WHERE x.account_id = c.account_id AND x.day = c.day
                            AND x.project_id < c.project_id), 0))) AS credit
    FROM charges AS c
    JOIN account_flow AS f USING (account_id, day)
)
SELECT p.project_id,
       COALESCE(SUM(CASE WHEN x.day >= :first_day THEN x.gross ELSE 0 END), 0)
         AS gross_cents,
       COALESCE(SUM(CASE WHEN x.day >= :first_day THEN x.gross - x.charge ELSE 0 END), 0)
         AS waived_cents,
       COALESCE(SUM(CASE WHEN x.day >= :first_day THEN x.credit ELSE 0 END), 0)
         AS credit_cents,
       COALESCE(SUM(CASE WHEN x.day >= :first_day THEN x.charge - x.credit ELSE 0 END), 0)
         AS due_cents
FROM projects AS p
LEFT JOIN project_payments AS x USING (project_id)
GROUP BY p.project_id
ORDER BY p.project_id;
