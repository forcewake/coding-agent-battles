WITH RECURSIVE
ranked AS (
    SELECT j.*,
           ROW_NUMBER() OVER (
               PARTITION BY j.job_id
               ORDER BY j.batch DESC, j.revision DESC
           ) AS rn
    FROM jobs AS j
    WHERE j.batch <= :as_of
),
retained AS (
    SELECT *
    FROM ranked
    WHERE rn = 1 AND voided = 0
),
days(day) AS (
    SELECT 0
    UNION ALL
    SELECT day + 1
    FROM days
    WHERE day + 1 < :end_day
),
project_usage AS (
    SELECT r.project_id,
           d.day,
           SUM((MIN(COALESCE(r.end_s, :end_day * 86400), (d.day + 1) * 86400)
                - MAX(r.start_s, d.day * 86400)) * r.cents_per_hour) AS numerator
    FROM retained AS r
    JOIN days AS d
      ON r.start_s < (d.day + 1) * 86400
     AND COALESCE(r.end_s, :end_day * 86400) > d.day * 86400
    GROUP BY r.project_id, d.day
),
gross_day AS (
    SELECT p.project_id,
           p.account_id,
           d.day,
           COALESCE((
               SELECT (u.numerator + 1800) / 3600
               FROM project_usage AS u
               WHERE u.project_id = p.project_id
                 AND u.day = d.day
           ), 0) AS gross
    FROM projects AS p
    CROSS JOIN days AS d
),
account_gross_day AS (
    SELECT account_id, day, SUM(gross) AS account_gross
    FROM gross_day
    GROUP BY account_id, day
),
floor_alloc AS (
    SELECT g.project_id,
           g.account_id,
           g.day,
           g.gross,
           ag.account_gross,
           a.daily_cap,
           CASE
               WHEN ag.account_gross > a.daily_cap
               THEN (a.daily_cap * g.gross) / ag.account_gross
               ELSE g.gross
           END AS floor_charge,
           CASE
               WHEN ag.account_gross > a.daily_cap
               THEN (a.daily_cap * g.gross) % ag.account_gross
               ELSE 0
           END AS remainder
    FROM gross_day AS g
    JOIN account_gross_day AS ag
      ON ag.account_id = g.account_id AND ag.day = g.day
    JOIN accounts AS a
      ON a.account_id = g.account_id
),
floor_totals AS (
    SELECT account_id, day, SUM(floor_charge) AS floor_total
    FROM floor_alloc
    GROUP BY account_id, day
),
charge_day AS (
    SELECT f.project_id,
           f.account_id,
           f.day,
           f.gross,
           CASE
               WHEN f.account_gross <= f.daily_cap THEN f.gross
               ELSE f.floor_charge + CASE
                   WHEN 1 + (
                       SELECT COUNT(*)
                       FROM floor_alloc AS x
                       WHERE x.account_id = f.account_id
                         AND x.day = f.day
                         AND (
                             x.remainder > f.remainder
                             OR (x.remainder = f.remainder
                                 AND x.project_id < f.project_id)
                         )
                   ) <= f.daily_cap - ft.floor_total
                   THEN 1 ELSE 0
               END
           END AS charge
    FROM floor_alloc AS f
    JOIN floor_totals AS ft
      ON ft.account_id = f.account_id AND ft.day = f.day
),
grant_day AS (
    SELECT account_id, day, SUM(cents) AS cents
    FROM credits
    GROUP BY account_id, day
),
project_min AS (
    SELECT account_id, MIN(project_id) AS project_id
    FROM projects
    GROUP BY account_id
),
project_sequence AS (
    SELECT p.account_id,
           p.project_id,
           (
               SELECT MIN(p2.project_id)
               FROM projects AS p2
               WHERE p2.account_id = p.account_id
                 AND p2.project_id > p.project_id
           ) AS next_project
    FROM projects AS p
),
seed_values AS (
    SELECT m.account_id,
           m.project_id,
           0 AS day,
           COALESCE(c.charge, 0) AS charge,
           0 AS g0,
           0 AS g1,
           COALESCE(g.cents, 0) AS g2
    FROM project_min AS m
    LEFT JOIN charge_day AS c
      ON c.account_id = m.account_id
     AND c.day = 0
     AND c.project_id = m.project_id
    LEFT JOIN grant_day AS g
      ON g.account_id = m.account_id
     AND g.day = 0
),
seed_calc AS (
    SELECT *,
           MIN(charge, g0) AS u0,
           0 AS u1,
           0 AS u2
    FROM seed_values
),
seed_calc2 AS (
    SELECT *,
           MIN(charge - u0, g1) AS u1b,
           0 AS u2b
    FROM seed_calc
),
seed_final AS (
    SELECT account_id,
           day,
           project_id,
           g0 - u0 AS g0_after,
           g1 - u1b AS g1_after,
           g2 - MIN(charge - u0 - u1b, g2) AS g2_after,
           u0 + u1b + MIN(charge - u0 - u1b, g2) AS credit,
           charge - (u0 + u1b + MIN(charge - u0 - u1b, g2)) AS due
    FROM seed_calc2
),
credit_sim(account_id, day, project_id, g0, g1, g2, credit, due) AS (
    SELECT account_id,
           day,
           project_id,
           g0_after,
           g1_after,
           g2_after,
           credit,
           due
    FROM seed_final

    UNION ALL

    SELECT s.account_id,
           CASE
               WHEN ps.next_project IS NOT NULL THEN s.day
               ELSE s.day + 1
           END AS next_day,
           CASE
               WHEN ps.next_project IS NOT NULL THEN ps.next_project
               ELSE pm.project_id
           END AS next_project,
           CASE
               WHEN ps.next_project IS NOT NULL THEN s.g0
               ELSE s.g1
           END
           - MIN(
               COALESCE(cd.charge, 0),
               CASE
                   WHEN ps.next_project IS NOT NULL THEN s.g0
                   ELSE s.g1
               END
           ) AS g0_after,
           CASE
               WHEN ps.next_project IS NOT NULL THEN s.g1
               ELSE s.g2
           END
           - MIN(
               COALESCE(cd.charge, 0)
               - MIN(
                   COALESCE(cd.charge, 0),
                   CASE
                       WHEN ps.next_project IS NOT NULL THEN s.g0
                       ELSE s.g1
                   END
                 ),
               CASE
                   WHEN ps.next_project IS NOT NULL THEN s.g1
                   ELSE s.g2
               END
           ) AS g1_after,
           CASE
               WHEN ps.next_project IS NOT NULL THEN s.g2
               ELSE COALESCE(gd.cents, 0)
           END
           - MIN(
               COALESCE(cd.charge, 0)
               - MIN(COALESCE(cd.charge, 0),
                     CASE
                         WHEN ps.next_project IS NOT NULL THEN s.g0
                         ELSE s.g1
                     END)
               - MIN(
                   COALESCE(cd.charge, 0)
                   - MIN(COALESCE(cd.charge, 0),
                         CASE
                             WHEN ps.next_project IS NOT NULL THEN s.g0
                             ELSE s.g1
                         END),
                   CASE
                       WHEN ps.next_project IS NOT NULL THEN s.g1
                       ELSE s.g2
                   END
                 ),
               CASE
                   WHEN ps.next_project IS NOT NULL THEN s.g2
                   ELSE COALESCE(gd.cents, 0)
               END
           ) AS g2_after,
           MIN(
               COALESCE(cd.charge, 0),
               CASE
                   WHEN ps.next_project IS NOT NULL THEN s.g0
                   ELSE s.g1
               END
           )
           + MIN(
               COALESCE(cd.charge, 0)
               - MIN(COALESCE(cd.charge, 0),
                     CASE
                         WHEN ps.next_project IS NOT NULL THEN s.g0
                         ELSE s.g1
                     END),
               CASE
                   WHEN ps.next_project IS NOT NULL THEN s.g1
                   ELSE s.g2
               END
           )
           + MIN(
               COALESCE(cd.charge, 0)
               - MIN(COALESCE(cd.charge, 0),
                     CASE
                         WHEN ps.next_project IS NOT NULL THEN s.g0
                         ELSE s.g1
                     END)
               - MIN(
                   COALESCE(cd.charge, 0)
                   - MIN(COALESCE(cd.charge, 0),
                         CASE
                             WHEN ps.next_project IS NOT NULL THEN s.g0
                             ELSE s.g1
                         END),
                   CASE
                       WHEN ps.next_project IS NOT NULL THEN s.g1
                       ELSE s.g2
                   END
                 ),
               CASE
                   WHEN ps.next_project IS NOT NULL THEN s.g2
                   ELSE COALESCE(gd.cents, 0)
               END
           ) AS credit,
           COALESCE(cd.charge, 0)
           - (
               MIN(
                   COALESCE(cd.charge, 0),
                   CASE
                       WHEN ps.next_project IS NOT NULL THEN s.g0
                       ELSE s.g1
                   END
               )
               + MIN(
                   COALESCE(cd.charge, 0)
                   - MIN(COALESCE(cd.charge, 0),
                         CASE
                             WHEN ps.next_project IS NOT NULL THEN s.g0
                             ELSE s.g1
                         END),
                   CASE
                       WHEN ps.next_project IS NOT NULL THEN s.g1
                       ELSE s.g2
                   END
               )
               + MIN(
                   COALESCE(cd.charge, 0)
                   - MIN(COALESCE(cd.charge, 0),
                         CASE
                             WHEN ps.next_project IS NOT NULL THEN s.g0
                             ELSE s.g1
                         END)
                   - MIN(
                       COALESCE(cd.charge, 0)
                       - MIN(COALESCE(cd.charge, 0),
                             CASE
                                 WHEN ps.next_project IS NOT NULL THEN s.g0
                                 ELSE s.g1
                             END),
                       CASE
                           WHEN ps.next_project IS NOT NULL THEN s.g1
                           ELSE s.g2
                       END
                     ),
                   CASE
                       WHEN ps.next_project IS NOT NULL THEN s.g2
                       ELSE COALESCE(gd.cents, 0)
                   END
               )
           ) AS due
    FROM credit_sim AS s
    JOIN project_sequence AS ps
      ON ps.account_id = s.account_id
     AND ps.project_id = s.project_id
    JOIN project_min AS pm
      ON pm.account_id = s.account_id
    LEFT JOIN charge_day AS cd
      ON cd.account_id = s.account_id
     AND cd.day = CASE
                      WHEN ps.next_project IS NOT NULL THEN s.day
                      ELSE s.day + 1
                  END
     AND cd.project_id = CASE
                             WHEN ps.next_project IS NOT NULL THEN ps.next_project
                             ELSE pm.project_id
                         END
    LEFT JOIN grant_day AS gd
      ON gd.account_id = s.account_id
     AND gd.day = s.day + 1
     AND ps.next_project IS NULL
    WHERE (ps.next_project IS NOT NULL)
       OR s.day + 1 < :end_day
),
gross_summary AS (
    SELECT project_id,
           SUM(gross) AS gross_cents,
           SUM(gross - charge) AS waived_cents
    FROM charge_day
    WHERE day >= :first_day AND day < :end_day
    GROUP BY project_id
),
credit_summary AS (
    SELECT project_id,
           SUM(credit) AS credit_cents,
           SUM(due) AS due_cents
    FROM credit_sim
    WHERE day >= :first_day AND day < :end_day
    GROUP BY project_id
)
SELECT p.project_id,
       COALESCE(g.gross_cents, 0) AS gross_cents,
       COALESCE(g.waived_cents, 0) AS waived_cents,
       COALESCE(c.credit_cents, 0) AS credit_cents,
       COALESCE(c.due_cents, 0) AS due_cents
FROM projects AS p
LEFT JOIN gross_summary AS g ON g.project_id = p.project_id
LEFT JOIN credit_summary AS c ON c.project_id = p.project_id
ORDER BY p.project_id;
