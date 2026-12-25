"""Exact package resolver with optimization and smallest unsatisfied cores."""

from functools import lru_cache
from itertools import combinations
import json
import operator
import sys

OPS = {
    "=": operator.eq, "!=": operator.ne, "<": operator.lt,
    "<=": operator.le, ">": operator.gt, ">=": operator.ge,
}


@lru_cache(maxsize=None)
def parse(version):
    return tuple(int(part) for part in version.split("."))


@lru_cache(maxsize=None)
def holds(version, comparator):
    text = comparator.lstrip("<>=!^")
    op, bound = comparator[:-len(text)], parse(text)
    if op == "^":
        return bound <= parse(version) < (bound[0] + 1, 0, 0)
    return OPS[op](parse(version), bound)


@lru_cache(maxsize=None)
def matches(version, spec):
    if spec == "*":
        return True
    return any(all(holds(version, item) for item in option.split())
               for option in spec.split(" || "))


class Resolver:
    def __init__(self, index):
        self.index = index
        self.names = sorted(index)
        self.releases = {
            name: sorted(releases, key=lambda r: parse(r["version"]), reverse=True)
            for name, releases in index.items()
        }
        self.dep_graph = {name: set() for name in index}
        self.graph = {name: set() for name in index}
        self.conflict_partners = {name: set() for name in index}
        for name, releases in self.releases.items():
            for release in releases:
                for dep in release["requires"]:
                    self.dep_graph[name].add(dep)
                    if dep in index and dep != name:
                        self.graph[name].add(dep)
                        self.graph[dep].add(name)
                for other, spec in release["conflicts"].items():
                    if other in index and other != name:
                        self.graph[name].add(other)
                        self.graph[other].add(name)
                        self.conflict_partners[name].add(other)
                        self.conflict_partners[other].add(name)
        self.lag = {}
        for name, releases in self.releases.items():
            usable = [r for r in releases if not r.get("yanked")]
            for release in releases:
                version = parse(release["version"])
                self.lag[name, release["version"]] = sum(
                    parse(other["version"]) > version for other in usable
                )

    def reachable(self, roots):
        seen = set()
        stack = list(roots)
        while stack:
            name = stack.pop()
            if name in seen:
                continue
            seen.add(name)
            stack.extend(self.dep_graph.get(name, ()))
        return seen

    def components(self, names):
        left = set(names)
        result = []
        while left:
            first = min(left)
            left.remove(first)
            component = {first}
            stack = [first]
            while stack:
                name = stack.pop()
                for other in self.graph.get(name, ()):
                    if other in left:
                        left.remove(other)
                        component.add(other)
                        stack.append(other)
            result.append(component)
        return result

    def prepare(self, query, names):
        overrides = query["overrides"]
        locked = query["locked"]
        installs = {}
        forbids = {}
        for request in query["requests"]:
            if request["op"] == "install":
                installs.setdefault(request["name"], []).append(
                    overrides.get(request["name"], request["range"])
                )
            else:
                forbids.setdefault(request["name"], []).append(request["range"])

        candidates = {}
        for name in names:
            mask = 0
            for i, release in enumerate(self.releases.get(name, [])):
                version = release["version"]
                if release.get("yanked") and locked.get(name) != version:
                    continue
                if any(not matches(version, spec) for spec in installs.get(name, ())):
                    continue
                if any(matches(version, spec) for spec in forbids.get(name, ())):
                    continue
                own_spec = release["requires"].get(name)
                if own_spec is not None:
                    own_spec = overrides.get(name, own_spec)
                    if not matches(version, own_spec):
                        continue
                mask |= 1 << i
            candidates[name] = mask
        return candidates, installs

    def conflict_mask(self, name, i, other):
        release = self.releases[name][i]
        direct = release["conflicts"].get(other)
        mask = 0
        for j, candidate in enumerate(self.releases.get(other, [])):
            reverse = candidate["conflicts"].get(name)
            if ((direct is not None and matches(candidate["version"], direct)) or
                    (reverse is not None and matches(release["version"], reverse))):
                mask |= 1 << j
        return mask

    def solve_component(self, component, candidates, installs, optimize):
        names = sorted(component)
        required = {name: candidates[name] for name in names if name in installs}
        if any(mask == 0 for mask in required.values()):
            return None
        assignment = {}
        best = None
        best_objective = None

        def option_cost(name, i):
            release = self.releases[name][i]
            changed = int(name in self.query_locked and
                          self.query_locked[name] != release["version"])
            return changed, self.lag[name, release["version"]], 1

        def tie_key(plan, optimistic=False):
            key = []
            for name in names:
                if name not in plan:
                    key.append((0,))
                else:
                    version = parse(self.releases[name][plan[name]]["version"])
                    key.append((1, tuple(-part for part in version)))
            return tuple(key)

        def search(required, assignment, costs):
            nonlocal best, best_objective
            if not required:
                if not optimize:
                    best = assignment.copy()
                    return True
                score = tuple(costs)
                objective = (score, tie_key(assignment))
                if best_objective is None or objective < best_objective:
                    best_objective = objective
                    best = assignment.copy()
                return False

            if optimize and best_objective is not None:
                lower = list(costs)
                for name, mask in required.items():
                    values = [option_cost(name, i) for i in range(8) if mask & (1 << i)]
                    minimum = min(values)
                    for k in range(3):
                        lower[k] += minimum[k]
                lower_score = tuple(lower)
                best_score = best_objective[0]
                if lower_score > best_score:
                    return False
                if lower_score == best_score:
                    optimistic = (lower_score, tie_key(assignment, True))
                    if optimistic >= best_objective:
                        return False

            name = min(required, key=lambda n: (required[n].bit_count(), n))
            mask = required[name]
            options = [i for i in range(len(self.releases.get(name, ()))) if mask & (1 << i)]
            options.sort(key=lambda i: (option_cost(name, i),
                                        tuple(-x for x in parse(self.releases[name][i]["version"]))))
            for i in options:
                release = self.releases[name][i]
                next_assignment = assignment.copy()
                next_required = required.copy()
                del next_required[name]
                possible = True

                for other in self.conflict_partners.get(name, ()):
                    bad = self.conflict_mask(name, i, other)
                    if other in next_assignment:
                        if bad & (1 << next_assignment[other]):
                            possible = False
                            break
                    elif other in next_required:
                        next_required[other] &= ~bad
                        if not next_required[other]:
                            possible = False
                            break
                if not possible:
                    continue

                for dep, original_spec in release["requires"].items():
                    if dep == name:
                        continue
                    spec = self.query_overrides.get(dep, original_spec)
                    support = 0
                    for j, candidate in enumerate(self.releases.get(dep, [])):
                        if candidates.get(dep, 0) & (1 << j) and matches(candidate["version"], spec):
                            support |= 1 << j
                    if not support:
                        possible = False
                        break
                    if dep in next_assignment:
                        if not support & (1 << next_assignment[dep]):
                            possible = False
                            break
                    else:
                        narrowed = next_required.get(dep, candidates.get(dep, 0)) & support
                        if not narrowed:
                            possible = False
                            break
                        next_required[dep] = narrowed
                if not possible:
                    continue

                next_assignment[name] = i
                cost = option_cost(name, i)
                next_costs = tuple(costs[k] + cost[k] for k in range(3))
                if search(next_required, next_assignment, next_costs):
                    return True
            return False

        if not search(required, assignment, (0, 0, 0)):
            return best
        return best

    def solve(self, query, optimize=True):
        self.query_locked = query["locked"]
        self.query_overrides = query["overrides"]
        install_roots = {r["name"] for r in query["requests"] if r["op"] == "install"}
        if not install_roots:
            return {}
        names = self.reachable(install_roots)
        candidates, installs = self.prepare(query, names)
        answer = {}
        for component in self.components(names):
            part = self.solve_component(component, candidates, installs, optimize)
            if part is None:
                return None
            for name, i in part.items():
                answer[name] = self.releases[name][i]["version"]
        return answer

    def answer(self, query):
        plan = self.solve(query, True)
        if plan is not None:
            changed = sum(name in query["locked"] and query["locked"][name] != version
                          for name, version in plan.items())
            lag = sum(self.lag[name, version] for name, version in plan.items())
            return {"plan": plan, "score": [changed, lag, len(plan)]}

        requests = query["requests"]
        roots = {r["name"] for r in requests if r["op"] == "install"}
        reachable = self.reachable(roots)
        relevant = [i for i, request in enumerate(requests)
                    if request["op"] == "install" or request["name"] in reachable]
        cache = {}

        def valid(indices):
            key = tuple(indices)
            if key not in cache:
                subset = dict(query)
                subset["requests"] = [requests[i] for i in indices]
                cache[key] = self.solve(subset, False) is not None
            return cache[key]

        core = list(relevant)
        changed = True
        while changed:
            changed = False
            for i in core.copy():
                trial = [j for j in core if j != i]
                if not valid(trial):
                    core = trial
                    changed = True
        for size in range(1, len(core) + 1):
            for trial in combinations(relevant, size):
                if not valid(trial):
                    return {"core": list(trial)}
        return {"core": core}


def main():
    jobs = json.load(sys.stdin)
    results = []
    for job in jobs:
        resolver = Resolver(job["index"])
        results.append([resolver.answer(query) for query in job["queries"]])
    json.dump(results, sys.stdout)


if __name__ == "__main__":
    main()
