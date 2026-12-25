WITH RECURSIVE
days(day) AS (
    SELECT 0
    UNION ALL
    SELECT day + 1 FROM days WHERE day + 1 < :end_day
),
ranked AS (
    SELECT jobs.*,
           ROW_NUMBER() OVER (PARTITION BY job_id ORDER BY batch DESC, revision DESC) AS n
    FROM jobs
    WHERE batch <= :as_of
),
live AS (
    SELECT project_id, start_s, COALESCE(end_s, :end_day * 86400) AS end_s, cents_per_hour
    FROM ranked
    WHERE n = 1 AND voided = 0
),
-- One cell per project and day; zero rows keep inactive projects without an outer join.
cells AS (
    SELECT project_id, day, SUM(raw) AS raw
    FROM (
        SELECT projects.project_id, days.day, 0 AS raw
        FROM projects CROSS JOIN days
        UNION ALL
        SELECT l.project_id, d.day,
               (MIN(l.end_s, (d.day + 1) * 86400) - MAX(l.start_s, d.day * 86400))
               * l.cents_per_hour
        FROM live AS l
        JOIN days AS d ON l.start_s < (d.day + 1) * 86400 AND l.end_s > d.day * 86400
    )
    GROUP BY project_id, day
),
grid AS (
    SELECT c.project_id, p.account_id, c.day, (c.raw + 1800) / 3600 AS gross, a.daily_cap AS cap
    FROM cells AS c
    JOIN projects AS p ON p.project_id = c.project_id
    JOIN accounts AS a ON a.account_id = p.account_id
),
totals AS (
    SELECT grid.*, SUM(gross) OVER (PARTITION BY account_id, day) AS total
    FROM grid
),
floors AS (
    SELECT project_id, account_id, day, gross, cap, total,
           CASE WHEN total > cap THEN cap * gross / total ELSE gross END AS share,
           CASE WHEN total > cap THEN (cap * gross) % total ELSE 0 END AS remainder
    FROM totals
),
ordered AS (
    SELECT floors.*,
           SUM(share) OVER (PARTITION BY account_id, day) AS shared,
           ROW_NUMBER() OVER (PARTITION BY account_id, day
                              ORDER BY remainder DESC, project_id) AS place
    FROM floors
),
charged AS (
    SELECT project_id, account_id, day, gross,
           share + CASE WHEN total > cap AND place <= cap - shared THEN 1 ELSE 0 END AS charge
    FROM ordered
),
billed AS (
    SELECT charged.*,
           SUM(charge) OVER (PARTITION BY account_id, day ORDER BY project_id
                             ROWS UNBOUNDED PRECEDING) - charge AS earlier
    FROM charged
),
account_days AS (
    SELECT account_id, day, SUM(charge) AS charge, SUM(granted) AS granted
    FROM (
        SELECT account_id, day, charge, 0 AS granted FROM billed
        UNION ALL
        SELECT account_id, day, 0, cents FROM credits
    )
    GROUP BY account_id, day
    LIMIT -1
),
-- left1 and left2 are what remains of yesterday's and the previous day's grants
-- as seen by the next day.
ledger(account_id, day, left1, left2, spent) AS (
    SELECT account_id, -1, 0, 0, 0 FROM accounts
    UNION ALL
    SELECT l.account_id, a.day,
           a.granted - MIN(a.granted, MAX(a.charge - l.left2 - l.left1, 0)),
           l.left1 - MIN(l.left1, MAX(a.charge - l.left2, 0)),
           MIN(a.charge, l.left2 + l.left1 + a.granted)
    FROM ledger AS l
    CROSS JOIN account_days AS a ON a.account_id = l.account_id AND a.day = l.day + 1
),
merged AS (
    SELECT account_id, day, project_id, gross, charge, earlier, 0 AS spent FROM billed
    UNION ALL
    SELECT account_id, day, NULL, 0, 0, 0, spent FROM ledger
),
pooled AS (
    SELECT merged.*, SUM(spent) OVER (PARTITION BY account_id, day) AS pool
    FROM merged
),
paid AS (
    SELECT project_id, day, gross, charge, MAX(0, MIN(charge, pool - earlier)) AS credit
    FROM pooled
    WHERE project_id IS NOT NULL
)
SELECT project_id,
       SUM(CASE WHEN day >= :first_day THEN gross ELSE 0 END) AS gross_cents,
       SUM(CASE WHEN day >= :first_day THEN gross - charge ELSE 0 END) AS waived_cents,
       SUM(CASE WHEN day >= :first_day THEN credit ELSE 0 END) AS credit_cents,
       SUM(CASE WHEN day >= :first_day THEN charge - credit ELSE 0 END) AS due_cents
FROM paid
GROUP BY project_id
ORDER BY project_id
