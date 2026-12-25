WITH
bounds AS (
  SELECT :period_start AS ps, :period_end AS pe
),
out_w AS (
  SELECT o.service_id,
         MAX(o.starts_at, b.ps) AS a,
         MIN(COALESCE(o.ends_at, b.pe), b.pe) AS z
  FROM outages AS o
  CROSS JOIN bounds AS b
  WHERE o.starts_at < b.pe
    AND (o.ends_at IS NULL OR o.ends_at > b.ps)
),
maint_w AS (
  SELECT m.service_id,
         MAX(m.starts_at, b.ps) AS a,
         MIN(COALESCE(m.ends_at, b.pe), b.pe) AS z
  FROM maintenance AS m
  CROSS JOIN bounds AS b
  WHERE m.starts_at < b.pe
    AND (m.ends_at IS NULL OR m.ends_at > b.ps)
),
events AS (
  SELECT service_id, a AS t, 1 AS od, 0 AS md FROM out_w
  UNION ALL
  SELECT service_id, z AS t, -1 AS od, 0 AS md FROM out_w
  UNION ALL
  SELECT service_id, a AS t, 0 AS od, 1 AS md FROM maint_w
  UNION ALL
  SELECT service_id, z AS t, 0 AS od, -1 AS md FROM maint_w
  UNION ALL
  SELECT service_id, ps AS t, 0 AS od, 0 AS md FROM services CROSS JOIN bounds
  UNION ALL
  SELECT service_id, pe AS t, 0 AS od, 0 AS md FROM services CROSS JOIN bounds
),
agg AS (
  SELECT service_id, t, SUM(od) AS od, SUM(md) AS md
  FROM events
  GROUP BY service_id, t
),
cum AS (
  SELECT service_id, t,
         SUM(od) OVER (PARTITION BY service_id ORDER BY t
                       ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW) AS active_o,
         SUM(md) OVER (PARTITION BY service_id ORDER BY t
                       ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW) AS active_m,
         COALESCE(LEAD(t) OVER (PARTITION BY service_id ORDER BY t), :period_end) AS next_t
  FROM agg
)
SELECT s.service_id,
       COALESCE(SUM(CASE
         WHEN c.active_o > 0 AND c.active_m = 0 THEN c.next_t - c.t
         ELSE 0
       END), 0) AS downtime_seconds
FROM services AS s
LEFT JOIN cum AS c ON c.service_id = s.service_id
GROUP BY s.service_id
ORDER BY s.service_id;
