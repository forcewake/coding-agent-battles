# BB-024 · Reroute the field teams

A contractor has one day to visit customer sites. The dashboard dispatches the first crew that fits and sometimes misses the most important jobs. Replace only `solve.py` (Python 3.11+, standard library). Read one JSON array from stdin and write one JSON array of answers in request order. The command is `python3 -IB solve.py`. Use `python3 -B smoke.py` for the public examples.

Each request contains:

- `travel` is a square matrix of nonnegative integer travel times. Use the given direct leg in the indicated direction. There is no detour via an unvisited site. Diagonals are zero. Different jobs may use the same site.
- `crews` is an array of 1–3 records with unique string `id`, site index `base`, array of strings `skills`, and shift `[start,end]`. A crew starts at base at start and must return to the same base by end inclusive.
- `jobs` is an array of 0–10 records with unique string `id`, site index `site`, array of required `skills` (all required), positive integer `duration`, and one or more service `windows` of the form `[open,close]`. The entire service must fit in **one** window, finishing exactly at close is fine. Windows may overlap or be unsorted. Each job also has a nonnegative integer `value` and `preferred` (a crew ID or null). All identifiers are case-sensitive ASCII. Times are integer minutes 0–1440. Indices start at zero.

Each crew may visit at most five jobs in sequence. A job may be skipped or visited once by one crew. Crews operate independently. Leave base at shift start for the first job and travel immediately after completing each service. Always start service at the earliest feasible time at or after arrival, waiting if necessary. Return immediately after the final service. An idle crew returns at shift start. Never return to base between jobs unless it is the next job's site.

Find the **globally best feasible plan**. Compare these criteria in order:

1. Maximize total value of served jobs.
2. Maximize number of jobs served.
3. Minimize reassignments (a served job with non-null preference assigned to a different crew).
4. Minimize the maximum duty time over crews (return minus shift start, including waits).
5. Minimize total travel time including return legs.
6. Minimize the list of job-ID sequences, one sequence per crew in ascending crew ID order. Use standard lexicographic order at both levels, with a proper prefix smaller. Compare strings by ASCII, without concatenation.

Return an object per request with exactly these keys:

- `score` is the five nonnegative objective values in order, without sign changes.
- `routes` is an array in ascending crew ID order including idle crews. Each entry is `[crewID, [[jobID,serviceStart], ...], returnTime]`.
- `unserved` is the ascending array of skipped job IDs.
- `essential` is the ascending array of jobs served in **every plan tied on criteria 1–3**. Ignore criteria 4–6 for this question.

All inputs satisfy the schema. Each number other than a time or index is at most 10,000. Compute exact answers without relying on fixed IDs or input order.
