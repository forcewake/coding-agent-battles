WITH RECURSIVE
ranked_jobs AS (
    SELECT jobs.*,
           ROW_NUMBER() OVER (
               PARTITION BY job_id
               ORDER BY batch DESC, revision DESC
           ) AS snapshot_rank
    FROM jobs
    WHERE batch <= :as_of
),
retained_jobs AS (
    SELECT job_id, project_id, start_s, end_s, cents_per_hour
    FROM ranked_jobs
    WHERE snapshot_rank = 1 AND voided = 0
),
days(day) AS (
    SELECT 0
    UNION ALL
    SELECT day + 1 FROM days WHERE day + 1 < :end_day
),
daily_gross AS (
    SELECT j.project_id,
           d.day,
           (SUM((MIN(COALESCE(j.end_s, (d.day + 1) * 86400),
                      (d.day + 1) * 86400)
                 - MAX(j.start_s, d.day * 86400)) * j.cents_per_hour)
            + 1800) / 3600 AS gross_cents
    FROM retained_jobs AS j
    JOIN days AS d
      ON j.start_s < (d.day + 1) * 86400
     AND (j.end_s IS NULL OR j.end_s > d.day * 86400)
    GROUP BY j.project_id, d.day
),
account_gross AS (
    SELECT p.account_id, g.day, SUM(g.gross_cents) AS gross_cents,
           a.daily_cap
    FROM daily_gross AS g
    JOIN projects AS p USING (project_id)
    JOIN accounts AS a USING (account_id)
    GROUP BY p.account_id, g.day
),
allocation_base AS (
    SELECT g.project_id, p.account_id, g.day, g.gross_cents,
           ag.daily_cap, ag.gross_cents AS account_gross,
           CASE WHEN ag.gross_cents <= ag.daily_cap THEN g.gross_cents
                ELSE ag.daily_cap * g.gross_cents / ag.gross_cents
           END AS base_charge,
           CASE WHEN ag.gross_cents <= ag.daily_cap THEN 0
                ELSE (ag.daily_cap * g.gross_cents) % ag.gross_cents
           END AS remainder
    FROM daily_gross AS g
    JOIN projects AS p USING (project_id)
    JOIN account_gross AS ag
      ON ag.account_id = p.account_id AND ag.day = g.day
),
allocation_ranked AS (
    SELECT *,
           ROW_NUMBER() OVER (
               PARTITION BY account_id, day
               ORDER BY remainder DESC, project_id ASC
           ) AS remainder_rank,
           daily_cap - SUM(base_charge) OVER (
               PARTITION BY account_id, day
           ) AS extra_cents
    FROM allocation_base
),
charges AS (
    SELECT project_id, account_id, day, gross_cents,
           base_charge + CASE
               WHEN account_gross > daily_cap AND remainder_rank <= extra_cents THEN 1
               ELSE 0
           END AS charge_cents
    FROM allocation_ranked
),
project_order AS (
    SELECT p.project_id, p.account_id,
           ROW_NUMBER() OVER (
               PARTITION BY p.account_id ORDER BY p.project_id
           ) AS project_rank,
           COUNT(*) OVER (PARTITION BY p.account_id) AS project_count
    FROM projects AS p
),
charge_grid AS (
    SELECT po.project_id, po.account_id, po.project_rank,
           po.project_count, d.day,
           COALESCE(c.gross_cents, 0) AS gross_cents,
           COALESCE(c.charge_cents, 0) AS charge_cents
    FROM project_order AS po
    CROSS JOIN days AS d
    LEFT JOIN charges AS c
      ON c.project_id = po.project_id AND c.day = d.day
),
grants AS (
    SELECT account_id, day, SUM(cents) AS cents
    FROM credits
    GROUP BY account_id, day
),
flow(project_id, account_id, day, project_rank, project_count,
     gross_cents, charge_cents, old2, old1, current, credit_cents) AS (
    SELECT g.project_id, g.account_id, g.day, g.project_rank, g.project_count,
           g.gross_cents, g.charge_cents,
           0, 0,
           COALESCE(gr.cents, 0) - MIN(g.charge_cents, COALESCE(gr.cents, 0)),
           MIN(g.charge_cents, COALESCE(gr.cents, 0))
    FROM charge_grid AS g
    LEFT JOIN grants AS gr
      ON gr.account_id = g.account_id AND gr.day = g.day
    WHERE g.day = 0 AND g.project_rank = 1

    UNION ALL

    SELECT g.project_id, g.account_id, g.day, g.project_rank, g.project_count,
           g.gross_cents, g.charge_cents,
           (CASE WHEN g.project_rank = 1 THEN f.old1 ELSE f.old2 END)
             - MIN(g.charge_cents,
                   CASE WHEN g.project_rank = 1 THEN f.old1 ELSE f.old2 END),
           (CASE WHEN g.project_rank = 1 THEN f.current ELSE f.old1 END)
             - MIN(
                 MAX(g.charge_cents
                     - (CASE WHEN g.project_rank = 1 THEN f.old1 ELSE f.old2 END), 0),
                 CASE WHEN g.project_rank = 1 THEN f.current ELSE f.old1 END),
           (CASE WHEN g.project_rank = 1 THEN COALESCE(gr.cents, 0) ELSE f.current END)
             - MIN(
                 MAX(g.charge_cents
                     - (CASE WHEN g.project_rank = 1 THEN f.old1 ELSE f.old2 END)
                     - (CASE WHEN g.project_rank = 1 THEN f.current ELSE f.old1 END), 0),
                 CASE WHEN g.project_rank = 1 THEN COALESCE(gr.cents, 0) ELSE f.current END),
           MIN(g.charge_cents,
               (CASE WHEN g.project_rank = 1 THEN f.old1 ELSE f.old2 END)
               + (CASE WHEN g.project_rank = 1 THEN f.current ELSE f.old1 END)
               + (CASE WHEN g.project_rank = 1 THEN COALESCE(gr.cents, 0) ELSE f.current END))
    FROM flow AS f
    JOIN charge_grid AS g
      ON g.account_id = f.account_id
     AND ((g.day = f.day AND g.project_rank = f.project_rank + 1)
          OR (g.day = f.day + 1 AND g.project_rank = 1
              AND f.project_rank = f.project_count))
    LEFT JOIN grants AS gr
      ON gr.account_id = g.account_id AND gr.day = g.day
),
totals AS (
    SELECT project_id,
           SUM(gross_cents) AS gross_cents,
           SUM(gross_cents - charge_cents) AS waived_cents,
           SUM(credit_cents) AS credit_cents,
           SUM(charge_cents - credit_cents) AS due_cents
    FROM flow
    WHERE day >= :first_day AND day < :end_day
    GROUP BY project_id
)
SELECT p.project_id,
       COALESCE(t.gross_cents, 0) AS gross_cents,
       COALESCE(t.waived_cents, 0) AS waived_cents,
       COALESCE(t.credit_cents, 0) AS credit_cents,
       COALESCE(t.due_cents, 0) AS due_cents
FROM projects AS p
LEFT JOIN totals AS t USING (project_id)
ORDER BY p.project_id;
