# BB-019 · Reconcile marketplace settlements

The payout desk cannot reproduce old statements after corrections. Split
refunds also move pennies between sellers. Repair only `solve.py` using
Python 3.11+ and the standard library. Run `python3 -B smoke.py` from its
directory.

`python3 -IB solve.py` reads a JSON array of independent reports on stdin.
Write a JSON array of results to stdout in order. Each report has `events`
in arrival order and `queries`. Return an array of snapshots in query order.

## Reconstruct each statement

For a query `[seen, through]`, consider only the first `seen` arrivals.
Each event has `id`, `rev`, `at` and `op`. Per id, keep the highest revision,
taking the first arrival at that revision. This replaces the whole event,
even if it changes operation or fails. Now discard winners with op `void` or
`at > through`. Replay the rest from scratch by increasing `at`, breaking
ties by the winning records' arrival positions.

All money is in integer minor units. Round to nearest integer with exact
halves going to the even integer wherever rounding is specified.

* `capture` creates a lot for (`order`, `src`) with source `amount` A. Its
  `rate` is [p,q]. Credit T = round(A × p / q) units of currency `dst`.
  Split T by `weights`, a map from payee to weight. Give each payee the
  floor of T times its weight divided by total weight. Hand out remaining
  units one each in decreasing order of fractional remainder, ties by
  ascending payee name in ASCII lexicographic order.
* `refund` consumes source `amount` from outstanding lots for the same
  (`order`, `src`), oldest in replay order first, across all destinations.
  If insufficient, reject the whole refund without changing balances or lots.
  Otherwise debit each affected lot's payees in its own destination currency.

## Debit a lot

After cumulative consumption F from this lot, its cumulative debit must
equal D = round(T × F / A). Use the original **rounded** T. For a payee
originally credited n units, label its units with the exact fractions
(2k−1)/(2n) for k = 1 through n. Merge all payees' units for this lot in
ascending fraction order, breaking ties by ascending payee name in ASCII lexicographic order. The first
D units are the cumulative debits. Debit only newly reached units on each
refund. Zero credits contribute no units.

Each snapshot contains

* `net` mapping destination currency to payee to total remaining credit.
  Retain every payee listed by a replayed capture in that currency, even at zero.
* `open` mapping capture id to remaining source amount, omitting exhausted lots.
* `rejected` listing rejected refund ids in replay order.

For example, after a capture of 5 at [1,1] with weights
`{"a":1,"b":1,"z":3}`, the unit order is z, a, b, z, z. Refunding 3
leaves both remaining units with z.

Inputs are well formed. Each report has at most 200 events and 40 queries.
`seen` ranges from zero to the event count. Times and revisions are integers
from 0 to 10⁹. Amounts, rate components and weights are integers from 1 to
10¹⁸. Each capture has 1–16 payees. Identifiers, currency codes and payee
names are case-sensitive ASCII alphanumeric strings of length 1–20.
Compare names lexicographically by ASCII code.
Work must scale without iterating over monetary units.
