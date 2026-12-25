WITH boundaries AS (
  SELECT service_id, MAX(starts_at, :period_start) AS t, 1 AS outage_delta, 0 AS maintenance_delta
  FROM outages
  WHERE starts_at < :period_end AND COALESCE(ends_at, :period_end) > :period_start
    AND starts_at < COALESCE(ends_at, :period_end)
  UNION ALL
  SELECT service_id, MIN(COALESCE(ends_at, :period_end), :period_end), -1, 0
  FROM outages
  WHERE starts_at < :period_end AND COALESCE(ends_at, :period_end) > :period_start
    AND starts_at < COALESCE(ends_at, :period_end)
  UNION ALL
  SELECT service_id, MAX(starts_at, :period_start), 0, 1
  FROM maintenance
  WHERE starts_at < :period_end AND COALESCE(ends_at, :period_end) > :period_start
    AND starts_at < COALESCE(ends_at, :period_end)
  UNION ALL
  SELECT service_id, MIN(COALESCE(ends_at, :period_end), :period_end), 0, -1
  FROM maintenance
  WHERE starts_at < :period_end AND COALESCE(ends_at, :period_end) > :period_start
    AND starts_at < COALESCE(ends_at, :period_end)
), grouped AS (
  SELECT service_id, t, SUM(outage_delta) AS od, SUM(maintenance_delta) AS md
  FROM boundaries GROUP BY service_id, t
), segments AS (
  SELECT service_id, t,
         LEAD(t) OVER (PARTITION BY service_id ORDER BY t) AS next_t,
         SUM(od) OVER (PARTITION BY service_id ORDER BY t ROWS UNBOUNDED PRECEDING) AS outages_active,
         SUM(md) OVER (PARTITION BY service_id ORDER BY t ROWS UNBOUNDED PRECEDING) AS maintenance_active
  FROM grouped
), totals AS (
  SELECT service_id, SUM(CASE WHEN outages_active > 0 AND maintenance_active = 0
                              THEN COALESCE(next_t - t, 0) ELSE 0 END) AS downtime_seconds
  FROM segments GROUP BY service_id
)
SELECT s.service_id, COALESCE(t.downtime_seconds, 0) AS downtime_seconds
FROM services s LEFT JOIN totals t ON t.service_id = s.service_id
ORDER BY s.service_id;
