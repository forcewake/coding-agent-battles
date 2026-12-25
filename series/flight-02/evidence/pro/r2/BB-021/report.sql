-- Reconcile cloud compute invoices: gross -> daily cap -> credits -> due.
WITH RECURSIVE
days AS (
    SELECT 0 AS d
    UNION ALL
    SELECT d + 1 FROM days WHERE d + 1 < :end_day
),
retained AS (
    SELECT job_id, project_id, start_s, end_s, cents_per_hour
    FROM (
        SELECT job_id, project_id, start_s, end_s, cents_per_hour, voided,
               ROW_NUMBER() OVER (PARTITION BY job_id
                                  ORDER BY batch DESC, revision DESC) AS rn
        FROM jobs
        WHERE batch <= :as_of
    )
    WHERE rn = 1 AND voided = 0
),
segs AS (
    SELECT r.project_id, d.d, r.cents_per_hour,
           MIN(COALESCE(r.end_s, :end_day * 86400), (d.d + 1) * 86400)
           - MAX(r.start_s, d.d * 86400) AS secs
    FROM retained r
    JOIN days d
      ON r.start_s < (d.d + 1) * 86400
     AND COALESCE(r.end_s, :end_day * 86400) > d.d * 86400
),
gross AS (
    SELECT project_id, d, (SUM(secs * cents_per_hour) + 1800) / 3600 AS gross
    FROM segs
    GROUP BY project_id, d
),
agross AS (
    SELECT p.account_id, g.d, SUM(g.gross) AS ag
    FROM gross g
    JOIN projects p ON p.project_id = g.project_id
    GROUP BY p.account_id, g.d
),
charges AS (
    SELECT p.account_id, g.project_id, g.d, g.gross,
           CASE
             WHEN ag.ag <= a.daily_cap THEN g.gross
             ELSE (a.daily_cap * g.gross) / ag.ag
                  + CASE WHEN ROW_NUMBER() OVER (
                              PARTITION BY p.account_id, g.d
                              ORDER BY (a.daily_cap * g.gross) % ag.ag DESC,
                                       g.project_id ASC)
                            <= a.daily_cap
                               - SUM((a.daily_cap * g.gross) / ag.ag)
                                 OVER (PARTITION BY p.account_id, g.d)
                         THEN 1 ELSE 0 END
           END AS charge
    FROM gross g
    JOIN projects p ON p.project_id = g.project_id
    JOIN accounts a ON a.account_id = p.account_id
    JOIN agross ag ON ag.account_id = p.account_id AND ag.d = g.d
),
ctot AS (
    SELECT account_id, d, SUM(charge) AS charge
    FROM charges
    GROUP BY account_id, d
),
gtot AS (
    SELECT account_id, day AS d, SUM(cents) AS cents
    FROM credits
    WHERE day < :end_day
    GROUP BY account_id, day
),
rec(account_id, d, rem_a, rem_b) AS (
    SELECT account_id, 0, 0, 0
    FROM (SELECT DISTINCT account_id FROM projects)
    UNION ALL
    SELECT r.account_id, r.d + 1,
           r.rem_b - MIN(COALESCE(c.charge, 0) - MIN(COALESCE(c.charge, 0), r.rem_a),
                         r.rem_b),
           COALESCE(g.cents, 0)
           - MIN(COALESCE(c.charge, 0)
                 - MIN(COALESCE(c.charge, 0), r.rem_a)
                 - MIN(COALESCE(c.charge, 0) - MIN(COALESCE(c.charge, 0), r.rem_a),
                       r.rem_b),
                 COALESCE(g.cents, 0))
    FROM rec r
    LEFT JOIN ctot c ON c.account_id = r.account_id AND c.d = r.d
    LEFT JOIN gtot g ON g.account_id = r.account_id AND g.d = r.d
    WHERE r.d + 1 < :end_day
),
used AS (
    SELECT r.account_id, r.d,
           MIN(COALESCE(c.charge, 0), r.rem_a + r.rem_b + COALESCE(g.cents, 0)) AS used
    FROM rec r
    LEFT JOIN ctot c ON c.account_id = r.account_id AND c.d = r.d
    LEFT JOIN gtot g ON g.account_id = r.account_id AND g.d = r.d
),
ordered AS (
    SELECT c.project_id, c.d, c.gross, c.charge, u.used,
           SUM(c.charge) OVER (PARTITION BY c.account_id, c.d
                               ORDER BY c.project_id) AS cum
    FROM charges c
    JOIN used u ON u.account_id = c.account_id AND u.d = c.d
),
credited AS (
    SELECT project_id, d, gross, charge,
           CASE WHEN cum - charge < used
                THEN MIN(charge, used - (cum - charge))
                ELSE 0 END AS credit
    FROM ordered
),
perday AS (
    SELECT project_id, d, gross,
           gross - charge AS waived,
           credit,
           charge - credit AS due
    FROM credited
)
SELECT p.project_id,
       COALESCE(SUM(pd.gross), 0)  AS gross_cents,
       COALESCE(SUM(pd.waived), 0) AS waived_cents,
       COALESCE(SUM(pd.credit), 0) AS credit_cents,
       COALESCE(SUM(pd.due), 0)    AS due_cents
FROM projects p
LEFT JOIN perday pd
       ON pd.project_id = p.project_id AND pd.d >= :first_day
GROUP BY p.project_id
ORDER BY p.project_id;
