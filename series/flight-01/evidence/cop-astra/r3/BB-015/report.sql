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
changes(service_id, t, outage_delta, maint_delta) AS (
    SELECT service_id, lo, outage, maint FROM clipped WHERE lo < hi
    UNION ALL
    SELECT service_id, hi, -outage, -maint FROM clipped WHERE lo < hi
),
spans AS (
    SELECT service_id, LEAD(t) OVER timeline - t AS seconds,
           SUM(SUM(outage_delta)) OVER timeline AS active_outages,
           SUM(SUM(maint_delta)) OVER timeline AS active_maintenance
    FROM changes
    GROUP BY service_id, t
    WINDOW timeline AS (PARTITION BY service_id ORDER BY t)
),
downtime AS (
    SELECT service_id, SUM(seconds) AS downtime_seconds
    FROM spans
    WHERE active_outages > 0 AND active_maintenance = 0
    GROUP BY service_id
)
SELECT s.service_id, COALESCE(d.downtime_seconds, 0) AS downtime_seconds
FROM services AS s
LEFT JOIN downtime AS d ON d.service_id = s.service_id
ORDER BY s.service_id;
