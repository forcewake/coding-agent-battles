SELECT s.service_id,
       SUM(MIN(COALESCE(o.ends_at, :period_end), :period_end)
           - MAX(o.starts_at, :period_start)) AS downtime_seconds
FROM services AS s
JOIN outages AS o ON o.service_id = s.service_id
WHERE o.starts_at < :period_end
  AND (o.ends_at IS NULL OR o.ends_at > :period_start)
GROUP BY s.service_id
ORDER BY s.service_id;
