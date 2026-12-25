WITH
outage_clipped AS (
    SELECT service_id,
           MAX(starts_at, :period_start) AS s,
           MIN(COALESCE(ends_at, :period_end), :period_end) AS e
    FROM outages
),
outage_valid AS (
    SELECT service_id, s, e
    FROM outage_clipped
    WHERE s < e
),
outage_marked AS (
    SELECT service_id, s, e,
           MAX(e) OVER (
               PARTITION BY service_id
               ORDER BY s, e
               ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING
           ) AS prev_max
    FROM outage_valid
),
outage_grouped AS (
    SELECT service_id, s, e,
           SUM(CASE WHEN prev_max IS NULL OR s > prev_max THEN 1 ELSE 0 END)
               OVER (
                   PARTITION BY service_id
                   ORDER BY s, e
                   ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
               ) AS grp
    FROM outage_marked
),
outage_merged AS (
    SELECT service_id, MIN(s) AS s, MAX(e) AS e
    FROM outage_grouped
    GROUP BY service_id, grp
),
outage_totals AS (
    SELECT service_id, SUM(e - s) AS total
    FROM outage_merged
    GROUP BY service_id
),
maintenance_clipped AS (
    SELECT service_id,
           MAX(starts_at, :period_start) AS s,
           MIN(COALESCE(ends_at, :period_end), :period_end) AS e
    FROM maintenance
),
maintenance_valid AS (
    SELECT service_id, s, e
    FROM maintenance_clipped
    WHERE s < e
),
maintenance_marked AS (
    SELECT service_id, s, e,
           MAX(e) OVER (
               PARTITION BY service_id
               ORDER BY s, e
               ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING
           ) AS prev_max
    FROM maintenance_valid
),
maintenance_grouped AS (
    SELECT service_id, s, e,
           SUM(CASE WHEN prev_max IS NULL OR s > prev_max THEN 1 ELSE 0 END)
               OVER (
                   PARTITION BY service_id
                   ORDER BY s, e
                   ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
               ) AS grp
    FROM maintenance_marked
),
maintenance_merged AS (
    SELECT service_id, MIN(s) AS s, MAX(e) AS e
    FROM maintenance_grouped
    GROUP BY service_id, grp
),
overlaps AS (
    SELECT o.service_id,
           SUM(MIN(o.e, m.e) - MAX(o.s, m.s)) AS total
    FROM outage_merged AS o
    JOIN maintenance_merged AS m
      ON m.service_id = o.service_id
     AND o.s < m.e
     AND m.s < o.e
    GROUP BY o.service_id
)
SELECT s.service_id,
       COALESCE(ot.total, 0) - COALESCE(ov.total, 0) AS downtime_seconds
FROM services AS s
LEFT JOIN outage_totals AS ot ON ot.service_id = s.service_id
LEFT JOIN overlaps AS ov ON ov.service_id = s.service_id
ORDER BY s.service_id;
