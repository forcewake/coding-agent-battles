WITH o AS (
  SELECT service_id,
         MAX(starts_at, :period_start) AS a,
         MIN(COALESCE(ends_at, :period_end), :period_end) AS b
  FROM outages
),
m AS (
  SELECT service_id,
         MAX(starts_at, :period_start) AS a,
         MIN(COALESCE(ends_at, :period_end), :period_end) AS b
  FROM maintenance
),
events AS (
  SELECT service_id, a AS t, 1 AS od, 0 AS md FROM o WHERE a < b
  UNION ALL
  SELECT service_id, b AS t, -1 AS od, 0 AS md FROM o WHERE a < b
  UNION ALL
  SELECT service_id, a AS t, 0 AS od, 1 AS md FROM m WHERE a < b
  UNION ALL
  SELECT service_id, b AS t, 0 AS od, -1 AS md FROM m WHERE a < b
),
points AS (
  SELECT service_id, t, SUM(od) AS od, SUM(md) AS md
  FROM events
  GROUP BY service_id, t
),
spans AS (
  SELECT service_id, t,
         SUM(od) OVER (PARTITION BY service_id ORDER BY t) AS outage_depth,
         SUM(md) OVER (PARTITION BY service_id ORDER BY t) AS maint_depth,
         LEAD(t) OVER (PARTITION BY service_id ORDER BY t) AS next_t
  FROM points
),
downtime AS (
  SELECT service_id,
         SUM(CASE WHEN outage_depth > 0 AND maint_depth = 0
                  THEN next_t - t ELSE 0 END) AS seconds
  FROM spans
  GROUP BY service_id
)
SELECT s.service_id AS service_id,
       COALESCE(d.seconds, 0) AS downtime_seconds
FROM services AS s
LEFT JOIN downtime AS d ON d.service_id = s.service_id
ORDER BY s.service_id;
