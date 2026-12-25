WITH clipped_outages AS (
  SELECT service_id,
         MAX(starts_at, :period_start) AS s,
         CASE
           WHEN ends_at IS NULL THEN :period_end
           ELSE MIN(ends_at, :period_end)
         END AS e
  FROM outages
  WHERE starts_at < :period_end
    AND (ends_at IS NULL OR ends_at > :period_start)
),
clipped_maintenance AS (
  SELECT service_id,
         MAX(starts_at, :period_start) AS s,
         CASE
           WHEN ends_at IS NULL THEN :period_end
           ELSE MIN(ends_at, :period_end)
         END AS e
  FROM maintenance
  WHERE starts_at < :period_end
    AND (ends_at IS NULL OR ends_at > :period_start)
),
raw_events AS (
  SELECT service_id, s AS t, 1 AS d_outage, 0 AS d_maint
  FROM clipped_outages
  WHERE s < e
  UNION ALL
  SELECT service_id, e AS t, -1 AS d_outage, 0 AS d_maint
  FROM clipped_outages
  WHERE s < e
  UNION ALL
  SELECT service_id, s AS t, 0 AS d_outage, 1 AS d_maint
  FROM clipped_maintenance
  WHERE s < e
  UNION ALL
  SELECT service_id, e AS t, 0 AS d_outage, -1 AS d_maint
  FROM clipped_maintenance
  WHERE s < e
),
point_deltas AS (
  SELECT service_id,
         t,
         SUM(d_outage) AS d_outage,
         SUM(d_maint) AS d_maint
  FROM raw_events
  GROUP BY service_id, t
  HAVING SUM(d_outage) != 0 OR SUM(d_maint) != 0
),
segments AS (
  SELECT service_id,
         t,
         LEAD(t) OVER (PARTITION BY service_id ORDER BY t) AS next_t,
         SUM(d_outage) OVER (
           PARTITION BY service_id
           ORDER BY t
           ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
         ) AS active_outages,
         SUM(d_maint) OVER (
           PARTITION BY service_id
           ORDER BY t
           ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
         ) AS active_maint
  FROM point_deltas
),
downtime_by_service AS (
  SELECT service_id,
         SUM(next_t - t) AS downtime_seconds
  FROM segments
  WHERE next_t IS NOT NULL
    AND active_outages > 0
    AND active_maint = 0
  GROUP BY service_id
)
SELECT s.service_id AS service_id,
       COALESCE(d.downtime_seconds, 0) AS downtime_seconds
FROM services AS s
LEFT JOIN downtime_by_service AS d ON d.service_id = s.service_id
ORDER BY s.service_id ASC;
