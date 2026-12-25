-- Sweep each service's timeline: every clipped interval contributes an opening
-- and a closing edge, and running totals give the number of outages and
-- maintenance windows covering the stretch up to the next edge.
WITH spans(service_id, a, b, is_maint) AS (
    SELECT service_id,
           MAX(starts_at, :period_start),
           MIN(COALESCE(ends_at, :period_end), :period_end),
           0
    FROM outages
    WHERE service_id IN (SELECT service_id FROM services)
    UNION ALL
    SELECT service_id,
           MAX(starts_at, :period_start),
           MIN(COALESCE(ends_at, :period_end), :period_end),
           1
    FROM maintenance
    WHERE service_id IN (SELECT service_id FROM services)
),
edges(service_id, t, d_out, d_maint) AS (
    -- A neutral edge keeps services without any interval in the report.
    SELECT service_id, :period_start, 0, 0 FROM services
    UNION ALL
    SELECT service_id, a, 1 - is_maint, is_maint FROM spans WHERE a < b
    UNION ALL
    SELECT service_id, b, is_maint - 1, -is_maint FROM spans WHERE a < b
),
sweep AS (
    -- The default frame includes every edge at the same second, so tied rows
    -- share the totals and all but one of them span zero seconds.
    SELECT service_id,
           t,
           SUM(d_out) OVER (PARTITION BY service_id ORDER BY t) AS n_out,
           SUM(d_maint) OVER (PARTITION BY service_id ORDER BY t) AS n_maint,
           LEAD(t) OVER (PARTITION BY service_id ORDER BY t) AS next_t
    FROM edges
)
SELECT service_id,
       COALESCE(SUM(CASE WHEN n_out > 0 AND n_maint = 0 THEN next_t - t END), 0)
           AS downtime_seconds
FROM sweep
GROUP BY service_id
ORDER BY service_id;
