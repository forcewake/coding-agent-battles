-- Exact day-by-day invoice reconciliation.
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
               ROW_NUMBER() OVER (PARTITION BY job_id ORDER BY batch DESC, revision DESC) AS rn
        FROM jobs AS j
        WHERE batch <= :as_of
    )
    WHERE rn = 1 AND voided = 0
),
pgross AS (
    SELECT d.d AS day, r.project_id,
           (SUM((MIN(COALESCE(r.end_s, (d.d + 1) * 86400), (d.d + 1) * 86400)
                 - MAX(r.start_s, d.d * 86400)) * r.cents_per_hour) + 1800) / 3600 AS gross
    FROM days AS d
    JOIN retained AS r
      ON r.start_s < (d.d + 1) * 86400
     AND (r.end_s IS NULL OR r.end_s > d.d * 86400)
    GROUP BY d.d, r.project_id
),
agross AS (
    SELECT g.day, p.account_id, SUM(g.gross) AS gross
    FROM pgross AS g
    JOIN projects AS p USING (project_id)
    GROUP BY g.day, p.account_id
),
apportion_base AS (
    SELECT g.day, g.project_id, p.account_id, g.gross,
           CASE WHEN a.gross > acc.daily_cap THEN 1 ELSE 0 END AS capped,
           CASE WHEN a.gross > acc.daily_cap
                THEN (acc.daily_cap * g.gross) / a.gross
                ELSE g.gross END AS base_charge,
           CASE WHEN a.gross > acc.daily_cap
                THEN -((acc.daily_cap * g.gross) % a.gross)
                ELSE 0 END AS neg_remainder
    FROM pgross AS g
    JOIN projects AS p USING (project_id)
    JOIN agross AS a ON a.day = g.day AND a.account_id = p.account_id
    JOIN accounts AS acc USING (account_id)
),
apportion AS (
    SELECT day, project_id, account_id, gross, capped, base_charge,
           ROW_NUMBER() OVER (PARTITION BY day, account_id
                              ORDER BY neg_remainder, project_id) - 1 AS rank_no,
           SUM(base_charge) OVER (PARTITION BY day, account_id) AS base_sum
    FROM apportion_base
),
charge AS (
    SELECT day, project_id, account_id, gross,
           base_charge + CASE WHEN capped = 1 AND rank_no < acc.daily_cap - base_sum
                              THEN 1 ELSE 0 END AS charge,
           gross - (base_charge + CASE WHEN capped = 1 AND rank_no < acc.daily_cap - base_sum
                                       THEN 1 ELSE 0 END) AS waived
    FROM apportion AS ap
    JOIN accounts AS acc USING (account_id)
),
daily_charge AS (
    SELECT day, account_id, SUM(charge) AS total_charge
    FROM charge
    GROUP BY day, account_id
),
grant_cum AS (
    SELECT ac.account_id, d.d,
           (SELECT COALESCE(SUM(c.cents), 0) FROM credits AS c
            WHERE c.account_id = ac.account_id AND c.day <= d.d) AS sg,
           (SELECT COALESCE(SUM(c.cents), 0) FROM credits AS c
            WHERE c.account_id = ac.account_id AND c.day <= d.d - 3) AS sg3
    FROM accounts AS ac CROSS JOIN days AS d
),
credit_state(account_id, d, cum_spent) AS (
    SELECT account_id, -1, 0 FROM accounts
    UNION ALL
    SELECT cs.account_id, d.d,
           cs.cum_spent + MIN(
               MAX(0, gc.sg - MAX(gc.sg3, cs.cum_spent)),
               COALESCE(dc.total_charge, 0))
    FROM credit_state AS cs
    JOIN days AS d ON d.d = cs.d + 1
    JOIN grant_cum AS gc ON gc.account_id = cs.account_id AND gc.d = d.d
    LEFT JOIN daily_charge AS dc
           ON dc.account_id = cs.account_id AND dc.day = d.d
),
day_avail AS (
    SELECT cs.account_id, cs.d,
           gc.sg - MAX(gc.sg3, COALESCE(
               LAG(cs.cum_spent) OVER (PARTITION BY cs.account_id ORDER BY cs.d), 0)) AS avail
    FROM credit_state AS cs
    JOIN grant_cum AS gc ON gc.account_id = cs.account_id AND gc.d = cs.d
    WHERE cs.d >= 0
),
alloc AS (
    SELECT c.day, c.project_id, c.gross, c.waived, c.charge,
           MIN(c.charge, MAX(0, da.avail - COALESCE(SUM(c.charge) OVER (
               PARTITION BY c.day, da.account_id
               ORDER BY c.project_id
               ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING), 0))) AS credit
    FROM charge AS c
    JOIN day_avail AS da
      ON da.account_id = c.account_id AND da.d = c.day
)
SELECT p.project_id,
       COALESCE(SUM(CASE WHEN a.day >= :first_day THEN a.gross END), 0) AS gross_cents,
       COALESCE(SUM(CASE WHEN a.day >= :first_day THEN a.waived END), 0) AS waived_cents,
       COALESCE(SUM(CASE WHEN a.day >= :first_day THEN a.credit END), 0) AS credit_cents,
       COALESCE(SUM(CASE WHEN a.day >= :first_day THEN a.charge - a.credit END), 0) AS due_cents
FROM projects AS p
LEFT JOIN alloc AS a USING (project_id)
GROUP BY p.project_id
ORDER BY p.project_id;
