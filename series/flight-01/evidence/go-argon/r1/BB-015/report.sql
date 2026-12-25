WITH clamped_outages AS (
    SELECT service_id,
           MAX(starts_at, :period_start) AS s,
           MIN(COALESCE(ends_at, :period_end), :period_end) AS e
    FROM outages
    WHERE starts_at < :period_end
      AND (ends_at IS NULL OR ends_at > :period_start)
),
clamped_maintenance AS (
    SELECT service_id,
           MAX(starts_at, :period_start) AS s,
           MIN(COALESCE(ends_at, :period_end), :period_end) AS e
    FROM maintenance
    WHERE starts_at < :period_end
      AND (ends_at IS NULL OR ends_at > :period_start)
),
events AS (
    SELECT service_id, s AS t, 1 AS d_out, 0 AS d_maint
    FROM clamped_outages
    WHERE s < e
    UNION ALL
    SELECT service_id, e AS t, -1 AS d_out, 0 AS d_maint
    FROM clamped_outages
    WHERE s < e
    UNION ALL
    SELECT service_id, s AS t, 0 AS d_out, 1 AS d_maint
    FROM clamped_maintenance
    WHERE s < e
    UNION ALL
    SELECT service_id, e AS t, 0 AS d_out, -1 AS d_maint
    FROM clamped_maintenance
    WHERE s < e
),
points AS (
    SELECT service_id,
           t,
           SUM(d_out) AS d_out,
           SUM(d_maint) AS d_maint
    FROM events
    GROUP BY service_id, t
),
segments AS (
    SELECT service_id,
           t,
           LEAD(t) OVER (PARTITION BY service_id ORDER BY t) AS next_t,
           SUM(d_out) OVER (
               PARTITION BY service_id
               ORDER BY t
               ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
           ) AS active_out,
           SUM(d_maint) OVER (
               PARTITION BY service_id
               ORDER BY t
               ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
           ) AS active_maint
    FROM points
),
totals AS (
    SELECT service_id,
           SUM(
               CASE
                   WHEN active_out > 0 AND active_maint = 0 AND next_t IS NOT NULL
                   THEN next_t - t
                   ELSE 0
               END
           ) AS downtime_seconds
    FROM segments
    GROUP BY service_id
)
SELECT s.service_id AS service_id,
       COALESCE(t.downtime_seconds, 0) AS downtime_seconds
FROM services AS s
LEFT JOIN totals AS t ON t.service_id = s.service_id
ORDER BY s.service_id ASC;
