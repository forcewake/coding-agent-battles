"""Dependency resolver behind the package manager's install command."""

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
        return bound <= version < (bound[0] + 1, 0, 0)
    return OPS[op](version, bound)


@lru_cache(maxsize=None)
def matches_text(version, spec):
    if spec == "*":
        return True
    parsed = parse(version)
    return any(all(holds(parsed, item) for item in option.split())
               for option in spec.split(" || "))


def matches(version, spec):
    return matches_text(version, spec)


class Resolver:
    def __init__(self, index, query):
        self.index = index
        self.overrides = query["overrides"]
        self.locked = query["locked"]
        self.releases = {}
        self.versions = {}
        self.lag = {}
        for name, releases in index.items():
            ordered = sorted(releases, key=lambda r: parse(r["version"]), reverse=True)
            self.releases[name] = ordered
            self.versions[name] = [r["version"] for r in ordered]
            self.lag[name] = {
                version: sum(
                    not release.get("yanked")
                    and parse(release["version"]) > parse(version)
                    for release in releases
                )
                for version in self.versions[name]
            }
        self.best_plan = None
        self.best_key = None
        self.dead = set()
        self.names = sorted(index)

    def spec_for(self, name, spec):
        return self.overrides.get(name, spec)

    def conflict(self, candidate, name, selected):
        for other_name, other in selected.items():
            if other_name == name:
                continue
            spec = candidate["conflicts"].get(other_name)
            if spec is not None and matches(other["version"], spec):
                return True
            spec = other["conflicts"].get(name)
            if spec is not None and matches(candidate["version"], spec):
                return True
        return False

    def candidates(self, name, specs, selected, forbidden):
        if name not in self.releases:
            return []
        locked = self.locked.get(name)
        result = []
        for release in self.releases[name]:
            version = release["version"]
            if release.get("yanked") and version != locked:
                continue
            if not all(matches(version, spec) for spec in specs):
                continue
            bad = forbidden.get(name)
            if bad is not None and any(matches(version, spec) for spec in bad):
                continue
            if self.conflict(release, name, selected):
                continue
            result.append(release)
        return result

    def plan_key(self, plan):
        versions = {name: parse(release["version"]) for name, release in plan.items()}
        return tuple(
            (0, 0, 0, 0) if name not in versions
            else (1, -versions[name][0], -versions[name][1], -versions[name][2])
            for name in self.names
        )

    def score(self, plan):
        changed = sum(self.locked.get(name, version) != version
                      for name, version in (
                          (name, release["version"]) for name, release in plan.items()))
        lag = sum(self.lag[name][release["version"]]
                  for name, release in plan.items())
        return (changed, lag, len(plan))

    def state_key(self, selected, constraints):
        selected_key = tuple(sorted((name, release["version"])
                                    for name, release in selected.items()))
        constraint_key = tuple(sorted(
            (name, tuple(sorted(specs))) for name, specs in constraints.items()))
        return selected_key, constraint_key

    def optimistic_bound(self, selected, constraints, forbidden, domains):
        score = self.score(selected)
        changed, lag, size = score
        optimistic = dict(selected)
        for name, domain in domains.items():
            if not domain:
                return None
            changed += min(
                self.locked.get(name, release["version"]) != release["version"]
                for release in domain)
            lag += min(self.lag[name][release["version"]] for release in domain)
            size += 1
            optimistic[name] = domain[0]
        return (changed, lag, size), self.plan_key(optimistic)

    def solve(self, requests):
        self.best_plan = None
        self.best_key = None
        self.dead = set()
        constraints = {}
        forbidden = {}
        for request in requests:
            name = request["name"]
            if request["op"] == "install":
                spec = self.spec_for(name, request["range"])
                constraints[name] = constraints.get(name, frozenset()) | {spec}
            else:
                forbidden[name] = forbidden.get(name, frozenset()) | {request["range"]}

        self._search({}, constraints, forbidden)
        if self.best_plan is None:
            return None
        return ({name: release["version"] for name, release in sorted(self.best_plan.items())},
                list(self.best_key[0]))

    def _search(self, selected, constraints, forbidden):
        state = self.state_key(selected, constraints)
        if state in self.dead:
            return

        pending = {}
        for name, specs in constraints.items():
            if name in selected:
                continue
            domain = self.candidates(name, specs, selected, forbidden)
            if not domain:
                self.dead.add(state)
                return
            pending[name] = domain

        if not pending:
            score = self.score(selected)
            key = score, self.plan_key(selected)
            if self.best_key is None or key < self.best_key:
                self.best_plan = dict(selected)
                self.best_key = key
            return

        bound = self.optimistic_bound(selected, constraints, forbidden, pending)
        if bound is None:
            self.dead.add(state)
            return
        bound_score, bound_plan = bound
        if self.best_key is not None:
            if bound_score > self.best_key[0]:
                return
            if bound_score == self.best_key[0] and bound_plan >= self.best_key[1]:
                return

        name = min(pending, key=lambda n: (len(pending[n]), n))
        domain = sorted(
            pending[name],
            key=lambda release: (
                self.locked.get(name, release["version"]) != release["version"],
                self.lag[name][release["version"]],
                -parse(release["version"])[0],
                -parse(release["version"])[1],
                -parse(release["version"])[2],
            )
        )
        for release in domain:
            selected_next = dict(selected)
            selected_next[name] = release
            constraints_next = dict(constraints)
            valid = True
            for required_name, raw_spec in release["requires"].items():
                spec = self.spec_for(required_name, raw_spec)
                constraints_next[required_name] = (
                    constraints_next.get(required_name, frozenset()) | {spec})
                if (required_name in selected_next
                        and not matches(selected_next[required_name]["version"], spec)):
                    valid = False
                    break
            if valid:
                self._search(selected_next, constraints_next, forbidden)


def answer(index, query):
    requests = query["requests"]
    resolver = Resolver(index, query)
    result = resolver.solve(requests)
    if result is not None:
        plan, score = result
        return {"plan": plan, "score": score}

    for size in range(1, len(requests) + 1):
        for positions in combinations(range(len(requests)), size):
            subset = [requests[position] for position in positions]
            if resolver.solve(subset) is None:
                return {"core": list(positions)}
    raise AssertionError("the empty request set must be satisfiable")


def main():
    jobs = json.load(sys.stdin)
    json.dump([[answer(job["index"], query) for query in job["queries"]]
               for job in jobs], sys.stdout)


if __name__ == "__main__":
    main()
