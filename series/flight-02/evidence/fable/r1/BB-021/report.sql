-- Day-by-day invoice: latest job snapshots, daily cap allocation, FIFO credits.
WITH RECURSIVE
days(day) AS (
    SELECT 0 WHERE :end_day > 0
    UNION ALL
    SELECT day + 1 FROM days WHERE day + 1 < :end_day
),
latest AS (
    SELECT j.project_id AS project_id,
           j.start_s AS start_s,
           MIN(COALESCE(j.end_s, :end_day * 86400), :end_day * 86400) AS end_s,
           j.cents_per_hour AS rate
    FROM jobs AS j
    WHERE j.batch <= :as_of
      AND j.voided = 0
      AND NOT EXISTS (
          SELECT 1 FROM jobs AS k
          WHERE k.job_id = j.job_id
            AND k.batch <= :as_of
            AND (k.batch > j.batch
                 OR (k.batch = j.batch AND k.revision > j.revision))
      )
),
pieces AS (
    SELECT l.project_id AS project_id,
           d.day AS day,
           (MIN(l.end_s, (d.day + 1) * 86400)
            - MAX(l.start_s, d.day * 86400)) * l.rate AS amt
    FROM latest AS l
    JOIN days AS d
      ON d.day >= l.start_s / 86400 AND d.day * 86400 < l.end_s
    WHERE l.end_s > l.start_s
),
pg AS (
    SELECT p.account_id AS account_id,
           x.project_id AS project_id,
           x.day AS day,
           (SUM(x.amt) + 1800) / 3600 AS gross
    FROM pieces AS x
    JOIN projects AS p ON p.project_id = x.project_id
    GROUP BY x.project_id, x.day
),
ag AS (
    SELECT g.account_id AS account_id,
           g.project_id AS project_id,
           g.day AS day,
           g.gross AS gross,
           a.daily_cap AS cap,
           SUM(g.gross) OVER (PARTITION BY g.account_id, g.day) AS total
    FROM pg AS g
    JOIN accounts AS a ON a.account_id = g.account_id
),
fl AS (
    SELECT account_id, project_id, day, gross, cap, total,
           CASE WHEN total > cap THEN (cap * gross) / total ELSE gross END AS base,
           CASE WHEN total > cap THEN (cap * gross) % total ELSE 0 END AS rem
    FROM ag
),
rk AS (
    SELECT account_id, project_id, day, gross, cap, total, base,
           ROW_NUMBER() OVER (PARTITION BY account_id, day
                              ORDER BY rem DESC, project_id) AS rn,
           SUM(base) OVER (PARTITION BY account_id, day) AS given
    FROM fl
),
ch AS (
    SELECT account_id, project_id, day, gross,
           CASE WHEN total > cap
                THEN base + (CASE WHEN rn <= cap - given THEN 1 ELSE 0 END)
                ELSE gross END AS charge
    FROM rk
),
cum AS (
    SELECT account_id, project_id, day, gross, charge,
           COALESCE(SUM(charge) OVER (
               PARTITION BY account_id, day ORDER BY project_id
               ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING), 0) AS prior
    FROM ch
),
ad AS (
    SELECT account_id, day, SUM(c) AS c, SUM(g) AS g
    FROM (
        SELECT a.account_id AS account_id, d.day AS day, 0 AS c, 0 AS g
        FROM accounts AS a CROSS JOIN days AS d
        UNION ALL
        SELECT account_id, day, charge, 0 FROM cum
        UNION ALL
        SELECT account_id, day, 0, cents FROM credits
        WHERE day >= 0 AND day < :end_day
    )
    GROUP BY account_id, day
),
-- x1: credit left from yesterday's grants, x0: from today's grants.
sim(account_id, day, x1, x0, used) AS (
    SELECT account_id, -1, 0, 0, 0 FROM accounts
    UNION ALL
    SELECT s.account_id,
           t.day,
           s.x0 - MIN(s.x0, MAX(t.c - s.x1, 0)),
           t.g - MIN(t.g, MAX(t.c - s.x1 - s.x0, 0)),
           MIN(t.c, s.x1 + s.x0 + t.g)
    FROM sim AS s
    CROSS JOIN ad AS t
      ON t.account_id = s.account_id AND t.day = s.day + 1
),
res AS (
    SELECT r.project_id AS project_id,
           r.gross AS gross,
           r.charge AS charge,
           MAX(0, MIN(r.charge, s.used - r.prior)) AS credit
    FROM cum AS r
    JOIN sim AS s ON s.account_id = r.account_id AND s.day = r.day
    WHERE r.day >= :first_day
)
SELECT p.project_id AS project_id,
       COALESCE(SUM(r.gross), 0) AS gross_cents,
       COALESCE(SUM(r.gross - r.charge), 0) AS waived_cents,
       COALESCE(SUM(r.credit), 0) AS credit_cents,
       COALESCE(SUM(r.charge - r.credit), 0) AS due_cents
FROM projects AS p
LEFT JOIN res AS r ON r.project_id = p.project_id
GROUP BY p.project_id
ORDER BY p.project_id;
