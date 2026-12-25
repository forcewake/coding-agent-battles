WITH RECURSIVE
nums(d) AS (
    SELECT 0 UNION ALL SELECT d + 1 FROM nums WHERE d + 1 < :end_day
),
pairs AS (
    SELECT d, d * 86400 AS lo, (d + 1) * 86400 AS hi FROM nums
),
eligible AS (
    SELECT j.*,
           ROW_NUMBER() OVER (
               PARTITION BY j.job_id
               ORDER BY j.batch DESC, j.revision DESC
           ) AS rn
    FROM jobs AS j
    WHERE j.batch <= :as_of
),
kept AS (
    SELECT job_id, project_id, start_s, COALESCE(end_s, :end_day * 86400) AS end_s,
           cents_per_hour
    FROM eligible
    WHERE rn = 1 AND voided = 0
),
segs AS (
    SELECT k.project_id, p.d,
           MIN(k.end_s, p.hi) - MAX(k.start_s, p.lo) AS secs,
           k.cents_per_hour
    FROM kept AS k
    JOIN pairs AS p ON k.start_s < p.hi AND k.end_s > p.lo
),
pd AS (
    SELECT project_id, d, SUM(secs * cents_per_hour) AS prod
    FROM segs
    GROUP BY project_id, d
),
pg AS (
    SELECT project_id, d,
           (prod / 3600) + CASE WHEN (prod % 3600) * 2 >= 3600 THEN 1 ELSE 0 END AS gross
    FROM pd
),
all_pd AS (
    SELECT p.project_id, a.d, COALESCE(g.gross, 0) AS gross, a2.account_id, a2.daily_cap
    FROM projects AS p
    CROSS JOIN pairs AS a
    JOIN accounts AS a2 ON a2.account_id = p.account_id
    LEFT JOIN pg AS g ON g.project_id = p.project_id AND g.d = a.d
),
agg AS (
    SELECT account_id, d, SUM(gross) AS agross, MAX(daily_cap) AS cap
    FROM all_pd
    GROUP BY account_id, d
),
capped AS (
    SELECT x.project_id, x.d, x.gross, x.account_id, x.daily_cap,
           CASE WHEN a.agross > a.cap AND a.cap > 0 THEN 1 ELSE 0 END AS is_cap,
           a.cap, a.agross
    FROM all_pd AS x
    JOIN agg AS a ON a.account_id = x.account_id AND a.d = x.d
),
qcalc AS (
    SELECT project_id, d, account_id, cap, gross,
           (cap * gross) / agross AS q,
           (cap * gross) % agross AS r
    FROM capped
    WHERE is_cap = 1
),
ranked AS (
    SELECT q.*,
           ROW_NUMBER() OVER (
               PARTITION BY account_id, d
               ORDER BY r DESC, project_id ASC
           ) AS bonus_rank,
           SUM(q) OVER (PARTITION BY account_id, d) AS qsum
    FROM qcalc AS q
),
charge0 AS (
    SELECT c.project_id, c.d, c.account_id, c.gross,
           CASE WHEN c.is_cap = 1
                THEN r.q + CASE WHEN r.bonus_rank <= (c.cap - r.qsum) THEN 1 ELSE 0 END
                ELSE c.gross END AS charge
    FROM capped AS c
    LEFT JOIN ranked AS r ON r.project_id = c.project_id AND r.d = c.d
),
daily AS (
    SELECT project_id, d, account_id, gross, charge, gross - charge AS waived
    FROM charge0
),
daytot AS (
    SELECT account_id, d, SUM(charge) AS tot_charge
    FROM daily
    GROUP BY account_id, d
),
grants_win AS (
    SELECT a.account_id, p.d, COALESCE(SUM(c.cents), 0) AS grants
    FROM accounts AS a
    CROSS JOIN pairs AS p
    LEFT JOIN credits AS c
      ON c.account_id = a.account_id AND c.day BETWEEN p.d - 2 AND p.d
    GROUP BY a.account_id, p.d
),
avail_state(account_id, d, s1, s2, avail, spent) AS (
    SELECT a.account_id, 0, 0, 0,
           MAX(0, g.grants),
           MIN(COALESCE(t.tot_charge, 0), MAX(0, g.grants))
    FROM accounts AS a
    JOIN grants_win AS g ON g.account_id = a.account_id AND g.d = 0
    LEFT JOIN daytot AS t ON t.account_id = a.account_id AND t.d = 0
    UNION ALL
    SELECT s.account_id, s.d + 1, s.s2, s.spent,
           MAX(0, g.grants - s.s2 - s.spent),
           MIN(COALESCE(t.tot_charge, 0), MAX(0, g.grants - s.s2 - s.spent))
    FROM avail_state AS s
    JOIN grants_win AS g ON g.account_id = s.account_id AND g.d = s.d + 1
    LEFT JOIN daytot AS t ON t.account_id = s.account_id AND t.d = s.d + 1
    WHERE s.d + 1 < :end_day
),
ordered AS (
    SELECT d.*, s.avail,
           SUM(d.charge) OVER (
               PARTITION BY d.account_id, d.d ORDER BY d.project_id
               ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
           ) AS cum_charge
    FROM daily AS d
    JOIN avail_state AS s ON s.account_id = d.account_id AND s.d = d.d
),
fin AS (
    SELECT project_id, d, gross, waived,
           MIN(charge, MAX(0, avail - (cum_charge - charge))) AS credit
    FROM ordered
)
SELECT p.project_id,
       COALESCE(SUM(f.gross) FILTER (WHERE f.d >= :first_day), 0) AS gross_cents,
       COALESCE(SUM(f.waived) FILTER (WHERE f.d >= :first_day), 0) AS waived_cents,
       COALESCE(SUM(f.credit) FILTER (WHERE f.d >= :first_day), 0) AS credit_cents,
       COALESCE(SUM(f.gross - f.waived - f.credit) FILTER (WHERE f.d >= :first_day), 0) AS due_cents
FROM projects AS p
LEFT JOIN fin AS f ON f.project_id = p.project_id
GROUP BY p.project_id
ORDER BY p.project_id;
