WITH boundary_points AS (
    SELECT service_id, :period_start AS boundary
    FROM services

    UNION

    SELECT service_id, :period_end AS boundary
    FROM services

    UNION

    SELECT o.service_id,
           MAX(o.starts_at, :period_start) AS boundary
    FROM outages AS o
    WHERE o.starts_at < :period_end
      AND COALESCE(o.ends_at, :period_end) > :period_start

    UNION

    SELECT o.service_id,
           MIN(COALESCE(o.ends_at, :period_end), :period_end) AS boundary
    FROM outages AS o
    WHERE o.starts_at < :period_end
      AND COALESCE(o.ends_at, :period_end) > :period_start

    UNION

    SELECT m.service_id,
           MAX(m.starts_at, :period_start) AS boundary
    FROM maintenance AS m
    WHERE m.starts_at < :period_end
      AND COALESCE(m.ends_at, :period_end) > :period_start

    UNION

    SELECT m.service_id,
           MIN(COALESCE(m.ends_at, :period_end), :period_end) AS boundary
    FROM maintenance AS m
    WHERE m.starts_at < :period_end
      AND COALESCE(m.ends_at, :period_end) > :period_start
),
sorted_points AS (
    SELECT service_id,
           boundary,
           LEAD(boundary) OVER (
               PARTITION BY service_id
               ORDER BY boundary
           ) AS next_boundary
    FROM boundary_points
),
segments AS (
    SELECT service_id, boundary, next_boundary
    FROM sorted_points
    WHERE next_boundary IS NOT NULL
      AND next_boundary > boundary
)
SELECT s.service_id,
       COALESCE(SUM(
           CASE WHEN EXISTS (
               SELECT 1
               FROM outages AS o
               WHERE o.service_id = g.service_id
                 AND o.starts_at < g.next_boundary
                 AND COALESCE(o.ends_at, :period_end) > g.boundary
           )
           AND NOT EXISTS (
               SELECT 1
               FROM maintenance AS m
               WHERE m.service_id = g.service_id
                 AND m.starts_at < g.next_boundary
                 AND COALESCE(m.ends_at, :period_end) > g.boundary
           )
           THEN g.next_boundary - g.boundary
           ELSE 0
           END
       ), 0) AS downtime_seconds
FROM services AS s
LEFT JOIN segments AS g ON g.service_id = s.service_id
GROUP BY s.service_id
ORDER BY s.service_id;
