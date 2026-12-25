WITH
outage_points AS (
    SELECT service_id,
           MAX(starts_at, :period_start) AS s,
           MIN(COALESCE(ends_at, :period_end), :period_end) AS e
    FROM outages
    WHERE starts_at < :period_end
      AND (ends_at IS NULL OR ends_at > :period_start)
),
maint_points AS (
    SELECT service_id,
           MAX(starts_at, :period_start) AS s,
           MIN(COALESCE(ends_at, :period_end), :period_end) AS e
    FROM maintenance
    WHERE starts_at < :period_end
      AND (ends_at IS NULL OR ends_at > :period_start)
),
o_flagged AS (
    SELECT service_id, s, e,
           CASE
               WHEN MAX(e) OVER (
                        PARTITION BY service_id ORDER BY s, e
                        ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING
                    ) IS NULL
                 OR s > MAX(e) OVER (
                        PARTITION BY service_id ORDER BY s, e
                        ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING
                    )
               THEN 1 ELSE 0
           END AS is_new
    FROM outage_points
    WHERE s < e
),
o_numbered AS (
    SELECT service_id, s, e,
           SUM(is_new) OVER (PARTITION BY service_id ORDER BY s, e) AS grp
    FROM o_flagged
),
outage_islands AS (
    SELECT service_id, grp, MIN(s) AS s, MAX(e) AS e
    FROM o_numbered
    GROUP BY service_id, grp
),
m_flagged AS (
    SELECT service_id, s, e,
           CASE
               WHEN MAX(e) OVER (
                        PARTITION BY service_id ORDER BY s, e
                        ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING
                    ) IS NULL
                 OR s > MAX(e) OVER (
                        PARTITION BY service_id ORDER BY s, e
                        ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING
                    )
               THEN 1 ELSE 0
           END AS is_new
    FROM maint_points
    WHERE s < e
),
m_numbered AS (
    SELECT service_id, s, e,
           SUM(is_new) OVER (PARTITION BY service_id ORDER BY s, e) AS grp
    FROM m_flagged
),
maint_islands AS (
    SELECT service_id, grp, MIN(s) AS s, MAX(e) AS e
    FROM m_numbered
    GROUP BY service_id, grp
),
outage_totals AS (
    SELECT service_id, SUM(e - s) AS total_seconds
    FROM outage_islands
    GROUP BY service_id
),
overlaps AS (
    SELECT oi.service_id,
           SUM(MIN(oi.e, mi.e) - MAX(oi.s, mi.s)) AS overlap_seconds
    FROM outage_islands AS oi
    JOIN maint_islands AS mi
      ON mi.service_id = oi.service_id
     AND mi.s < oi.e
     AND mi.e > oi.s
    GROUP BY oi.service_id
)
SELECT s.service_id,
       COALESCE(ot.total_seconds, 0) - COALESCE(ov.overlap_seconds, 0) AS downtime_seconds
FROM services AS s
LEFT JOIN outage_totals AS ot ON ot.service_id = s.service_id
LEFT JOIN overlaps AS ov ON ov.service_id = s.service_id
ORDER BY s.service_id;
