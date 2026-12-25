WITH RECURSIVE
days(day) AS (
    VALUES (0)
    UNION ALL SELECT day + 1 FROM days WHERE day + 1 < :end_day
),
snapshots AS (
    SELECT *, ROW_NUMBER() OVER (
        PARTITION BY job_id ORDER BY batch DESC, revision DESC
    ) AS seq
    FROM jobs WHERE batch <= :as_of
),
usage AS (
    SELECT project_id, day,
           (SUM((MIN(COALESCE(end_s, :end_day * 86400), (day + 1) * 86400)
                 - MAX(start_s, day * 86400)) * cents_per_hour) + 1800) / 3600 AS gross
    FROM snapshots JOIN days
      ON start_s < (day + 1) * 86400 AND (end_s IS NULL OR end_s > day * 86400)
    WHERE seq = 1 AND voided = 0
    GROUP BY project_id, day
),
totals AS (
    SELECT p.account_id, p.project_id, d.day, a.daily_cap,
           COALESCE(u.gross, 0) AS gross,
           SUM(COALESCE(u.gross, 0)) OVER (PARTITION BY p.account_id, d.day) AS total
    FROM projects p JOIN accounts a USING (account_id)
    CROSS JOIN days d
    LEFT JOIN usage u ON u.project_id = p.project_id AND u.day = d.day
),
shares AS (
    SELECT *, MIN(total, daily_cap) AS bill,
           CASE WHEN total > daily_cap THEN daily_cap * gross / total ELSE gross END AS base,
           CASE WHEN total > daily_cap THEN daily_cap * gross % total ELSE 0 END AS rem
    FROM totals
),
charges AS (
    SELECT *, base + (ROW_NUMBER() OVER (
               PARTITION BY account_id, day ORDER BY rem DESC, project_id
           ) <= bill - SUM(base) OVER (PARTITION BY account_id, day)) AS charge
    FROM shares
),
grants AS (
    SELECT account_id, day, SUM(cents) AS issued FROM credits GROUP BY account_id, day
),
daily AS (
    SELECT account_id, day, bill, COALESCE(issued, 0) AS issued
    FROM (SELECT DISTINCT account_id, day, bill FROM charges)
    LEFT JOIN grants USING (account_id, day)
),
-- Carry the two youngest balances after paying the bill oldest first.
balances(account_id, day, older, younger, available) AS (
    SELECT account_id, -1, 0, 0, 0 FROM accounts
    UNION ALL
    SELECT b.account_id, d.day,
           MIN(younger, MAX(0, older + younger - bill)),
           MIN(issued, MAX(0, older + younger + issued - bill)),
           older + younger + issued
    FROM balances b JOIN daily d
      ON d.account_id = b.account_id AND d.day = b.day + 1
),
payments AS (
    SELECT project_id, gross, charge,
           MIN(charge, MAX(0, available + charge - SUM(charge) OVER (
               PARTITION BY account_id, day ORDER BY project_id
           ))) AS paid
    FROM charges JOIN balances USING (account_id, day)
    WHERE day >= :first_day
)
SELECT project_id, SUM(gross) AS gross_cents, SUM(gross - charge) AS waived_cents,
       SUM(paid) AS credit_cents, SUM(charge - paid) AS due_cents
FROM payments GROUP BY project_id ORDER BY project_id;
