WITH
out_raw AS (
  SELECT service_id,
         MAX(starts_at, :period_start) AS lo,
         MIN(COALESCE(ends_at, :period_end), :period_end) AS hi
  FROM outages
  WHERE starts_at < :period_end
    AND COALESCE(ends_at, :period_end) > :period_start
),
out_prev AS (
  SELECT service_id, lo, hi,
         MAX(hi) OVER (PARTITION BY service_id ORDER BY lo, hi
                       ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING) AS prev_hi
  FROM out_raw
),
out_marked AS (
  SELECT service_id, lo, hi,
         CASE WHEN prev_hi IS NULL OR lo > prev_hi THEN 1 ELSE 0 END AS new_group
  FROM out_prev
),
out_grouped AS (
  SELECT service_id, lo, hi,
         SUM(new_group) OVER (PARTITION BY service_id ORDER BY lo, hi) AS grp
  FROM out_marked
),
out_union AS (
  SELECT service_id, MIN(lo) AS lo, MAX(hi) AS hi
  FROM out_grouped
  GROUP BY service_id, grp
),
maint_raw AS (
  SELECT service_id,
         MAX(starts_at, :period_start) AS lo,
         MIN(COALESCE(ends_at, :period_end), :period_end) AS hi
  FROM maintenance
  WHERE starts_at < :period_end
    AND COALESCE(ends_at, :period_end) > :period_start
),
maint_prev AS (
  SELECT service_id, lo, hi,
         MAX(hi) OVER (PARTITION BY service_id ORDER BY lo, hi
                       ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING) AS prev_hi
  FROM maint_raw
),
maint_marked AS (
  SELECT service_id, lo, hi,
         CASE WHEN prev_hi IS NULL OR lo > prev_hi THEN 1 ELSE 0 END AS new_group
  FROM maint_prev
),
maint_grouped AS (
  SELECT service_id, lo, hi,
         SUM(new_group) OVER (PARTITION BY service_id ORDER BY lo, hi) AS grp
  FROM maint_marked
),
maint_union AS (
  SELECT service_id, MIN(lo) AS lo, MAX(hi) AS hi
  FROM maint_grouped
  GROUP BY service_id, grp
),
out_totals AS (
  SELECT service_id, SUM(hi - lo) AS seconds
  FROM out_union
  GROUP BY service_id
),
excused AS (
  SELECT o.service_id, SUM(MIN(o.hi, m.hi) - MAX(o.lo, m.lo)) AS seconds
  FROM out_union AS o
  JOIN maint_union AS m ON m.service_id = o.service_id
    AND m.lo < o.hi AND m.hi > o.lo
  GROUP BY o.service_id
)
SELECT s.service_id,
       CAST(COALESCE(o.seconds, 0) - COALESCE(e.seconds, 0) AS INTEGER) AS downtime_seconds
FROM services AS s
LEFT JOIN out_totals AS o ON o.service_id = s.service_id
LEFT JOIN excused AS e ON e.service_id = s.service_id
ORDER BY s.service_id;
