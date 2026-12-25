-- Day-by-day statement: latest job snapshots -> daily gross -> capped charge -> credit / due.
WITH RECURSIVE
days(day) AS (
    SELECT 0
    UNION ALL
    SELECT day + 1 FROM days WHERE day + 1 < :end_day
),
-- Newest (batch, revision) per job among batches up to :as_of.
latest AS (
    SELECT project_id, start_s, COALESCE(end_s, 2764800) AS end_s, cents_per_hour, voided,
           ROW_NUMBER() OVER (PARTITION BY job_id ORDER BY batch DESC, revision DESC) AS rn
    FROM jobs
    WHERE batch <= :as_of
),
-- Gross per project and day, rounded half up.
usage AS (
    SELECT l.project_id AS project_id, d.day AS day,
           (SUM((MIN(l.end_s, (d.day + 1) * 86400) - MAX(l.start_s, d.day * 86400))
                * l.cents_per_hour) + 1800) / 3600 AS gross
    FROM latest AS l
    JOIN days AS d ON l.start_s < (d.day + 1) * 86400 AND l.end_s > d.day * 86400
    WHERE l.rn = 1 AND l.voided = 0
    GROUP BY l.project_id, d.day
),
pg AS (
    SELECT u.project_id AS project_id, p.account_id AS account_id, u.day AS day,
           u.gross AS gross, a.daily_cap AS cap,
           SUM(u.gross) OVER (PARTITION BY p.account_id, u.day) AS ag
    FROM usage AS u
    JOIN projects AS p ON p.project_id = u.project_id
    JOIN accounts AS a ON a.account_id = p.account_id
),
alloc AS (
    SELECT project_id, account_id, day, gross, cap, ag,
           CASE WHEN ag > cap THEN (cap * gross) / ag ELSE gross END AS base,
           CASE WHEN ag > cap THEN (cap * gross) % ag ELSE 0 END AS rem
    FROM pg
),
ranked AS (
    SELECT project_id, account_id, day, gross, cap, ag, base,
           SUM(base) OVER (PARTITION BY account_id, day) AS sb,
           ROW_NUMBER() OVER (PARTITION BY account_id, day ORDER BY rem DESC, project_id) AS rn
    FROM alloc
),
charged AS (
    SELECT project_id, account_id, day, gross,
           base + (CASE WHEN ag > cap AND rn <= cap - sb THEN 1 ELSE 0 END) AS charge
    FROM ranked
),
-- "before" is what lower project ids of the same account were charged that day.
pref AS (
    SELECT project_id, account_id, day, gross, charge,
           SUM(charge) OVER (PARTITION BY account_id, day ORDER BY project_id) - charge AS before
    FROM charged
),
ac AS (
    SELECT account_id, day, SUM(charge) AS charge FROM pref GROUP BY account_id, day
),
gr AS (
    SELECT account_id, day, SUM(cents) AS cents FROM credits GROUP BY account_id, day
),
-- Credit balance walk. After a day: x = unused cents of the previous day's grants,
-- y = unused cents of that day's grants, used = credit spent that day.
bal(account_id, day, x, y, used) AS (
    SELECT account_id, -1, 0, 0, 0 FROM accounts
    UNION ALL
    SELECT b.account_id, b.day + 1,
           b.y - MIN(b.y, MAX(COALESCE(c.charge, 0) - b.x, 0)),
           COALESCE(g.cents, 0)
               - MIN(COALESCE(g.cents, 0), MAX(COALESCE(c.charge, 0) - b.x - b.y, 0)),
           MIN(COALESCE(c.charge, 0), b.x + b.y + COALESCE(g.cents, 0))
    FROM bal AS b
    LEFT JOIN ac AS c ON c.account_id = b.account_id AND c.day = b.day + 1
    LEFT JOIN gr AS g ON g.account_id = b.account_id AND g.day = b.day + 1
    WHERE b.day + 1 < :end_day
),
tagged AS (
    SELECT account_id, day, project_id, gross, charge, before, NULL AS used
    FROM pref WHERE day >= :first_day
    UNION ALL
    SELECT account_id, day, NULL, 0, 0, 0, used
    FROM bal WHERE day >= :first_day
),
spread AS (
    SELECT project_id, gross, charge, before,
           MAX(used) OVER (PARTITION BY account_id, day) AS used
    FROM tagged
),
fin AS (
    SELECT project_id,
           SUM(gross) AS gross,
           SUM(gross - charge) AS waived,
           SUM(MAX(0, MIN(charge, used - before))) AS credit,
           SUM(charge - MAX(0, MIN(charge, used - before))) AS due
    FROM spread
    WHERE project_id IS NOT NULL
    GROUP BY project_id
)
SELECT p.project_id AS project_id,
       COALESCE(f.gross, 0) AS gross_cents,
       COALESCE(f.waived, 0) AS waived_cents,
       COALESCE(f.credit, 0) AS credit_cents,
       COALESCE(f.due, 0) AS due_cents
FROM projects AS p
LEFT JOIN fin AS f ON f.project_id = p.project_id
ORDER BY p.project_id;
