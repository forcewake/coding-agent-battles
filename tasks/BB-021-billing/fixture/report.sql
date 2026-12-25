-- Legacy report totals the submitted usage over the whole statement.
WITH usage AS (
    SELECT project_id,
           SUM((MIN(COALESCE(end_s, :end_day * 86400), :end_day * 86400)
                - MAX(start_s, :first_day * 86400)) * cents_per_hour / 3600) AS cents
    FROM jobs
    WHERE batch <= :as_of AND voided = 0 AND start_s < :end_day * 86400
      AND (end_s IS NULL OR end_s > :first_day * 86400)
    GROUP BY project_id
)
SELECT p.project_id, COALESCE(u.cents, 0) AS gross_cents,
       0 AS waived_cents, 0 AS credit_cents, COALESCE(u.cents, 0) AS due_cents
FROM projects AS p LEFT JOIN usage AS u USING (project_id)
ORDER BY p.project_id;
