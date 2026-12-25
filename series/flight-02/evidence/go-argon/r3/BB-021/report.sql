WITH RECURSIVE
days(day) AS (
    SELECT 0
    WHERE :end_day > 0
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
        job_id,
        project_id,
        start_s,
        end_s,
        cents_per_hour
    FROM ranked_jobs
    WHERE rn = 1 AND voided = 0
),
raw_proj_day AS (
    SELECT
        j.project_id,
        d.day,
        SUM(
            (
                MIN(COALESCE(j.end_s, (d.day + 1) * 86400), (d.day + 1) * 86400)
                - MAX(j.start_s, d.day * 86400)
            ) * j.cents_per_hour
        ) AS raw_num
    FROM active_jobs AS j
    JOIN days AS d
      ON j.start_s < (d.day + 1) * 86400
     AND (j.end_s IS NULL OR j.end_s > d.day * 86400)
    GROUP BY j.project_id, d.day
),
proj_gross AS (
    SELECT
        p.project_id,
        p.account_id,
        d.day,
        CASE
            WHEN r.raw_num IS NULL THEN 0
            ELSE (r.raw_num + 1800) / 3600
        END AS gross
    FROM projects AS p
    CROSS JOIN days AS d
    LEFT JOIN raw_proj_day AS r
      ON r.project_id = p.project_id
     AND r.day = d.day
),
proj_cap_prep AS (
    SELECT
        pg.project_id,
        pg.account_id,
        pg.day,
        pg.gross,
        a.daily_cap,
        SUM(pg.gross) OVER (PARTITION BY pg.account_id, pg.day) AS acct_gross
    FROM proj_gross AS pg
    JOIN accounts AS a
      ON a.account_id = pg.account_id
),
proj_cap_ranked AS (
    SELECT
        project_id,
        account_id,
        day,
        gross,
        daily_cap,
        acct_gross,
        CASE
            WHEN acct_gross > daily_cap THEN (daily_cap * gross) / acct_gross
            ELSE gross
        END AS base_charge,
        ROW_NUMBER() OVER (
            PARTITION BY account_id, day
            ORDER BY
                CASE
                    WHEN acct_gross > daily_cap THEN (daily_cap * gross) % acct_gross
                    ELSE 0
                END DESC,
                project_id ASC
        ) AS rem_rank,
        SUM(
            CASE
                WHEN acct_gross > daily_cap THEN (daily_cap * gross) / acct_gross
                ELSE 0
            END
        ) OVER (PARTITION BY account_id, day) AS sum_base_capped
    FROM proj_cap_prep
),
proj_charges AS (
    SELECT
        project_id,
        account_id,
        day,
        gross,
        CASE
            WHEN acct_gross > daily_cap THEN
                base_charge + CASE WHEN rem_rank <= (daily_cap - sum_base_capped) THEN 1 ELSE 0 END
            ELSE
                gross
        END AS charge
    FROM proj_cap_ranked
),
acct_charges AS (
    SELECT
        account_id,
        day,
        SUM(charge) AS total_charge
    FROM proj_charges
    GROUP BY account_id, day
),
daily_grants AS (
    SELECT
        account_id,
        day,
        SUM(cents) AS grant_cents
    FROM credits
    WHERE day >= 0 AND day < :end_day
    GROUP BY account_id, day
),
credit_state(account_id, day, b2, b1, b0) AS (
    SELECT
        a.account_id,
        0 AS day,
        0 AS b2,
        0 AS b1,
        COALESCE(dg.grant_cents, 0) AS b0
    FROM accounts AS a
    LEFT JOIN daily_grants AS dg
      ON dg.account_id = a.account_id
     AND dg.day = 0
    WHERE :end_day > 0
    UNION ALL
    SELECT
        cs.account_id,
        cs.day + 1 AS day,
        MAX(0, cs.b1 - MAX(0, COALESCE(ac.total_charge, 0) - cs.b2)) AS b2,
        MAX(0, cs.b0 - MAX(0, COALESCE(ac.total_charge, 0) - cs.b2 - cs.b1)) AS b1,
        COALESCE(dg.grant_cents, 0) AS b0
    FROM credit_state AS cs
    LEFT JOIN acct_charges AS ac
      ON ac.account_id = cs.account_id
     AND ac.day = cs.day
    LEFT JOIN daily_grants AS dg
      ON dg.account_id = cs.account_id
     AND dg.day = cs.day + 1
    WHERE cs.day + 1 < :end_day
),
period_charges AS (
    SELECT
        pc.project_id,
        pc.account_id,
        pc.day,
        pc.gross,
        pc.gross - pc.charge AS waived,
        pc.charge,
        COALESCE(
            SUM(pc.charge) OVER (
                PARTITION BY pc.account_id, pc.day
                ORDER BY pc.project_id ASC
                ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING
            ),
            0
        ) AS prior_charge,
        cs.b2 + cs.b1 + cs.b0 AS avail_credit
    FROM proj_charges AS pc
    JOIN credit_state AS cs
      ON cs.account_id = pc.account_id
     AND cs.day = pc.day
    WHERE pc.day >= :first_day AND pc.day < :end_day
),
period_settled AS (
    SELECT
        project_id,
        gross,
        waived,
        MIN(charge, MAX(0, avail_credit - prior_charge)) AS credit_used,
        charge - MIN(charge, MAX(0, avail_credit - prior_charge)) AS due
    FROM period_charges
)
SELECT
    p.project_id AS project_id,
    COALESCE(SUM(ps.gross), 0) AS gross_cents,
    COALESCE(SUM(ps.waived), 0) AS waived_cents,
    COALESCE(SUM(ps.credit_used), 0) AS credit_cents,
    COALESCE(SUM(ps.due), 0) AS due_cents
FROM projects AS p
LEFT JOIN period_settled AS ps
  ON ps.project_id = p.project_id
GROUP BY p.project_id
ORDER BY p.project_id ASC;
