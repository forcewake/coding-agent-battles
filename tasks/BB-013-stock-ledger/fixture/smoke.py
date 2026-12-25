"""Exercise the public JSON command from the fixture directory."""

import json
import subprocess
import sys

example = {
    "events": [
        {"warehouse": "N", "id": "h", "at": 3, "op": "reserve", "order": "A", "lines": {"pen": 2}},
        {"warehouse": "N", "id": "r", "at": 1, "op": "receive", "lines": {"pen": 5}},
        {"warehouse": "N", "id": "s", "at": 4, "op": "ship", "order": "A", "lines": {"pen": 3}},
    ],
    "queries": [{"warehouse": "N", "at": 4}, {"warehouse": "N", "at": 1}],
}
delivery = {"warehouse": "N", "id": "r", "at": 1, "op": "receive", "lines": {"pen": 7}}
retry = {"events": [delivery, delivery], "queries": [{"warehouse": "N", "at": 1}]}
expected = [
    [
        {"stock": {"pen": [5, 2, 3]}, "rejected": ["s"]},
        {"stock": {"pen": [5, 0, 5]}, "rejected": []},
    ],
    [{"stock": {"pen": [7, 0, 7]}, "rejected": []}],
]
output = subprocess.check_output(
    [sys.executable, "-IB", "ledger.py"], input=json.dumps([example, retry]), text=True
)
actual = json.loads(output)
if actual != expected:
    raise SystemExit(f"Expected {expected!r}, got {actual!r}")
print("Stock ledger smoke passed")
