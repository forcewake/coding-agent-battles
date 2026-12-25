"""Sample statements from the billing desk."""

import json
import subprocess
import sys

examples = [
    {
        "period": [0, 2],
        "as_of": 3,
        "accounts": [[1, 100]],
        "projects": [[19, 1], [2, 1], [8, 1]],
        "jobs": [
            [1, 1, 1, 2, 0, 3600, 300, 0],
            [1, 2, 1, 2, 84600, 88200, 120, 0],
            [2, 3, 1, 19, 0, 3600, 90, 0],
        ],
        "credits": [[1, 0, 50]],
    },
    {
        "period": [1, 2],
        "as_of": 1,
        "accounts": [[7, 500]],
        "projects": [[5, 7]],
        "jobs": [[1, 1, 0, 5, 0, None, 2, 0]],
        "credits": [[7, 0, 60]],
    },
]
expected = [
    [[2, 120, 20, 40, 60], [8, 0, 0, 0, 0], [19, 90, 30, 10, 50]],
    [[5, 48, 0, 12, 36]],
]

result = subprocess.run(
    [sys.executable, "-IB", "run.py"],
    input=json.dumps(examples), capture_output=True, text=True,
)
if result.returncode:
    sys.exit(result.stderr)
actual = json.loads(result.stdout)
if actual != expected:
    sys.exit(f"Expected {expected}, got {actual}")
print("Invoice examples passed.")
