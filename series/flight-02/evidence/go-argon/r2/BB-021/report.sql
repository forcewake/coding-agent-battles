WITH RECURSIVE
days(day) AS (
    SELECT 0
    UNION ALL
    SELECT day + 1
    FROM days
    WHERE day + 1 < :end_day
),
ranked_jobs AS (
    SELECT
        job_id,
        project_id,
        start_s,
        end_s,
        cents_per_hour,
        voided,
        ROW_NUMBER() OVER (
            PARTITION BY job_id
            ORDER BY batch DESC, revision DESC
        ) AS rn
    FROM jobs
    WHERE batch <= :as_of
),
active_jobs AS (
    SELECT
        project_id,
        start_s,
        end_s,
        cents_per_hour
    FROM ranked_jobs
    WHERE rn = 1
      AND voided = 0
      AND start_s < :end_day * 86400
      AND (end_s IS NULL OR end_s > 0)
),
project_day_gross AS (
    SELECT
        d.day,
        p.project_id,
        p.account_id,
        a.daily_cap,
        COALESCE(
            (
                SUM(
                    (
                        CASE
                            WHEN j.end_s IS NULL THEN (d.day + 1) * 86400
                            ELSE MIN(j.end_s, (d.day + 1) * 86400)
                        END
                        - MAX(j.start_s, d.day * 86400)
                    ) * j.cents_per_hour
                ) + 1800
            ) / 3600,
            0
        ) AS gross_cents
    FROM days AS d
    CROSS JOIN projects AS p
    JOIN accounts AS a ON a.account_id = p.account_id
    LEFT JOIN active_jobs AS j
        ON j.project_id = p.project_id
       AND j.start_s < (d.day + 1) * 86400
       AND (j.end_s IS NULL OR j.end_s > d.day * 86400)
    GROUP BY d.day, p.project_id, p.account_id, a.daily_cap
),
cap_calc AS (
    SELECT
        day,
        project_id,
        account_id,
        daily_cap,
        gross_cents,
        SUM(gross_cents) OVER (PARTITION BY day, account_id) AS acct_gross
    FROM project_day_gross
),
cap_parts AS (
    SELECT
        day,
        project_id,
        account_id,
        daily_cap,
        gross_cents,
        acct_gross,
        CASE
            WHEN acct_gross > daily_cap THEN (daily_cap * gross_cents) / acct_gross
            ELSE gross_cents
        END AS base_charge,
        CASE
            WHEN acct_gross > daily_cap THEN (daily_cap * gross_cents) % acct_gross
            ELSE 0
        END AS rem_num
    FROM cap_calc
),
cap_ranked AS (
    SELECT
        day,
        project_id,
        account_id,
        daily_cap,
        gross_cents,
        acct_gross,
        base_charge,
        SUM(base_charge) OVER (PARTITION BY day, account_id) AS sum_base_charge,
        ROW_NUMBER() OVER (
            PARTITION BY day, account_id
            ORDER BY rem_num DESC, project_id ASC
        ) AS rem_rank
    FROM cap_parts
),
project_day_charges AS (
    SELECT
        day,
        project_id,
        account_id,
        gross_cents,
        CASE
            WHEN acct_gross > daily_cap THEN
                base_charge + CASE
                    WHEN rem_rank <= daily_cap - sum_base_charge THEN 1
                    ELSE 0
                END
            ELSE gross_cents
        END AS charge_cents
    FROM cap_ranked
),
acct_day_charges AS (
    SELECT
        d.day,
        a.account_id,
        COALESCE(SUM(c.charge_cents), 0) AS acct_charge
    FROM days AS d
    CROSS JOIN accounts AS a
    LEFT JOIN project_day_charges AS c
        ON c.day = d.day AND c.account_id = a.account_id
    GROUP BY d.day, a.account_id
),
acct_day_grants AS (
    SELECT
        account_id,
        day,
        SUM(cents) AS grant_cents
    FROM credits
    WHERE day >= 0 AND day < :end_day
    GROUP BY account_id, day
),
acct_day_inputs AS (
    SELECT
        c.day,
        c.account_id,
        c.acct_charge,
        COALESCE(g.grant_cents, 0) AS grant_0
    FROM acct_day_charges AS c
    LEFT JOIN acct_day_grants AS g
        ON g.account_id = c.account_id AND g.day = c.day
),
credit_ledger(day, account_id, avail_credit, end_m1, end_0) AS (
    SELECT
        i.day,
        i.account_id,
        i.grant_0 AS avail_credit,
        0 AS end_m1,
        MAX(0, i.grant_0 - i.acct_charge) AS end_0
    FROM acct_day_inputs AS i
    WHERE i.day = 0

    UNION ALL

    SELECT
        i.day,
        i.account_id,
        prev.end_m1 + prev.end_0 + i.grant_0 AS avail_credit,
        MAX(0, prev.end_0 - MAX(0, i.acct_charge - prev.end_m1)) AS end_m1,
        MAX(0, i.grant_0 - MAX(0, i.acct_charge - prev.end_m1 - prev.end_0)) AS end_0
    FROM credit_ledger AS prev
    JOIN acct_day_inputs AS i
        ON i.account_id = prev.account_id AND i.day = prev.day + 1
),
project_day_window AS (
    SELECT
        c.day,
        c.project_id,
        c.gross_cents,
        c.gross_cents - c.charge_cents AS waived_cents,
        c.charge_cents,
        l.avail_credit,
        SUM(c.charge_cents) OVER (
            PARTITION BY c.day, c.account_id
            ORDER BY c.project_id ASC
            ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
        ) - c.charge_cents AS prev_charges
    FROM project_day_charges AS c
    JOIN credit_ledger AS l
        ON l.day = c.day AND l.account_id = c.account_id
    WHERE c.day >= :first_day AND c.day < :end_day
),
project_day_paid AS (
    SELECT
        day,
        project_id,
        gross_cents,
        waived_cents,
        charge_cents,
        MIN(charge_cents, MAX(0, avail_credit - prev_charges)) AS credit_cents
    FROM project_day_window
)
SELECT
    p.project_id,
    CAST(COALESCE(SUM(d.gross_cents), 0) AS INTEGER) AS gross_cents,
    CAST(COALESCE(SUM(d.waived_cents), 0) AS INTEGER) AS waived_cents,
    CAST(COALESCE(SUM(d.credit_cents), 0) AS INTEGER) AS credit_cents,
    CAST(COALESCE(SUM(d.charge_cents - d.credit_cents), 0) AS INTEGER) AS due_cents
FROM projects AS p
LEFT JOIN project_day_paid AS d
    ON d.project_id = p.project_id
GROUP BY p.project_id
ORDER BY p.project_id ASC;
