WITH intervals(service_id, starts_at, ends_at, outage, maint) AS (
    SELECT service_id, starts_at, ends_at, 1, 0 FROM outages
    UNION ALL
    SELECT service_id, starts_at, ends_at, 0, 1 FROM maintenance
),
clipped AS (
    SELECT service_id, MAX(starts_at, :period_start) AS lo,
           MIN(COALESCE(ends_at, :period_end), :period_end) AS hi,
           outage, maint
    FROM intervals
),
edges(service_id, t, outage_delta, maint_delta) AS (
    SELECT service_id, lo, outage, maint FROM clipped WHERE lo < hi
    UNION ALL
    SELECT service_id, hi, -outage, -maint FROM clipped WHERE lo < hi
),
changes AS (
    SELECT service_id, t, SUM(outage_delta) AS outages, SUM(maint_delta) AS maintenance
    FROM edges
    GROUP BY service_id, t
),
segments AS (
    SELECT service_id, t, LEAD(t) OVER timeline AS next_t,
           SUM(outages) OVER timeline AS active_outages,
           SUM(maintenance) OVER timeline AS active_maintenance
    FROM changes
    WINDOW timeline AS (PARTITION BY service_id ORDER BY t)
)
SELECT s.service_id, COALESCE(SUM(g.next_t - g.t), 0) AS downtime_seconds
FROM services AS s
LEFT JOIN segments AS g ON g.service_id = s.service_id
                       AND g.active_outages > 0 AND g.active_maintenance = 0
GROUP BY s.service_id
ORDER BY s.service_id;
