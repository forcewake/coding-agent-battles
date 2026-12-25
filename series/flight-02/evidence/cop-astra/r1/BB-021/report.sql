WITH RECURSIVE
    days(day) AS (
        VALUES(0) UNION ALL SELECT day + 1 FROM days WHERE day + 1 < :end_day
    ),
    snapshots AS (
        SELECT *, ROW_NUMBER() OVER (
            PARTITION BY job_id ORDER BY batch DESC, revision DESC
        ) AS rn
        FROM jobs WHERE batch <= :as_of
    ),
    usage AS (
        SELECT p.account_id, p.project_id, d.day, a.daily_cap,
               (COALESCE(SUM((MIN(COALESCE(j.end_s, :end_day * 86400), (d.day + 1) * 86400)
                           - MAX(j.start_s, d.day * 86400)) * j.cents_per_hour), 0) + 1800) / 3600 AS gross
        FROM projects p JOIN accounts a USING (account_id) CROSS JOIN days d
        LEFT JOIN snapshots j ON j.project_id = p.project_id AND j.rn = 1 AND j.voided = 0
             AND j.start_s < (d.day + 1) * 86400 AND (j.end_s IS NULL OR j.end_s > d.day * 86400)
        GROUP BY p.project_id, d.day
    ),
    totals AS (
        SELECT *, SUM(gross) OVER (PARTITION BY account_id, day) AS total FROM usage
    ),
    shares AS (
        SELECT *, CASE WHEN total > daily_cap THEN daily_cap * gross / total ELSE gross END AS base,
               ROW_NUMBER() OVER (PARTITION BY account_id, day
                   ORDER BY daily_cap * gross % total DESC, project_id) AS priority
        FROM totals
    ),
    charges AS (
        SELECT *, base + (priority <= MIN(total, daily_cap)
                    - SUM(base) OVER (PARTITION BY account_id, day)) AS charge
        FROM shares
    ),
    grants AS (
        SELECT account_id, day, SUM(cents) AS issued FROM credits GROUP BY account_id, day
    ),
    daily AS (
        SELECT account_id, day, SUM(charge) AS cost, COALESCE(issued, 0) AS issued
        FROM charges LEFT JOIN grants USING (account_id, day)
        GROUP BY account_id, day
    ),
    -- After payment only yesterday's and today's grants can carry forward.
    wallet(account_id, day, older, newer, spent) AS (
        SELECT account_id, -1, 0, 0, 0 FROM accounts
        UNION ALL
        SELECT d.account_id, d.day,
               MAX(0, w.newer - MAX(0, d.cost - w.older)),
               MAX(0, d.issued - MAX(0, d.cost - w.older - w.newer)),
               MIN(d.cost, w.older + w.newer + d.issued)
        FROM wallet w JOIN daily d ON d.account_id = w.account_id AND d.day = w.day + 1
    ),
    paid AS (
        SELECT project_id, gross, charge,
               MIN(charge, MAX(0, spent + charge - SUM(charge) OVER (
                   PARTITION BY account_id, day ORDER BY project_id
               ))) AS applied
        FROM charges JOIN wallet USING (account_id, day)
        WHERE day >= :first_day
    )
SELECT project_id, SUM(gross) AS gross_cents, SUM(gross - charge) AS waived_cents,
       SUM(applied) AS credit_cents, SUM(charge - applied) AS due_cents
FROM paid GROUP BY project_id ORDER BY project_id;
