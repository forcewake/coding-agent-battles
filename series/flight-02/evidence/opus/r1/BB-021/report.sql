-- Daily project statement: usage, daily caps, then expiring credit.
WITH RECURSIVE
days(day) AS (
    SELECT 0 UNION ALL SELECT day + 1 FROM days WHERE day + 1 < :end_day
),
ranked AS (
    SELECT project_id, start_s, COALESCE(end_s, :end_day * 86400) AS stop_s,
           cents_per_hour, voided,
           ROW_NUMBER() OVER (PARTITION BY job_id ORDER BY batch DESC, revision DESC) AS pick
    FROM jobs
    WHERE batch <= :as_of
),
-- Zero rows keep every project present on every day.
usage AS (
    SELECT r.project_id, d.day,
           (MIN(r.stop_s, (d.day + 1) * 86400) - MAX(r.start_s, d.day * 86400))
               * r.cents_per_hour AS amount
    FROM ranked AS r CROSS JOIN days AS d
    WHERE r.pick = 1 AND r.voided = 0
      AND r.start_s < (d.day + 1) * 86400 AND r.stop_s > d.day * 86400
    UNION ALL
    SELECT p.project_id, d.day, 0 FROM projects AS p CROSS JOIN days AS d
),
gross AS (
    SELECT project_id, day, (SUM(amount) + 1800) / 3600 AS gross
    FROM usage GROUP BY project_id, day
),
totals AS (
    SELECT p.account_id, g.project_id, g.day, g.gross, a.daily_cap AS cap,
           SUM(g.gross) OVER (PARTITION BY p.account_id, g.day) AS account_gross
    FROM gross AS g
    CROSS JOIN projects AS p ON p.project_id = g.project_id
    CROSS JOIN accounts AS a ON a.account_id = p.account_id
),
shares AS (
    SELECT account_id, project_id, day, gross, cap, account_gross,
           CASE WHEN account_gross > cap THEN cap * gross / account_gross ELSE gross END AS base,
           CASE WHEN account_gross > cap THEN cap * gross % account_gross ELSE 0 END AS rest
    FROM totals
),
placed AS (
    SELECT account_id, project_id, day, gross, base,
           CASE WHEN account_gross > cap
                THEN cap - SUM(base) OVER (PARTITION BY account_id, day) ELSE 0 END AS spare,
           ROW_NUMBER() OVER (PARTITION BY account_id, day ORDER BY rest DESC, project_id) AS place
    FROM shares
),
charges AS (
    SELECT account_id, project_id, day, gross, base + (place <= spare) AS charge
    FROM placed
),
daily AS (
    SELECT account_id, day, SUM(charge) AS charge, SUM(issued) AS issued
    FROM (
        SELECT account_id, day, charge, 0 AS issued FROM charges
        UNION ALL
        SELECT account_id, day, 0, cents FROM credits WHERE day < :end_day
    )
    GROUP BY account_id, day
),
-- After each day: credit left from the previous day's and that day's grants.
wallet(account_id, day, older, newer, spent) AS (
    SELECT account_id, -1, 0, 0, 0 FROM accounts
    UNION ALL
    SELECT w.account_id, n.day,
           MAX(0, w.newer - MAX(0, n.charge - w.older)),
           MAX(0, n.issued - MAX(0, n.charge - w.older - w.newer)),
           MIN(n.charge, w.older + w.newer + n.issued)
    FROM wallet AS w
    CROSS JOIN daily AS n ON n.account_id = w.account_id AND n.day = w.day + 1
),
-- Wallet rows carry project 0; real project ids are positive.
ledger AS (
    SELECT project_id, day, gross, charge,
           SUM(spent) OVER (PARTITION BY account_id, day)
             - (SUM(charge) OVER (PARTITION BY account_id, day ORDER BY project_id) - charge)
             AS credit_left
    FROM (
        SELECT account_id, project_id, day, gross, charge, 0 AS spent FROM charges
        UNION ALL
        SELECT account_id, 0, day, 0, 0, spent FROM wallet WHERE day >= 0
    )
)
SELECT project_id,
       SUM(gross) AS gross_cents,
       SUM(gross - charge) AS waived_cents,
       SUM(MAX(0, MIN(charge, credit_left))) AS credit_cents,
       SUM(charge - MAX(0, MIN(charge, credit_left))) AS due_cents
FROM ledger
WHERE project_id > 0 AND day >= :first_day
GROUP BY project_id
ORDER BY project_id;
