WITH windows AS (
    SELECT service_id, starts_at, ends_at, 1 AS outage, 0 AS planned
    FROM outages
    UNION ALL
    SELECT service_id, starts_at, ends_at, 0, 1
    FROM maintenance
), clipped AS (
    SELECT service_id, MAX(starts_at, :period_start) AS lo,
           MIN(COALESCE(ends_at, :period_end), :period_end) AS hi,
           outage, planned
    FROM windows
), changes AS (
    SELECT service_id, lo AS t, outage, planned FROM clipped WHERE lo < hi
    UNION ALL
    SELECT service_id, hi, -outage, -planned FROM clipped WHERE lo < hi
), spans AS (
    SELECT service_id, t, LEAD(t) OVER timeline AS next_t,
           SUM(SUM(outage)) OVER timeline AS outages_active,
           SUM(SUM(planned)) OVER timeline AS maintenance_active
    FROM changes
    GROUP BY service_id, t
    WINDOW timeline AS (PARTITION BY service_id ORDER BY t)
), totals AS (
    SELECT service_id, SUM(next_t - t) AS seconds
    FROM spans
    WHERE outages_active > 0 AND maintenance_active = 0
    GROUP BY service_id
)
SELECT s.service_id, COALESCE(totals.seconds, 0) AS downtime_seconds
FROM services AS s
LEFT JOIN totals ON totals.service_id = s.service_id
ORDER BY s.service_id;
