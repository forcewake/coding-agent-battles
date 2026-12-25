WITH outage_intervals AS (
    SELECT service_id,
           MAX(starts_at, :period_start) AS s,
           MIN(COALESCE(ends_at, :period_end), :period_end) AS e
    FROM outages
    WHERE starts_at < :period_end
      AND (ends_at IS NULL OR ends_at > :period_start)
),
maint_intervals AS (
    SELECT service_id,
           MAX(starts_at, :period_start) AS s,
           MIN(COALESCE(ends_at, :period_end), :period_end) AS e
    FROM maintenance
    WHERE starts_at < :period_end
      AND (ends_at IS NULL OR ends_at > :period_start)
),
events AS (
    SELECT service_id, s AS t, 1 AS od, 0 AS md FROM outage_intervals WHERE s < e
    UNION ALL
    SELECT service_id, e AS t, -1 AS od, 0 AS md FROM outage_intervals WHERE s < e
    UNION ALL
    SELECT service_id, s AS t, 0 AS od, 1 AS md FROM maint_intervals WHERE s < e
    UNION ALL
    SELECT service_id, e AS t, 0 AS od, -1 AS md FROM maint_intervals WHERE s < e
),
points AS (
    SELECT service_id, t, SUM(od) AS od, SUM(md) AS md
    FROM events
    GROUP BY service_id, t
),
sweep AS (
    SELECT service_id,
           t,
           SUM(od) OVER (
               PARTITION BY service_id ORDER BY t
               ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
           ) AS outage_active,
           SUM(md) OVER (
               PARTITION BY service_id ORDER BY t
               ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
           ) AS maint_active,
           LEAD(t) OVER (PARTITION BY service_id ORDER BY t) AS next_t
    FROM points
),
downtime AS (
    SELECT service_id,
           SUM(CASE
                   WHEN outage_active > 0 AND maint_active = 0
                   THEN next_t - t
                   ELSE 0
               END) AS downtime_seconds
    FROM sweep
    WHERE next_t IS NOT NULL
    GROUP BY service_id
)
SELECT s.service_id,
       COALESCE(d.downtime_seconds, 0) AS downtime_seconds
FROM services AS s
LEFT JOIN downtime AS d ON d.service_id = s.service_id
ORDER BY s.service_id;
