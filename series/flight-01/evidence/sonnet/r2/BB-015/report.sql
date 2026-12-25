WITH clipped AS (
    SELECT service_id,
           MAX(starts_at, :period_start) AS a,
           MIN(COALESCE(ends_at, :period_end), :period_end) AS b,
           1 AS o,
           0 AS m
    FROM outages
    UNION ALL
    SELECT service_id,
           MAX(starts_at, :period_start),
           MIN(COALESCE(ends_at, :period_end), :period_end),
           0,
           1
    FROM maintenance
),
events AS (
    SELECT service_id, a AS t, o, m FROM clipped WHERE a < b
    UNION ALL
    SELECT service_id, b, -o, -m FROM clipped WHERE a < b
),
segments AS (
    SELECT service_id,
           t,
           LEAD(t) OVER (PARTITION BY service_id ORDER BY t) AS next_t,
           SUM(o) OVER (PARTITION BY service_id ORDER BY t) AS outage_depth,
           SUM(m) OVER (PARTITION BY service_id ORDER BY t) AS maintenance_depth
    FROM events
),
totals AS (
    SELECT service_id, SUM(next_t - t) AS downtime
    FROM segments
    WHERE outage_depth > 0 AND maintenance_depth = 0 AND next_t IS NOT NULL
    GROUP BY service_id
)
SELECT s.service_id,
       COALESCE(x.downtime, 0) AS downtime_seconds
FROM services AS s
LEFT JOIN totals AS x ON x.service_id = s.service_id
ORDER BY s.service_id;
