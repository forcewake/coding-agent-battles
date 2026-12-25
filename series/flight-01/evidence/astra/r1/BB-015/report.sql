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
changes AS (
    SELECT service_id, lo AS t, outage AS od, maint AS md FROM clipped WHERE lo < hi
    UNION ALL
    SELECT service_id, hi, -outage, -maint FROM clipped WHERE lo < hi
),
-- Apply all changes at t before counting the span [t, next_t).
spans AS (
    SELECT service_id, t, LEAD(t) OVER w AS next_t,
           SUM(SUM(od)) OVER w AS active_outages,
           SUM(SUM(md)) OVER w AS active_maintenance
    FROM changes
    GROUP BY service_id, t
    WINDOW w AS (PARTITION BY service_id ORDER BY t)
),
totals AS (
    SELECT service_id, SUM(next_t - t) AS seconds
    FROM spans
    WHERE active_outages > 0 AND active_maintenance = 0
    GROUP BY service_id
)
SELECT s.service_id, COALESCE(totals.seconds, 0) AS downtime_seconds
FROM services AS s
LEFT JOIN totals ON totals.service_id = s.service_id
ORDER BY s.service_id;
