WITH points AS (
  SELECT service_id, :period_start AS t FROM services
  UNION SELECT service_id, :period_end FROM services
  UNION SELECT service_id, MAX(starts_at, :period_start) FROM outages WHERE starts_at < :period_end AND (ends_at IS NULL OR ends_at > :period_start)
  UNION SELECT service_id, MIN(COALESCE(ends_at, :period_end), :period_end) FROM outages WHERE starts_at < :period_end AND (ends_at IS NULL OR ends_at > :period_start)
  UNION SELECT service_id, MAX(starts_at, :period_start) FROM maintenance WHERE starts_at < :period_end AND (ends_at IS NULL OR ends_at > :period_start)
  UNION SELECT service_id, MIN(COALESCE(ends_at, :period_end), :period_end) FROM maintenance WHERE starts_at < :period_end AND (ends_at IS NULL OR ends_at > :period_start)
), segments AS (
  SELECT service_id, t, LEAD(t) OVER (PARTITION BY service_id ORDER BY t) AS next_t FROM points
)
SELECT s.service_id, COALESCE(SUM(CASE WHEN seg.next_t IS NOT NULL
  AND EXISTS (SELECT 1 FROM outages o WHERE o.service_id = s.service_id AND o.starts_at <= seg.t AND (o.ends_at IS NULL OR o.ends_at > seg.t))
  AND NOT EXISTS (SELECT 1 FROM maintenance m WHERE m.service_id = s.service_id AND m.starts_at <= seg.t AND (m.ends_at IS NULL OR m.ends_at > seg.t))
  THEN seg.next_t - seg.t ELSE 0 END), 0) AS downtime_seconds
FROM services s LEFT JOIN segments seg ON seg.service_id = s.service_id
GROUP BY s.service_id ORDER BY s.service_id;
