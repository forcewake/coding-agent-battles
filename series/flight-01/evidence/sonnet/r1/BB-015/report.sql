WITH clipped AS (
    SELECT service_id,
           MAX(starts_at, :period_start) AS lo,
           MIN(COALESCE(ends_at, :period_end), :period_end) AS hi,
           1 AS outage, 0 AS maint
    FROM outages
    UNION ALL
    SELECT service_id,
           MAX(starts_at, :period_start),
           MIN(COALESCE(ends_at, :period_end), :period_end),
           0, 1
    FROM maintenance
),
edges AS (
    SELECT service_id, lo AS t, outage, maint FROM clipped WHERE lo < hi
    UNION ALL
    SELECT service_id, hi, -outage, -maint FROM clipped WHERE lo < hi
),
segments AS (
    -- Rows sharing a time are window peers, so only the last one has a nonzero length.
    SELECT service_id,
           LEAD(t) OVER w - t AS seconds,
           SUM(outage) OVER w AS open_outages,
           SUM(maint) OVER w AS open_maintenance
    FROM edges
    WINDOW w AS (PARTITION BY service_id ORDER BY t)
)
SELECT s.service_id AS service_id,
       COALESCE(SUM(CASE WHEN g.open_outages > 0 AND g.open_maintenance = 0
                         THEN g.seconds END), 0) AS downtime_seconds
FROM services AS s
LEFT JOIN segments AS g ON g.service_id = s.service_id
GROUP BY s.service_id
ORDER BY s.service_id;
