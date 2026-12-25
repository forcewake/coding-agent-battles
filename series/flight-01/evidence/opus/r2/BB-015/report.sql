-- Sweep over the clipped interval boundaries of each service, tracking how
-- many outages and maintenance windows are open between adjacent boundaries.
WITH intervals(service_id, starts_at, ends_at, is_outage, is_maintenance) AS (
    SELECT service_id,
           MAX(starts_at, :period_start),
           MIN(COALESCE(ends_at, :period_end), :period_end),
           1, 0
    FROM outages
    WHERE starts_at < :period_end
      AND (ends_at IS NULL OR ends_at > :period_start)
    UNION ALL
    SELECT service_id,
           MAX(starts_at, :period_start),
           MIN(COALESCE(ends_at, :period_end), :period_end),
           0, 1
    FROM maintenance
    WHERE starts_at < :period_end
      AND (ends_at IS NULL OR ends_at > :period_start)
),
changes(service_id, at, outage_change, maintenance_change) AS (
    SELECT service_id, starts_at, is_outage, is_maintenance FROM intervals
    UNION ALL
    SELECT service_id, ends_at, -is_outage, -is_maintenance FROM intervals
),
-- One row per boundary, so the running totals never depend on tie order.
boundaries AS (
    SELECT service_id, at,
           SUM(outage_change) AS outage_change,
           SUM(maintenance_change) AS maintenance_change
    FROM changes
    GROUP BY service_id, at
),
segments AS (
    SELECT service_id, at,
           LEAD(at) OVER w AS next_at,
           SUM(outage_change) OVER w AS open_outages,
           SUM(maintenance_change) OVER w AS open_maintenance
    FROM boundaries
    WINDOW w AS (PARTITION BY service_id ORDER BY at)
),
downtime AS (
    SELECT service_id, SUM(next_at - at) AS seconds
    FROM segments
    WHERE open_outages > 0 AND open_maintenance = 0
    GROUP BY service_id
)
SELECT s.service_id AS service_id,
       COALESCE(d.seconds, 0) AS downtime_seconds
FROM services AS s
LEFT JOIN downtime AS d ON d.service_id = s.service_id
ORDER BY s.service_id;
