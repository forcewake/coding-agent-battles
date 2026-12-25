WITH
clipped_outages AS (
  SELECT o.service_id,
         MAX(o.starts_at, :period_start) AS start_at,
         MIN(COALESCE(o.ends_at, :period_end), :period_end) AS end_at
  FROM outages AS o
  JOIN services AS s ON s.service_id = o.service_id
  WHERE o.starts_at < :period_end
    AND (o.ends_at IS NULL OR o.ends_at > :period_start)
),
clipped_maintenance AS (
  SELECT m.service_id,
         MAX(m.starts_at, :period_start) AS start_at,
         MIN(COALESCE(m.ends_at, :period_end), :period_end) AS end_at
  FROM maintenance AS m
  JOIN services AS s ON s.service_id = m.service_id
  WHERE m.starts_at < :period_end
    AND (m.ends_at IS NULL OR m.ends_at > :period_start)
),
bounds AS (
  SELECT service_id, :period_start AS point FROM services
  UNION
  SELECT service_id, :period_end AS point FROM services
  UNION
  SELECT service_id, start_at AS point FROM clipped_outages
  UNION
  SELECT service_id, end_at AS point FROM clipped_outages
  UNION
  SELECT service_id, start_at AS point FROM clipped_maintenance
  UNION
  SELECT service_id, end_at AS point FROM clipped_maintenance
),
ordered_bounds AS (
  SELECT service_id,
         point,
         LEAD(point) OVER (PARTITION BY service_id ORDER BY point) AS next_point
  FROM bounds
),
segments AS (
  SELECT service_id, point AS start_at, next_point AS end_at
  FROM ordered_bounds
  WHERE next_point IS NOT NULL AND point < next_point
)
SELECT s.service_id,
       COALESCE(SUM(
         CASE WHEN EXISTS (
           SELECT 1
           FROM clipped_outages AS o
           WHERE o.service_id = s.service_id
             AND o.start_at <= g.start_at
             AND o.end_at >= g.end_at
         )
         AND NOT EXISTS (
           SELECT 1
           FROM clipped_maintenance AS m
           WHERE m.service_id = s.service_id
             AND m.start_at <= g.start_at
             AND m.end_at >= g.end_at
         )
         THEN g.end_at - g.start_at
         ELSE 0 END
       ), 0) AS downtime_seconds
FROM services AS s
LEFT JOIN segments AS g ON g.service_id = s.service_id
GROUP BY s.service_id
ORDER BY s.service_id;
