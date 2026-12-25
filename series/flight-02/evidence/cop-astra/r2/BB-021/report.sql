WITH RECURSIVE
  days(day) AS (
    SELECT 0 UNION ALL SELECT day + 1 FROM days WHERE day + 1 < :end_day
  ),
  snapshots AS (
    SELECT j.*, ROW_NUMBER() OVER (
      PARTITION BY job_id ORDER BY batch DESC, revision DESC
    ) AS priority
    FROM jobs j WHERE batch <= :as_of
  ),
  usage AS (
    SELECT project_id, day,
           (SUM((MIN(COALESCE(end_s, :end_day * 86400), (day + 1) * 86400)
                 - MAX(start_s, day * 86400)) * cents_per_hour) + 1800) / 3600 AS gross
    FROM snapshots JOIN days ON start_s < (day + 1) * 86400
                             AND (end_s IS NULL OR end_s > day * 86400)
    WHERE priority = 1 AND voided = 0
    GROUP BY project_id, day
  ),
  totals AS (
    SELECT account_id, day, daily_cap, project_id, gross,
           SUM(gross) OVER (PARTITION BY account_id, day) AS total
    FROM usage JOIN projects USING (project_id) JOIN accounts USING (account_id)
  ),
  shares AS (
    SELECT *, CASE WHEN total > daily_cap THEN daily_cap * gross / total ELSE gross END AS floor_cost,
           CASE WHEN total > daily_cap THEN daily_cap * gross % total ELSE 0 END AS remainder
    FROM totals
  ),
  charges AS (
    SELECT account_id, day, project_id, gross,
           floor_cost + (ROW_NUMBER() OVER (PARTITION BY account_id, day ORDER BY remainder DESC, project_id)
                         <= MIN(total, daily_cap) - SUM(floor_cost) OVER (PARTITION BY account_id, day)) AS cost
    FROM shares
  ),
  bills AS (
    SELECT account_id, day, SUM(cost) AS bill FROM charges GROUP BY account_id, day
  ),
  grants AS (
    SELECT account_id, day, SUM(cents) AS issued FROM credits GROUP BY account_id, day
  ),
  ledger AS (
    SELECT account_id, day, COALESCE(bill, 0) AS bill, COALESCE(issued, 0) AS issued
    FROM accounts CROSS JOIN days LEFT JOIN bills USING (account_id, day)
                                  LEFT JOIN grants USING (account_id, day)
  ),
  -- Opening balances by age. Only the two younger buckets can carry forward.
  balances(account_id, day, bill, oldest, prior, fresh) AS (
    SELECT account_id, day, bill, 0, 0, issued FROM ledger WHERE day = 0
    UNION ALL
    SELECT l.account_id, l.day, l.bill,
           MAX(0, b.prior - MAX(0, b.bill - b.oldest)),
           MAX(0, b.fresh - MAX(0, b.bill - b.oldest - b.prior)), l.issued
    FROM balances b JOIN ledger l ON l.account_id = b.account_id AND l.day = b.day + 1
  ),
  paid AS (
    SELECT project_id, gross, cost,
           MIN(cost, MAX(0, oldest + prior + fresh + cost - SUM(cost) OVER (
             PARTITION BY account_id, day ORDER BY project_id
           ))) AS spent
    FROM charges JOIN balances USING (account_id, day) WHERE day >= :first_day
  )
SELECT project_id, COALESCE(SUM(gross), 0) AS gross_cents,
       COALESCE(SUM(gross - cost), 0) AS waived_cents,
       COALESCE(SUM(spent), 0) AS credit_cents,
       COALESCE(SUM(cost - spent), 0) AS due_cents
FROM projects LEFT JOIN paid USING (project_id)
GROUP BY project_id ORDER BY project_id;
