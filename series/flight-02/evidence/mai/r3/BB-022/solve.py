"""Dependency resolver behind the package manager's install command."""

import itertools
import json
import operator
import sys

OPS = {
    "=": operator.eq, "!=": operator.ne, "<": operator.lt,
    "<=": operator.le, ">": operator.gt, ">=": operator.ge,
}


def parse(version):
    return tuple(int(part) for part in version.split("."))


def matches_parsed(version, spec):
    if spec == "*":
        return True
    for option in spec.split(" || "):
        accepted = True
        for comparator in option.split():
            if comparator.startswith("^"):
                bound = parse(comparator[1:])
                if not bound <= version < (bound[0] + 1, 0, 0):
                    accepted = False
                    break
                continue
            for op in ("<=", ">=", "!=", "=", "<", ">"):
                if comparator.startswith(op):
                    if not OPS[op](version, parse(comparator[len(op):])):
                        accepted = False
                    break
            if not accepted:
                break
        if accepted:
            return True
    return False


class PackageResolver:
    def __init__(self, job_index, query, requests):
        self.raw_index = job_index
        self.query = query
        self.requests = requests
        self.overrides = query["overrides"]
        self.locked = query["locked"]
        self.forbidden = {}
        self.index = {}
        self.match_cache = {}
        self.best_score = None
        self.best_plan = None

        for request in requests:
            if request["op"] == "forbid":
                self.forbidden.setdefault(request["name"], []).append(request["range"])
        for name, releases in job_index.items():
            entries = []
            newer = sorted((parse(r["version"]) for r in releases if not r.get("yanked")), reverse=True)
            for release in releases:
                version = parse(release["version"])
                if release.get("yanked") and self.locked.get(name) != release["version"]:
                    continue
                if any(self.matches(release["version"], spec) for spec in self.forbidden.get(name, ())):
                    continue
                lag = sum(version < other for other in newer)
                changed = int(name in self.locked and self.locked[name] != release["version"])
                entries.append({
                    "version": release["version"], "parsed": version,
                    "requires": release["requires"], "conflicts": release["conflicts"],
                    "changed": changed, "lag": lag,
                })
            entries.sort(key=lambda r: (r["changed"], r["lag"], tuple(-x for x in r["parsed"])))
            self.index[name] = entries

    def matches(self, version, spec):
        key = (version, spec)
        if key not in self.match_cache:
            self.match_cache[key] = matches_parsed(parse(version), spec)
        return self.match_cache[key]

    def conflicts(self, left_name, left, right_name, right):
        if left_name == right_name:
            return False
        spec = left["conflicts"].get(right_name)
        return spec is not None and self.matches(right["version"], spec)

    def candidates(self, name, requirements, plan):
        result = []
        for release in self.index.get(name, ()):
            if not all(self.matches(release["version"], spec) for spec in requirements):
                continue
            if any(self.conflicts(name, release, other_name, other)
                   or self.conflicts(other_name, other, name, release)
                   for other_name, other in plan.items()):
                continue
            result.append(release)
        return result

    @staticmethod
    def plan_better(candidate, incumbent):
        for name in sorted(set(candidate) | set(incumbent)):
            if (name in candidate) != (name in incumbent):
                return name not in candidate
            if name in candidate and candidate[name]["parsed"] != incumbent[name]["parsed"]:
                return candidate[name]["parsed"] > incumbent[name]["parsed"]
        return False

    def solve(self, optimize=True):
        demands = {}
        for request in self.requests:
            if request["op"] == "install":
                name = request["name"]
                spec = self.overrides.get(name, request["range"])
                demands.setdefault(name, []).append(spec)

        def search(plan, remaining, changed, lag, size):
            if not remaining:
                score = (changed, lag, size)
                if (self.best_score is None or score < self.best_score
                        or (score == self.best_score and self.plan_better(plan, self.best_plan))):
                    self.best_score = score
                    self.best_plan = dict(plan)
                return not optimize

            choices = []
            bound_changed, bound_lag, bound_size = changed, lag, size
            for name in sorted(remaining):
                candidates = self.candidates(name, remaining[name], plan)
                if not candidates:
                    return False
                choices.append((len(candidates), name, candidates))
                minimum = min((r["changed"], r["lag"], 1) for r in candidates)
                bound_changed += minimum[0]
                bound_lag += minimum[1]
                bound_size += 1
            if self.best_score is not None and (bound_changed, bound_lag, bound_size) > self.best_score:
                return False

            _, name, candidates = min(choices, key=lambda item: (item[0], item[1]))
            own_requirements = remaining.pop(name)
            for release in candidates:
                next_remaining = {other: list(specs) for other, specs in remaining.items()}
                valid = True
                for dependency, spec in release["requires"].items():
                    effective = self.overrides.get(dependency, spec)
                    if dependency == name:
                        if not self.matches(release["version"], effective):
                            valid = False
                            break
                    elif dependency in plan:
                        if not self.matches(plan[dependency]["version"], effective):
                            valid = False
                            break
                    else:
                        next_remaining.setdefault(dependency, []).append(effective)
                if not valid:
                    continue
                plan[name] = release
                if search(plan, next_remaining,
                          changed + release["changed"], lag + release["lag"], size + 1):
                    del plan[name]
                    remaining[name] = own_requirements
                    return True
                del plan[name]
            remaining[name] = own_requirements
            return False

        search({}, {name: list(specs) for name, specs in demands.items()}, 0, 0, 0)
        if self.best_plan is None:
            return None
        return {name: release["version"] for name, release in self.best_plan.items()}, self.best_score


def request_components(index, requests):
    parent = {name: name for name in index}

    def find(name):
        while parent[name] != name:
            parent[name] = parent[parent[name]]
            name = parent[name]
        return name

    def union(left, right):
        if left not in parent or right not in parent:
            return
        left, right = find(left), find(right)
        if left != right:
            parent[right] = left

    for name, releases in index.items():
        for release in releases:
            for other in set(release["requires"]) | set(release["conflicts"]):
                union(name, other)

    groups = {}
    for position, request in enumerate(requests):
        name = request["name"]
        if name in parent:
            key = ("component", find(name))
        elif request["op"] == "install":
            key = ("missing", name, position)
        else:
            continue
        groups.setdefault(key, []).append(position)
    return list(groups.values())


def smallest_core(index, query):
    requests = query["requests"]
    cache = {}

    def satisfiable(positions):
        key = tuple(positions)
        if key not in cache:
            subset = [requests[i] for i in key]
            cache[key] = PackageResolver(index, query, subset).solve(optimize=False) is not None
        return cache[key]

    if satisfiable(tuple(range(len(requests)))):
        return None

    best = None
    for positions in request_components(index, requests):
        positions = tuple(positions)
        if satisfiable(positions):
            continue
        for size in range(1, len(positions) + 1):
            found = False
            for subset in itertools.combinations(positions, size):
                if not satisfiable(subset):
                    if best is None or (len(subset), subset) < (len(best), best):
                        best = subset
                    found = True
                    break
            if found or (best is not None and size >= len(best)):
                break
    return list(best)


def answer(index, query):
    result = PackageResolver(index, query, query["requests"]).solve(optimize=True)
    if result is not None:
        plan, score = result
        return {"plan": plan, "score": list(score)}
    return {"core": smallest_core(index, query)}


def main():
    jobs = json.load(sys.stdin)
    json.dump([[answer(job["index"], query) for query in job["queries"]]
               for job in jobs], sys.stdout)


if __name__ == "__main__":
    main()
