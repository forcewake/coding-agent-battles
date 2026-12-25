"""Check forward sampling and a complete reversal."""
import json
import subprocess
import sys

example = [
    {"range": ["0", "2", "1/3"], "slices": [[1, 5, 2]], "at": [0, -1, 2]},
    {"range": ["7", "0", "-2"], "slices": [[None, None, -1]], "at": [0, -1, 4]},
]
expected = [
    {"count": 2, "values": ["1/3", "1", None]},
    {"count": 4, "values": ["1", "7", None]},
]
out = subprocess.check_output(
    [sys.executable, "-IB", "solve.py"], input=json.dumps(example), text=True
)
if json.loads(out) != expected:
    sys.exit(f"Expected {expected!r}, got {out}")
print("Range smoke passed")
