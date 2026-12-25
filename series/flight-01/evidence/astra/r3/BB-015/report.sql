WITH intervals(service_id, starts_at, ends_at, outage, maint) AS (
    SELECT service_id, starts_at, ends_at, 1, 0 FROM outages
    UNION ALL
    SELECT service_id, starts_at, ends_at, 0, 1 FROM maintenance
),
clipped AS (
    SELECT service_id, outage, maint,
           MAX(starts_at, :period_start) AS lo,
           MIN(COALESCE(ends_at, :period_end), :period_end) AS hi
    FROM intervals
    WHERE starts_at < :period_end AND (ends_at IS NULL OR ends_at > :period_start)
),
changes(service_id, t, outage_delta, maint_delta) AS (
    SELECT service_id, lo, outage, maint FROM clipped WHERE lo < hi
    UNION ALL
    SELECT service_id, hi, -outage, -maint FROM clipped WHERE lo < hi
),
-- Apply simultaneous changes together before counting the span to the next boundary.
spans AS (
    SELECT service_id, t, LEAD(t) OVER timeline AS next_t,
           SUM(SUM(outage_delta)) OVER timeline AS outages_active,
           SUM(SUM(maint_delta)) OVER timeline AS maintenance_active
    FROM changes
    GROUP BY service_id, t
    WINDOW timeline AS (PARTITION BY service_id ORDER BY t)
),
totals AS (
    SELECT service_id, SUM(next_t - t) AS seconds
    FROM spans
    WHERE outages_active > 0 AND maintenance_active = 0
    GROUP BY service_id
)
SELECT s.service_id, COALESCE(totals.seconds, 0) AS downtime_seconds
FROM services AS s
LEFT JOIN totals ON totals.service_id = s.service_id
ORDER BY s.service_id;
