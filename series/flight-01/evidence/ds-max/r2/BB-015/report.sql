WITH
outages_clipped AS (
  SELECT service_id,
         MAX(starts_at, :period_start) AS s,
         MIN(COALESCE(ends_at, :period_end), :period_end) AS e
  FROM outages
  WHERE starts_at < :period_end
    AND COALESCE(ends_at, :period_end) > :period_start
),
maint_clipped AS (
  SELECT service_id,
         MAX(starts_at, :period_start) AS s,
         MIN(COALESCE(ends_at, :period_end), :period_end) AS e
  FROM maintenance
  WHERE starts_at < :period_end
    AND COALESCE(ends_at, :period_end) > :period_start
),
events AS (
  SELECT service_id, s AS t, 1 AS d_out, 0 AS d_maint FROM outages_clipped WHERE s < e
  UNION ALL
  SELECT service_id, e AS t, -1 AS d_out, 0 AS d_maint FROM outages_clipped WHERE s < e
  UNION ALL
  SELECT service_id, s AS t, 0 AS d_out, 1 AS d_maint FROM maint_clipped WHERE s < e
  UNION ALL
  SELECT service_id, e AS t, 0 AS d_out, -1 AS d_maint FROM maint_clipped WHERE s < e
),
events_agg AS (
  SELECT service_id, t, SUM(d_out) AS d_out, SUM(d_maint) AS d_maint
  FROM events
  GROUP BY service_id, t
),
states AS (
  SELECT service_id, t,
         SUM(d_out) OVER (
           PARTITION BY service_id ORDER BY t
           ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
         ) AS out_cnt,
         SUM(d_maint) OVER (
           PARTITION BY service_id ORDER BY t
           ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
         ) AS maint_cnt,
         LEAD(t) OVER (PARTITION BY service_id ORDER BY t) AS next_t
  FROM events_agg
),
downtime AS (
  SELECT service_id,
         SUM(CASE WHEN out_cnt > 0 AND maint_cnt = 0 THEN next_t - t ELSE 0 END) AS dt
  FROM states
  WHERE next_t IS NOT NULL
  GROUP BY service_id
)
SELECT s.service_id,
       COALESCE(d.dt, 0) AS downtime_seconds
FROM services AS s
LEFT JOIN downtime AS d ON d.service_id = s.service_id
ORDER BY s.service_id;
