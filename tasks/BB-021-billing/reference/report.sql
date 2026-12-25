WITH RECURSIVE
days(d) AS (
    VALUES (0) UNION ALL SELECT d + 1 FROM days WHERE d + 1 < :end_day
),
snapshots AS (
    SELECT *, ROW_NUMBER() OVER (
        PARTITION BY job_id ORDER BY batch DESC, revision DESC
    ) AS version_rank
    FROM jobs
    WHERE batch <= :as_of
),
usage AS (
    SELECT p.account_id, p.project_id, d,
           (COALESCE(SUM(j.cents_per_hour * (
               MIN(COALESCE(j.end_s, 86400 * (d + 1)), 86400 * (d + 1))
               - MAX(j.start_s, 86400 * d)
           )), 0) + 1800) / 3600 AS gross
    FROM projects AS p CROSS JOIN days
    LEFT JOIN snapshots AS j ON j.project_id = p.project_id
        AND j.version_rank = 1 AND j.voided = 0 AND j.start_s < 86400 * (d + 1)
        AND (j.end_s IS NULL OR j.end_s > 86400 * d)
    GROUP BY p.account_id, p.project_id, d
),
totals AS (
    SELECT u.*, daily_cap, SUM(gross) OVER (PARTITION BY account_id, d) AS total
    FROM usage AS u JOIN accounts USING (account_id)
),
shares AS (
    SELECT *, CASE WHEN total > daily_cap THEN daily_cap * gross / total
                   ELSE gross END AS base,
              CASE WHEN total > daily_cap THEN daily_cap * gross % total
                   ELSE 0 END AS remainder
    FROM totals
),
charges AS (
    SELECT account_id, d, project_id, gross,
           base + (ROW_NUMBER() OVER (
               PARTITION BY account_id, d ORDER BY remainder DESC, project_id
           ) <= MIN(total, daily_cap) - SUM(base) OVER (PARTITION BY account_id, d)) AS charge
    FROM shares
),
daily AS (
    SELECT account_id, d, SUM(charge) AS cost
    FROM charges GROUP BY account_id, d
),
funds AS (
    SELECT a.account_id, d, cost,
           SUM(COALESCE(c.cents, 0)) AS issued,
           SUM(CASE WHEN c.day <= d - 3 THEN c.cents ELSE 0 END) AS expired
    FROM daily AS a
    LEFT JOIN credits AS c ON c.account_id = a.account_id AND c.day <= d
    GROUP BY a.account_id, d, cost
),
-- Number grant cents in issue order. The cursor skips spent and expired cents.
ledger(account_id, d, cursor, paid) AS (
    SELECT account_id, -1, 0, 0 FROM accounts
    UNION ALL
    SELECT f.account_id, f.d,
           MIN(f.issued, MAX(l.cursor, f.expired) + f.cost),
           MIN(f.cost, f.issued - MAX(l.cursor, f.expired))
    FROM ledger AS l JOIN funds AS f ON f.account_id = l.account_id AND f.d = l.d + 1
),
lines AS (
    SELECT project_id, gross, charge,
           MIN(charge, MAX(0, paid + charge - SUM(charge) OVER (
               PARTITION BY account_id, d ORDER BY project_id
           ))) AS applied
    FROM charges JOIN ledger USING (account_id, d)
    WHERE d >= :first_day
)
SELECT project_id, SUM(gross) AS gross_cents, SUM(gross - charge) AS waived_cents,
       SUM(applied) AS credit_cents, SUM(charge - applied) AS due_cents
FROM lines GROUP BY project_id ORDER BY project_id;
