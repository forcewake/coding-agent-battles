# BB-013 · Repair the warehouse stock ledger

The picking desk sees different stock after delayed scans and retries. A failed
pick can also consume part of an order. Fix the report in `ledger.py`. Edit only
that file. Use Python 3.11+ and the standard library. Run `python3 -B smoke.py`
from the fixture directory.

`python3 -IB ledger.py` reads one JSON array of independent reports on stdin.
Write one JSON array of results to stdout in the same order. Each report has
`events` in arrival order and `queries`. Return an array of snapshots in query
order, including repeated queries.

Each event has a string `warehouse`, string `id`, integer `at`, `op`, and
`lines` mapping product codes to positive integer quantities. All operations
except `receive` also have a string `order`. Inputs are well formed.

* Keep the first arrival for each (warehouse, id), even if it fails or a retry
  has an earlier timestamp. Ignore retries completely.
* Each query selects one `warehouse` through time `at` inclusive. Replay its
  retained events from zero stock by increasing time, breaking ties by arrival.
* `receive` adds on-hand stock. `reserve` adds to the order's hold using only
  available units. `release` frees held units. `ship` removes both held and
  on-hand units. Both require enough held by that order for each product.
* If any line fails, reject the whole event, record its id once and continue.
  A snapshot contains `rejected` ids in replay order and `stock` mapping every
  product received so far (including sold-out ones) to
  `[on hand, held across all orders, available]`. Available is on hand minus held.

Example report

```json
{
  "events": [
    {"warehouse":"N","id":"h","at":3,"op":"reserve","order":"A","lines":{"pen":2}},
    {"warehouse":"N","id":"r","at":1,"op":"receive","lines":{"pen":5}},
    {"warehouse":"N","id":"s","at":4,"op":"ship","order":"A","lines":{"pen":3}}
  ],
  "queries": [{"warehouse":"N","at":4},{"warehouse":"N","at":1}]
}
```

Its two snapshots

```json
[
  {"stock":{"pen":[5,2,3]},"rejected":["s"]},
  {"stock":{"pen":[5,0,5]},"rejected":[]}
]
```
