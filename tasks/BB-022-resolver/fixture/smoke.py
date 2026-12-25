"""Exercise the public JSON command from the fixture directory."""

import json
import subprocess
import sys


def release(version, requires=None, conflicts=None):
    return {"version": version, "requires": requires or {}, "conflicts": conflicts or {}}


def install(name, spec="*"):
    return {"op": "install", "name": name, "range": spec}


def query(*requests, overrides=None, locked=None):
    return {"requests": list(requests), "overrides": overrides or {}, "locked": locked or {}}


index = {
    "app": [release("2.0.0", {"lib": "^2.0.0"}), release("1.0.0", {"lib": "*"})],
    "lib": [release("2.0.0"), release("1.0.0")],
}
example = {"index": index, "queries": [
    query(install("app"), locked={"lib": "1.0.0"}),
    query(install("lib"), install("app", "^2.0.0"),
          {"op": "forbid", "name": "lib", "range": ">=2.0.0"}),
]}
extra = {"index": index, "queries": [
    query(install("app")),
    query(install("app", "=2.0.0"), overrides={"lib": "<2.0.0"}),
    query(),
]}
expected = [
    [{"plan": {"app": "1.0.0", "lib": "1.0.0"}, "score": [0, 2, 2]}, {"core": [1, 2]}],
    [
        {"plan": {"app": "2.0.0", "lib": "2.0.0"}, "score": [0, 0, 2]},
        {"plan": {"app": "2.0.0", "lib": "1.0.0"}, "score": [0, 1, 2]},
        {"plan": {}, "score": [0, 0, 0]},
    ],
]
output = subprocess.check_output(
    [sys.executable, "-IB", "solve.py"], input=json.dumps([example, extra]), text=True
)
actual = json.loads(output)
if actual != expected:
    raise SystemExit(f"Expected {expected!r}, got {actual!r}")
print("Resolver smoke passed")
