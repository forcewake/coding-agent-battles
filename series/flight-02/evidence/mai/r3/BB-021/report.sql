WITH RECURSIVE
days(day) AS (
    SELECT 0
    UNION ALL
    SELECT day + 1 FROM days WHERE day + 1 < :end_day
),
ranked_jobs AS (
    SELECT j.*,
           ROW_NUMBER() OVER (
               PARTITION BY job_id
               ORDER BY batch DESC, revision DESC
           ) AS rn
    FROM jobs AS j
    WHERE batch <= :as_of
),
retained_jobs AS (
    SELECT * FROM ranked_jobs WHERE rn = 1 AND voided = 0
),
usage_numerators AS (
    SELECT j.project_id, d.day,
           SUM((MIN(COALESCE(j.end_s, (d.day + 1) * 86400), (d.day + 1) * 86400)
                - MAX(j.start_s, d.day * 86400)) * j.cents_per_hour) AS numerator
    FROM retained_jobs AS j
    JOIN days AS d
      ON j.start_s < (d.day + 1) * 86400
     AND COALESCE(j.end_s, :end_day * 86400) > d.day * 86400
    GROUP BY j.project_id, d.day
),
gross AS (
    SELECT project_id, day, CAST((numerator + 1800) / 3600 AS INTEGER) AS gross_cents
    FROM usage_numerators
),
account_gross AS (
    SELECT g.project_id, g.day, p.account_id, g.gross_cents,
           SUM(g.gross_cents) OVER (PARTITION BY p.account_id, g.day) AS total_gross,
           a.daily_cap
    FROM gross AS g
    JOIN projects AS p USING (project_id)
    JOIN accounts AS a USING (account_id)
),
floors AS (
    SELECT *,
           CASE WHEN total_gross > daily_cap
                THEN (daily_cap * gross_cents) / total_gross
                ELSE gross_cents
           END AS floor_charge,
           CASE WHEN total_gross > daily_cap
                THEN (daily_cap * gross_cents) % total_gross
                ELSE 0
           END AS fraction_remainder
    FROM account_gross
),
ranked_floors AS (
    SELECT *,
           ROW_NUMBER() OVER (
               PARTITION BY account_id, day
               ORDER BY fraction_remainder DESC, project_id
           ) AS allocation_rank,
           SUM(floor_charge) OVER (PARTITION BY account_id, day) AS allocated_floor
    FROM floors
),
charges AS (
    SELECT project_id, account_id, day, gross_cents,
           CASE
             WHEN total_gross > daily_cap
               THEN floor_charge +
                    CASE WHEN allocation_rank <= daily_cap - allocated_floor THEN 1 ELSE 0 END
             ELSE gross_cents
           END AS charge_cents
    FROM ranked_floors
),
daily_charges AS (
    SELECT account_id, day, SUM(charge_cents) AS charge_cents
    FROM charges
    GROUP BY account_id, day
),
daily_grants AS (
    SELECT account_id, day, SUM(cents) AS grant_cents
    FROM credits
    WHERE day < :end_day
    GROUP BY account_id, day
),
account_days AS (
    SELECT a.account_id, d.day,
           COALESCE(c.charge_cents, 0) AS charge_cents,
           COALESCE(g.grant_cents, 0) AS grant_cents
    FROM accounts AS a
    CROSS JOIN days AS d
    LEFT JOIN daily_charges AS c USING (account_id, day)
    LEFT JOIN daily_grants AS g USING (account_id, day)
),
credit_walk(account_id, day, available_cents, remaining_today, remaining_yesterday) AS (
    SELECT account_id, -1, 0, 0, 0
    FROM accounts
    UNION ALL
    SELECT s.account_id, d.day,
           d.grant_cents + s.remaining_today + s.remaining_yesterday,
           MAX(0, d.grant_cents
                  - MAX(0, d.charge_cents - s.remaining_yesterday - s.remaining_today)),
           MAX(0, s.remaining_today
                  - MAX(0, d.charge_cents - s.remaining_yesterday))
    FROM credit_walk AS s
    JOIN account_days AS d
      ON d.account_id = s.account_id AND d.day = s.day + 1
),
project_steps AS (
    SELECT c.project_id, c.account_id, c.day, c.gross_cents, c.charge_cents,
           w.available_cents,
           COALESCE(SUM(c.charge_cents) OVER (
               PARTITION BY c.account_id, c.day
               ORDER BY c.project_id
               ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING
           ), 0) AS preceding_charge
    FROM charges AS c
    JOIN credit_walk AS w USING (account_id, day)
),
daily_result AS (
    SELECT project_id, day,
           gross_cents,
           gross_cents - charge_cents AS waived_cents,
           MIN(charge_cents, MAX(0, available_cents - preceding_charge)) AS credit_cents,
           charge_cents - MIN(charge_cents, MAX(0, available_cents - preceding_charge)) AS due_cents
    FROM project_steps
),
period_totals AS (
    SELECT project_id,
           SUM(gross_cents) AS gross_cents,
           SUM(waived_cents) AS waived_cents,
           SUM(credit_cents) AS credit_cents,
           SUM(due_cents) AS due_cents
    FROM daily_result
    WHERE day >= :first_day AND day < :end_day
    GROUP BY project_id
)
SELECT p.project_id,
       COALESCE(t.gross_cents, 0) AS gross_cents,
       COALESCE(t.waived_cents, 0) AS waived_cents,
       COALESCE(t.credit_cents, 0) AS credit_cents,
       COALESCE(t.due_cents, 0) AS due_cents
FROM projects AS p
LEFT JOIN period_totals AS t USING (project_id)
ORDER BY p.project_id;
