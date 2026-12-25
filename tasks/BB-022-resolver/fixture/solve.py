"""Dependency resolver behind the package manager's install command."""

import json
import operator
import sys

OPS = {
    "=": operator.eq, "!=": operator.ne, "<": operator.lt,
    "<=": operator.le, ">": operator.gt, ">=": operator.ge,
}


def parse(version):
    return tuple(int(part) for part in version.split("."))


def holds(version, comparator):
    text = comparator.lstrip("<>=!^")
    op, bound = comparator[:-len(text)], parse(text)
    if op == "^":
        return bound <= version < (bound[0] + 1, 0, 0)
    return OPS[op](version, bound)


def matches(version, spec):
    if spec == "*":
        return True
    version = parse(version)
    return any(all(holds(version, item) for item in option.split())
               for option in spec.split(" || "))


def resolve(index, query):
    """Walk the requirements, taking the newest release that fits each one."""
    requests, overrides = query["requests"], query["overrides"]
    plan = {}
    queue = [(r["name"], r["range"]) for r in requests if r["op"] == "install"]
    while queue:
        name, spec = queue.pop(0)
        spec = overrides.get(name, spec)
        if name in plan:
            if not matches(plan[name]["version"], spec):
                return None
            continue
        fits = [release for release in index.get(name, [])
                if matches(release["version"], spec)
                and not release.get("yanked")
                and not any(r["op"] == "forbid" and r["name"] == name
                            and matches(release["version"], r["range"]) for r in requests)
                and not any(other in plan and matches(plan[other]["version"], bad)
                            for other, bad in release["conflicts"].items())]
        if not fits:
            return None
        plan[name] = max(fits, key=lambda release: parse(release["version"]))
        queue.extend(plan[name]["requires"].items())
    return {name: release["version"] for name, release in plan.items()}


def answer(index, query):
    plan = resolve(index, query)
    if plan is None:
        return {"core": list(range(len(query["requests"])))}
    changed = sum(query["locked"].get(name, version) != version
                  for name, version in plan.items())
    lag = sum(parse(release["version"]) > parse(version)
              for name, version in plan.items() for release in index[name])
    return {"plan": plan, "score": [changed, lag, len(plan)]}


def main():
    jobs = json.load(sys.stdin)
    json.dump([[answer(job["index"], query) for query in job["queries"]]
               for job in jobs], sys.stdout)


if __name__ == "__main__":
    main()
