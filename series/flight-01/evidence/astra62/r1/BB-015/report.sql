WITH intervals AS (
    SELECT service_id, starts_at, ends_at, 1 AS outage, 0 AS maint FROM outages
    UNION ALL
    SELECT service_id, starts_at, ends_at, 0, 1 FROM maintenance
),
clipped AS (
    SELECT service_id, MAX(starts_at, :period_start) AS lo,
           MIN(COALESCE(ends_at, :period_end), :period_end) AS hi,
           outage, maint
    FROM intervals
),
edges AS (
    SELECT service_id, lo AS t, outage AS od, maint AS md FROM clipped WHERE lo < hi
    UNION ALL
    SELECT service_id, hi, -outage, -maint FROM clipped WHERE lo < hi
),
spans AS (
    SELECT service_id, t, LEAD(t) OVER timeline AS next_t,
           SUM(SUM(od)) OVER timeline AS outage_count,
           SUM(SUM(md)) OVER timeline AS maintenance_count
    FROM edges
    GROUP BY service_id, t
    WINDOW timeline AS (PARTITION BY service_id ORDER BY t)
)
SELECT s.service_id, COALESCE(SUM(spans.next_t - spans.t), 0) AS downtime_seconds
FROM services AS s
LEFT JOIN spans ON spans.service_id = s.service_id
               AND spans.outage_count > 0 AND spans.maintenance_count = 0
GROUP BY s.service_id
ORDER BY s.service_id;
