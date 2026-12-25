WITH
clipped_outages AS (
  SELECT service_id,
         MAX(starts_at, :period_start) AS s,
         MIN(COALESCE(ends_at, :period_end), :period_end) AS e
  FROM outages
  WHERE starts_at < :period_end
    AND (ends_at IS NULL OR ends_at > :period_start)
),
clipped_maintenance AS (
  SELECT service_id,
         MAX(starts_at, :period_start) AS s,
         MIN(COALESCE(ends_at, :period_end), :period_end) AS e
  FROM maintenance
  WHERE starts_at < :period_end
    AND (ends_at IS NULL OR ends_at > :period_start)
),
points AS (
  SELECT service_id, s AS t, 1 AS od, 0 AS md FROM clipped_outages
  UNION ALL
  SELECT service_id, e AS t, -1 AS od, 0 AS md FROM clipped_outages
  UNION ALL
  SELECT service_id, s AS t, 0 AS od, 1 AS md FROM clipped_maintenance
  UNION ALL
  SELECT service_id, e AS t, 0 AS od, -1 AS md FROM clipped_maintenance
),
deltas AS (
  SELECT service_id, t, SUM(od) AS od, SUM(md) AS md
  FROM points
  GROUP BY service_id, t
),
sweep AS (
  SELECT service_id,
         t,
         SUM(od) OVER (
           PARTITION BY service_id ORDER BY t
           ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
         ) AS o_cnt,
         SUM(md) OVER (
           PARTITION BY service_id ORDER BY t
           ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
         ) AS m_cnt,
         LEAD(t) OVER (PARTITION BY service_id ORDER BY t) AS next_t
  FROM deltas
)
SELECT s.service_id,
       COALESCE(SUM(
         CASE WHEN sw.o_cnt > 0 AND sw.m_cnt = 0
              THEN COALESCE(sw.next_t, :period_end) - sw.t
              ELSE 0
         END
       ), 0) AS downtime_seconds
FROM services AS s
LEFT JOIN sweep AS sw ON sw.service_id = s.service_id
GROUP BY s.service_id
ORDER BY s.service_id
