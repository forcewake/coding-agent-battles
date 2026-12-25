WITH RECURSIVE
days(day) AS (
    SELECT 0
    UNION ALL
    SELECT day + 1 FROM days WHERE day + 1 < :end_day
),
ranked_jobs AS (
    SELECT j.*, ROW_NUMBER() OVER (
        PARTITION BY job_id ORDER BY batch DESC, revision DESC
    ) AS priority
    FROM jobs AS j
    WHERE batch <= :as_of
),
usage AS (
    SELECT j.project_id, d.day,
           (SUM((MIN(COALESCE(j.end_s, :end_day * 86400), (d.day + 1) * 86400)
                 - MAX(j.start_s, d.day * 86400)) * j.cents_per_hour) + 1800) / 3600 AS gross
    FROM ranked_jobs AS j
    JOIN days AS d ON j.start_s < (d.day + 1) * 86400
                  AND (j.end_s IS NULL OR j.end_s > d.day * 86400)
    WHERE j.priority = 1 AND j.voided = 0
    GROUP BY j.project_id, d.day
),
gross_by_project AS (
    SELECT p.project_id, p.account_id, d.day, a.daily_cap,
           COALESCE(u.gross, 0) AS gross,
           SUM(COALESCE(u.gross, 0)) OVER (PARTITION BY p.account_id, d.day) AS total
    FROM projects AS p
    JOIN accounts AS a ON a.account_id = p.account_id
    CROSS JOIN days AS d
    LEFT JOIN usage AS u ON u.project_id = p.project_id AND u.day = d.day
),
shares AS (
    SELECT *,
           CASE WHEN total > daily_cap THEN daily_cap * gross / total ELSE gross END AS floor_cents,
           CASE WHEN total > daily_cap THEN daily_cap * gross % total ELSE 0 END AS remainder
    FROM gross_by_project
),
charges AS (
    SELECT project_id, account_id, day, gross,
           floor_cents + (ROW_NUMBER() OVER (
               PARTITION BY account_id, day ORDER BY remainder DESC, project_id
           ) <= MIN(total, daily_cap) - SUM(floor_cents) OVER (
               PARTITION BY account_id, day
           )) AS charge
    FROM shares
),
ordered_charges AS (
    SELECT *, SUM(charge) OVER (
        PARTITION BY account_id, day ORDER BY project_id
        ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
    ) - charge AS prior
    FROM charges
),
grants AS (
    SELECT account_id, day, SUM(cents) AS issued
    FROM credits
    GROUP BY account_id, day
),
daily AS (
    SELECT c.account_id, c.day, SUM(c.charge) AS cost, COALESCE(g.issued, 0) AS issued
    FROM charges AS c
    LEFT JOIN grants AS g ON g.account_id = c.account_id AND g.day = c.day
    GROUP BY c.account_id, c.day, g.issued
),
-- Opening balances by age. Spend oldest first, then discard its remainder.
wallet(account_id, day, oldest, previous, fresh, cost) AS (
    SELECT account_id, 0, 0, 0, issued, cost FROM daily WHERE day = 0
    UNION ALL
    SELECT d.account_id, d.day,
           MAX(0, w.previous - MAX(0, w.cost - w.oldest)),
           MAX(0, w.fresh - MAX(0, w.cost - w.oldest - w.previous)),
           d.issued, d.cost
    FROM wallet AS w
    JOIN daily AS d ON d.account_id = w.account_id AND d.day = w.day + 1
),
paid AS (
    SELECT c.project_id, c.gross, c.charge,
           MIN(c.charge, MAX(0, w.oldest + w.previous + w.fresh - c.prior)) AS spent
    FROM ordered_charges AS c
    JOIN wallet AS w ON w.account_id = c.account_id AND w.day = c.day
    WHERE c.day >= :first_day
)
SELECT project_id, SUM(gross) AS gross_cents, SUM(gross - charge) AS waived_cents,
       SUM(spent) AS credit_cents, SUM(charge - spent) AS due_cents
FROM paid
GROUP BY project_id
ORDER BY project_id;
