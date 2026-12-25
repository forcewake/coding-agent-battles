WITH RECURSIVE
days(day) AS (
    SELECT 0 UNION ALL SELECT day + 1 FROM days WHERE day + 1 < :end_day
),
ranked_jobs AS (
    SELECT j.*, ROW_NUMBER() OVER (
        PARTITION BY job_id ORDER BY batch DESC, revision DESC
    ) AS position
    FROM jobs j WHERE batch <= :as_of
),
usage AS (
    SELECT j.project_id, d.day,
           (SUM((MIN(COALESCE(j.end_s, 86400 * (d.day + 1)), 86400 * (d.day + 1))
                 - MAX(j.start_s, 86400 * d.day)) * j.cents_per_hour) + 1800) / 3600 AS gross
    FROM ranked_jobs j JOIN days d
      ON j.start_s < 86400 * (d.day + 1)
     AND (j.end_s IS NULL OR j.end_s > 86400 * d.day)
    WHERE j.position = 1 AND j.voided = 0
    GROUP BY j.project_id, d.day
),
grosses AS (
    SELECT p.project_id, p.account_id, d.day, a.daily_cap, COALESCE(u.gross, 0) AS gross,
           SUM(COALESCE(u.gross, 0)) OVER (PARTITION BY p.account_id, d.day) AS total
    FROM projects p JOIN accounts a USING (account_id) CROSS JOIN days d
    LEFT JOIN usage u ON u.project_id = p.project_id AND u.day = d.day
),
shares AS (
    SELECT *, CASE WHEN total > daily_cap THEN daily_cap * gross / total ELSE gross END AS floor_charge,
              CASE WHEN total > daily_cap THEN daily_cap * gross % total ELSE 0 END AS remainder
    FROM grosses
),
charges AS (
    SELECT *, floor_charge + (ROW_NUMBER() OVER (
                  PARTITION BY account_id, day ORDER BY remainder DESC, project_id
              ) <= MIN(total, daily_cap) - SUM(floor_charge) OVER (
                  PARTITION BY account_id, day
              )) AS charge
    FROM shares
),
grants AS (
    SELECT account_id, day, SUM(cents) AS issued FROM credits GROUP BY account_id, day
),
account_days AS (
    SELECT c.account_id, c.day, SUM(c.charge) AS demand, COALESCE(g.issued, 0) AS issued
    FROM charges c LEFT JOIN grants g USING (account_id, day)
    GROUP BY c.account_id, c.day
),
wallet(account_id, day, oldest, middle) AS (
    SELECT account_id, 0, 0, 0 FROM accounts
    UNION ALL
    SELECT w.account_id, w.day + 1,
           MAX(0, w.middle - MAX(0, a.demand - w.oldest)),
           MAX(0, a.issued - MAX(0, a.demand - w.oldest - w.middle))
    FROM wallet w JOIN account_days a USING (account_id, day)
    WHERE w.day + 1 < :end_day
),
payments AS (
    SELECT c.*, MIN(c.charge, MAX(0, w.oldest + w.middle + a.issued -
        (SUM(c.charge) OVER (PARTITION BY c.account_id, c.day ORDER BY c.project_id) - c.charge)
    )) AS paid
    FROM charges c
    JOIN wallet w USING (account_id, day)
    JOIN account_days a USING (account_id, day)
    WHERE c.day >= :first_day
)
SELECT project_id, SUM(gross) AS gross_cents, SUM(gross - charge) AS waived_cents,
       SUM(paid) AS credit_cents, SUM(charge - paid) AS due_cents
FROM payments GROUP BY project_id ORDER BY project_id;
