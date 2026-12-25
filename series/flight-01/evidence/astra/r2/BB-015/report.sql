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
    WHERE starts_at < :period_end AND (ends_at IS NULL OR ends_at > :period_start)
),
events(service_id, t, outage_delta, maint_delta) AS (
    SELECT service_id, lo, outage, maint FROM clipped WHERE lo < hi
    UNION ALL
    SELECT service_id, hi, -outage, -maint FROM clipped WHERE lo < hi
),
-- Apply all simultaneous changes before measuring the next half-open span.
spans AS (
    SELECT service_id, LEAD(t) OVER timeline - t AS duration,
           SUM(SUM(outage_delta)) OVER timeline AS outages_active,
           SUM(SUM(maint_delta)) OVER timeline AS maintenance_active
    FROM events
    GROUP BY service_id, t
    WINDOW timeline AS (PARTITION BY service_id ORDER BY t)
),
totals AS (
    SELECT service_id, SUM(duration) AS downtime_seconds
    FROM spans
    WHERE outages_active > 0 AND maintenance_active = 0
    GROUP BY service_id
)
SELECT s.service_id, COALESCE(t.downtime_seconds, 0) AS downtime_seconds
FROM services AS s
LEFT JOIN totals AS t ON t.service_id = s.service_id
ORDER BY s.service_id;
