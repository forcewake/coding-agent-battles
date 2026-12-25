"""Exact dependency resolution with optimal plans and smallest request cores."""

import json
import sys
from functools import lru_cache
from itertools import combinations


@lru_cache(maxsize=None)
def parse_version(version):
    return tuple(int(part) for part in version.split("."))


@lru_cache(maxsize=None)
def compile_range(spec):
    if spec == "*":
        return ()
    alternatives = []
    for option in spec.split(" || "):
        comparators = []
        for item in option.split():
            if item[:2] in ("<=", ">=", "!="):
                op, version = item[:2], item[2:]
            else:
                op, version = item[0], item[1:]
            comparators.append((op, parse_version(version)))
        alternatives.append(tuple(comparators))
    return tuple(alternatives)


@lru_cache(maxsize=None)
def matches(version, spec):
    if spec == "*":
        return True
    for alternative in compile_range(spec):
        valid = True
        for op, bound in alternative:
            if op == "=":
                valid = version == bound
            elif op == "!=":
                valid = version != bound
            elif op == "<":
                valid = version < bound
            elif op == "<=":
                valid = version <= bound
            elif op == ">":
                valid = version > bound
            elif op == ">=":
                valid = version >= bound
            else:
                valid = bound <= version < (bound[0] + 1, 0, 0)
            if not valid:
                break
        if valid:
            return True
    return False


class Release:
    __slots__ = ("name", "version", "parsed", "requires", "conflicts", "yanked", "lag")

    def __init__(self, name, data):
        self.name = name
        self.version = data["version"]
        self.parsed = parse_version(self.version)
        self.requires = tuple(data["requires"].items())
        self.conflicts = tuple(data["conflicts"].items())
        self.yanked = data.get("yanked", False)
        self.lag = 0


