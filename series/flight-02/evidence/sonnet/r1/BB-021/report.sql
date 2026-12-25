WITH RECURSIVE
days(d) AS (
    SELECT 0
    UNION ALL
    SELECT d + 1 FROM days WHERE d + 1 < :end_day
),
ranked AS (
    SELECT job_id, project_id, start_s, end_s, cents_per_hour, voided,
           ROW_NUMBER() OVER (PARTITION BY job_id ORDER BY batch DESC, revision DESC) AS rn
    FROM jobs
    WHERE batch <= :as_of
),
usage AS (
    SELECT j.project_id, days.d,
           (SUM((MIN(COALESCE(j.end_s, :end_day * 86400), (days.d + 1) * 86400)
                 - MAX(j.start_s, days.d * 86400)) * j.cents_per_hour) + 1800) / 3600 AS gross
    FROM ranked AS j
    JOIN days ON j.start_s < (days.d + 1) * 86400
             AND COALESCE(j.end_s, :end_day * 86400) > days.d * 86400
    WHERE j.rn = 1 AND j.voided = 0
    GROUP BY j.project_id, days.d
),
project_days AS (
    SELECT p.project_id, p.account_id, days.d, COALESCE(u.gross, 0) AS gross
    FROM projects AS p
    CROSS JOIN days
    LEFT JOIN usage AS u ON u.project_id = p.project_id AND u.d = days.d
),
totals AS (
    SELECT pd.project_id, pd.account_id, pd.d, pd.gross, a.daily_cap AS cap,
           SUM(pd.gross) OVER (PARTITION BY pd.account_id, pd.d) AS account_gross
    FROM project_days AS pd
    JOIN accounts AS a ON a.account_id = pd.account_id
),
shares AS (
    SELECT project_id, account_id, d, gross, cap, account_gross,
           CASE WHEN account_gross > cap THEN cap * gross / account_gross ELSE gross END AS base,
           CASE WHEN account_gross > cap THEN cap * gross % account_gross ELSE 0 END AS remainder
    FROM totals
),
ordered AS (
    SELECT project_id, account_id, d, gross, cap, account_gross, base,
           ROW_NUMBER() OVER (PARTITION BY account_id, d
                              ORDER BY remainder DESC, project_id) AS position,
           SUM(base) OVER (PARTITION BY account_id, d) AS base_total
    FROM shares
),
charges AS (
    SELECT project_id, account_id, d, gross,
           base + CASE WHEN account_gross > cap AND position <= cap - base_total
                       THEN 1 ELSE 0 END AS charge
    FROM ordered
),
grants AS (
    SELECT account_id, day, SUM(cents) AS cents
    FROM credits
    GROUP BY account_id, day
),
grid AS (
    SELECT c.account_id, c.d, SUM(c.charge) AS charge, COALESCE(MAX(g.cents), 0) AS granted
    FROM charges AS c
    LEFT JOIN grants AS g ON g.account_id = c.account_id AND g.day = c.d
    GROUP BY c.account_id, c.d
    LIMIT -1
),
-- older / middle: unspent grants issued two days and one day before day d.
wallet(account_id, d, charge, older, middle, granted) AS (
    SELECT account_id, d, charge, 0, 0, granted FROM grid WHERE d = 0
    UNION ALL
    SELECT g.account_id, g.d, g.charge,
           MAX(w.middle - MAX(w.charge - w.older, 0), 0),
           MAX(w.granted - MAX(w.charge - w.older - w.middle, 0), 0),
           g.granted
    FROM wallet AS w
    JOIN grid AS g ON g.account_id = w.account_id AND g.d = w.d + 1
),
running AS (
    SELECT project_id, account_id, d, gross, charge,
           SUM(charge) OVER (PARTITION BY account_id, d ORDER BY project_id) - charge AS prior
    FROM charges
),
paid AS (
    SELECT r.project_id, r.d, r.gross, r.charge,
           MAX(MIN(r.charge, MIN(w.charge, w.older + w.middle + w.granted) - r.prior), 0) AS credit
    FROM running AS r
    JOIN wallet AS w ON w.account_id = r.account_id AND w.d = r.d
)
SELECT project_id,
       SUM(CASE WHEN d >= :first_day THEN gross ELSE 0 END) AS gross_cents,
       SUM(CASE WHEN d >= :first_day THEN gross - charge ELSE 0 END) AS waived_cents,
       SUM(CASE WHEN d >= :first_day THEN credit ELSE 0 END) AS credit_cents,
       SUM(CASE WHEN d >= :first_day THEN charge - credit ELSE 0 END) AS due_cents
FROM paid
GROUP BY project_id
ORDER BY project_id;
