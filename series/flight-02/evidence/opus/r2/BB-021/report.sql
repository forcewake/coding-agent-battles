-- Usage, daily caps and expiring credits, replayed from day zero.
WITH RECURSIVE
days(day) AS (
    SELECT 0
    UNION ALL
    SELECT day + 1 FROM days WHERE day + 1 < :end_day
),
ranked AS (
    SELECT project_id, start_s, end_s, cents_per_hour, voided,
           ROW_NUMBER() OVER (
               PARTITION BY job_id ORDER BY batch DESC, revision DESC
           ) AS recency
    FROM jobs
    WHERE batch <= :as_of
),
project_gross AS (
    SELECT r.project_id, d.day,
           (2 * SUM((MIN(COALESCE(r.end_s, (d.day + 1) * 86400), (d.day + 1) * 86400)
                     - MAX(r.start_s, d.day * 86400)) * r.cents_per_hour)
            + 3600) / 7200 AS gross
    FROM ranked AS r
    JOIN days AS d
      ON r.start_s < (d.day + 1) * 86400
     AND (r.end_s IS NULL OR r.end_s > d.day * 86400)
    WHERE r.recency = 1 AND r.voided = 0
    GROUP BY r.project_id, d.day
),
account_gross AS (
    SELECT g.project_id, p.account_id, g.day, g.gross, a.daily_cap AS cap,
           SUM(g.gross) OVER (PARTITION BY p.account_id, g.day) AS total
    FROM project_gross AS g
    JOIN projects AS p ON p.project_id = g.project_id
    JOIN accounts AS a ON a.account_id = p.account_id
),
shares AS (
    SELECT project_id, account_id, day, gross, cap, total,
           CASE WHEN total > cap THEN cap * gross / total ELSE gross END AS share,
           CASE WHEN total > cap THEN cap * gross % total ELSE 0 END AS remainder
    FROM account_gross
),
placed AS (
    SELECT project_id, account_id, day, gross, cap, total, share,
           SUM(share) OVER (PARTITION BY account_id, day) AS shared,
           ROW_NUMBER() OVER (
               PARTITION BY account_id, day ORDER BY remainder DESC, project_id
           ) AS place
    FROM shares
),
charges AS (
    SELECT project_id, account_id, day, gross,
           share + (total > cap AND place <= cap - shared) AS charge
    FROM placed
),
ledger AS (
    SELECT account_id, day, SUM(charge) AS charge, SUM(granted) AS granted
    FROM (
        SELECT account_id, day, charge, 0 AS granted FROM charges
        UNION ALL
        SELECT account_id, day, 0, cents FROM credits WHERE day < :end_day
        UNION ALL
        SELECT a.account_id, d.day, 0, 0 FROM accounts AS a CROSS JOIN days AS d
    )
    GROUP BY account_id, day
),
-- older and newer: what is left, after the day's charges, of the grants
-- issued the day before and on the day itself. Both remain usable next day.
balance(account_id, day, spent, older, newer) AS (
    SELECT account_id, -1, 0, 0, 0 FROM accounts
    UNION ALL
    SELECT b.account_id, l.day,
           MIN(l.charge, b.older + b.newer + l.granted),
           MAX(0, b.newer - MAX(0, l.charge - b.older)),
           MAX(0, l.granted - MAX(0, l.charge - b.older - b.newer))
    FROM balance AS b
    JOIN ledger AS l ON l.account_id = b.account_id AND l.day = b.day + 1
),
queued AS (
    SELECT project_id, account_id, day, gross, charge,
           SUM(charge) OVER (
               PARTITION BY account_id, day ORDER BY project_id
               ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
           ) - charge AS ahead
    FROM charges
    WHERE day >= :first_day
),
paid AS (
    SELECT q.project_id, q.gross, q.charge,
           MAX(0, MIN(q.charge, b.spent - q.ahead)) AS credit
    FROM queued AS q
    JOIN balance AS b ON b.account_id = q.account_id AND b.day = q.day
),
totals AS (
    SELECT project_id, SUM(gross) AS gross, SUM(charge) AS charge, SUM(credit) AS credit
    FROM paid
    GROUP BY project_id
)
SELECT p.project_id,
       COALESCE(t.gross, 0) AS gross_cents,
       COALESCE(t.gross - t.charge, 0) AS waived_cents,
       COALESCE(t.credit, 0) AS credit_cents,
       COALESCE(t.charge - t.credit, 0) AS due_cents
FROM projects AS p
LEFT JOIN totals AS t ON t.project_id = p.project_id
ORDER BY p.project_id;
