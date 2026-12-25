WITH intervals AS (
    SELECT service_id, starts_at, ends_at, 'outage' AS kind FROM outages
    UNION ALL
    SELECT service_id, starts_at, ends_at, 'planned' FROM maintenance
),
clipped AS (
    SELECT service_id, kind, MAX(starts_at, :period_start) AS lo,
           MIN(COALESCE(ends_at, :period_end), :period_end) AS hi
    FROM intervals
    WHERE starts_at < :period_end AND (ends_at IS NULL OR ends_at > :period_start)
),
boundaries AS (
    SELECT *, CASE WHEN lo <= LAG(hi) OVER (
        PARTITION BY service_id, kind ORDER BY lo, hi
    ) THEN 0 ELSE 1 END AS new_group
    FROM clipped
),
numbered AS (
    SELECT *, SUM(new_group) OVER (
        PARTITION BY service_id, kind ORDER BY lo, hi
    ) AS group_id
    FROM boundaries
),
merged AS (
    SELECT service_id, kind, MIN(lo) AS lo, MAX(hi) AS hi
    FROM numbered
    GROUP BY service_id, kind, group_id
)
SELECT s.service_id, COALESCE(SUM(o.hi - o.lo - COALESCE((
    SELECT SUM(MIN(o.hi, m.hi) - MAX(o.lo, m.lo))
    FROM merged AS m
    WHERE m.service_id = o.service_id AND m.kind = 'planned'
      AND m.lo < o.hi AND m.hi > o.lo
), 0)), 0) AS downtime_seconds
FROM services AS s
LEFT JOIN merged AS o ON o.service_id = s.service_id AND o.kind = 'outage'
GROUP BY s.service_id
ORDER BY s.service_id;