class Resolver:
    def __init__(self, index):
        self.names = sorted(index)
        self.releases = {}
        for name in self.names:
            releases = [Release(name, data) for data in index[name]]
            releases.sort(key=lambda release: release.parsed, reverse=True)
            for release in releases:
                release.lag = sum(other.parsed > release.parsed and not other.yanked
                                  for other in releases)
            self.releases[name] = releases
        self.partners = {name: set() for name in self.names}
        for name, releases in self.releases.items():
            for release in releases:
                for other, _ in release.conflicts:
                    if other != name and other in self.releases:
                        self.partners[name].add(other)
                        self.partners[other].add(name)

    def compatible(self, first, second):
        for other, spec in first.conflicts:
            if other == second.name and other != first.name and matches(second.parsed, spec):
                return False
        for other, spec in second.conflicts:
            if other == first.name and other != second.name and matches(first.parsed, spec):
                return False
        return True

    def better_plan(self, first, second):
        """Whether plan first is lexicographically preferable to plan second."""
        for name in self.names:
            a, b = first.get(name), second.get(name)
            if a is None:
                if b is not None:
                    return True
            elif b is None:
                return False
            elif a.parsed != b.parsed:
                return a.parsed > b.parsed
        return False

    def solve(self, query, positions, optimize):
        overrides = query["overrides"]
        locked = query["locked"]
        requests = [query["requests"][position] for position in positions]
        forbids = [request for request in requests if request["op"] == "forbid"]

        allowed = {}
        for name in self.names:
            allowed[name] = [
                release for release in self.releases[name]
                if (not release.yanked or locked.get(name) == release.version)
                and not any(request["name"] == name
                            and matches(release.parsed, request["range"])
                            for request in forbids)
            ]

        requirements = {}
        for request in requests:
            if request["op"] == "install":
                name = request["name"]
                requirements.setdefault(name, []).append(
                    overrides.get(name, request["range"]))

        best_plan = None
        best_score = None

        def propagate(assignments, specs):
            while True:
                for name, release in assignments.items():
                    if any(not matches(release.parsed, spec)
                           for spec in specs.get(name, ())):
                        return None

                domains = {}
                for name, needed in specs.items():
                    if name in assignments:
                        continue
                    candidates = [
                        release for release in allowed.get(name, ())
                        if all(matches(release.parsed, spec) for spec in needed)
                        and all(self.compatible(release, other)
                                for other in assignments.values())
                    ]
                    if not candidates:
                        return None
                    domains[name] = candidates

                # Arc consistency on conflicts between packages that are both required.
                changed = True
                while changed:
                    changed = False
                    for first_name in sorted(domains):
                        first_domain = domains[first_name]
                        if not first_domain:
                            return None
                        for second_name in self.partners.get(first_name, ()):
                            if second_name not in domains or second_name < first_name:
                                continue
                            second_domain = domains[second_name]
                            new_first = [
                                first for first in first_domain
                                if any(self.compatible(first, second)
                                       for second in second_domain)
                            ]
                            if not new_first:
                                return None
                            new_second = [
                                second for second in second_domain
                                if any(self.compatible(first, second)
                                       for first in new_first)
                            ]
                            if not new_second:
                                return None
                            if len(new_first) != len(first_domain):
                                domains[first_name] = new_first
                                first_domain = new_first
                                changed = True
                            if len(new_second) != len(second_domain):
                                domains[second_name] = new_second
                                changed = True

                singleton = next((name for name in sorted(domains)
                                  if len(domains[name]) == 1), None)
                if singleton is None:
                    return assignments, specs, domains
                release = domains[singleton][0]
                assignments[singleton] = release
                for name, spec in release.requires:
                    specs.setdefault(name, []).append(overrides.get(name, spec))

        def score_of(plan):
            changed = sum(name in locked and locked[name] != release.version
                          for name, release in plan.items())
            lag = sum(release.lag for release in plan.values())
            return changed, lag, len(plan)

        def search(assignments, specs):
            nonlocal best_plan, best_score
            state = propagate(assignments, specs)
            if state is None:
                return False
            assignments, specs, domains = state

            if not domains:
                score = score_of(assignments)
                if (best_score is None or score < best_score
                        or (score == best_score
                            and self.better_plan(assignments, best_plan))):
                    best_score = score
                    best_plan = assignments.copy()
                return not optimize

            if optimize and best_score is not None:
                changed = sum(name in locked and locked[name] != release.version
                              for name, release in assignments.items())
                lag = sum(release.lag for release in assignments.values())
                for name, candidates in domains.items():
                    changed += min(int(name in locked and locked[name] != release.version)
                                   for release in candidates)
                    lag += min(release.lag for release in candidates)
                lower = (changed, lag, len(assignments) + len(domains))
                if lower > best_score:
                    return False
                if lower == best_score:
                    optimistic = assignments.copy()
                    for name, candidates in domains.items():
                        optimistic[name] = max(candidates,
                                               key=lambda release: release.parsed)
                    if not self.better_plan(optimistic, best_plan):
                        return False

            name = min(domains, key=lambda item: (len(domains[item]), item))
            candidates = sorted(domains[name], key=lambda release: (
                int(name in locked and locked[name] != release.version),
                release.lag,
                tuple(-component for component in release.parsed),
            ))
            for release in candidates:
                next_assignments = assignments.copy()
                next_assignments[name] = release
                next_specs = {key: list(values) for key, values in specs.items()}
                for required, spec in release.requires:
                    next_specs.setdefault(required, []).append(overrides.get(required, spec))
                if search(next_assignments, next_specs) and not optimize:
                    return True
            return False

        search({}, requirements)
        if best_plan is None:
            return None
        return best_score, best_plan

    def answer(self, query):
        requests = query["requests"]
        full = (1 << len(requests)) - 1
        solved = self.solve(query, tuple(range(len(requests))), True)
        if solved is not None:
            score, plan = solved
            return {
                "plan": {name: plan[name].version for name in sorted(plan)},
                "score": list(score),
            }

        cache = {full: False}

        def satisfiable(mask):
            if mask not in cache:
                positions = tuple(index for index in range(len(requests))
                                  if mask & (1 << index))
                cache[mask] = self.solve(query, positions, False) is not None
            return cache[mask]

        # Find a small core first, providing an upper bound for exhaustive
        # cardinality-first search and avoiding one when every request is needed.
        current = full
        for index in range(len(requests)):
            reduced = current & ~(1 << index)
            if reduced != current and not satisfiable(reduced):
                current = reduced
        if current == full:
            return {"core": list(range(len(requests)))}

        upper = current.bit_count()
        for mask, sat in cache.items():
            if not sat and mask.bit_count() < upper:
                current, upper = mask, mask.bit_count()

        for size in range(1, upper + 1):
            for positions in combinations(range(len(requests)), size):
                mask = sum(1 << position for position in positions)
                if not satisfiable(mask):
                    return {"core": list(positions)}
        return {"core": [index for index in range(len(requests))
                         if current & (1 << index)]}


def main():
    jobs = json.load(sys.stdin)
    answers = []
    for job in jobs:
        resolver = Resolver(job["index"])
        answers.append([resolver.answer(query) for query in job["queries"]])
    json.dump(answers, sys.stdout)


if __name__ == "__main__":
    main()
