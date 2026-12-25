WITH raw AS (
    SELECT service_id, starts_at, ends_at, 0 AS kind FROM outages
    UNION ALL
    SELECT service_id, starts_at, ends_at, 1 AS kind FROM maintenance
),
clipped AS (
    SELECT service_id, kind,
           MAX(starts_at, :period_start) AS s,
           MIN(COALESCE(ends_at, :period_end), :period_end) AS e
    FROM raw
),
events AS (
    SELECT service_id, s AS t, CASE kind WHEN 0 THEN 1 ELSE 0 END AS o,
           CASE kind WHEN 0 THEN 0 ELSE 1 END AS m FROM clipped WHERE s < e
    UNION ALL
    SELECT service_id, e AS t, CASE kind WHEN 0 THEN -1 ELSE 0 END AS o,
           CASE kind WHEN 0 THEN 0 ELSE -1 END AS m FROM clipped WHERE s < e
    UNION ALL
    SELECT service_id, :period_end AS t, 0 AS o, 0 AS m FROM services
),
pts AS (
    SELECT service_id, t, SUM(o) AS o_d, SUM(m) AS m_d
    FROM events GROUP BY service_id, t
),
sweep AS (
    SELECT service_id, t,
           SUM(o_d) OVER (PARTITION BY service_id ORDER BY t) AS o_cnt,
           SUM(m_d) OVER (PARTITION BY service_id ORDER BY t) AS m_cnt
    FROM pts
),
segs AS (
    SELECT service_id,
           LEAD(t) OVER (PARTITION BY service_id ORDER BY t) - t AS dt,
           o_cnt > 0 AND m_cnt = 0 AS down
    FROM sweep
)
SELECT s.service_id,
       COALESCE(SUM(segs.dt), 0) AS downtime_seconds
FROM services AS s
LEFT JOIN segs ON segs.service_id = s.service_id AND segs.down
GROUP BY s.service_id
ORDER BY s.service_id
