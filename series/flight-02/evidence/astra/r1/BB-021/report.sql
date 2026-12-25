WITH RECURSIVE
days(day) AS (
    SELECT 0
    UNION ALL SELECT day + 1 FROM days WHERE day + 1 < :end_day
),
versions AS (
    SELECT j.*, ROW_NUMBER() OVER (
        PARTITION BY job_id ORDER BY batch DESC, revision DESC
    ) AS position
    FROM jobs AS j
    WHERE batch <= :as_of
),
usage AS (
    SELECT project_id, day,
           (SUM((MIN(COALESCE(end_s, :end_day * 86400), (day + 1) * 86400)
                 - MAX(start_s, day * 86400)) * cents_per_hour) + 1800) / 3600 AS gross
    FROM versions JOIN days
      ON start_s < (day + 1) * 86400 AND (end_s IS NULL OR end_s > day * 86400)
    WHERE position = 1 AND voided = 0
    GROUP BY project_id, day
),
totals AS (
    SELECT p.account_id, u.day, SUM(u.gross) AS total
    FROM usage AS u JOIN projects AS p USING (project_id)
    GROUP BY p.account_id, u.day
),
grants AS (
    SELECT account_id, day, SUM(cents) AS issued
    FROM credits GROUP BY account_id, day
),
daily AS (
    SELECT a.account_id, d.day, COALESCE(t.total, 0) AS total,
           MIN(a.daily_cap, COALESCE(t.total, 0)) AS bill,
           COALESCE(g.issued, 0) AS issued
    FROM accounts AS a CROSS JOIN days AS d
    LEFT JOIN totals AS t ON t.account_id = a.account_id AND t.day = d.day
    LEFT JOIN grants AS g ON g.account_id = a.account_id AND g.day = d.day
),
-- Carry the two youngest balances after payment. The oldest expires.
wallet(account_id, day, available, previous, current_grant) AS (
    SELECT account_id, -1, 0, 0, 0 FROM accounts
    UNION ALL
    SELECT w.account_id, d.day,
           w.previous + w.current_grant + d.issued,
           MAX(0, w.current_grant - MAX(0, d.bill - w.previous)),
           MAX(0, d.issued - MAX(0, d.bill - w.previous - w.current_grant))
    FROM wallet AS w JOIN daily AS d
      ON d.account_id = w.account_id AND d.day = w.day + 1
),
shares AS (
    SELECT p.project_id, d.account_id, d.day, u.gross, d.bill,
           d.bill * u.gross / d.total AS base,
           d.bill * u.gross % d.total AS remainder
    FROM usage AS u JOIN projects AS p USING (project_id)
    JOIN daily AS d ON d.account_id = p.account_id AND d.day = u.day
    WHERE u.gross > 0 AND d.day >= :first_day
),
charges AS (
    SELECT project_id, account_id, day, gross,
           base + (ROW_NUMBER() OVER (
               PARTITION BY account_id, day ORDER BY remainder DESC, project_id
           ) <= bill - SUM(base) OVER (PARTITION BY account_id, day)) AS charge
    FROM shares
),
ordered AS (
    SELECT *, SUM(charge) OVER (
        PARTITION BY account_id, day ORDER BY project_id
        ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
    ) - charge AS prior_charge
    FROM charges
),
paid AS (
    SELECT o.project_id, o.gross, o.charge,
           MIN(o.charge, MAX(0, w.available - o.prior_charge)) AS spent
    FROM ordered AS o JOIN wallet AS w USING (account_id, day)
)
SELECT p.project_id,
       COALESCE(SUM(gross), 0) AS gross_cents,
       COALESCE(SUM(gross - charge), 0) AS waived_cents,
       COALESCE(SUM(spent), 0) AS credit_cents,
       COALESCE(SUM(charge - spent), 0) AS due_cents
FROM projects AS p LEFT JOIN paid USING (project_id)
GROUP BY p.project_id
ORDER BY p.project_id;
