WITH
out_clipped AS (
  SELECT service_id,
         MAX(starts_at, :period_start) AS s,
         MIN(COALESCE(ends_at, :period_end), :period_end) AS e
  FROM outages
  WHERE starts_at < :period_end
    AND (ends_at IS NULL OR ends_at > :period_start)
),
out_marked AS (
  SELECT service_id, s, e,
         CASE
           WHEN MAX(e) OVER (
             PARTITION BY service_id ORDER BY s, e
             ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING
           ) >= s THEN 0
           ELSE 1
         END AS new_group
  FROM out_clipped
),
out_grouped AS (
  SELECT service_id, s, e,
         SUM(new_group) OVER (
           PARTITION BY service_id ORDER BY s, e
           ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
         ) AS grp
  FROM out_marked
),
out_merged AS (
  SELECT service_id, MIN(s) AS s, MAX(e) AS e
  FROM out_grouped
  GROUP BY service_id, grp
),
out_totals AS (
  SELECT service_id, SUM(e - s) AS total
  FROM out_merged
  GROUP BY service_id
),
maint_clipped AS (
  SELECT service_id,
         MAX(starts_at, :period_start) AS s,
         MIN(COALESCE(ends_at, :period_end), :period_end) AS e
  FROM maintenance
  WHERE starts_at < :period_end
    AND (ends_at IS NULL OR ends_at > :period_start)
),
maint_marked AS (
  SELECT service_id, s, e,
         CASE
           WHEN MAX(e) OVER (
             PARTITION BY service_id ORDER BY s, e
             ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING
           ) >= s THEN 0
           ELSE 1
         END AS new_group
  FROM maint_clipped
),
maint_grouped AS (
  SELECT service_id, s, e,
         SUM(new_group) OVER (
           PARTITION BY service_id ORDER BY s, e
           ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
         ) AS grp
  FROM maint_marked
),
maint_merged AS (
  SELECT service_id, MIN(s) AS s, MAX(e) AS e
  FROM maint_grouped
  GROUP BY service_id, grp
),
excused AS (
  SELECT o.service_id,
         SUM(MIN(o.e, m.e) - MAX(o.s, m.s)) AS total
  FROM out_merged AS o
  JOIN maint_merged AS m
    ON m.service_id = o.service_id
   AND m.s < o.e
   AND o.s < m.e
  GROUP BY o.service_id
)
SELECT sv.service_id AS service_id,
       COALESCE(ot.total, 0) - COALESCE(x.total, 0) AS downtime_seconds
FROM services AS sv
LEFT JOIN out_totals AS ot ON ot.service_id = sv.service_id
LEFT JOIN excused AS x ON x.service_id = sv.service_id
ORDER BY sv.service_id;
