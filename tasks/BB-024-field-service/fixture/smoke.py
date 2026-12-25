"""Run two small public requests."""
import json
import subprocess
import sys

examples = [{'jobs': [{'id': 'J', 'site': 1, 'value': 1, 'duration': 2, 'windows': [[0, 12]], 'skills': ['net'], 'preferred': None}], 'crews': [{'id': 'A', 'base': 0, 'shift': [0, 12], 'skills': ['net']}], 'travel': [[0, 1, 2], [1, 0, 1], [2, 1, 0]]}, {'jobs': [{'id': 'cheap', 'site': 1, 'value': 1, 'duration': 9, 'windows': [[0, 12]], 'skills': ['net'], 'preferred': None}, {'id': 'urgent', 'site': 2, 'value': 9, 'duration': 8, 'windows': [[0, 12]], 'skills': ['net'], 'preferred': None}], 'crews': [{'id': 'A', 'base': 0, 'shift': [0, 12], 'skills': ['net']}], 'travel': [[0, 1, 2], [1, 0, 1], [2, 1, 0]]}]
expected = [{'score': [1, 1, 0, 4, 2], 'routes': [['A', [['J', 1]], 4]], 'unserved': [], 'essential': ['J']}, {'score': [9, 1, 0, 12, 4], 'routes': [['A', [['urgent', 2]], 12]], 'unserved': ['cheap'], 'essential': ['urgent']}]
result = subprocess.check_output([sys.executable, "-IB", "solve.py"], input=json.dumps(examples), text=True)
if json.loads(result) != expected:
    raise SystemExit(f"Expected {expected!r}, got {result}")
print("Dispatch smoke passed")
