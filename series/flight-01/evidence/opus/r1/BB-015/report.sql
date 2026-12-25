WITH clipped(service_id, is_outage, s, e) AS (
    SELECT service_id, 1,
           MAX(starts_at, :period_start),
           MIN(COALESCE(ends_at, :period_end), :period_end)
    FROM outages
    UNION ALL
    SELECT service_id, 0,
           MAX(starts_at, :period_start),
           MIN(COALESCE(ends_at, :period_end), :period_end)
    FROM maintenance
),
edges(service_id, t, outage_delta, maintenance_delta) AS (
    SELECT service_id, s, is_outage, 1 - is_outage FROM clipped WHERE s < e
    UNION ALL
    SELECT service_id, e, -is_outage, is_outage - 1 FROM clipped WHERE s < e
),
points(service_id, t, outage_delta, maintenance_delta) AS (
    SELECT service_id, t, SUM(outage_delta), SUM(maintenance_delta)
    FROM edges
    GROUP BY service_id, t
),
segments(service_id, seconds, outages_open, maintenance_open) AS (
    SELECT service_id,
           LEAD(t) OVER w - t,
           SUM(outage_delta) OVER w,
           SUM(maintenance_delta) OVER w
    FROM points
    WINDOW w AS (PARTITION BY service_id ORDER BY t)
),
downtime(service_id, seconds) AS (
    SELECT service_id, SUM(seconds)
    FROM segments
    WHERE outages_open > 0 AND maintenance_open = 0
    GROUP BY service_id
)
SELECT s.service_id AS service_id,
       COALESCE(d.seconds, 0) AS downtime_seconds
FROM services AS s
LEFT JOIN downtime AS d ON d.service_id = s.service_id
ORDER BY s.service_id;
