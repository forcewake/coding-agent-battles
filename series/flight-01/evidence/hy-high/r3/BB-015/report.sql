WITH o AS (
  SELECT service_id,
         MAX(starts_at, :period_start) AS a,
         MIN(COALESCE(ends_at, :period_end), :period_end) AS b
  FROM outages
  WHERE starts_at < :period_end
    AND COALESCE(ends_at, :period_end) > :period_start
),
m AS (
  SELECT service_id,
         MAX(starts_at, :period_start) AS a,
         MIN(COALESCE(ends_at, :period_end), :period_end) AS b
  FROM maintenance
  WHERE starts_at < :period_end
    AND COALESCE(ends_at, :period_end) > :period_start
),
delta AS (
  SELECT service_id, a AS t, 1 AS od, 0 AS md FROM o
  UNION ALL
  SELECT service_id, b AS t, -1 AS od, 0 AS md FROM o
  UNION ALL
  SELECT service_id, a AS t, 0 AS od, 1 AS md FROM m
  UNION ALL
  SELECT service_id, b AS t, 0 AS od, -1 AS md FROM m
  UNION ALL
  SELECT service_id, :period_start AS t, 0 AS od, 0 AS md FROM services
  UNION ALL
  SELECT service_id, :period_end AS t, 0 AS od, 0 AS md FROM services
),
grouped AS (
  SELECT service_id, t, SUM(od) AS od, SUM(md) AS md
  FROM delta
  GROUP BY service_id, t
),
sweep AS (
  SELECT service_id, t,
         SUM(od) OVER (PARTITION BY service_id ORDER BY t
                       ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW) AS out_active,
         SUM(md) OVER (PARTITION BY service_id ORDER BY t
                       ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW) AS maint_active,
         LEAD(t) OVER (PARTITION BY service_id ORDER BY t) AS next_t
  FROM grouped
)
SELECT s.service_id,
       COALESCE(SUM(CASE
         WHEN sw.out_active > 0 AND sw.maint_active = 0
         THEN sw.next_t - sw.t
         ELSE 0
       END), 0) AS downtime_seconds
FROM services AS s
LEFT JOIN sweep AS sw ON sw.service_id = s.service_id
GROUP BY s.service_id
ORDER BY s.service_id;
