"""Check the statement command against a short processor journal."""

import json
import subprocess
import sys

example = {
    "events": [
        {"id": "p", "rev": 0, "at": 1, "op": "capture", "order": "X",
         "src": "USD", "amount": 5, "dst": "EUR", "rate": [3, 2], "weights": {"a": 1, "b": 2}},
        {"id": "r", "rev": 1, "at": 2, "op": "refund", "order": "X", "src": "USD", "amount": 2},
        {"id": "p", "rev": 1, "at": 1, "op": "void"},
    ],
    "queries": [[2, 1], [2, 2], [3, 2]],
}
expected = [
    [
        {"net": {"EUR": {"a": 3, "b": 5}}, "open": {"p": 5}, "rejected": []},
        {"net": {"EUR": {"a": 2, "b": 3}}, "open": {"p": 3}, "rejected": []},
        {"net": {}, "open": {}, "rejected": ["r"]},
    ],
    [],
]
output = subprocess.check_output(
    [sys.executable, "-IB", "solve.py"],
    input=json.dumps([example, {"events": [], "queries": []}]), text=True
)
actual = json.loads(output)
if actual != expected:
    raise SystemExit(f"Expected {expected!r}, got {actual!r}")
print("Settlement smoke passed")
