WITH RECURSIVE
    days(day) AS (
        VALUES (0)
        UNION ALL
        SELECT day + 1 FROM days WHERE day + 1 < :end_day
    ),
    ranked_jobs AS (
        SELECT *, ROW_NUMBER() OVER (
            PARTITION BY job_id ORDER BY batch DESC, revision DESC
        ) AS job_rank
        FROM jobs
        WHERE batch <= :as_of
    ),
    usage AS (
        SELECT j.project_id, d.day,
               (SUM((MIN(COALESCE(j.end_s, :end_day * 86400), (d.day + 1) * 86400)
                     - MAX(j.start_s, d.day * 86400)) * j.cents_per_hour) + 1800) / 3600 AS gross
        FROM ranked_jobs AS j
        JOIN days AS d ON j.start_s < (d.day + 1) * 86400
                      AND (j.end_s IS NULL OR j.end_s > d.day * 86400)
        WHERE j.job_rank = 1 AND j.voided = 0
        GROUP BY j.project_id, d.day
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
    ledger AS (
        SELECT a.account_id, d.day, COALESCE(t.total, 0) AS total,
               MIN(a.daily_cap, COALESCE(t.total, 0)) AS billed,
               COALESCE(g.issued, 0) AS issued
        FROM accounts AS a CROSS JOIN days AS d
        LEFT JOIN totals AS t USING (account_id, day)
        LEFT JOIN grants AS g USING (account_id, day)
    ),
    -- Carry only the two unexpired grant vintages after each day's charges.
    balances(account_id, day, older, newer, spent) AS (
        SELECT account_id, -1, 0, 0, 0 FROM accounts
        UNION ALL
        SELECT l.account_id, l.day,
               MAX(0, b.newer - MAX(0, l.billed - b.older)),
               MAX(0, l.issued - MAX(0, l.billed - b.older - b.newer)),
               MIN(l.billed, b.older + b.newer + l.issued)
        FROM balances AS b
        JOIN ledger AS l ON l.account_id = b.account_id AND l.day = b.day + 1
    ),
    shares AS (
        SELECT p.account_id, u.day, u.project_id, u.gross, l.billed,
               l.billed * u.gross / l.total AS floor_cents,
               l.billed * u.gross % l.total AS remainder
        FROM usage AS u JOIN projects AS p USING (project_id)
        JOIN ledger AS l USING (account_id, day)
        WHERE u.day >= :first_day AND l.total > 0
    ),
    charges AS (
        SELECT account_id, day, project_id, gross,
               floor_cents + (ROW_NUMBER() OVER (
                   PARTITION BY account_id, day ORDER BY remainder DESC, project_id
               ) <= billed - SUM(floor_cents) OVER (PARTITION BY account_id, day)) AS charge
        FROM shares
    ),
    payments AS (
        SELECT c.project_id, c.gross, c.charge,
               MIN(c.charge, MAX(0, b.spent + c.charge - SUM(c.charge) OVER (
                   PARTITION BY c.account_id, c.day ORDER BY c.project_id
               ))) AS paid
        FROM charges AS c JOIN balances AS b USING (account_id, day)
    )
SELECT p.project_id, COALESCE(SUM(x.gross), 0) AS gross_cents,
       COALESCE(SUM(x.gross - x.charge), 0) AS waived_cents,
       COALESCE(SUM(x.paid), 0) AS credit_cents,
       COALESCE(SUM(x.charge - x.paid), 0) AS due_cents
FROM projects AS p LEFT JOIN payments AS x USING (project_id)
GROUP BY p.project_id
ORDER BY p.project_id;
