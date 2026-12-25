"""Weak smoke check: do the tests pass on the one bundled correct calendar?

It does not show whether the tests catch any bug, pass on the other correct
implementations, or follow the test file rules.
"""
import sys
import traceback

import booking
import tests

names = [n for n, v in vars(tests).items() if n.startswith("test_") and callable(v)]
failures = 0
for name in names:
    try:
        getattr(tests, name)(booking.Calendar)
        print(f"ok    {name}")
    except Exception:
        failures += 1
        print(f"FAIL  {name}")
        traceback.print_exc(limit=-1)

if not names:
    sys.exit("smoke: no test_* function in tests.py")
if failures:
    sys.exit(f"smoke: {failures} of {len(names)} tests fail on the correct calendar")
print(f"smoke: {len(names)} tests pass on the correct calendar")
