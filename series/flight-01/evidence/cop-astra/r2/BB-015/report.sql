WITH intervals AS (
    SELECT service_id, MAX(starts_at, :period_start) AS lo,
           MIN(COALESCE(ends_at, :period_end), :period_end) AS hi,
           1 AS outage, 0 AS maint
    FROM outages
    UNION ALL
    SELECT service_id, MAX(starts_at, :period_start),
           MIN(COALESCE(ends_at, :period_end), :period_end), 0, 1
    FROM maintenance
), changes AS (
    SELECT service_id, lo AS t, outage, maint FROM intervals WHERE lo < hi
    UNION ALL
    SELECT service_id, hi, -outage, -maint FROM intervals WHERE lo < hi
), spans AS (
    SELECT service_id, LEAD(t) OVER timeline - t AS seconds,
           SUM(SUM(outage)) OVER timeline AS down_count,
           SUM(SUM(maint)) OVER timeline AS maint_count
    FROM changes
    GROUP BY service_id, t
    WINDOW timeline AS (PARTITION BY service_id ORDER BY t)
), totals AS (
    SELECT service_id, SUM(seconds) AS downtime_seconds
    FROM spans
    WHERE down_count > 0 AND maint_count = 0
    GROUP BY service_id
)
SELECT s.service_id, COALESCE(t.downtime_seconds, 0) AS downtime_seconds
FROM services AS s
LEFT JOIN totals AS t ON t.service_id = s.service_id
ORDER BY s.service_id;
