WITH RECURSIVE
days(day) AS (
    SELECT 0
    UNION ALL
    SELECT day + 1 FROM days WHERE day + 1 < :end_day
),
ranked_jobs AS (
    SELECT j.*,
           ROW_NUMBER() OVER (PARTITION BY job_id
                              ORDER BY batch DESC, revision DESC) AS position
    FROM jobs AS j
    WHERE batch <= :as_of
),
retained_jobs AS (
    SELECT job_id, project_id, start_s, end_s, cents_per_hour
    FROM ranked_jobs
    WHERE position = 1 AND voided = 0
),
usage AS (
    SELECT r.project_id, d.day,
           (SUM((MIN(COALESCE(r.end_s, :end_day * 86400), (d.day + 1) * 86400)
                 - MAX(r.start_s, d.day * 86400)) * r.cents_per_hour) + 1800) / 3600
               AS gross
    FROM retained_jobs AS r
    JOIN days AS d
      ON r.start_s < (d.day + 1) * 86400
     AND COALESCE(r.end_s, :end_day * 86400) > d.day * 86400
    GROUP BY r.project_id, d.day
),
grosses AS (
    SELECT p.account_id, u.project_id, u.day, u.gross
    FROM usage AS u
    JOIN projects AS p USING (project_id)
),
totals AS (
    SELECT g.*, a.daily_cap,
           SUM(g.gross) OVER (PARTITION BY g.account_id, g.day) AS account_gross
    FROM grosses AS g
    JOIN accounts AS a USING (account_id)
),
bases AS (
    SELECT t.*,
           CASE WHEN account_gross > daily_cap
                THEN daily_cap * gross / account_gross
                ELSE gross END AS base_charge,
           CASE WHEN account_gross > daily_cap
                THEN daily_cap * gross % account_gross
                ELSE 0 END AS remainder
    FROM totals AS t
),
ranked_charges AS (
    SELECT b.*,
           SUM(base_charge) OVER (PARTITION BY account_id, day) AS base_total,
           ROW_NUMBER() OVER (PARTITION BY account_id, day
                              ORDER BY remainder DESC, project_id) AS remainder_rank
    FROM bases AS b
),
allocated AS (
    SELECT r.*,
           base_charge + CASE
               WHEN account_gross > daily_cap
                AND remainder_rank <= daily_cap - base_total THEN 1
               ELSE 0 END AS charge
    FROM ranked_charges AS r
),
charges AS (
    SELECT account_id, project_id, day, gross, gross - charge AS waived, charge
    FROM allocated
),
daily_accounts AS (
    SELECT account_id, day, SUM(charge) AS charge
    FROM charges
    GROUP BY account_id, day
),
grant_totals AS (
    SELECT account_id, day, SUM(cents) AS cents
    FROM credits
    GROUP BY account_id, day
),
ledger(account_id, day, oldest, middle, newest) AS (
    SELECT a.account_id, 0, 0, 0, COALESCE(g.cents, 0)
    FROM accounts AS a
    LEFT JOIN grant_totals AS g ON g.account_id = a.account_id AND g.day = 0
    UNION ALL
    SELECT l.account_id,
           l.day + 1,
           MAX(l.middle - MAX(COALESCE(d.charge, 0) - l.oldest, 0), 0),
           MAX(l.newest - MAX(COALESCE(d.charge, 0) - l.oldest - l.middle, 0), 0),
           COALESCE(g.cents, 0)
    FROM ledger AS l
    LEFT JOIN daily_accounts AS d
      ON d.account_id = l.account_id AND d.day = l.day
    LEFT JOIN grant_totals AS g
      ON g.account_id = l.account_id AND g.day = l.day + 1
    WHERE l.day + 1 < :end_day
),
ordered_charges AS (
    SELECT c.*,
           COALESCE(SUM(charge) OVER (
               PARTITION BY account_id, day
               ORDER BY project_id
               ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
           ), 0) - charge AS prior_charge
    FROM charges AS c
),
daily_results AS (
    SELECT o.project_id,
           o.day,
           o.gross,
           o.waived,
           MAX(0, MIN(o.prior_charge + o.charge, l.oldest) - o.prior_charge)
             + MAX(0, MIN(o.prior_charge + o.charge, l.oldest + l.middle)
                     - MAX(o.prior_charge, l.oldest))
             + MAX(0, MIN(o.prior_charge + o.charge,
                          l.oldest + l.middle + l.newest)
                     - MAX(o.prior_charge, l.oldest + l.middle)) AS credit,
           o.charge - (
             MAX(0, MIN(o.prior_charge + o.charge, l.oldest) - o.prior_charge)
             + MAX(0, MIN(o.prior_charge + o.charge, l.oldest + l.middle)
                     - MAX(o.prior_charge, l.oldest))
             + MAX(0, MIN(o.prior_charge + o.charge,
                          l.oldest + l.middle + l.newest)
                     - MAX(o.prior_charge, l.oldest + l.middle))) AS due
    FROM ordered_charges AS o
    JOIN ledger AS l USING (account_id, day)
)
SELECT p.project_id,
       COALESCE(SUM(r.gross), 0) AS gross_cents,
       COALESCE(SUM(r.waived), 0) AS waived_cents,
       COALESCE(SUM(r.credit), 0) AS credit_cents,
       COALESCE(SUM(r.due), 0) AS due_cents
FROM projects AS p
LEFT JOIN daily_results AS r
  ON r.project_id = p.project_id
 AND r.day >= :first_day
GROUP BY p.project_id
ORDER BY p.project_id;
