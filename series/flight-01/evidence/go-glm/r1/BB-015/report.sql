WITH o_span AS (
  SELECT DISTINCT service_id,
         max(starts_at, :period_start) AS a,
         min(coalesce(ends_at, 9223372036854775807), :period_end) AS b
  FROM outages
  WHERE starts_at < :period_end
    AND coalesce(ends_at, 9223372036854775807) > :period_start
),
o_run AS (
  SELECT service_id, a, b,
         max(b) OVER (PARTITION BY service_id ORDER BY a, b
                      ROWS UNBOUNDED PRECEDING) AS run
  FROM o_span
),
o_mark AS (
  SELECT service_id, a, b,
         CASE WHEN a <= lag(run) OVER (PARTITION BY service_id ORDER BY a, b)
              THEN 0 ELSE 1 END AS head
  FROM o_run
),
o_grp AS (
  SELECT service_id, a, b,
         sum(head) OVER (PARTITION BY service_id ORDER BY a, b) AS grp
  FROM o_mark
),
o_isle AS (
  SELECT service_id, min(a) AS x, max(b) AS y
  FROM o_grp
  GROUP BY service_id, grp
),
m_span AS (
  SELECT DISTINCT service_id,
         max(starts_at, :period_start) AS a,
         min(coalesce(ends_at, 9223372036854775807), :period_end) AS b
  FROM maintenance
  WHERE starts_at < :period_end
    AND coalesce(ends_at, 9223372036854775807) > :period_start
),
m_run AS (
  SELECT service_id, a, b,
         max(b) OVER (PARTITION BY service_id ORDER BY a, b
                      ROWS UNBOUNDED PRECEDING) AS run
  FROM m_span
),
m_mark AS (
  SELECT service_id, a, b,
         CASE WHEN a <= lag(run) OVER (PARTITION BY service_id ORDER BY a, b)
              THEN 0 ELSE 1 END AS head
  FROM m_run
),
m_grp AS (
  SELECT service_id, a, b,
         sum(head) OVER (PARTITION BY service_id ORDER BY a, b) AS grp
  FROM m_mark
),
m_isle AS (
  SELECT service_id, min(a) AS x, max(b) AS y
  FROM m_grp
  GROUP BY service_id, grp
),
per_outage AS (
  SELECT o.service_id AS service_id, o.x AS x, o.y AS y,
         o.y - o.x - coalesce(sum(
           CASE WHEN m.x IS NULL THEN 0
                ELSE max(0, min(o.y, m.y) - max(o.x, m.x)) END
         ), 0) AS dt
  FROM o_isle o
  LEFT JOIN m_isle m
         ON m.service_id = o.service_id AND m.x < o.y AND m.y > o.x
  GROUP BY o.service_id, o.x, o.y
),
per_service AS (
  SELECT service_id, sum(dt) AS dt
  FROM per_outage
  GROUP BY service_id
)
SELECT s.service_id, coalesce(p.dt, 0) AS downtime_seconds
FROM services AS s
LEFT JOIN per_service AS p ON p.service_id = s.service_id
ORDER BY s.service_id;
