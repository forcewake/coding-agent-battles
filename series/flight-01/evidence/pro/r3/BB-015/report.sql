WITH bounds AS (
    SELECT service_id, MAX(starts_at, :period_start) AS t, 1 AS o, 0 AS m
    FROM outages
    WHERE MAX(starts_at, :period_start) < MIN(COALESCE(ends_at, :period_end), :period_end)
    UNION ALL
    SELECT service_id, MIN(COALESCE(ends_at, :period_end), :period_end), -1, 0
    FROM outages
    WHERE MAX(starts_at, :period_start) < MIN(COALESCE(ends_at, :period_end), :period_end)
    UNION ALL
    SELECT service_id, MAX(starts_at, :period_start), 0, 1
    FROM maintenance
    WHERE MAX(starts_at, :period_start) < MIN(COALESCE(ends_at, :period_end), :period_end)
    UNION ALL
    SELECT service_id, MIN(COALESCE(ends_at, :period_end), :period_end), 0, -1
    FROM maintenance
    WHERE MAX(starts_at, :period_start) < MIN(COALESCE(ends_at, :period_end), :period_end)
),
agg AS (
    SELECT service_id, t, SUM(o) AS so, SUM(m) AS sm
    FROM bounds
    GROUP BY service_id, t
),
run AS (
    SELECT service_id,
           SUM(so) OVER (PARTITION BY service_id ORDER BY t) AS od,
           SUM(sm) OVER (PARTITION BY service_id ORDER BY t) AS md,
           LEAD(t) OVER (PARTITION BY service_id ORDER BY t) - t AS span
    FROM agg
)
SELECT s.service_id,
       COALESCE(SUM(CASE WHEN od > 0 AND md = 0 THEN span END), 0) AS downtime_seconds
FROM services AS s
LEFT JOIN run AS r ON r.service_id = s.service_id
GROUP BY s.service_id
ORDER BY s.service_id
