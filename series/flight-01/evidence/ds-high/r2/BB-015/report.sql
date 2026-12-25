WITH clipped AS (
  SELECT service_id, 'o' AS kind,
         MAX(starts_at, :period_start) AS s,
         MIN(COALESCE(ends_at, :period_end), :period_end) AS e
  FROM outages
  UNION ALL
  SELECT service_id, 'm',
         MAX(starts_at, :period_start),
         MIN(COALESCE(ends_at, :period_end), :period_end)
  FROM maintenance
),
valid AS (
  SELECT service_id, kind, s, e FROM clipped WHERE s < e
),
points AS (
  SELECT service_id, :period_start AS p FROM services
  UNION
  SELECT service_id, :period_end FROM services
  UNION
  SELECT service_id, s FROM valid
  UNION
  SELECT service_id, e FROM valid
),
segs AS (
  SELECT service_id, p AS a, LEAD(p) OVER (PARTITION BY service_id ORDER BY p) AS b
  FROM points
),
good AS (
  SELECT segs.service_id, segs.a, segs.b
  FROM segs
  WHERE segs.a < segs.b
    AND EXISTS (
      SELECT 1 FROM valid o
      WHERE o.service_id = segs.service_id AND o.kind = 'o'
        AND o.s <= segs.a AND o.e >= segs.b
    )
    AND NOT EXISTS (
      SELECT 1 FROM valid m
      WHERE m.service_id = segs.service_id AND m.kind = 'm'
        AND m.s <= segs.a AND m.e >= segs.b
    )
)
SELECT s.service_id,
       COALESCE(SUM(g.b - g.a), 0) AS downtime_seconds
FROM services AS s
LEFT JOIN good AS g ON g.service_id = s.service_id
GROUP BY s.service_id
ORDER BY s.service_id;
