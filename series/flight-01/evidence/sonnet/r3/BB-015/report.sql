WITH clipped AS (
    SELECT service_id,
           MAX(starts_at, :period_start) AS from_at,
           MIN(COALESCE(ends_at, :period_end), :period_end) AS to_at,
           1 AS outage,
           0 AS maint
    FROM outages
    UNION ALL
    SELECT service_id,
           MAX(starts_at, :period_start),
           MIN(COALESCE(ends_at, :period_end), :period_end),
           0,
           1
    FROM maintenance
),
edges AS (
    SELECT service_id, from_at AS at, outage, maint
    FROM clipped
    WHERE from_at < to_at
    UNION ALL
    SELECT service_id, to_at, -outage, -maint
    FROM clipped
    WHERE from_at < to_at
),
points AS (
    SELECT service_id, at, SUM(outage) AS outage, SUM(maint) AS maint
    FROM edges
    GROUP BY service_id, at
),
spans AS (
    SELECT service_id,
           LEAD(at) OVER timeline - at AS seconds,
           SUM(outage) OVER timeline AS open_outages,
           SUM(maint) OVER timeline AS open_maint
    FROM points
    WINDOW timeline AS (PARTITION BY service_id ORDER BY at)
)
SELECT s.service_id,
       COALESCE(SUM(CASE WHEN p.open_outages > 0 AND p.open_maint = 0 THEN p.seconds END), 0)
           AS downtime_seconds
FROM services AS s
LEFT JOIN spans AS p ON p.service_id = s.service_id
GROUP BY s.service_id
ORDER BY s.service_id;
