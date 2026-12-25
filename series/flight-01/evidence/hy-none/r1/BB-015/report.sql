WITH
clipped_outages AS (
  SELECT service_id,
         MAX(starts_at, :period_start) AS s,
         MIN(COALESCE(ends_at, :period_end), :period_end) AS e
  FROM outages
  WHERE starts_at < :period_end
    AND COALESCE(ends_at, :period_end) > :period_start
),
clipped_maintenance AS (
  SELECT service_id,
         MAX(starts_at, :period_start) AS s,
         MIN(COALESCE(ends_at, :period_end), :period_end) AS e
  FROM maintenance
  WHERE starts_at < :period_end
    AND COALESCE(ends_at, :period_end) > :period_start
),
boundaries AS (
  SELECT service_id, s AS t FROM clipped_outages
  UNION
  SELECT service_id, e AS t FROM clipped_outages
  UNION
  SELECT service_id, s AS t FROM clipped_maintenance
  UNION
  SELECT service_id, e AS t FROM clipped_maintenance
  UNION
  SELECT service_id, :period_start AS t FROM services
  UNION
  SELECT service_id, :period_end AS t FROM services
),
segments AS (
  SELECT service_id, t AS a,
         LEAD(t) OVER (PARTITION BY service_id ORDER BY t) AS b
  FROM boundaries
)
SELECT s.service_id,
       COALESCE(SUM(CASE
         WHEN seg.b IS NOT NULL AND seg.b > seg.a
          AND EXISTS (SELECT 1 FROM clipped_outages o
                      WHERE o.service_id = s.service_id
                        AND o.s <= seg.a AND seg.a < o.e)
          AND NOT EXISTS (SELECT 1 FROM clipped_maintenance m
                          WHERE m.service_id = s.service_id
                            AND m.s <= seg.a AND seg.a < m.e)
         THEN seg.b - seg.a ELSE 0 END), 0) AS downtime_seconds
FROM services AS s
LEFT JOIN segments AS seg ON seg.service_id = s.service_id
GROUP BY s.service_id
ORDER BY s.service_id;
