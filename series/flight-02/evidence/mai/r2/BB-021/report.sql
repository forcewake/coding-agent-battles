WITH RECURSIVE
ranked_jobs AS (
    SELECT j.*,
           ROW_NUMBER() OVER (
               PARTITION BY job_id
               ORDER BY batch DESC, revision DESC
           ) AS rn
    FROM jobs AS j
    WHERE batch <= :as_of
),
days(day) AS (
    SELECT 0
    UNION ALL
    SELECT day + 1 FROM days WHERE day + 1 < :end_day
),
project_days AS (
    SELECT p.project_id, p.account_id, d.day,
           COALESCE(SUM(
               CASE WHEN r.job_id IS NULL THEN 0
                    ELSE (
                        MIN(COALESCE(r.end_s, :end_day * 86400), (d.day + 1) * 86400)
                        - MAX(r.start_s, d.day * 86400)
                    ) * r.cents_per_hour
               END
           ), 0) AS usage_numerator
    FROM projects AS p
    CROSS JOIN days AS d
    LEFT JOIN ranked_jobs AS r
      ON r.project_id = p.project_id
     AND r.rn = 1
     AND r.voided = 0
     AND r.start_s < (d.day + 1) * 86400
     AND (r.end_s IS NULL OR r.end_s > d.day * 86400)
    GROUP BY p.project_id, p.account_id, d.day
),
gross_days AS (
    SELECT project_id, account_id, day,
           (usage_numerator + 1800) / 3600 AS gross_cents
    FROM project_days
),
account_gross AS (
    SELECT account_id, day, SUM(gross_cents) AS gross_cents
    FROM gross_days
    GROUP BY account_id, day
),
allocated AS (
    SELECT g.project_id, g.account_id, g.day, g.gross_cents,
           CASE
             WHEN ag.gross_cents <= a.daily_cap THEN g.gross_cents
             ELSE (a.daily_cap * g.gross_cents) / ag.gross_cents
           END AS charge_cents,
           CASE
             WHEN ag.gross_cents <= a.daily_cap THEN 0
             ELSE (a.daily_cap * g.gross_cents) % ag.gross_cents
           END AS remainder,
           CASE WHEN ag.gross_cents > a.daily_cap THEN
             a.daily_cap - SUM(
                 (a.daily_cap * g.gross_cents) / ag.gross_cents
             ) OVER (PARTITION BY g.account_id, g.day)
             ELSE 0
           END AS cents_left,
           ROW_NUMBER() OVER (
               PARTITION BY g.account_id, g.day
               ORDER BY CASE
                          WHEN ag.gross_cents > a.daily_cap
                          THEN (a.daily_cap * g.gross_cents) % ag.gross_cents
                          ELSE 0
                        END DESC,
                        g.project_id
           ) AS allocation_rank
    FROM gross_days AS g
    JOIN accounts AS a ON a.account_id = g.account_id
    JOIN account_gross AS ag
      ON ag.account_id = g.account_id AND ag.day = g.day
),
daily_charges AS (
    SELECT project_id, account_id, day, gross_cents,
           charge_cents + CASE
             WHEN allocation_rank <= cents_left AND remainder > 0 THEN 1 ELSE 0
           END AS charge_cents
    FROM allocated
),
grants AS (
    SELECT account_id, day, SUM(cents) AS cents
    FROM credits
    WHERE day < :end_day
    GROUP BY account_id, day
),
account_days AS (
    SELECT a.account_id, d.day,
           COALESCE(SUM(dc.charge_cents), 0) AS charge_cents,
           COALESCE(g.cents, 0) AS grant_cents
    FROM accounts AS a
    CROSS JOIN days AS d
    LEFT JOIN daily_charges AS dc
      ON dc.account_id = a.account_id AND dc.day = d.day
    LEFT JOIN grants AS g
      ON g.account_id = a.account_id AND g.day = d.day
    GROUP BY a.account_id, d.day, g.cents
),
credit_state(
    account_id, day, old_cents, recent_cents, available_cents,
    spent_cents, next_old_cents, next_recent_cents
) AS (
    SELECT ad.account_id, 0, 0, 0, ad.grant_cents,
           MIN(ad.grant_cents, ad.charge_cents),
           0,
           ad.grant_cents - MIN(ad.grant_cents, ad.charge_cents)
    FROM account_days AS ad
    WHERE ad.day = 0

    UNION ALL

    SELECT next_day.account_id,
           next_day.day,
           prior.next_old_cents,
           prior.next_recent_cents,
           prior.next_old_cents + prior.next_recent_cents + next_day.grant_cents,
           MIN(prior.next_old_cents + prior.next_recent_cents + next_day.grant_cents,
               next_day.charge_cents),
           MAX(prior.next_recent_cents - MAX(next_day.charge_cents - prior.next_old_cents, 0), 0),
           next_day.grant_cents
             - MAX(next_day.charge_cents - prior.next_old_cents - prior.next_recent_cents, 0)
    FROM credit_state AS prior
    JOIN account_days AS next_day
      ON next_day.account_id = prior.account_id
     AND next_day.day = prior.day + 1
),
ordered_charges AS (
    SELECT dc.*,
           cs.available_cents,
           COALESCE(SUM(dc.charge_cents) OVER (
               PARTITION BY dc.account_id, dc.day
               ORDER BY dc.project_id
               ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING
           ), 0) AS prior_charge_cents
    FROM daily_charges AS dc
    JOIN credit_state AS cs
      ON cs.account_id = dc.account_id AND cs.day = dc.day
)
SELECT p.project_id,
       SUM(CASE WHEN oc.day >= :first_day THEN oc.gross_cents ELSE 0 END) AS gross_cents,
       SUM(CASE WHEN oc.day >= :first_day
                THEN oc.gross_cents - oc.charge_cents ELSE 0 END) AS waived_cents,
       SUM(CASE WHEN oc.day >= :first_day
                THEN MIN(oc.charge_cents,
                         MAX(oc.available_cents - oc.prior_charge_cents, 0))
                ELSE 0 END) AS credit_cents,
       SUM(CASE WHEN oc.day >= :first_day
                THEN MAX(oc.charge_cents
                         - MAX(oc.available_cents - oc.prior_charge_cents, 0), 0)
                ELSE 0 END) AS due_cents
FROM projects AS p
LEFT JOIN ordered_charges AS oc USING (project_id)
GROUP BY p.project_id
ORDER BY p.project_id;
