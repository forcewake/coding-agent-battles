# Reconcile cloud compute invoices

Finance found duplicate charges after job corrections and missing credits on
partial statements. Edit only `report.sql`. Supply one read-only SQLite SELECT
(CTEs allowed). Each input is an independent ledger.

The adapter binds `:as_of` to an ingestion batch and `:first_day`, `:end_day`
to a reporting range. Days start at zero. Day d covers seconds
[86400 × d, 86400 × (d + 1)). All ranges include the start and exclude the end.

Tables and input row order

- `accounts(account_id, daily_cap)` gives each account's spending cap in cents.
- `projects(project_id, account_id)` assigns each project to one account.
- `jobs(job_id, batch, revision, project_id, start_s, end_s, cents_per_hour, voided)`
  contains complete snapshots. For each job across all projects, discard
  batches above `:as_of`, then take the greatest remaining (batch, revision)
  lexicographically. If absent or voided (1), the job contributes nothing.
  Corrections can change any job detail, including account via project. A NULL
  end means ongoing. Batch numbers have no relation to usage time.
- `credits(account_id, day, cents)` lists grants, all confirmed regardless of
  batch. Identical grants count separately.

Calculate from day zero through day `:end_day - 1` in chronological order.

1. Split each retained job at day boundaries. Concurrent jobs all count. For
   each project and day, sum (seconds used × cents_per_hour) across jobs,
   divide by 3600 and round to the nearest cent, halves up. This is gross.
2. If the account's gross for the day exceeds its daily cap, allocate that cap
   proportionally to project gross. Give each project the floor of
   (daily_cap × project gross / account gross), then distribute remaining
   cents one each in descending order of the exact fractional remainder,
   breaking ties by lower project_id. Otherwise charge gross. The cap resets
   daily. The difference between gross and charge is waived.
3. Pay the account's charges in ascending project_id order using available
   credit first, oldest grants first. A grant is available on its issue day
   and the next two days. Unused cents then expire. Any amount left unpaid
   on a project that day becomes due and cannot use future grants.

Return one row per project, including inactive projects, ordered by ascending
project_id. Return exactly these integer columns in order, summing only days
in [`:first_day`, `:end_day`) after processing earlier usage and grants.

`project_id, gross_cents, waived_cents, credit_cents, due_cents`

`credit_cents` counts credit actually spent. All inputs are well formed and
unordered. IDs are positive and globally unique within each entity type.
Job keys (job_id, batch, revision) are unique. All references exist. Fields
and parameters are integers from 0 to 2,000,000,000 except NULL ends.
Voided is 0 or 1. Days are 0–31, with 0 ≤ first_day < end_day ≤ 32.
Job endpoints lie within [0, 2764800] with positive duration. Rates are at
most 1,000,000. There are at most 12 accounts, 40 projects, 96 job rows and
64 grants. Use exact arithmetic. The adapter limits each query to 10 million
SQLite VM instructions.

Run `python3 -B smoke.py` beside `report.sql` (Python 3.11+, SQLite 3.25+).
`python3 -IB run.py` takes a JSON array like the examples in `smoke.py` on
stdin and writes the result sets as an array in input order.
