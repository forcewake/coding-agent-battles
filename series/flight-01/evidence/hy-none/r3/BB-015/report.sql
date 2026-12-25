WITH clipped_outages AS (
  SELECT service_id,
         MAX(starts_at, :period_start) AS a,
         MIN(COALESCE(ends_at, :period_end), :period_end) AS b
  FROM outages
  WHERE starts_at < :period_end
    AND (ends_at IS NULL OR ends_at > :period_start)
),
clipped_maintenance AS (
  SELECT service_id,
         MAX(starts_at, :period_start) AS a,
         MIN(COALESCE(ends_at, :period_end), :period_end) AS b
  FROM maintenance
  WHERE starts_at < :period_end
    AND (ends_at IS NULL OR ends_at > :period_start)
),
points AS (
  SELECT service_id, a AS t, 1 AS do, 0 AS dm FROM clipped_outages
  UNION ALL
  SELECT service_id, b AS t, -1 AS do, 0 AS dm FROM clipped_outages
  UNION ALL
  SELECT service_id, a AS t, 0 AS do, 1 AS dm FROM clipped_maintenance
  UNION ALL
  SELECT service_id, b AS t, 0 AS do, -1 AS dm FROM clipped_maintenance
),
deltas AS (
  SELECT service_id, t, SUM(do) AS do, SUM(dm) AS dm
  FROM points
  GROUP BY service_id, t
),
sweep AS (
  SELECT service_id, t,
         SUM(do) OVER (PARTITION BY service_id ORDER BY t) AS active_o,
         SUM(dm) OVER (PARTITION BY service_id ORDER BY t) AS active_m,
         LEAD(t) OVER (PARTITION BY service_id ORDER BY t) AS next_t
  FROM deltas
)
SELECT s.service_id,
       COALESCE((
         SELECT SUM(w.next_t - w.t)
         FROM sweep AS w
         WHERE w.service_id = s.service_id
           AND w.active_o > 0
           AND w.active_m = 0
           AND w.next_t IS NOT NULL
       ), 0) AS downtime_seconds
FROM services AS s
ORDER BY s.service_id;
