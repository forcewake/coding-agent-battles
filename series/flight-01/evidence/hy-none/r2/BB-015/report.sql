WITH ev AS (
  SELECT o.service_id, MAX(o.starts_at, :period_start) AS ts, 1 AS d_out, 0 AS d_maint
  FROM outages AS o
  WHERE o.starts_at < :period_end
    AND (o.ends_at IS NULL OR o.ends_at > :period_start)
    AND (o.ends_at IS NULL OR o.starts_at < o.ends_at)
  UNION ALL
  SELECT o.service_id, MIN(COALESCE(o.ends_at, :period_end), :period_end) AS ts, -1, 0
  FROM outages AS o
  WHERE o.starts_at < :period_end
    AND (o.ends_at IS NULL OR o.ends_at > :period_start)
    AND (o.ends_at IS NULL OR o.starts_at < o.ends_at)
  UNION ALL
  SELECT m.service_id, MAX(m.starts_at, :period_start) AS ts, 0, 1
  FROM maintenance AS m
  WHERE m.starts_at < :period_end
    AND (m.ends_at IS NULL OR m.ends_at > :period_start)
    AND (m.ends_at IS NULL OR m.starts_at < m.ends_at)
  UNION ALL
  SELECT m.service_id, MIN(COALESCE(m.ends_at, :period_end), :period_end) AS ts, 0, -1
  FROM maintenance AS m
  WHERE m.starts_at < :period_end
    AND (m.ends_at IS NULL OR m.ends_at > :period_start)
    AND (m.ends_at IS NULL OR m.starts_at < m.ends_at)
),
agg AS (
  SELECT service_id, ts, SUM(d_out) AS ddo, SUM(d_maint) AS ddm
  FROM ev
  WHERE ts BETWEEN :period_start AND :period_end
  GROUP BY service_id, ts
),
cov AS (
  SELECT service_id,
         ts,
         SUM(ddo) OVER (
           PARTITION BY service_id ORDER BY ts
           ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
         ) AS out_count,
         SUM(ddm) OVER (
           PARTITION BY service_id ORDER BY ts
           ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
         ) AS maint_count,
         LEAD(ts) OVER (PARTITION BY service_id ORDER BY ts) AS next_ts
  FROM agg
),
segs AS (
  SELECT service_id, next_ts - ts AS dur
  FROM cov
  WHERE next_ts IS NOT NULL
    AND out_count > 0
    AND maint_count = 0
)
SELECT s.service_id,
       COALESCE(SUM(segs.dur), 0) AS downtime_seconds
FROM services AS s
LEFT JOIN segs ON segs.service_id = s.service_id
GROUP BY s.service_id
ORDER BY s.service_id;
