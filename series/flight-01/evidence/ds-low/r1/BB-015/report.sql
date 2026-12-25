WITH
outage_source AS (
  SELECT service_id,
         MAX(starts_at, :period_start) AS s,
         MIN(COALESCE(ends_at, :period_end), :period_end) AS e
  FROM outages
  WHERE starts_at < :period_end
    AND (ends_at IS NULL OR ends_at > :period_start)
),
outage_clipped AS (
  SELECT service_id, s, e
  FROM outage_source
  WHERE s < e
),
outage_ordered AS (
  SELECT service_id, s, e,
         MAX(e) OVER (
           PARTITION BY service_id ORDER BY s, e
           ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING
         ) AS previous_end
  FROM outage_clipped
),
outage_marked AS (
  SELECT service_id, s, e,
         CASE WHEN previous_end IS NULL OR s > previous_end THEN 1 ELSE 0 END AS marker
  FROM outage_ordered
),
outage_grouped AS (
  SELECT service_id, s, e,
         SUM(marker) OVER (
           PARTITION BY service_id ORDER BY s, e
           ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
         ) AS grp
  FROM outage_marked
),
outage_merged AS (
  SELECT service_id, MIN(s) AS s, MAX(e) AS e
  FROM outage_grouped
  GROUP BY service_id, grp
),
maint_source AS (
  SELECT service_id,
         MAX(starts_at, :period_start) AS s,
         MIN(COALESCE(ends_at, :period_end), :period_end) AS e
  FROM maintenance
  WHERE starts_at < :period_end
    AND (ends_at IS NULL OR ends_at > :period_start)
),
maint_clipped AS (
  SELECT service_id, s, e
  FROM maint_source
  WHERE s < e
),
maint_ordered AS (
  SELECT service_id, s, e,
         MAX(e) OVER (
           PARTITION BY service_id ORDER BY s, e
           ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING
         ) AS previous_end
  FROM maint_clipped
),
maint_marked AS (
  SELECT service_id, s, e,
         CASE WHEN previous_end IS NULL OR s > previous_end THEN 1 ELSE 0 END AS marker
  FROM maint_ordered
),
maint_grouped AS (
  SELECT service_id, s, e,
         SUM(marker) OVER (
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
outage_totals AS (
  SELECT service_id, SUM(e - s) AS total
  FROM outage_merged
  GROUP BY service_id
),
overlap_totals AS (
  SELECT o.service_id,
         SUM(MIN(o.e, m.e) - MAX(o.s, m.s)) AS overlap
  FROM outage_merged AS o
  JOIN maint_merged AS m
    ON m.service_id = o.service_id
   AND o.s < m.e
   AND m.s < o.e
  GROUP BY o.service_id
)
SELECT s.service_id,
       COALESCE(ot.total, 0) - COALESCE(ov.overlap, 0) AS downtime_seconds
FROM services AS s
LEFT JOIN outage_totals AS ot ON ot.service_id = s.service_id
LEFT JOIN overlap_totals AS ov ON ov.service_id = s.service_id
ORDER BY s.service_id;
