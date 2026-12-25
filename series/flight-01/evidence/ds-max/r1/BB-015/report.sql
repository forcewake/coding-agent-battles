WITH bounds(period_start, period_end) AS (
  SELECT :period_start, :period_end
),
clipped(service_id, starts_at, ends_at, kind) AS (
  SELECT o.service_id,
         MAX(o.starts_at, b.period_start),
         MIN(COALESCE(o.ends_at, b.period_end), b.period_end),
         'outage'
  FROM outages AS o
  CROSS JOIN bounds AS b
  WHERE o.starts_at < b.period_end
    AND COALESCE(o.ends_at, b.period_end) > b.period_start
  UNION ALL
  SELECT m.service_id,
         MAX(m.starts_at, b.period_start),
         MIN(COALESCE(m.ends_at, b.period_end), b.period_end),
         'maintenance'
  FROM maintenance AS m
  CROSS JOIN bounds AS b
  WHERE m.starts_at < b.period_end
    AND COALESCE(m.ends_at, b.period_end) > b.period_start
),
events(service_id, at, outage_delta, maintenance_delta) AS (
  SELECT service_id, starts_at, 1, 0 FROM clipped WHERE kind = 'outage'
  UNION ALL
  SELECT service_id, ends_at, -1, 0 FROM clipped WHERE kind = 'outage'
  UNION ALL
  SELECT service_id, starts_at, 0, 1 FROM clipped WHERE kind = 'maintenance'
  UNION ALL
  SELECT service_id, ends_at, 0, -1 FROM clipped WHERE kind = 'maintenance'
),
grouped AS (
  SELECT service_id,
         at,
         SUM(outage_delta) AS outage_delta,
         SUM(maintenance_delta) AS maintenance_delta
  FROM events
  GROUP BY service_id, at
),
running AS (
  SELECT service_id,
         at,
         SUM(outage_delta) OVER (
           PARTITION BY service_id ORDER BY at
           ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
         ) AS outage_active,
         SUM(maintenance_delta) OVER (
           PARTITION BY service_id ORDER BY at
           ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
         ) AS maintenance_active
  FROM grouped
),
segments AS (
  SELECT service_id,
         at,
         LEAD(at) OVER (PARTITION BY service_id ORDER BY at) AS next_at,
         outage_active,
         maintenance_active
  FROM running
)
SELECT s.service_id,
       COALESCE(
         SUM(
           CASE
             WHEN g.outage_active > 0 AND g.maintenance_active = 0
             THEN g.next_at - g.at
             ELSE 0
           END
         ),
         0
       ) AS downtime_seconds
FROM services AS s
LEFT JOIN segments AS g
  ON g.service_id = s.service_id
 AND g.next_at IS NOT NULL
GROUP BY s.service_id
ORDER BY s.service_id
