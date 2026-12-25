WITH raw_events AS (
    SELECT service_id,
           MAX(starts_at, :period_start) AS t,
           1 AS outage_delta,
           0 AS maintenance_delta
    FROM outages
    WHERE starts_at < :period_end
      AND (ends_at IS NULL OR ends_at > :period_start)
    UNION ALL
    SELECT service_id,
           MIN(COALESCE(ends_at, :period_end), :period_end) AS t,
           -1 AS outage_delta,
           0 AS maintenance_delta
    FROM outages
    WHERE starts_at < :period_end
      AND (ends_at IS NULL OR ends_at > :period_start)
    UNION ALL
    SELECT service_id,
           MAX(starts_at, :period_start) AS t,
           0 AS outage_delta,
           1 AS maintenance_delta
    FROM maintenance
    WHERE starts_at < :period_end
      AND (ends_at IS NULL OR ends_at > :period_start)
    UNION ALL
    SELECT service_id,
           MIN(COALESCE(ends_at, :period_end), :period_end) AS t,
           0 AS outage_delta,
           -1 AS maintenance_delta
    FROM maintenance
    WHERE starts_at < :period_end
      AND (ends_at IS NULL OR ends_at > :period_start)
), events AS (
    SELECT service_id, t,
           SUM(outage_delta) AS outage_delta,
           SUM(maintenance_delta) AS maintenance_delta
    FROM raw_events
    GROUP BY service_id, t
), states AS (
    SELECT service_id, t,
           LEAD(t) OVER (PARTITION BY service_id ORDER BY t) AS next_t,
           SUM(outage_delta) OVER (
               PARTITION BY service_id ORDER BY t
               ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
           ) AS outage_count,
           SUM(maintenance_delta) OVER (
               PARTITION BY service_id ORDER BY t
               ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
           ) AS maintenance_count
    FROM events
), totals AS (
    SELECT service_id,
           SUM(CASE WHEN outage_count > 0 AND maintenance_count = 0
                    THEN next_t - t ELSE 0 END) AS downtime_seconds
    FROM states
    GROUP BY service_id
)
SELECT s.service_id, COALESCE(t.downtime_seconds, 0) AS downtime_seconds
FROM services AS s
LEFT JOIN totals AS t ON t.service_id = s.service_id
ORDER BY s.service_id;
