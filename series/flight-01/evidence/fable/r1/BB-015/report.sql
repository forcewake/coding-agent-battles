-- Sweep each service's interval boundaries once instead of pairing rows,
-- so overlapping, nested and repeated intervals count each second once.
WITH clipped(service_id, is_maintenance, from_at, to_at) AS (
    -- Cut every interval to the reporting period. An open end runs to its end.
    SELECT service_id, 0,
           MAX(starts_at, :period_start),
           MIN(COALESCE(ends_at, :period_end), :period_end)
    FROM outages
    WHERE service_id IN (SELECT service_id FROM services)
    UNION ALL
    SELECT service_id, 1,
           MAX(starts_at, :period_start),
           MIN(COALESCE(ends_at, :period_end), :period_end)
    FROM maintenance
    WHERE service_id IN (SELECT service_id FROM services)
),
edges(service_id, at, outage_delta, maintenance_delta) AS (
    SELECT service_id, from_at, 1 - is_maintenance, is_maintenance
    FROM clipped
    WHERE from_at < to_at
    UNION ALL
    SELECT service_id, to_at, is_maintenance - 1, -is_maintenance
    FROM clipped
    WHERE from_at < to_at
),
boundaries(service_id, at, outage_delta, maintenance_delta) AS (
    SELECT service_id, at, SUM(outage_delta), SUM(maintenance_delta)
    FROM edges
    GROUP BY service_id, at
),
sweep(service_id, at, next_at, outages_open, maintenance_open) AS (
    SELECT service_id,
           at,
           LEAD(at) OVER (PARTITION BY service_id ORDER BY at),
           SUM(outage_delta) OVER (PARTITION BY service_id ORDER BY at),
           SUM(maintenance_delta) OVER (PARTITION BY service_id ORDER BY at)
    FROM boundaries
)
SELECT service_id, SUM(seconds) AS downtime_seconds
FROM (
    SELECT service_id, 0 AS seconds
    FROM services
    UNION ALL
    SELECT service_id, next_at - at
    FROM sweep
    WHERE outages_open > 0
      AND maintenance_open = 0
      AND next_at IS NOT NULL
)
GROUP BY service_id
ORDER BY service_id;
