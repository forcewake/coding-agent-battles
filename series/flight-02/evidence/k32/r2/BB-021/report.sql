WITH RECURSIVE days(d) AS (
    VALUES (0),(1),(2),(3),(4),(5),(6),(7),(8),(9),(10),(11),(12),(13),(14),(15),
           (16),(17),(18),(19),(20),(21),(22),(23),(24),(25),(26),(27),(28),(29),(30),(31)
),
latest_jobs AS (
    SELECT project_id, start_s, end_s, cents_per_hour
    FROM (
        SELECT project_id, start_s, end_s, cents_per_hour, voided,
               ROW_NUMBER() OVER (PARTITION BY job_id ORDER BY batch DESC, revision DESC) AS rn
        FROM jobs
        WHERE batch <= :as_of
    )
    WHERE rn = 1 AND voided = 0
),
job_sums AS (
    SELECT j.project_id, d.d AS day,
           SUM((MIN(COALESCE(j.end_s, (d.d + 1) * 86400), (d.d + 1) * 86400) - MAX(j.start_s, d.d * 86400)) * j.cents_per_hour) AS amount
    FROM latest_jobs j
    JOIN days d ON j.start_s < (d.d + 1) * 86400
               AND COALESCE(j.end_s, (d.d + 1) * 86400) > d.d * 86400
    WHERE d.d < :end_day
    GROUP BY j.project_id, d.d
),
daily AS (
    SELECT p.project_id, p.account_id, d.d AS day, a.daily_cap,
           (COALESCE(js.amount, 0) + 1800) / 3600 AS gross
    FROM projects p
    JOIN accounts a ON a.account_id = p.account_id
    CROSS JOIN days d
    LEFT JOIN job_sums js ON js.project_id = p.project_id AND js.day = d.d
    WHERE d.d < :end_day
),
alloc AS (
    SELECT d.*, SUM(gross) OVER (PARTITION BY account_id, day) AS acct_gross
    FROM daily d
),
alloc2 AS (
    SELECT a.*,
           CASE WHEN acct_gross > daily_cap THEN (daily_cap * gross) / acct_gross ELSE gross END AS base_charge,
           CASE WHEN acct_gross > daily_cap THEN (daily_cap * gross) % acct_gross ELSE 0 END AS frac_rem
    FROM alloc a
),
alloc3 AS (
    SELECT b.*, SUM(base_charge) OVER (PARTITION BY account_id, day) AS sum_base
    FROM alloc2 b
),
alloc4 AS (
    SELECT c.*, ROW_NUMBER() OVER (PARTITION BY account_id, day ORDER BY frac_rem DESC, project_id ASC) AS rn
    FROM alloc3 c
),
charges AS (
    SELECT project_id, account_id, day, gross,
           base_charge + CASE WHEN acct_gross > daily_cap AND rn <= daily_cap - sum_base THEN 1 ELSE 0 END AS charge
    FROM alloc4
),
grant_sums AS (
    SELECT account_id, day, SUM(cents) AS cents
    FROM credits
    GROUP BY account_id, day
),
steps AS (
    SELECT account_id, day, project_id, charge,
           ROW_NUMBER() OVER (PARTITION BY account_id ORDER BY day, project_id) AS seq
    FROM charges
),
sim(account_id, seq, day, project_id, b0, b1, b2, credit_used, due) AS (
    SELECT s.account_id, s.seq, s.day, s.project_id,
           0, 0,
           MAX(COALESCE(g.cents, 0) - s.charge, 0),
           MIN(COALESCE(g.cents, 0), s.charge),
           MAX(s.charge - COALESCE(g.cents, 0), 0)
    FROM steps s
    LEFT JOIN grant_sums g ON g.account_id = s.account_id AND g.day = 0
    WHERE s.seq = 1
    UNION ALL
    SELECT s.account_id, s.seq, s.day, s.project_id,
           MAX((CASE WHEN s.day = r.day THEN r.b0 ELSE r.b1 END) - s.charge, 0),
           MAX((CASE WHEN s.day = r.day THEN r.b1 ELSE r.b2 END) - MAX(s.charge - (CASE WHEN s.day = r.day THEN r.b0 ELSE r.b1 END), 0), 0),
           MAX((CASE WHEN s.day = r.day THEN r.b2 ELSE COALESCE(g.cents, 0) END)
               - MAX(MAX(s.charge - (CASE WHEN s.day = r.day THEN r.b0 ELSE r.b1 END), 0)
                     - (CASE WHEN s.day = r.day THEN r.b1 ELSE r.b2 END), 0), 0),
           s.charge - MAX(MAX(MAX(s.charge - (CASE WHEN s.day = r.day THEN r.b0 ELSE r.b1 END), 0)
                                - (CASE WHEN s.day = r.day THEN r.b1 ELSE r.b2 END), 0)
                            - (CASE WHEN s.day = r.day THEN r.b2 ELSE COALESCE(g.cents, 0) END), 0),
           MAX(MAX(MAX(s.charge - (CASE WHEN s.day = r.day THEN r.b0 ELSE r.b1 END), 0)
                     - (CASE WHEN s.day = r.day THEN r.b1 ELSE r.b2 END), 0)
                 - (CASE WHEN s.day = r.day THEN r.b2 ELSE COALESCE(g.cents, 0) END), 0)
    FROM sim r
    JOIN steps s ON s.account_id = r.account_id AND s.seq = r.seq + 1
    LEFT JOIN grant_sums g ON g.account_id = s.account_id AND g.day = s.day
)
SELECT s.project_id,
       SUM(c.gross) AS gross_cents,
       SUM(c.gross - c.charge) AS waived_cents,
       SUM(s.credit_used) AS credit_cents,
       SUM(s.due) AS due_cents
FROM sim s
JOIN charges c ON c.project_id = s.project_id AND c.day = s.day
WHERE s.day >= :first_day AND s.day < :end_day
GROUP BY s.project_id
ORDER BY s.project_id;
