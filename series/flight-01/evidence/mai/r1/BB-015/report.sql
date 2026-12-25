WITH
outage_clips AS (
    SELECT service_id,
           MAX(starts_at, :period_start) AS starts_at,
           MIN(COALESCE(ends_at, :period_end), :period_end) AS ends_at
    FROM outages
    WHERE starts_at < :period_end
      AND (ends_at IS NULL OR ends_at > :period_start)
),
maintenance_clips AS (
    SELECT service_id,
           MAX(starts_at, :period_start) AS starts_at,
           MIN(COALESCE(ends_at, :period_end), :period_end) AS ends_at
    FROM maintenance
    WHERE starts_at < :period_end
      AND (ends_at IS NULL OR ends_at > :period_start)
),
points(service_id, at) AS (
    SELECT service_id, :period_start FROM services
    UNION
    SELECT service_id, :period_end FROM services
    UNION
    SELECT service_id, starts_at FROM outage_clips
    UNION
    SELECT service_id, ends_at FROM outage_clips
    UNION
    SELECT service_id, starts_at FROM maintenance_clips
    UNION
    SELECT service_id, ends_at FROM maintenance_clips
),
segments AS (
    SELECT service_id,
           at AS starts_at,
           LEAD(at) OVER (PARTITION BY service_id ORDER BY at) AS ends_at
    FROM points
)
SELECT s.service_id,
       COALESCE(SUM(
           CASE
               WHEN seg.ends_at IS NOT NULL
                AND EXISTS (
                    SELECT 1
                    FROM outage_clips AS o
                    WHERE o.service_id = seg.service_id
                      AND o.starts_at < seg.ends_at
                      AND o.ends_at > seg.starts_at
                )
                AND NOT EXISTS (
                    SELECT 1
                    FROM maintenance_clips AS m
                    WHERE m.service_id = seg.service_id
                      AND m.starts_at < seg.ends_at
                      AND m.ends_at > seg.starts_at
                )
               THEN seg.ends_at - seg.starts_at
               ELSE 0
           END
       ), 0) AS downtime_seconds
FROM services AS s
LEFT JOIN segments AS seg ON seg.service_id = s.service_id
GROUP BY s.service_id
ORDER BY s.service_id;
