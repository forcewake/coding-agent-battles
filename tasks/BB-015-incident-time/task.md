# Fix the service interruption report

Support uses this report to review service credits. Two monitors can log the
same interruption, and scheduled maintenance should only excuse time when
that service was actually down. The current report can overstate downtime
and drop healthy services.

Edit **only `report.sql`**. Return one read-only SQLite statement. The adapter
binds `:period_start` and `:period_end` to the reporting period.

- `services(service_id)` lists unique integer IDs.
- `outages(service_id, starts_at, ends_at)` and
  `maintenance(service_id, starts_at, ends_at)` contain intervals for those IDs.
  Rows can arrive in any order, overlap, nest or repeat.
- All times are integer seconds. Each interval and the reporting period
  include the start and exclude the end. A NULL end in either table means
  the interval is still open. Periods can span billions of seconds.

Return exactly two integer columns, `service_id` and `downtime_seconds`, in
ascending service ID order. Include every service once, even at zero.
Count each second in the period once if at least one outage and no
maintenance window cover it for that service.

Run `python3 -B smoke.py` from the directory containing `report.sql`
(Python 3.11+ with SQLite 3.25+). For custom examples, `python3 -IB run.py`
reads a JSON array of inputs like those in `smoke.py` and prints an array
of result sets in the same order.
