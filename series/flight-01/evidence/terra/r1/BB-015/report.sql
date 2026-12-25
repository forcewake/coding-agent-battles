WITH intervals AS (
  SELECT service_id, MAX(starts_at, :period_start) AS start_at,
         MIN(COALESCE(ends_at, :period_end), :period_end) AS end_at, 1 AS outage
  FROM outages
  WHERE starts_at < :period_end AND COALESCE(ends_at, :period_end) > :period_start
  UNION ALL
  SELECT service_id, MAX(starts_at, :period_start),
         MIN(COALESCE(ends_at, :period_end), :period_end), 0
  FROM maintenance
  WHERE starts_at < :period_end AND COALESCE(ends_at, :period_end) > :period_start
), points AS (
  SELECT service_id, start_at AS t, outage AS od, 1 - outage AS md FROM intervals WHERE start_at < end_at
  UNION ALL
  SELECT service_id, end_at, -outage, outage - 1 FROM intervals WHERE start_at < end_at
), changes AS (
  SELECT service_id, t, SUM(od) AS od, SUM(md) AS md
  FROM points GROUP BY service_id, t
), segments AS (
  SELECT service_id, t,
         LEAD(t) OVER (PARTITION BY service_id ORDER BY t) AS next_t,
         SUM(od) OVER (PARTITION BY service_id ORDER BY t) AS outages_active,
         SUM(md) OVER (PARTITION BY service_id ORDER BY t) AS maintenance_active
  FROM changes
), totals AS (
  SELECT service_id, SUM(CASE WHEN outages_active > 0 AND maintenance_active = 0
                              THEN COALESCE(next_t - t, 0) ELSE 0 END) AS seconds
  FROM segments GROUP BY service_id
)
SELECT s.service_id, COALESCE(t.seconds, 0) AS downtime_seconds
FROM services AS s LEFT JOIN totals AS t ON t.service_id = s.service_id
ORDER BY s.service_id;
