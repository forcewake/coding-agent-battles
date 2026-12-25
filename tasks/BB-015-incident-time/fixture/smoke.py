"""Small examples from the support team's report."""

import json
import subprocess
import sys

examples = [
    {
        "period": [100, 160],
        "services": [19, 2],
        "outages": [[19, 90, 120], [19, 115, 145]],
        "maintenance": [[19, 125, 135]],
    },
    {
        "period": [0, 60],
        "services": [3],
        "outages": [[3, 45, None]],
        "maintenance": [],
    },
]
expected = [[[2, 0], [19, 35]], [[3, 15]]]

result = subprocess.run(
    [sys.executable, "-IB", "run.py"],
    input=json.dumps(examples), capture_output=True, text=True,
)
if result.returncode:
    sys.exit(result.stderr)
actual = json.loads(result.stdout)
if actual != expected:
    sys.exit(f"Expected {expected}, got {actual}")
print("Report examples passed.")
