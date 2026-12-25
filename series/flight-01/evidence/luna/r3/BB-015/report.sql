WITH
outage_clipped AS (
  SELECT service_id,
         MAX(starts_at, :period_start) AS start_at,
         MIN(COALESCE(ends_at, :period_end), :period_end) AS end_at
  FROM outages
  WHERE starts_at < :period_end
    AND COALESCE(ends_at, :period_end) > :period_start
),
outage_prior AS (
  SELECT service_id, start_at, end_at,
         MAX(end_at) OVER (
           PARTITION BY service_id ORDER BY start_at, end_at
           ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING
         ) AS prior_end
  FROM outage_clipped
),
outage_groups AS (
  SELECT service_id, start_at, end_at,
         SUM(CASE WHEN prior_end IS NULL OR start_at > prior_end THEN 1 ELSE 0 END)
           OVER (PARTITION BY service_id ORDER BY start_at, end_at) AS grp
  FROM outage_prior
),
outage_union AS (
  SELECT service_id, MIN(start_at) AS start_at, MAX(end_at) AS end_at
  FROM outage_groups
  GROUP BY service_id, grp
),
maintenance_clipped AS (
  SELECT service_id,
         MAX(starts_at, :period_start) AS start_at,
         MIN(COALESCE(ends_at, :period_end), :period_end) AS end_at
  FROM maintenance
  WHERE starts_at < :period_end
    AND COALESCE(ends_at, :period_end) > :period_start
),
maintenance_prior AS (
  SELECT service_id, start_at, end_at,
         MAX(end_at) OVER (
           PARTITION BY service_id ORDER BY start_at, end_at
           ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING
         ) AS prior_end
  FROM maintenance_clipped
),
maintenance_groups AS (
  SELECT service_id, start_at, end_at,
         SUM(CASE WHEN prior_end IS NULL OR start_at > prior_end THEN 1 ELSE 0 END)
           OVER (PARTITION BY service_id ORDER BY start_at, end_at) AS grp
  FROM maintenance_prior
),
maintenance_union AS (
  SELECT service_id, MIN(start_at) AS start_at, MAX(end_at) AS end_at
  FROM maintenance_groups
  GROUP BY service_id, grp
),
outage_totals AS (
  SELECT service_id, SUM(end_at - start_at) AS seconds
  FROM outage_union
  GROUP BY service_id
),
excused_totals AS (
  SELECT o.service_id,
         SUM(MIN(o.end_at, m.end_at) - MAX(o.start_at, m.start_at)) AS seconds
  FROM outage_union AS o
  JOIN maintenance_union AS m
    ON m.service_id = o.service_id
   AND o.start_at < m.end_at
   AND m.start_at < o.end_at
  GROUP BY o.service_id
)
SELECT s.service_id AS service_id,
       COALESCE(o.seconds, 0) - COALESCE(e.seconds, 0) AS downtime_seconds
FROM services AS s
LEFT JOIN outage_totals AS o ON o.service_id = s.service_id
LEFT JOIN excused_totals AS e ON e.service_id = s.service_id
ORDER BY s.service_id;
