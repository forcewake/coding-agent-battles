WITH RECURSIVE
days(d) AS (
    SELECT 0
    UNION ALL
    SELECT d + 1 FROM days WHERE d + 1 < :end_day
),
ranked AS (
    SELECT project_id, start_s, end_s, cents_per_hour, voided,
           ROW_NUMBER() OVER (PARTITION BY job_id ORDER BY batch DESC, revision DESC) AS rn
    FROM jobs
    WHERE batch <= :as_of
),
live AS (
    SELECT project_id, start_s, COALESCE(end_s, :end_day * 86400) AS end_s, cents_per_hour
    FROM ranked
    WHERE rn = 1 AND voided = 0
),
gross AS (
    SELECT p.account_id, l.project_id, days.d,
           (SUM((MIN(l.end_s, (days.d + 1) * 86400) - MAX(l.start_s, days.d * 86400))
                * l.cents_per_hour) + 1800) / 3600 AS g
    FROM days
    JOIN live AS l ON l.start_s < (days.d + 1) * 86400 AND l.end_s > days.d * 86400
    JOIN projects AS p ON p.project_id = l.project_id
    GROUP BY p.account_id, l.project_id, days.d
),
shares AS (
    SELECT x.account_id, x.project_id, x.d, x.g, x.total, a.daily_cap,
           CASE WHEN x.total > a.daily_cap THEN a.daily_cap * x.g / x.total ELSE x.g END AS base,
           CASE WHEN x.total > a.daily_cap THEN a.daily_cap * x.g % x.total ELSE 0 END AS rem
    FROM (
        SELECT account_id, project_id, d, g,
               SUM(g) OVER (PARTITION BY account_id, d) AS total
        FROM gross
    ) AS x
    JOIN accounts AS a ON a.account_id = x.account_id
),
ordered AS (
    SELECT account_id, project_id, d, g, total, daily_cap, base,
           ROW_NUMBER() OVER (PARTITION BY account_id, d ORDER BY rem DESC, project_id) AS pos,
           SUM(base) OVER (PARTITION BY account_id, d) AS base_total
    FROM shares
),
charges AS (
    SELECT account_id, project_id, d, g,
           base + CASE WHEN total > daily_cap AND pos <= daily_cap - base_total THEN 1 ELSE 0 END AS c
    FROM ordered
),
running AS (
    SELECT account_id, project_id, d, g, c,
           SUM(c) OVER (PARTITION BY account_id, d ORDER BY project_id) AS upto
    FROM charges
),
account_day AS (
    SELECT account_id, d, SUM(charge) AS charge, SUM(granted) AS granted
    FROM (
        SELECT a.account_id, days.d, 0 AS charge, 0 AS granted
        FROM accounts AS a CROSS JOIN days
        UNION ALL
        SELECT account_id, d, c, 0 FROM charges
        UNION ALL
        SELECT account_id, day, 0, cents FROM credits WHERE day < :end_day
    )
    GROUP BY account_id, d
    LIMIT -1 OFFSET 0
),
wallet(account_id, d, b2, b1, b0, charge) AS (
    SELECT account_id, d, 0, 0, granted, charge FROM account_day WHERE d = 0
    UNION ALL
    SELECT w.account_id, n.d,
           w.b1 - MIN(w.b1, MAX(w.charge - w.b2, 0)),
           w.b0 - MIN(w.b0, MAX(w.charge - w.b2 - w.b1, 0)),
           n.granted, n.charge
    FROM wallet AS w
    JOIN account_day AS n ON n.account_id = w.account_id AND n.d = w.d + 1
),
paid AS (
    SELECT r.project_id, r.d, r.g, r.c,
           MIN(r.upto, w.b2 + w.b1 + w.b0) - MIN(r.upto - r.c, w.b2 + w.b1 + w.b0) AS used
    FROM running AS r
    JOIN wallet AS w ON w.account_id = r.account_id AND w.d = r.d
),
report AS (
    SELECT project_id, SUM(g) AS gross, SUM(g - c) AS waived,
           SUM(used) AS credit, SUM(c - used) AS due
    FROM paid
    WHERE d >= :first_day
    GROUP BY project_id
)
SELECT p.project_id,
       COALESCE(r.gross, 0) AS gross_cents,
       COALESCE(r.waived, 0) AS waived_cents,
       COALESCE(r.credit, 0) AS credit_cents,
       COALESCE(r.due, 0) AS due_cents
FROM projects AS p
LEFT JOIN report AS r ON r.project_id = p.project_id
ORDER BY p.project_id;
