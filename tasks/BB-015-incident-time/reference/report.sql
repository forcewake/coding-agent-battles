WITH intervals AS (
    SELECT service_id, starts_at, ends_at, 1 AS outage, 0 AS planned FROM outages
    UNION ALL
    SELECT service_id, starts_at, ends_at, 0, 1 FROM maintenance
),
clipped AS (
    SELECT service_id, MAX(starts_at, :period_start) AS lo,
           MIN(COALESCE(ends_at, :period_end), :period_end) AS hi,
           outage, planned
    FROM intervals
    WHERE starts_at < :period_end AND (ends_at IS NULL OR ends_at > :period_start)
),
events AS (
    SELECT service_id, lo AS t, outage AS down_delta, planned AS planned_delta FROM clipped
    UNION ALL
    SELECT service_id, hi, -outage, -planned FROM clipped
),
-- Apply every change at a timestamp before measuring the next segment.
changes AS (
    SELECT service_id, t, SUM(down_delta) AS down_delta, SUM(planned_delta) AS planned_delta
    FROM events
    GROUP BY service_id, t
),
segments AS (
    SELECT service_id, LEAD(t) OVER timeline - t AS seconds,
           SUM(down_delta) OVER timeline AS down_count,
           SUM(planned_delta) OVER timeline AS planned_count
    FROM changes
    WINDOW timeline AS (PARTITION BY service_id ORDER BY t)
)
SELECT s.service_id, COALESCE(SUM(g.seconds), 0) AS downtime_seconds
FROM services AS s
LEFT JOIN segments AS g ON g.service_id = s.service_id
    AND g.down_count > 0 AND g.planned_count = 0
GROUP BY s.service_id
ORDER BY s.service_id;
