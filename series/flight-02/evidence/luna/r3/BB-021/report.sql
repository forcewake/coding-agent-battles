WITH RECURSIVE
latest AS (
  SELECT job_id, project_id, start_s, end_s, cents_per_hour, voided,
         ROW_NUMBER() OVER (PARTITION BY job_id ORDER BY batch DESC, revision DESC) AS rn
  FROM jobs WHERE batch <= :as_of
),
days(day) AS (
  SELECT 0 UNION ALL SELECT day + 1 FROM days WHERE day + 1 < :end_day
),
segments AS (
  SELECT j.project_id, d.day,
         (MIN(COALESCE(j.end_s, :end_day * 86400), (d.day + 1) * 86400)
          - MAX(j.start_s, d.day * 86400)) * j.cents_per_hour AS units
  FROM days d JOIN latest j ON j.rn = 1 AND j.voided = 0
       AND j.start_s < (d.day + 1) * 86400
       AND COALESCE(j.end_s, :end_day * 86400) > d.day * 86400
  GROUP BY j.project_id, d.day, j.job_id
),
gross AS (
  SELECT p.project_id, p.account_id, d.day,
         COALESCE((SELECT (SUM(s.units) + 1800) / 3600 FROM segments s
                   WHERE s.project_id = p.project_id AND s.day = d.day), 0) AS gross
  FROM projects p CROSS JOIN days d
),
account_totals AS (
  SELECT g.account_id, g.day, SUM(g.gross) AS total, a.daily_cap AS cap
  FROM gross g JOIN accounts a USING (account_id)
  GROUP BY g.account_id, g.day
),
alloc_seed AS (
  SELECT g.project_id, g.account_id, g.day, g.gross, t.total, t.cap,
         30 AS bit, 0 AS q, 0 AS rem
  FROM gross g JOIN account_totals t USING (account_id, day)
  WHERE t.total > t.cap AND t.total > 0
),
alloc_walk(project_id, account_id, day, gross, total, cap, bit, q, rem) AS (
  SELECT * FROM alloc_seed
  UNION ALL
  SELECT project_id, account_id, day, gross, total, cap, bit - 1,
         q * 2 + ((rem * 2 + ((cap >> bit) & 1) * gross) / total),
         (rem * 2 + ((cap >> bit) & 1) * gross) % total
  FROM alloc_walk WHERE bit >= 0
),
alloc_floor AS (
  SELECT project_id, account_id, day, q AS floor_charge, rem AS remainder
  FROM alloc_walk WHERE bit = -1
),
ranked_alloc AS (
  SELECT f.*, t.cap - SUM(f.floor_charge) OVER (PARTITION BY f.account_id, f.day) AS extras,
         ROW_NUMBER() OVER (PARTITION BY f.account_id, f.day ORDER BY f.remainder DESC, f.project_id) AS rn
  FROM alloc_floor f JOIN account_totals t USING (account_id, day)
),
charges AS (
  SELECT g.project_id, g.account_id, g.day, g.gross,
         CASE WHEN t.total > t.cap THEN r.floor_charge + CASE WHEN r.rn <= r.extras THEN 1 ELSE 0 END
              ELSE g.gross END AS charge
  FROM gross g JOIN account_totals t USING (account_id, day)
  LEFT JOIN ranked_alloc r USING (project_id, account_id, day)
),
project_order AS (
  SELECT c.*, COALESCE(SUM(charge) OVER (PARTITION BY account_id, day ORDER BY project_id
             ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING), 0) AS prior_charge
  FROM charges c
),
daily_charge AS (
  SELECT a.account_id, d.day, COALESCE(SUM(c.charge), 0) AS total_charge
  FROM accounts a CROSS JOIN days d LEFT JOIN charges c
    ON c.account_id = a.account_id AND c.day = d.day
  GROUP BY a.account_id, d.day
),
credit_days AS (
  SELECT account_id, day, SUM(cents) AS grant_cents FROM credits
  WHERE day < :end_day GROUP BY account_id, day
),
credit_seed AS (
  SELECT a.account_id, 0 AS day, 0 AS age2, 0 AS age1, 0 AS fresh FROM accounts a
),
credit_flow(account_id, day, age2, age1, fresh) AS (
  SELECT * FROM credit_seed
  UNION ALL
  SELECT f.account_id, f.day + 1,
         MAX(0, f.age1 - MAX(0, MIN(f.age2 + f.age1 + f.fresh + COALESCE(cd.grant_cents,0), dc.total_charge) - f.age2)),
         MAX(0, f.fresh + COALESCE(cd.grant_cents,0) - MAX(0, MIN(f.age2 + f.age1 + f.fresh + COALESCE(cd.grant_cents,0), dc.total_charge) - f.age2 - f.age1)),
         0
  FROM credit_flow f JOIN daily_charge dc ON dc.account_id = f.account_id AND dc.day = f.day
  LEFT JOIN credit_days cd ON cd.account_id = f.account_id AND cd.day = f.day
  WHERE f.day + 1 < :end_day
),
account_credit AS (
  SELECT f.account_id, f.day,
         f.age2 + f.age1 + f.fresh + COALESCE(cd.grant_cents,0) AS available
  FROM credit_flow f LEFT JOIN credit_days cd ON cd.account_id = f.account_id AND cd.day = f.day
),
spent AS (
  SELECT po.project_id, po.day, po.gross, po.charge,
         MIN(po.charge, MAX(0, ac.available - po.prior_charge)) AS credit
  FROM project_order po JOIN account_credit ac USING (account_id, day)
)
SELECT p.project_id,
       COALESCE(SUM(CASE WHEN s.day >= :first_day THEN s.gross ELSE 0 END), 0) AS gross_cents,
       COALESCE(SUM(CASE WHEN s.day >= :first_day THEN s.gross - s.charge ELSE 0 END), 0) AS waived_cents,
       COALESCE(SUM(CASE WHEN s.day >= :first_day THEN s.credit ELSE 0 END), 0) AS credit_cents,
       COALESCE(SUM(CASE WHEN s.day >= :first_day THEN s.charge - s.credit ELSE 0 END), 0) AS due_cents
FROM projects p LEFT JOIN spent s USING (project_id)
GROUP BY p.project_id ORDER BY p.project_id;
