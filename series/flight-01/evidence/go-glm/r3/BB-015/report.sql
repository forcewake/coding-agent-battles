WITH clipped_outages AS (
  SELECT service_id,
         MAX(starts_at, :period_start) AS lo,
         MIN(COALESCE(ends_at, :period_end), :period_end) AS hi
  FROM outages
  WHERE starts_at < :period_end
    AND (ends_at IS NULL OR ends_at > :period_start)
),
marked_outages AS (
  SELECT service_id, lo, hi,
         CASE WHEN lo <= MAX(hi) OVER (
                PARTITION BY service_id ORDER BY lo, hi
                ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING
              )
              THEN 0 ELSE 1 END AS starts_island
  FROM clipped_outages
),
outage_islands AS (
  SELECT service_id, MIN(lo) AS lo, MAX(hi) AS hi
  FROM (
    SELECT service_id, lo, hi,
           SUM(starts_island) OVER (
             PARTITION BY service_id ORDER BY lo, hi
             ROWS UNBOUNDED PRECEDING
           ) AS island
    FROM marked_outages
  )
  GROUP BY service_id, island
),
clipped_maintenance AS (
  SELECT service_id,
         MAX(starts_at, :period_start) AS lo,
         MIN(COALESCE(ends_at, :period_end), :period_end) AS hi
  FROM maintenance
  WHERE starts_at < :period_end
    AND (ends_at IS NULL OR ends_at > :period_start)
),
marked_maintenance AS (
  SELECT service_id, lo, hi,
         CASE WHEN lo <= MAX(hi) OVER (
                PARTITION BY service_id ORDER BY lo, hi
                ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING
              )
              THEN 0 ELSE 1 END AS starts_island
  FROM clipped_maintenance
),
maintenance_islands AS (
  SELECT service_id, MIN(lo) AS lo, MAX(hi) AS hi
  FROM (
    SELECT service_id, lo, hi,
           SUM(starts_island) OVER (
             PARTITION BY service_id ORDER BY lo, hi
             ROWS UNBOUNDED PRECEDING
           ) AS island
    FROM marked_maintenance
  )
  GROUP BY service_id, island
)
SELECT s.service_id,
       COALESCE((SELECT SUM(o.hi - o.lo)
                 FROM outage_islands AS o
                 WHERE o.service_id = s.service_id), 0)
       - COALESCE((SELECT SUM(MIN(m.hi, o.hi) - MAX(m.lo, o.lo))
                   FROM outage_islands AS o
                   JOIN maintenance_islands AS m
                     ON m.service_id = o.service_id
                   WHERE o.service_id = s.service_id
                     AND m.hi > o.lo AND m.lo < o.hi), 0) AS downtime_seconds
FROM services AS s
ORDER BY s.service_id;
