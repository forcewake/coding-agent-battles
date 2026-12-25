WITH clipped_outages AS (
    SELECT service_id,
           MAX(starts_at, :period_start) AS starts_at,
           MIN(COALESCE(ends_at, :period_end), :period_end) AS ends_at
    FROM outages
    WHERE starts_at < :period_end
      AND (ends_at IS NULL OR ends_at > :period_start)
), clipped_maintenance AS (
    SELECT service_id,
           MAX(starts_at, :period_start) AS starts_at,
           MIN(COALESCE(ends_at, :period_end), :period_end) AS ends_at
    FROM maintenance
    WHERE starts_at < :period_end
      AND (ends_at IS NULL OR ends_at > :period_start)
), events AS (
    SELECT service_id, starts_at AS at, 1 AS outage_change, 0 AS maintenance_change
    FROM clipped_outages
    UNION ALL
    SELECT service_id, ends_at, -1, 0 FROM clipped_outages
    UNION ALL
    SELECT service_id, starts_at, 0, 1 FROM clipped_maintenance
    UNION ALL
    SELECT service_id, ends_at, 0, -1 FROM clipped_maintenance
), boundaries AS (
    SELECT service_id, at,
           SUM(outage_change) AS outage_change,
           SUM(maintenance_change) AS maintenance_change
    FROM events
    GROUP BY service_id, at
), coverage AS (
    SELECT service_id, at,
           LEAD(at) OVER (PARTITION BY service_id ORDER BY at) AS next_at,
           SUM(outage_change) OVER (
               PARTITION BY service_id ORDER BY at
               ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
           ) AS outage_depth,
           SUM(maintenance_change) OVER (
               PARTITION BY service_id ORDER BY at
               ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
           ) AS maintenance_depth
    FROM boundaries
), totals AS (
    SELECT service_id,
           SUM(CASE
               WHEN next_at IS NOT NULL AND outage_depth > 0 AND maintenance_depth = 0
               THEN next_at - at
               ELSE 0
           END) AS downtime_seconds
    FROM coverage
    GROUP BY service_id
)
SELECT s.service_id, COALESCE(t.downtime_seconds, 0) AS downtime_seconds
FROM services AS s
LEFT JOIN totals AS t ON t.service_id = s.service_id
ORDER BY s.service_id;
