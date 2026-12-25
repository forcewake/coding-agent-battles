WITH RECURSIVE
bounds(d) AS (
    SELECT 0
    UNION ALL
    SELECT d + 1 FROM bounds WHERE d + 1 < :end_day
),
ranked_jobs AS (
    SELECT j.*,
           ROW_NUMBER() OVER (
               PARTITION BY job_id
               ORDER BY batch DESC, revision DESC
           ) AS rn
    FROM jobs AS j
    WHERE batch <= :as_of
),
retained_jobs AS (
    SELECT r.*
    FROM ranked_jobs AS r
    WHERE r.rn = 1 AND r.voided = 0
),
job_usage AS (
    SELECT p.project_id, b.d,
           SUM((MIN(COALESCE(r.end_s, :end_day * 86400), (b.d + 1) * 86400)
                - MAX(r.start_s, b.d * 86400)) * r.cents_per_hour) AS numerator
    FROM retained_jobs AS r
    JOIN projects AS p ON p.project_id = r.project_id
    JOIN bounds AS b
      ON r.start_s < (b.d + 1) * 86400
     AND COALESCE(r.end_s, :end_day * 86400) > b.d * 86400
    GROUP BY p.project_id, b.d
),
project_day AS (
    SELECT p.project_id, p.account_id, b.d,
           CASE WHEN u.numerator IS NULL THEN 0
                ELSE (u.numerator + 1800) / 3600
           END AS gross
    FROM projects AS p
    CROSS JOIN bounds AS b
    LEFT JOIN job_usage AS u
      ON u.project_id = p.project_id AND u.d = b.d
),
account_day AS (
    SELECT account_id, d, SUM(gross) AS gross,
           (SELECT daily_cap FROM accounts AS a WHERE a.account_id = pd.account_id) AS daily_cap
    FROM project_day AS pd
    GROUP BY account_id, d
),
charge_base AS (
    SELECT pd.project_id, pd.account_id, pd.d, pd.gross,
           CASE
             WHEN ad.gross > ad.daily_cap
             THEN (ad.daily_cap * pd.gross) / ad.gross
             ELSE pd.gross
           END AS base_charge,
           ad.gross AS account_gross,
           ad.daily_cap
    FROM project_day AS pd
    JOIN account_day AS ad
      ON ad.account_id = pd.account_id AND ad.d = pd.d
),
account_base AS (
    SELECT account_id, d, SUM(base_charge) AS base_total
    FROM charge_base
    GROUP BY account_id, d
),
charge_alloc AS (
    SELECT cb.*,
           CASE WHEN cb.account_gross > cb.daily_cap THEN ab.base_total ELSE cb.base_charge END AS base_total
    FROM charge_base AS cb
    JOIN account_base AS ab
      ON ab.account_id = cb.account_id AND ab.d = cb.d
),
ranked_alloc AS (
    SELECT ca.*,
           CASE
             WHEN ca.account_gross > ca.daily_cap
             THEN (ca.daily_cap * ca.gross)
                  - ca.base_charge * ca.account_gross
             ELSE 0
           END AS remainder_numerator,
           CASE
             WHEN ca.account_gross > ca.daily_cap
             THEN ca.daily_cap - ca.base_total
             ELSE 0
           END AS extra_cents,
           ROW_NUMBER() OVER (
               PARTITION BY account_id, d
               ORDER BY
                   CASE
                     WHEN ca.account_gross > ca.daily_cap
                     THEN (ca.daily_cap * ca.gross)
                          - ca.base_charge * ca.account_gross
                     ELSE 0
                   END DESC,
                   project_id ASC
           ) AS remainder_rank
    FROM charge_alloc AS ca
),
charge_day AS (
    SELECT ra.project_id, ra.account_id, ra.d, ra.gross,
           CASE
             WHEN ra.account_gross > ra.daily_cap
                  AND ra.remainder_rank <= ra.extra_cents
             THEN ra.base_charge + 1
             ELSE ra.base_charge
           END AS charge
    FROM ranked_alloc AS ra
),
account_grants AS (
    SELECT c.account_id,
           ROW_NUMBER() OVER (
               PARTITION BY c.account_id
               ORDER BY c.day ASC, c.cents ASC
           ) - 1 AS gidx,
           c.day AS issue_day,
           c.cents
    FROM credits AS c
),
grant_counts AS (
    SELECT a.account_id, COUNT(ag.gidx) AS grant_count
    FROM accounts AS a
    LEFT JOIN account_grants AS ag ON ag.account_id = a.account_id
    GROUP BY a.account_id
),
account_projects AS (
    SELECT p.account_id, p.project_id
    FROM projects AS p
),
pay(account_id, d, project_id, stage, pos, state, remaining_charge, spent, project_charge) AS (
    SELECT a.account_id, 0,
           (SELECT MIN(ap.project_id)
            FROM account_projects AS ap
            WHERE ap.account_id = a.account_id),
           0, 0,
           (SELECT CASE WHEN COUNT(*) = 0 THEN '[]'
                        ELSE json_group_array(cents)
                   END
            FROM (SELECT cents
                  FROM account_grants AS ag
                  WHERE ag.account_id = a.account_id
                  ORDER BY gidx ASC)),
           cd.charge, 0, cd.charge
    FROM accounts AS a
    JOIN charge_day AS cd
      ON cd.account_id = a.account_id AND cd.d = 0
     AND cd.project_id = (SELECT MIN(ap.project_id)
                          FROM account_projects AS ap
                          WHERE ap.account_id = a.account_id)

    UNION ALL

    SELECT pay.account_id, pay.d, pay.project_id, 0, pay.pos + 1,
           json_set(pay.state, '$[' || pay.pos || ']',
                    CASE
                      WHEN ag.issue_day + 2 < pay.d THEN 0
                      WHEN ag.issue_day <= pay.d
                       AND ag.issue_day + 2 >= pay.d
                      THEN json_extract(pay.state, '$[' || pay.pos || ']')
                           - MIN(pay.remaining_charge,
                                 json_extract(pay.state, '$[' || pay.pos || ']'))
                      ELSE json_extract(pay.state, '$[' || pay.pos || ']')
                    END),
           pay.remaining_charge
             - CASE
                 WHEN ag.issue_day <= pay.d
                  AND ag.issue_day + 2 >= pay.d
                 THEN MIN(pay.remaining_charge,
                          json_extract(pay.state, '$[' || pay.pos || ']'))
                 ELSE 0
               END,
           pay.spent
             + CASE
                 WHEN ag.issue_day <= pay.d
                  AND ag.issue_day + 2 >= pay.d
                 THEN MIN(pay.remaining_charge,
                          json_extract(pay.state, '$[' || pay.pos || ']'))
                 ELSE 0
               END,
           pay.project_charge
    FROM pay
    JOIN account_grants AS ag
      ON ag.account_id = pay.account_id AND ag.gidx = pay.pos
    JOIN grant_counts AS gc
      ON gc.account_id = pay.account_id
    WHERE pay.stage = 0 AND pay.pos < gc.grant_count

    UNION ALL

    SELECT pay.account_id, pay.d, pay.project_id, 1, pay.pos,
           pay.state, 0, pay.spent, pay.project_charge
    FROM pay
    JOIN grant_counts AS gc
      ON gc.account_id = pay.account_id
    WHERE pay.stage = 0 AND pay.pos >= gc.grant_count

    UNION ALL

    SELECT pay.account_id, pay.d, np.project_id, 0, 0,
           pay.state, cd.charge, 0, cd.charge
    FROM pay
    JOIN account_projects AS np
      ON np.account_id = pay.account_id
     AND np.project_id = (
         SELECT MIN(ap.project_id)
         FROM account_projects AS ap
         WHERE ap.account_id = pay.account_id
           AND ap.project_id > pay.project_id
     )
    JOIN charge_day AS cd
      ON cd.account_id = pay.account_id
     AND cd.d = pay.d
     AND cd.project_id = np.project_id
    WHERE pay.stage = 1

    UNION ALL

    SELECT pay.account_id, pay.d + 1, np.project_id, 0, 0,
           pay.state, cd.charge, 0, cd.charge
    FROM pay
    JOIN account_projects AS np
      ON np.account_id = pay.account_id
     AND np.project_id = (
         SELECT MIN(ap.project_id)
         FROM account_projects AS ap
         WHERE ap.account_id = pay.account_id
     )
    JOIN charge_day AS cd
      ON cd.account_id = pay.account_id
     AND cd.d = pay.d + 1
     AND cd.project_id = np.project_id
    WHERE pay.stage = 1
      AND pay.d + 1 < :end_day
      AND NOT EXISTS (
          SELECT 1 FROM account_projects AS ap
          WHERE ap.account_id = pay.account_id
            AND ap.project_id > pay.project_id
      )
),
gross_totals AS (
    SELECT project_id, SUM(gross) AS gross_cents,
           SUM(gross - charge) AS waived_cents
    FROM charge_day
    WHERE d >= :first_day AND d < :end_day
    GROUP BY project_id
),
credit_totals AS (
    SELECT project_id,
           SUM(spent) AS credit_cents,
           SUM(project_charge - spent) AS due_cents
    FROM pay
    WHERE stage = 1 AND d >= :first_day AND d < :end_day
    GROUP BY project_id
)
SELECT p.project_id,
       COALESCE(gt.gross_cents, 0) AS gross_cents,
       COALESCE(gt.waived_cents, 0) AS waived_cents,
       COALESCE(ct.credit_cents, 0) AS credit_cents,
       COALESCE(ct.due_cents, 0) AS due_cents
FROM projects AS p
LEFT JOIN gross_totals AS gt ON gt.project_id = p.project_id
LEFT JOIN credit_totals AS ct ON ct.project_id = p.project_id
ORDER BY p.project_id;
