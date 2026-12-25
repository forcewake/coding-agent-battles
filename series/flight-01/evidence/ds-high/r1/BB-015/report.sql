WITH clipped_outages AS (
  SELECT service_id,
         MAX(starts_at, :period_start) AS starts_at,
         MIN(COALESCE(ends_at, :period_end), :period_end) AS ends_at
  FROM outages
  WHERE MAX(starts_at, :period_start) < MIN(COALESCE(ends_at, :period_end), :period_end)
),
clipped_maintenance AS (
  SELECT service_id,
         MAX(starts_at, :period_start) AS starts_at,
         MIN(COALESCE(ends_at, :period_end), :period_end) AS ends_at
  FROM maintenance
  WHERE MAX(starts_at, :period_start) < MIN(COALESCE(ends_at, :period_end), :period_end)
),
events AS (
  SELECT service_id, starts_at AS at_time, 1 AS outage_delta, 0 AS maintenance_delta
  FROM clipped_outages
  UNION ALL
  SELECT service_id, ends_at, -1, 0
  FROM clipped_outages
  UNION ALL
  SELECT service_id, starts_at, 0, 1
  FROM clipped_maintenance
  UNION ALL
  SELECT service_id, ends_at, 0, -1
  FROM clipped_maintenance
),
grouped AS (
  SELECT service_id,
         at_time,
         SUM(outage_delta) AS outage_delta,
         SUM(maintenance_delta) AS maintenance_delta
  FROM events
  GROUP BY service_id, at_time
),
sweep AS (
  SELECT service_id,
         at_time,
         SUM(outage_delta) OVER (
           PARTITION BY service_id ORDER BY at_time
           ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
         ) AS active_outages,
         SUM(maintenance_delta) OVER (
           PARTITION BY service_id ORDER BY at_time
           ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
         ) AS active_maintenance,
         LEAD(at_time) OVER (PARTITION BY service_id ORDER BY at_time) AS next_time
  FROM grouped
),
downtime AS (
  SELECT service_id,
         SUM(CASE
               WHEN active_outages > 0 AND active_maintenance = 0
               THEN next_time - at_time
               ELSE 0
             END) AS downtime_seconds
  FROM sweep
  WHERE next_time IS NOT NULL
  GROUP BY service_id
)
SELECT s.service_id AS service_id,
       COALESCE(d.downtime_seconds, 0) AS downtime_seconds
FROM services AS s
LEFT JOIN downtime AS d ON d.service_id = s.service_id
ORDER BY s.service_id;
