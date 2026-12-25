WITH RECURSIVE
days(day) AS (
    SELECT 0 UNION ALL SELECT day + 1 FROM days WHERE day + 1 < :end_day
),
snapshots AS (
    SELECT project_id, start_s, end_s, cents_per_hour, voided,
           ROW_NUMBER() OVER (PARTITION BY job_id ORDER BY batch DESC, revision DESC) AS age
    FROM jobs
    WHERE batch <= :as_of
),
usage AS (
    SELECT s.project_id, d.day,
           (SUM((MIN(COALESCE(s.end_s, :end_day * 86400), (d.day + 1) * 86400)
                 - MAX(s.start_s, d.day * 86400)) * s.cents_per_hour) + 1800) / 3600 AS gross
    FROM snapshots AS s CROSS JOIN days AS d
    WHERE s.age = 1 AND s.voided = 0
      AND s.start_s < (d.day + 1) * 86400
      AND COALESCE(s.end_s, :end_day * 86400) > d.day * 86400
    GROUP BY s.project_id, d.day
),
totals AS (
    SELECT p.account_id, u.project_id, u.day, u.gross, a.daily_cap AS cap,
           SUM(u.gross) OVER (PARTITION BY p.account_id, u.day) AS account_gross
    FROM usage AS u
    CROSS JOIN projects AS p ON p.project_id = u.project_id
    CROSS JOIN accounts AS a ON a.account_id = p.account_id
),
floors AS (
    SELECT account_id, project_id, day, gross, cap, account_gross > cap AS capped,
           CASE WHEN account_gross > cap THEN cap * gross / account_gross ELSE gross END AS share,
           CASE WHEN account_gross > cap THEN cap * gross % account_gross ELSE 0 END AS remainder
    FROM totals
),
ranked AS (
    SELECT account_id, project_id, day, gross, capped, share,
           cap - SUM(share) OVER (PARTITION BY account_id, day) AS spare,
           ROW_NUMBER() OVER (PARTITION BY account_id, day
                              ORDER BY remainder DESC, project_id) AS place
    FROM floors
),
charges AS (
    SELECT account_id, project_id, day, gross,
           share + (capped AND place <= spare) AS charge
    FROM ranked
),
ledger AS (
    SELECT account_id, day, SUM(charge) AS charge, SUM(granted) AS granted
    FROM (
        SELECT a.account_id, d.day, 0 AS charge, 0 AS granted
        FROM accounts AS a CROSS JOIN days AS d
        UNION ALL
        SELECT account_id, day, charge, 0 FROM charges
        UNION ALL
        SELECT account_id, day, 0, cents FROM credits WHERE day < :end_day
    )
    GROUP BY account_id, day
),
-- Unspent credit after each day: "oldest" has one day left, "newest" has two.
wallet(account_id, day, paid, oldest, newest) AS (
    SELECT account_id, -1, 0, 0, 0 FROM accounts
    UNION ALL
    SELECT w.account_id, l.day,
           MIN(l.charge, w.oldest + w.newest + l.granted),
           MAX(0, MIN(w.newest, w.oldest + w.newest - l.charge)),
           MAX(0, MIN(l.granted, w.oldest + w.newest + l.granted - l.charge))
    FROM wallet AS w
    CROSS JOIN ledger AS l ON l.account_id = w.account_id AND l.day = w.day + 1
),
-- Wallet rows use project 0, so they carry each day's payment to its charges.
payments AS (
    SELECT project_id, day, gross, charge,
           MAX(paid) OVER (PARTITION BY account_id, day)
           - (SUM(charge) OVER (PARTITION BY account_id, day ORDER BY project_id) - charge)
               AS available
    FROM (
        SELECT account_id, project_id, day, gross, charge, 0 AS paid FROM charges
        UNION ALL
        SELECT account_id, 0, day, 0, 0, paid FROM wallet
    )
),
statement AS (
    SELECT project_id, SUM(gross) AS gross, SUM(charge) AS charge,
           SUM(MAX(0, MIN(charge, available))) AS credit
    FROM payments
    WHERE project_id > 0 AND day >= :first_day
    GROUP BY project_id
)
SELECT p.project_id,
       COALESCE(s.gross, 0) AS gross_cents,
       COALESCE(s.gross - s.charge, 0) AS waived_cents,
       COALESCE(s.credit, 0) AS credit_cents,
       COALESCE(s.charge - s.credit, 0) AS due_cents
FROM projects AS p LEFT JOIN statement AS s ON s.project_id = p.project_id
ORDER BY p.project_id;
