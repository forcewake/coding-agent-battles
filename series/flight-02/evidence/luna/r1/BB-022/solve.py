"""Resolve package releases with dependency and conflict constraints."""

import json
import operator
import sys
from itertools import combinations

OPS = {"=": operator.eq, "!=": operator.ne, "<": operator.lt,
       "<=": operator.le, ">": operator.gt, ">=": operator.ge}


def parse(version):
    return tuple(int(part) for part in version.split("."))


def matches(version, spec):
    value = parse(version)
    if spec == "*":
        return True
    for option in spec.split(" || "):
        good = True
        for token in option.split():
            if token.startswith("^"):
                bound = parse(token[1:])
                good &= bound <= value < (bound[0] + 1, 0, 0)
            else:
                op = next(x for x in ("!=", ">=", "<=", "=", ">", "<") if token.startswith(x))
                good &= OPS[op](value, parse(token[len(op):]))
        if good:
            return True
    return False


def solve(index, query, requests=None, want_plan=True):
    requests = query["requests"] if requests is None else requests
    overrides, locked = query["overrides"], query["locked"]
    installs = [(r["name"], overrides.get(r["name"], r["range"]))
                for r in requests if r["op"] == "install"]
    forbids = {}
    for r in requests:
        if r["op"] == "forbid":
            forbids.setdefault(r["name"], []).append(r["range"])
    versions = {name: sorted((parse(r["version"]) for r in releases))
                for name, releases in index.items()}
    releases = {name: sorted(items, key=lambda r: parse(r["version"]))
                for name, items in index.items()}
    lag_cost = {}
    for name, items in releases.items():
        lag_cost[name] = {r["version"]: sum(parse(other["version"]) > parse(r["version"])
                                                   and not other.get("yanked", False)
                                                   for other in items)
                          for r in items}
    best = None
    best_plan = None
    initial = {}
    for name, spec in installs:
        if name not in index:
            return None
        initial.setdefault(name, []).append(spec)

    def tie_key(plan):
        allnames = sorted(index)
        return tuple((0,) if name not in plan else (1, tuple(-x for x in parse(plan[name])))
                     for name in allnames)

    def visit(chosen, needed):
        nonlocal best, best_plan
        for name, spec_list in needed.items():
            if name in chosen and any(not matches(chosen[name]["version"], spec) for spec in spec_list):
                return
        unresolved = [name for name in needed if name not in chosen]
        if not unresolved:
            plan = {n: r["version"] for n, r in chosen.items()}
            changed = sum(name in locked and locked[name] != ver for name, ver in plan.items())
            lag = sum(lag_cost[name][ver] for name, ver in plan.items())
            score = (changed, lag, len(plan))
            key = (score, tie_key(plan))
            if best is None or key < best:
                best, best_plan = key, plan
            return
        if best is not None:
            partial_changed = sum(n in locked and locked[n] != r["version"] for n, r in chosen.items())
            partial_lag = sum(lag_cost[n][r["version"]] for n, r in chosen.items())
            if (partial_changed, partial_lag, len(chosen)) > best[0]:
                return
        def candidates_for(name):
            result = []
            for release in releases.get(name, []):
                ver = release["version"]
                if release.get("yanked", False) and locked.get(name) != ver:
                    continue
                if any(not matches(ver, spec) for spec in needed[name]):
                    continue
                if any(matches(ver, spec) for spec in forbids.get(name, [])):
                    continue
                conflict = False
                for other, chosen_release in chosen.items():
                    if other != name and matches(ver, chosen_release.get("conflicts", {}).get(name, "*")) if name in chosen_release.get("conflicts", {}) else False:
                        conflict = True
                    if other != name and matches(chosen_release["version"], release.get("conflicts", {}).get(other, "*")) if other in release.get("conflicts", {}) else False:
                        conflict = True
                if not conflict:
                    result.append(release)
            result.sort(key=lambda r: (name in locked and locked[name] != r["version"],
                                      lag_cost[name][r["version"]], -parse(r["version"])[0],
                                      -parse(r["version"])[1], -parse(r["version"])[2]))
            return result
        domains = [(len(candidates_for(n)), n, candidates_for(n)) for n in unresolved]
        _, name, domain = min(domains, key=lambda x: (x[0], x[1]))
        for release in domain:
            new_chosen = dict(chosen)
            new_chosen[name] = release
            new_needed = {n: list(specs) for n, specs in needed.items()}
            valid = True
            for dep, spec in release["requires"].items():
                eff = overrides.get(dep, spec)
                if dep not in index:
                    valid = False
                    break
                new_needed.setdefault(dep, []).append(eff)
            if valid:
                visit(new_chosen, new_needed)
    visit({}, initial)
    return best_plan


def answer(index, query):
    plan = solve(index, query)
    if plan is not None:
        locked = query["locked"]
        changed = sum(name in locked and locked[name] != version for name, version in plan.items())
        lag = sum(sum(parse(other["version"]) > parse(version) and not other.get("yanked", False)
                       for other in index[name]) for name, version in plan.items())
        return {"plan": plan, "score": [changed, lag, len(plan)]}
    requests = query["requests"]
    for size in range(len(requests) + 1):
        for positions in combinations(range(len(requests)), size):
            subset = [requests[i] for i in positions]
            if solve(index, query, subset) is None:
                return {"core": list(positions)}
    return {"core": list(range(len(requests)))}


def main():
    jobs = json.load(sys.stdin)
    json.dump([[answer(job["index"], query) for query in job["queries"]]
               for job in jobs], sys.stdout)


if __name__ == "__main__":
    main()
