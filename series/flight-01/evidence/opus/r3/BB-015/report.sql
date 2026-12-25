WITH intervals AS (
    -- Clip everything to the reporting period; open intervals run to its end.
    SELECT service_id, 1 AS outage, 0 AS maint,
           MAX(starts_at, :period_start) AS s,
           MIN(COALESCE(ends_at, :period_end), :period_end) AS e
    FROM outages
    UNION ALL
    SELECT service_id, 0, 1,
           MAX(starts_at, :period_start),
           MIN(COALESCE(ends_at, :period_end), :period_end)
    FROM maintenance
),
edges AS (
    SELECT service_id, s AS t, outage, maint FROM intervals WHERE s < e
    UNION ALL
    SELECT service_id, e, -outage, -maint FROM intervals WHERE s < e
),
points AS (
    SELECT service_id, t, SUM(outage) AS outage, SUM(maint) AS maint
    FROM edges
    GROUP BY service_id, t
),
segments AS (
    -- Number of open outages and maintenance windows from t until next_t.
    SELECT service_id, t,
           LEAD(t) OVER (PARTITION BY service_id ORDER BY t) AS next_t,
           SUM(outage) OVER (PARTITION BY service_id ORDER BY t
                             ROWS UNBOUNDED PRECEDING) AS outages_open,
           SUM(maint) OVER (PARTITION BY service_id ORDER BY t
                            ROWS UNBOUNDED PRECEDING) AS maint_open
    FROM points
),
downtime AS (
    SELECT service_id, SUM(next_t - t) AS seconds
    FROM segments
    WHERE outages_open > 0 AND maint_open = 0 AND next_t IS NOT NULL
    GROUP BY service_id
)
SELECT s.service_id AS service_id,
       COALESCE(d.seconds, 0) AS downtime_seconds
FROM services AS s
LEFT JOIN downtime AS d ON d.service_id = s.service_id
ORDER BY s.service_id;
