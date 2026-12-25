WITH o AS (
    SELECT service_id,
           MAX(starts_at, :period_start) AS s,
           MIN(COALESCE(ends_at, :period_end), :period_end) AS e
    FROM outages
),
m AS (
    SELECT service_id,
           MAX(starts_at, :period_start) AS s,
           MIN(COALESCE(ends_at, :period_end), :period_end) AS e
    FROM maintenance
),
events AS (
    SELECT service_id, s AS t, 1 AS od, 0 AS md FROM o WHERE s < e
    UNION ALL
    SELECT service_id, e AS t, -1 AS od, 0 AS md FROM o WHERE s < e
    UNION ALL
    SELECT service_id, s AS t, 0 AS od, 1 AS md FROM m WHERE s < e
    UNION ALL
    SELECT service_id, e AS t, 0 AS od, -1 AS md FROM m WHERE s < e
),
agg AS (
    SELECT service_id, t, SUM(od) AS od, SUM(md) AS md
    FROM events
    GROUP BY service_id, t
),
sweep AS (
    SELECT service_id, t,
           SUM(od) OVER (
               PARTITION BY service_id ORDER BY t
               ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
           ) AS active_o,
           SUM(md) OVER (
               PARTITION BY service_id ORDER BY t
               ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
           ) AS active_m,
           LEAD(t) OVER (PARTITION BY service_id ORDER BY t) AS next_t
    FROM agg
)
SELECT s.service_id,
       COALESCE(SUM(CASE
           WHEN w.active_o > 0 AND w.active_m = 0 AND w.next_t IS NOT NULL
           THEN w.next_t - w.t
           ELSE 0
       END), 0) AS downtime_seconds
FROM services AS s
LEFT JOIN sweep AS w ON w.service_id = s.service_id
GROUP BY s.service_id
ORDER BY s.service_id;
