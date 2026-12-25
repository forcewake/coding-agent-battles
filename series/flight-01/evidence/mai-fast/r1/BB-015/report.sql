WITH bounds AS (
    SELECT s.service_id, :period_start AS point
    FROM services AS s

    UNION

    SELECT s.service_id, :period_end AS point
    FROM services AS s

    UNION

    SELECT o.service_id,
           CASE WHEN o.starts_at > :period_start
                THEN o.starts_at
                ELSE :period_start
           END AS point
    FROM outages AS o
    WHERE o.starts_at < :period_end
      AND (o.ends_at IS NULL OR o.ends_at > :period_start)

    UNION

    SELECT o.service_id,
           CASE WHEN o.ends_at IS NULL OR o.ends_at > :period_end
                THEN :period_end
                ELSE o.ends_at
           END AS point
    FROM outages AS o
    WHERE o.starts_at < :period_end
      AND (o.ends_at IS NULL OR o.ends_at > :period_start)

    UNION

    SELECT m.service_id,
           CASE WHEN m.starts_at > :period_start
                THEN m.starts_at
                ELSE :period_start
           END AS point
    FROM maintenance AS m
    WHERE m.starts_at < :period_end
      AND (m.ends_at IS NULL OR m.ends_at > :period_start)

    UNION

    SELECT m.service_id,
           CASE WHEN m.ends_at IS NULL OR m.ends_at > :period_end
                THEN :period_end
                ELSE m.ends_at
           END AS point
    FROM maintenance AS m
    WHERE m.starts_at < :period_end
      AND (m.ends_at IS NULL OR m.ends_at > :period_start)
),
ranked AS (
    SELECT service_id,
           point,
           ROW_NUMBER() OVER (PARTITION BY service_id ORDER BY point) AS rn
    FROM bounds
),
segments AS (
    SELECT a.service_id,
           a.point AS segment_start,
           b.point AS segment_end
    FROM ranked AS a
    JOIN ranked AS b
      ON b.service_id = a.service_id
     AND b.rn = a.rn + 1
)
SELECT s.service_id,
       COALESCE(SUM(CASE
           WHEN EXISTS (
               SELECT 1
               FROM outages AS o
               WHERE o.service_id = s.service_id
                 AND o.starts_at <= g.segment_start
                 AND (o.ends_at IS NULL OR o.ends_at >= g.segment_end)
           )
           AND NOT EXISTS (
               SELECT 1
               FROM maintenance AS m
               WHERE m.service_id = s.service_id
                 AND m.starts_at <= g.segment_start
                 AND (m.ends_at IS NULL OR m.ends_at >= g.segment_end)
           )
           THEN g.segment_end - g.segment_start
           ELSE 0
       END), 0) AS downtime_seconds
FROM services AS s
LEFT JOIN segments AS g ON g.service_id = s.service_id
GROUP BY s.service_id
ORDER BY s.service_id;
