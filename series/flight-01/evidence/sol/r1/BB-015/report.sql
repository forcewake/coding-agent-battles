WITH clipped AS (
    SELECT service_id,
           MAX(starts_at, :period_start) AS start_at,
           MIN(COALESCE(ends_at, :period_end), :period_end) AS end_at,
           1 AS outage, 0 AS maintenance
    FROM outages
    UNION ALL
    SELECT service_id,
           MAX(starts_at, :period_start),
           MIN(COALESCE(ends_at, :period_end), :period_end),
           0, 1
    FROM maintenance
),
boundaries AS (
    SELECT service_id, start_at AS at, outage, maintenance
    FROM clipped
    WHERE start_at < end_at
    UNION ALL
    SELECT service_id, end_at, -outage, -maintenance
    FROM clipped
    WHERE start_at < end_at
),
changes AS (
    SELECT service_id, at,
           SUM(outage) AS outages_change,
           SUM(maintenance) AS maintenance_change
    FROM boundaries
    GROUP BY service_id, at
),
segments AS (
    SELECT service_id, at,
           LEAD(at) OVER timeline AS next_at,
           SUM(outages_change) OVER timeline AS outages_active,
           SUM(maintenance_change) OVER timeline AS maintenance_active
    FROM changes
    WINDOW timeline AS (
        PARTITION BY service_id ORDER BY at ROWS UNBOUNDED PRECEDING
    )
),
downtime AS (
    SELECT service_id, SUM(next_at - at) AS downtime_seconds
    FROM segments
    WHERE outages_active > 0 AND maintenance_active = 0
    GROUP BY service_id
)
SELECT s.service_id, COALESCE(d.downtime_seconds, 0) AS downtime_seconds
FROM services AS s
LEFT JOIN downtime AS d ON d.service_id = s.service_id
ORDER BY s.service_id;
