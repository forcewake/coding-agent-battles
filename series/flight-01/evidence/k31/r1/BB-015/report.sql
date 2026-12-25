WITH changes(service_id, point, outage_change, maintenance_change) AS (
    SELECT service_id, MAX(starts_at, :period_start), 1, 0
    FROM outages
    WHERE starts_at < :period_end
      AND (ends_at IS NULL OR ends_at > :period_start)
    UNION ALL
    SELECT service_id, MIN(COALESCE(ends_at, :period_end), :period_end), -1, 0
    FROM outages
    WHERE starts_at < :period_end
      AND (ends_at IS NULL OR ends_at > :period_start)
    UNION ALL
    SELECT service_id, MAX(starts_at, :period_start), 0, 1
    FROM maintenance
    WHERE starts_at < :period_end
      AND (ends_at IS NULL OR ends_at > :period_start)
    UNION ALL
    SELECT service_id, MIN(COALESCE(ends_at, :period_end), :period_end), 0, -1
    FROM maintenance
    WHERE starts_at < :period_end
      AND (ends_at IS NULL OR ends_at > :period_start)
),
points AS (
    SELECT service_id, point,
           SUM(outage_change) AS outage_change,
           SUM(maintenance_change) AS maintenance_change
    FROM changes
    GROUP BY service_id, point
),
sweeps AS (
    SELECT service_id, point,
           LEAD(point) OVER coverage AS next_point,
           SUM(outage_change) OVER coverage AS outage_depth,
           SUM(maintenance_change) OVER coverage AS maintenance_depth
    FROM points
    WINDOW coverage AS (
        PARTITION BY service_id
        ORDER BY point
        ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
    )
)
SELECT s.service_id,
       COALESCE(SUM(CASE
           WHEN w.next_point IS NOT NULL
            AND w.outage_depth > 0
            AND w.maintenance_depth = 0
           THEN w.next_point - w.point
           ELSE 0
       END), 0) AS downtime_seconds
FROM services AS s
LEFT JOIN sweeps AS w ON w.service_id = s.service_id
GROUP BY s.service_id
ORDER BY s.service_id;
