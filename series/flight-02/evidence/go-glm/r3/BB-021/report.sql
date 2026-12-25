-- Daily invoice reconciliation: retained jobs, capped allocation, expiring credits.
WITH RECURSIVE
retained AS (
  SELECT job_id, project_id, start_s, end_s, cents_per_hour
  FROM (
    SELECT job_id, project_id, start_s, end_s, cents_per_hour, voided,
           ROW_NUMBER() OVER (PARTITION BY job_id ORDER BY batch DESC, revision DESC) AS rn
    FROM jobs WHERE batch <= :as_of
  ) WHERE rn = 1 AND voided = 0
),
days AS (
  SELECT 0 AS d UNION ALL SELECT d + 1 FROM days WHERE d + 1 < :end_day
),
job_day AS (
  SELECT r.project_id AS project_id, dd.d AS d,
         (MIN(COALESCE(r.end_s, 2764800), 86400 * (dd.d + 1))
          - MAX(r.start_s, 86400 * dd.d)) * r.cents_per_hour AS w
  FROM retained r JOIN days dd
    ON r.start_s < 86400 * (dd.d + 1)
   AND COALESCE(r.end_s, 2764800) > 86400 * dd.d
),
gross_raw AS (
  SELECT project_id, d, (SUM(w) + 1800) / 3600 AS gross_cents
  FROM job_day GROUP BY project_id, d
),
gross AS (SELECT * FROM gross_raw WHERE gross_cents > 0),
acct_day AS (
  SELECT p.account_id AS aid, g.d AS d, SUM(g.gross_cents) AS agross
  FROM gross g JOIN projects p ON p.project_id = g.project_id
  GROUP BY p.account_id, g.d
),
base_alloc AS (
  SELECT g.project_id AS project_id, p.account_id AS aid, g.d AS d,
         g.gross_cents AS pg,
         (ac.daily_cap * g.gross_cents) / a.agross AS base,
         (ac.daily_cap * g.gross_cents) % a.agross AS frac
  FROM gross g
  JOIN projects p ON p.project_id = g.project_id
  JOIN acct_day a ON a.aid = p.account_id AND a.d = g.d
  JOIN accounts ac ON ac.account_id = p.account_id
  WHERE a.agross > ac.daily_cap
),
rem AS (
  SELECT b.aid AS aid, b.d AS d, ac.daily_cap - SUM(b.base) AS r
  FROM base_alloc b JOIN accounts ac ON ac.account_id = b.aid
  GROUP BY b.aid, b.d, ac.daily_cap
),
charge AS (
  SELECT g.project_id AS project_id, g.d AS d,
         g.gross_cents AS gross, g.gross_cents AS charge
  FROM gross g
  JOIN projects p ON p.project_id = g.project_id
  JOIN acct_day a ON a.aid = p.account_id AND a.d = g.d
  JOIN accounts ac ON ac.account_id = p.account_id
  WHERE a.agross <= ac.daily_cap
  UNION ALL
  SELECT b.project_id, b.d, b.pg,
         b.base + (ROW_NUMBER() OVER (PARTITION BY b.aid, b.d
                                      ORDER BY b.frac DESC, b.project_id) <= rm.r)
  FROM base_alloc b JOIN rem rm ON rm.aid = b.aid AND rm.d = b.d
),
day_charge AS (
  SELECT p.account_id AS aid, c.d AS d, SUM(c.charge) AS total
  FROM charge c JOIN projects p ON p.project_id = c.project_id
  GROUP BY p.account_id, c.d
),
day_grant AS (
  SELECT account_id AS aid, day AS d, SUM(cents) AS g
  FROM credits GROUP BY account_id, day
),
day_info AS (
  SELECT a.account_id AS aid, dd.d AS d,
         COALESCE(dc.total, 0) AS chg, COALESCE(dg.g, 0) AS grt
  FROM accounts a
  CROSS JOIN days dd
  LEFT JOIN day_charge dc ON dc.aid = a.account_id AND dc.d = dd.d
  LEFT JOIN day_grant dg ON dg.aid = a.account_id AND dg.d = dd.d
),
walk AS (
  SELECT di.aid AS aid, di.d AS d, 0 AS r0, 0 AS r1, di.grt AS r2
  FROM day_info di WHERE di.d = 0
  UNION ALL
  SELECT w.aid, w.d + 1,
         w.r1 - MIN(w.r1, MAX(MIN(w.r0 + w.r1 + w.r2, di.chg) - w.r0, 0)),
         w.r2 - MIN(w.r2, MAX(MIN(w.r0 + w.r1 + w.r2, di.chg) - w.r0 - w.r1, 0)),
         di2.grt
  FROM walk w
  JOIN day_info di ON di.aid = w.aid AND di.d = w.d
  JOIN day_info di2 ON di2.aid = w.aid AND di2.d = w.d + 1
  WHERE w.d + 1 < :end_day
),
charge_seq AS (
  SELECT c.project_id AS project_id, c.d AS d, c.gross AS gross, c.charge AS charge,
         p.account_id AS aid,
         COALESCE(SUM(c.charge) OVER (PARTITION BY p.account_id, c.d
                 ORDER BY c.project_id
                 ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING), 0) AS prefix
  FROM charge c JOIN projects p ON p.project_id = c.project_id
),
paid AS (
  SELECT cs.project_id AS project_id, cs.d AS d, cs.gross AS gross, cs.charge AS charge,
         MIN(cs.charge, MAX(w.r0 + w.r1 + w.r2 - cs.prefix, 0)) AS credit
  FROM charge_seq cs JOIN walk w ON w.aid = cs.aid AND w.d = cs.d
)
SELECT p.project_id,
       COALESCE(SUM(t.gross), 0) AS gross_cents,
       COALESCE(SUM(t.gross - t.charge), 0) AS waived_cents,
       COALESCE(SUM(t.credit), 0) AS credit_cents,
       COALESCE(SUM(t.charge - t.credit), 0) AS due_cents
FROM projects p
LEFT JOIN paid t ON t.project_id = p.project_id AND t.d >= :first_day
GROUP BY p.project_id
ORDER BY p.project_id;
