WITH
outage_bounds(service_id, starts_at, ends_at) AS (
    SELECT service_id,
           MAX(starts_at, :period_start),
           MIN(COALESCE(ends_at, :period_end), :period_end)
    FROM outages
    WHERE starts_at < :period_end
      AND (ends_at IS NULL OR ends_at > :period_start)
),
maintenance_bounds(service_id, starts_at, ends_at) AS (
    SELECT service_id,
           MAX(starts_at, :period_start),
           MIN(COALESCE(ends_at, :period_end), :period_end)
    FROM maintenance
    WHERE starts_at < :period_end
      AND (ends_at IS NULL OR ends_at > :period_start)
),
events(service_id, point, outage_delta, maintenance_delta) AS (
    SELECT service_id, starts_at, 1, 0 FROM outage_bounds
    UNION ALL
    SELECT service_id, ends_at, -1, 0 FROM outage_bounds
    UNION ALL
    SELECT service_id, starts_at, 0, 1 FROM maintenance_bounds
    UNION ALL
    SELECT service_id, ends_at, 0, -1 FROM maintenance_bounds
),
boundaries(service_id, point, outage_delta, maintenance_delta) AS (
    SELECT service_id,
           point,
           SUM(outage_delta),
           SUM(maintenance_delta)
    FROM events
    GROUP BY service_id, point
),
states(service_id, point, next_point, active_outages, active_maintenance) AS (
    SELECT service_id,
           point,
           LEAD(point) OVER (PARTITION BY service_id ORDER BY point),
           SUM(outage_delta) OVER (
               PARTITION BY service_id ORDER BY point
               ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
           ),
           SUM(maintenance_delta) OVER (
               PARTITION BY service_id ORDER BY point
               ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
           )
    FROM boundaries
),
downtime(service_id, downtime_seconds) AS (
    SELECT service_id, SUM(next_point - point)
    FROM states
    WHERE active_outages > 0
      AND active_maintenance = 0
      AND next_point IS NOT NULL
    GROUP BY service_id
)
SELECT s.service_id,
       CAST(COALESCE(d.downtime_seconds, 0) AS INTEGER) AS downtime_seconds
FROM services AS s
LEFT JOIN downtime AS d ON d.service_id = s.service_id
ORDER BY s.service_id;
