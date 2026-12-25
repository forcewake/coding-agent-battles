WITH
out_iv AS (
  SELECT service_id,
         MAX(starts_at, :period_start) AS s,
         MIN(COALESCE(ends_at, :period_end), :period_end) AS e
  FROM outages
  WHERE starts_at < :period_end
    AND (ends_at IS NULL OR ends_at > :period_start)
),
maint_iv AS (
  SELECT service_id,
         MAX(starts_at, :period_start) AS s,
         MIN(COALESCE(ends_at, :period_end), :period_end) AS e
  FROM maintenance
  WHERE starts_at < :period_end
    AND (ends_at IS NULL OR ends_at > :period_start)
),
events AS (
  SELECT service_id, s AS t, 1 AS od, 0 AS md FROM out_iv WHERE e > s
  UNION ALL
  SELECT service_id, e AS t, -1 AS od, 0 AS md FROM out_iv WHERE e > s
  UNION ALL
  SELECT service_id, s AS t, 0 AS od, 1 AS md FROM maint_iv WHERE e > s
  UNION ALL
  SELECT service_id, e AS t, 0 AS od, -1 AS md FROM maint_iv WHERE e > s
),
grouped AS (
  SELECT service_id, t, SUM(od) AS od, SUM(md) AS md
  FROM events
  GROUP BY service_id, t
),
sweep AS (
  SELECT service_id, t,
         SUM(od) OVER (PARTITION BY service_id ORDER BY t ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW) AS oa,
         SUM(md) OVER (PARTITION BY service_id ORDER BY t ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW) AS ma,
         LEAD(t) OVER (PARTITION BY service_id ORDER BY t) AS nt
  FROM grouped
),
agg AS (
  SELECT service_id,
         SUM(CASE WHEN oa > 0 AND ma = 0 THEN nt - t ELSE 0 END) AS downtime_seconds
  FROM sweep
  WHERE nt IS NOT NULL
  GROUP BY service_id
)
SELECT s.service_id,
       COALESCE(a.downtime_seconds, 0) AS downtime_seconds
FROM services AS s
LEFT JOIN agg AS a ON a.service_id = s.service_id
ORDER BY s.service_id;
