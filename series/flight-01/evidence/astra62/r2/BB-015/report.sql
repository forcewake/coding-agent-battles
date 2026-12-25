WITH intervals AS (
    SELECT service_id, MAX(starts_at, :period_start) AS lo,
           MIN(COALESCE(ends_at, :period_end), :period_end) AS hi,
           1 AS outage, 0 AS maint
    FROM outages
    UNION ALL
    SELECT service_id, MAX(starts_at, :period_start),
           MIN(COALESCE(ends_at, :period_end), :period_end), 0, 1
    FROM maintenance
),
events AS (
    SELECT service_id, lo AS t, outage AS od, maint AS md FROM intervals WHERE lo < hi
    UNION ALL
    SELECT service_id, hi, -outage, -maint FROM intervals WHERE lo < hi
),
boundaries AS (
    SELECT service_id, t, SUM(od) AS od, SUM(md) AS md
    FROM events GROUP BY service_id, t
),
segments AS (
    SELECT service_id, t, LEAD(t) OVER timeline AS next_t,
           SUM(od) OVER timeline AS outages_active,
           SUM(md) OVER timeline AS maintenance_active
    FROM boundaries
    WINDOW timeline AS (PARTITION BY service_id ORDER BY t)
)
SELECT s.service_id, COALESCE(SUM(g.next_t - g.t), 0) AS downtime_seconds
FROM services AS s
LEFT JOIN segments AS g
    ON g.service_id = s.service_id AND g.outages_active > 0 AND g.maintenance_active = 0
GROUP BY s.service_id
ORDER BY s.service_id;
