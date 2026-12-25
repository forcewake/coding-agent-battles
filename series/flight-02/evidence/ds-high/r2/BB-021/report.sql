WITH RECURSIVE
days(d) AS (
    SELECT 0
    UNION ALL
    SELECT d + 1 FROM days WHERE d + 1 < :end_day
),
retained AS (
    SELECT job_id, project_id, start_s, end_s, cents_per_hour
    FROM (
        SELECT j.*,
               ROW_NUMBER() OVER (
                   PARTITION BY job_id
                   ORDER BY batch DESC, revision DESC
               ) AS rn
        FROM jobs AS j
        WHERE batch <= :as_of
    )
    WHERE rn = 1 AND voided = 0
),
job_day AS (
    SELECT r.project_id,
           days.d AS day,
           MIN(COALESCE(r.end_s, (days.d + 1) * 86400), (days.d + 1) * 86400)
             - MAX(r.start_s, days.d * 86400) AS sec,
           r.cents_per_hour AS rate
    FROM retained AS r
    CROSS JOIN days
    WHERE r.start_s < (days.d + 1) * 86400
      AND COALESCE(r.end_s, (days.d + 1) * 86400) > days.d * 86400
),
project_day_num AS (
    SELECT p.project_id,
           p.account_id,
           days.d AS day,
           COALESCE(SUM(jd.sec * jd.rate), 0) AS num
    FROM projects AS p
    CROSS JOIN days
    LEFT JOIN job_day AS jd
      ON jd.project_id = p.project_id AND jd.day = days.d
    GROUP BY p.project_id, p.account_id, days.d
),
project_day_gross AS (
    SELECT project_id,
           account_id,
           day,
           (num + 1800) / 3600 AS gross
    FROM project_day_num
),
account_day AS (
    SELECT account_id, day, SUM(gross) AS gross
    FROM project_day_gross
    GROUP BY account_id, day
),
alloc AS (
    SELECT pg.project_id,
           pg.account_id,
           pg.day,
           pg.gross,
           a.daily_cap,
           ad.gross AS account_gross,
           CASE WHEN ad.gross > a.daily_cap
                THEN (a.daily_cap * pg.gross) / ad.gross
                ELSE pg.gross END AS base,
           CASE WHEN ad.gross > a.daily_cap
                THEN (a.daily_cap * pg.gross) % ad.gross
                ELSE 0 END AS rem
    FROM project_day_gross AS pg
    JOIN accounts AS a ON a.account_id = pg.account_id
    JOIN account_day AS ad
      ON ad.account_id = pg.account_id AND ad.day = pg.day
),
alloc_rank AS (
    SELECT project_id,
           account_id,
           day,
           gross,
           daily_cap,
           account_gross,
           base,
           ROW_NUMBER() OVER (
               PARTITION BY account_id, day
               ORDER BY rem DESC, project_id ASC
           ) AS rn,
           SUM(base) OVER (PARTITION BY account_id, day) AS base_total
    FROM alloc
),
charged AS (
    SELECT project_id,
           account_id,
           day,
           gross,
           base + CASE WHEN account_gross > daily_cap
                        AND rn <= daily_cap - base_total
                       THEN 1 ELSE 0 END AS charge
    FROM alloc_rank
),
account_day_charge AS (
    SELECT account_id, day, SUM(charge) AS charge
    FROM charged
    GROUP BY account_id, day
),
grant_day AS (
    SELECT account_id, day, SUM(cents) AS cents
    FROM credits
    WHERE day < :end_day
    GROUP BY account_id, day
),
credit_state(account_id, day, carry1, carry2) AS (
    SELECT account_id, 0, 0, 0
    FROM accounts
    UNION ALL
    SELECT cs.account_id,
           cs.day + 1,
           cs.carry2 - MIN(
               cs.carry2,
               MAX(0, MIN(COALESCE(ch.charge, 0),
                           cs.carry1 + cs.carry2 + COALESCE(g.cents, 0))
                       - cs.carry1)
           ),
           COALESCE(g.cents, 0) - MIN(
               COALESCE(g.cents, 0),
               MAX(0, MIN(COALESCE(ch.charge, 0),
                           cs.carry1 + cs.carry2 + COALESCE(g.cents, 0))
                       - cs.carry1 - cs.carry2)
           )
    FROM credit_state AS cs
    LEFT JOIN account_day_charge AS ch
      ON ch.account_id = cs.account_id AND ch.day = cs.day
    LEFT JOIN grant_day AS g
      ON g.account_id = cs.account_id AND g.day = cs.day
    WHERE cs.day + 1 < :end_day
),
project_paid AS (
    SELECT project_id,
           account_id,
           day,
           gross,
           charge,
           MAX(0, MIN(charge, avail - (cum - charge))) AS credit_used
    FROM (
        SELECT c.project_id,
               c.account_id,
               c.day,
               c.gross,
               c.charge,
               cs.carry1 + cs.carry2 + COALESCE(g.cents, 0) AS avail,
               SUM(c.charge) OVER (
                   PARTITION BY c.account_id, c.day
                   ORDER BY c.project_id ASC
                   ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
               ) AS cum
        FROM charged AS c
        JOIN credit_state AS cs
          ON cs.account_id = c.account_id AND cs.day = c.day
        LEFT JOIN grant_day AS g
          ON g.account_id = c.account_id AND g.day = c.day
    )
)
SELECT p.project_id AS project_id,
       COALESCE(SUM(pp.gross), 0) AS gross_cents,
       COALESCE(SUM(pp.gross - pp.charge), 0) AS waived_cents,
       COALESCE(SUM(pp.credit_used), 0) AS credit_cents,
       COALESCE(SUM(pp.charge - pp.credit_used), 0) AS due_cents
FROM projects AS p
LEFT JOIN project_paid AS pp
  ON pp.project_id = p.project_id AND pp.day >= :first_day
GROUP BY p.project_id
ORDER BY p.project_id;
