WITH bounds AS (
    SELECT service_id,
           MAX(starts_at, :period_start) AS s,
           MIN(COALESCE(ends_at, :period_end), :period_end) AS e,
           1 AS is_outage,
           0 AS is_maintenance
    FROM outages
    UNION ALL
    SELECT service_id,
           MAX(starts_at, :period_start),
           MIN(COALESCE(ends_at, :period_end), :period_end),
           0,
           1
    FROM maintenance
),
edges AS (
    SELECT service_id, s AS t, is_outage AS d_outage, is_maintenance AS d_maintenance
    FROM bounds
    WHERE s < e
    UNION ALL
    SELECT service_id, e, -is_outage, -is_maintenance
    FROM bounds
    WHERE s < e
),
points AS (
    SELECT service_id, t,
           SUM(d_outage) AS d_outage,
           SUM(d_maintenance) AS d_maintenance
    FROM edges
    GROUP BY service_id, t
),
sweep AS (
    SELECT service_id, t,
           LEAD(t) OVER (PARTITION BY service_id ORDER BY t) AS next_t,
           SUM(d_outage) OVER (
               PARTITION BY service_id ORDER BY t
               ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
           ) AS open_outages,
           SUM(d_maintenance) OVER (
               PARTITION BY service_id ORDER BY t
               ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
           ) AS open_maintenance
    FROM points
)
SELECT s.service_id AS service_id,
       COALESCE(SUM(CASE
           WHEN w.open_outages > 0 AND w.open_maintenance = 0 THEN w.next_t - w.t
       END), 0) AS downtime_seconds
FROM services AS s
LEFT JOIN sweep AS w ON w.service_id = s.service_id
GROUP BY s.service_id
ORDER BY s.service_id;
