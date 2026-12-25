WITH
clamped_outages AS (
    SELECT
        service_id,
        MAX(starts_at, :period_start) AS s,
        CASE
            WHEN ends_at IS NULL THEN :period_end
            ELSE MIN(ends_at, :period_end)
        END AS e
    FROM outages
),
valid_outages AS (
    SELECT service_id, s, e
    FROM clamped_outages
    WHERE s < e
),
outage_bounds AS (
    SELECT
        service_id,
        MIN(s) AS min_s,
        MAX(e) AS max_e
    FROM valid_outages
    GROUP BY service_id
),
clamped_maintenance AS (
    SELECT
        m.service_id,
        MAX(m.starts_at, ob.min_s) AS s,
        CASE
            WHEN m.ends_at IS NULL THEN ob.max_e
            ELSE MIN(m.ends_at, ob.max_e)
        END AS e
    FROM maintenance AS m
    JOIN outage_bounds AS ob ON ob.service_id = m.service_id
),
valid_maintenance AS (
    SELECT service_id, s, e
    FROM clamped_maintenance
    WHERE s < e
),
combined_intervals AS (
    SELECT service_id, s, e FROM valid_outages
    UNION ALL
    SELECT service_id, s, e FROM valid_maintenance
),
combined_deltas AS (
    SELECT
        service_id,
        e - MAX(
            s,
            COALESCE(
                MAX(e) OVER (
                    PARTITION BY service_id
                    ORDER BY s, e
                    ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING
                ),
                s
            )
        ) AS delta
    FROM combined_intervals
),
combined_totals AS (
    SELECT
        service_id,
        SUM(CASE WHEN delta > 0 THEN delta ELSE 0 END) AS total_seconds
    FROM combined_deltas
    GROUP BY service_id
),
maintenance_deltas AS (
    SELECT
        service_id,
        e - MAX(
            s,
            COALESCE(
                MAX(e) OVER (
                    PARTITION BY service_id
                    ORDER BY s, e
                    ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING
                ),
                s
            )
        ) AS delta
    FROM valid_maintenance
),
maintenance_totals AS (
    SELECT
        service_id,
        SUM(CASE WHEN delta > 0 THEN delta ELSE 0 END) AS total_seconds
    FROM maintenance_deltas
    GROUP BY service_id
)
SELECT
    svc.service_id,
    COALESCE(ct.total_seconds, 0) - COALESCE(mt.total_seconds, 0) AS downtime_seconds
FROM services AS svc
LEFT JOIN combined_totals AS ct ON ct.service_id = svc.service_id
LEFT JOIN maintenance_totals AS mt ON mt.service_id = svc.service_id
ORDER BY svc.service_id ASC;
