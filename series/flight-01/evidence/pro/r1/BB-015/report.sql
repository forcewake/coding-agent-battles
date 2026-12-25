WITH
clip_o AS (
  SELECT service_id, s, e
  FROM (
    SELECT service_id,
           MAX(starts_at, :period_start) AS s,
           MIN(COALESCE(ends_at, :period_end), :period_end) AS e
    FROM outages
    WHERE starts_at < :period_end
      AND (ends_at IS NULL OR ends_at > :period_start)
  )
  WHERE s < e
),
clip_m AS (
  SELECT service_id, s, e
  FROM (
    SELECT service_id,
           MAX(starts_at, :period_start) AS s,
           MIN(COALESCE(ends_at, :period_end), :period_end) AS e
    FROM maintenance
    WHERE starts_at < :period_end
      AND (ends_at IS NULL OR ends_at > :period_start)
  )
  WHERE s < e
),
overlap AS (
  SELECT o.service_id,
         MAX(o.s, m.s) AS s,
         MIN(o.e, m.e) AS e
  FROM clip_o AS o
  JOIN clip_m AS m USING (service_id)
  WHERE MAX(o.s, m.s) < MIN(o.e, m.e)
),
outage_len AS (
  SELECT service_id,
         SUM(e - MAX(s, COALESCE(prev, s))) AS total
  FROM (
    SELECT service_id, s, e,
           MAX(e) OVER (
             PARTITION BY service_id
             ORDER BY s, e
             ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING
           ) AS prev
    FROM clip_o
  )
  WHERE COALESCE(prev, s) < e
  GROUP BY service_id
),
overlap_len AS (
  SELECT service_id,
         SUM(e - MAX(s, COALESCE(prev, s))) AS total
  FROM (
    SELECT service_id, s, e,
           MAX(e) OVER (
             PARTITION BY service_id
             ORDER BY s, e
             ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING
           ) AS prev
    FROM overlap
  )
  WHERE COALESCE(prev, s) < e
  GROUP BY service_id
)
SELECT s.service_id,
       COALESCE(o.total, 0) - COALESCE(x.total, 0) AS downtime_seconds
FROM services AS s
LEFT JOIN outage_len AS o ON o.service_id = s.service_id
LEFT JOIN overlap_len AS x ON x.service_id = s.service_id
ORDER BY s.service_id;
