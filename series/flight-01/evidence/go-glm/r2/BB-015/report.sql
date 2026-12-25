-- Downtime per service: seconds inside the reporting period covered by at
-- least one outage and by no maintenance window. Overlapping or repeated
-- outages count once; services with no outages still appear with zero.
WITH
-- Outage intervals clipped to the period (open end -> period end).
o AS (
    SELECT service_id,
           MAX(starts_at, :period_start) AS s,
           MIN(COALESCE(ends_at, :period_end), :period_end) AS e
    FROM outages
    WHERE starts_at < :period_end
      AND (ends_at IS NULL OR ends_at > :period_start)
      AND MAX(starts_at, :period_start) < MIN(COALESCE(ends_at, :period_end), :period_end)
),
-- Maintenance intervals clipped the same way.
m AS (
    SELECT service_id,
           MAX(starts_at, :period_start) AS s,
           MIN(COALESCE(ends_at, :period_end), :period_end) AS e
    FROM maintenance
    WHERE starts_at < :period_end
      AND (ends_at IS NULL OR ends_at > :period_start)
      AND MAX(starts_at, :period_start) < MIN(COALESCE(ends_at, :period_end), :period_end)
),
-- Every boundary point that can change coverage, plus the period ends.
pts AS (
    SELECT service_id, :period_start AS x FROM services
    UNION
    SELECT service_id, :period_end FROM services
    UNION
    SELECT service_id, s FROM o
    UNION
    SELECT service_id, e FROM o
    UNION
    SELECT service_id, s FROM m
    UNION
    SELECT service_id, e FROM m
),
-- Coverage is constant between consecutive boundary points.
seg AS (
    SELECT service_id, x AS lo,
           LEAD(x) OVER (PARTITION BY service_id ORDER BY x) AS hi
    FROM pts
),
-- A segment counts only if an outage covers it and no maintenance does.
counted AS (
    SELECT seg.service_id, seg.hi - seg.lo AS secs
    FROM seg
    WHERE seg.hi IS NOT NULL
      AND EXISTS (SELECT 1 FROM o
                  WHERE o.service_id = seg.service_id
                    AND o.s <= seg.lo AND o.e > seg.lo)
      AND NOT EXISTS (SELECT 1 FROM m
                      WHERE m.service_id = seg.service_id
                        AND m.s <= seg.lo AND m.e > seg.lo)
)
SELECT s.service_id,
       COALESCE(SUM(c.secs), 0) AS downtime_seconds
FROM services AS s
LEFT JOIN counted AS c ON c.service_id = s.service_id
GROUP BY s.service_id
ORDER BY s.service_id;
