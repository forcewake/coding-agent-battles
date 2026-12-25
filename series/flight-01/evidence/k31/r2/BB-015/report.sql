WITH boundaries(service_id, point) AS (
    SELECT service_id, :period_start FROM services
    UNION
    SELECT service_id, :period_end FROM services
    UNION
    SELECT service_id, starts_at
    FROM outages
    WHERE starts_at > :period_start AND starts_at < :period_end
    UNION
    SELECT service_id, ends_at
    FROM outages
    WHERE ends_at > :period_start AND ends_at < :period_end
    UNION
    SELECT service_id, starts_at
    FROM maintenance
    WHERE starts_at > :period_start AND starts_at < :period_end
    UNION
    SELECT service_id, ends_at
    FROM maintenance
    WHERE ends_at > :period_start AND ends_at < :period_end
),
segments AS (
    SELECT service_id,
           point AS starts_at,
           LEAD(point) OVER (PARTITION BY service_id ORDER BY point) AS ends_at
    FROM boundaries
)
SELECT s.service_id,
       COALESCE(SUM(g.ends_at - g.starts_at), 0) AS downtime_seconds
FROM services AS s
LEFT JOIN segments AS g
    ON g.service_id = s.service_id
   AND g.ends_at > g.starts_at
   AND EXISTS (
       SELECT 1
       FROM outages AS o
       WHERE o.service_id = g.service_id
         AND o.starts_at < g.ends_at
         AND COALESCE(o.ends_at, :period_end) > g.starts_at
   )
   AND NOT EXISTS (
       SELECT 1
       FROM maintenance AS m
       WHERE m.service_id = g.service_id
         AND m.starts_at < g.ends_at
         AND COALESCE(m.ends_at, :period_end) > g.starts_at
   )
GROUP BY s.service_id
ORDER BY s.service_id;
