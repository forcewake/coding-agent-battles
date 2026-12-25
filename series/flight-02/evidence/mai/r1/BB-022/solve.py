"""Dependency resolver behind the package manager's install command."""

import itertools
import json
import operator
import sys
from functools import lru_cache


OPS = {
    "=": operator.eq,
    "!=": operator.ne,
    "<": operator.lt,
    "<=": operator.le,
    ">": operator.gt,
    ">=": operator.ge,
}


@lru_cache(maxsize=None)
def parse(version):
    return tuple(int(part) for part in version.split("."))


@lru_cache(maxsize=None)
def parse_spec(spec):
    if spec == "*":
        return None
    choices = []
    for option in spec.split(" || "):
        tests = []
        for item in option.split():
            for symbol in ("<=", ">=", "!=", "=", "<", ">", "^"):
                if item.startswith(symbol):
                    tests.append((symbol, parse(item[len(symbol):])))
                    break
        choices.append(tuple(tests))
    return tuple(choices)


def holds(version, test):
    symbol, bound = test
    if symbol == "^":
        return bound <= version < (bound[0] + 1, 0, 0)
    return OPS[symbol](version, bound)


@lru_cache(maxsize=None)
def matches(version, spec):
    parsed_spec = parse_spec(spec)
    if parsed_spec is None:
        return True
    version_tuple = parse(version)
    return any(all(holds(version_tuple, test) for test in option)
               for option in parsed_spec)


class PackageIndex:
    def __init__(self, raw):
        self.releases = {}
        all_names = set(raw)
        for name, entries in raw.items():
            non_yanked = [parse(item["version"]) for item in entries
                          if not item.get("yanked", False)]
            releases = []
            for sequence, item in enumerate(entries):
                version_tuple = parse(item["version"])
                releases.append({
                    "name": name,
                    "version": item["version"],
                    "key": version_tuple,
                    "requires": item["requires"],
                    "conflicts": item["conflicts"],
                    "yanked": item.get("yanked", False),
                    "lag": sum(other > version_tuple for other in non_yanked),
                    "id": (name, item["version"]),
                })
                all_names.update(item["requires"])
                all_names.update(item["conflicts"])
            releases.sort(key=lambda release: release["key"], reverse=True)
            self.releases[name] = tuple(releases)

        parent = {name: name for name in all_names}

        def find(name):
            while parent[name] != name:
                parent[name] = parent[parent[name]]
                name = parent[name]
            return name

        def union(left, right):
            left_root, right_root = find(left), find(right)
            if left_root != right_root:
                parent[right_root] = left_root

        for entries in self.releases.values():
            for release in entries:
                for name in release["requires"]:
                    union(release["name"], name)
                for name in release["conflicts"]:
                    union(release["name"], name)
        self.component = {name: find(name) for name in all_names}
        components = {}
        for name, root in self.component.items():
            components.setdefault(root, set()).add(name)
        self.component_names = {root: tuple(sorted(names))
                                for root, names in components.items()}


class ComponentSolver:
    def __init__(self, package_index, query, request_positions, root):
        self.package_index = package_index
        self.query = query
        self.requests = query["requests"]
        self.request_positions = request_positions
        self.root = root
        self.names = package_index.component_names[root]
        self.overrides = query["overrides"]
        self.locked = query["locked"]
        self.base_domains = {}
        for name in self.names:
            allowed = []
            for release in package_index.releases.get(name, ()):
                if (not release["yanked"] or
                        self.locked.get(name) == release["version"]):
                    allowed.append(release)
            self.base_domains[name] = tuple(allowed)
        self.install_rules = {}
        self.forbid_rules = {}
        for position in request_positions:
            request = self.requests[position]
            name = request["name"]
            if request["op"] == "install":
                self.install_rules[position] = (name, self.overrides.get(
                    name, request["range"]))
            else:
                self.forbid_rules[position] = (name, request["range"])
        self.best_plan = None
        self.best_key = None

    def incompatible(self, left, right):
        if left["name"] == right["name"]:
            return False
        bad = left["conflicts"].get(right["name"])
        if bad is not None and matches(right["version"], bad):
            return True
        bad = right["conflicts"].get(left["name"])
        return bad is not None and matches(left["version"], bad)

    def initial_state(self, positions):
        mask = set(positions)
        domains = {}
        required = set()
        for position in positions:
            rule = self.install_rules.get(position)
            if rule is None:
                continue
            name, spec = rule
            required.add(name)
            current = domains.get(name, self.base_domains.get(name, ()))
            domains[name] = tuple(release for release in current
                                  if matches(release["version"], spec))
        forbidden = {name: [] for name, _ in self.forbid_rules.values()}
        for position in positions:
            rule = self.forbid_rules.get(position)
            if rule is not None:
                name, spec = rule
                forbidden[name].append(spec)
        for name, specs in forbidden.items():
            current = domains.get(name)
            if current is None:
                if name not in required:
                    continue
                current = self.base_domains.get(name, ())
            domains[name] = tuple(release for release in current
                                  if all(not matches(release["version"], spec)
                                         for spec in specs))
        if any(not domains.get(name) for name in required):
            return None
        return required, domains, forbidden

    def dependency_spec(self, release, name):
        return self.overrides.get(name, release["requires"][name])

    def release_allowed_by_assigned(self, candidate, assigned):
        return all(not self.incompatible(candidate, other)
                   for other in assigned.values())

    def candidate_viable(self, candidate, assigned, domains, forbidden):
        if not self.release_allowed_by_assigned(candidate, assigned):
            return False
        for dependency, raw_spec in candidate["requires"].items():
            spec = self.overrides.get(dependency, raw_spec)
            selected = assigned.get(dependency)
            if dependency == candidate["name"]:
                if not matches(candidate["version"], spec):
                    return False
                selected = candidate
            if selected is not None:
                if not matches(selected["version"], spec):
                    return False
                continue
            choices = domains.get(dependency, self.base_domains.get(dependency, ()))
            specs = forbidden.get(dependency, ())
            if any(matches(candidate["version"], bad)
                   for bad in specs) if dependency == candidate["name"] else False:
                return False
            if not any(matches(other["version"], spec)
                       and all(not matches(other["version"], bad) for bad in specs)
                       and not self.incompatible(candidate, other)
                       and self.release_allowed_by_assigned(other, assigned)
                       for other in choices):
                return False
        return True

    def normalize_domains(self, required, domains, assigned, forbidden):
        changed = True
        while changed:
            changed = False
            for name in tuple(required):
                if name in assigned:
                    continue
                source = domains.get(name, self.base_domains.get(name, ()))
                allowed = tuple(release for release in source
                                if self.release_allowed_by_assigned(release, assigned)
                                and all(not matches(release["version"], bad)
                                        for bad in forbidden.get(name, ())))
                viable = tuple(release for release in allowed
                               if self.candidate_viable(
                                   release, assigned, domains, forbidden))
                if not viable:
                    return False
                if viable != domains.get(name):
                    changed = True
                    domains[name] = viable
        return True

    def select(self, name, release, assigned, required, domains):
        new_assigned = dict(assigned)
        new_assigned[name] = release
        new_required = set(required)
        new_domains = dict(domains)
        new_domains[name] = (release,)
        for dependency, raw_spec in release["requires"].items():
            spec = self.overrides.get(dependency, raw_spec)
            if dependency == name:
                if not matches(release["version"], spec):
                    return None
                continue
            new_required.add(dependency)
            selected = new_assigned.get(dependency)
            if selected is not None:
                if not matches(selected["version"], spec):
                    return None
                continue
            source = new_domains.get(dependency,
                                     self.base_domains.get(dependency, ()))
            choices = tuple(item for item in source
                            if matches(item["version"], spec))
            if not choices:
                return None
            new_domains[dependency] = choices
        return new_assigned, new_required, new_domains

    def local_cost(self, release):
        changed = int(release["name"] in self.locked and
                      self.locked[release["name"]] != release["version"])
        return changed, release["lag"], 1

    def score_and_key(self, assigned):
        changed = sum(self.local_cost(release)[0]
                      for release in assigned.values())
        lag = sum(release["lag"] for release in assigned.values())
        tie = []
        for name in self.names:
            release = assigned.get(name)
            if release is None:
                tie.append((0,))
            else:
                tie.append((1, *(-part for part in release["key"])))
        return (changed, lag, len(assigned)), tuple(tie)

    def lower_bound(self, assigned, required, domains):
        changed = lag = 0
        optimistic = []
        assigned_names = set(assigned)
        unassigned = required - assigned_names
        for release in assigned.values():
            local = self.local_cost(release)
            changed += local[0]
            lag += local[1]
        for name in unassigned:
            costs = [self.local_cost(release) for release in domains[name]]
            changed += min(cost[0] for cost in costs)
            lag += min(cost[1] for cost in costs)
        for name in self.names:
            if name in assigned:
                optimistic.append((1, *(-part for part in assigned[name]["key"])))
            elif name in required:
                newest = max(release["key"] for release in domains[name])
                optimistic.append((1, *(-part for part in newest)))
            else:
                optimistic.append((0,))
        return (changed, lag, len(assigned) + len(unassigned)), tuple(optimistic)

    def search(self, positions, optimize, limit_one=False):
        state = self.initial_state(positions)
        if state is None:
            return None
        required, domains, forbidden = state
        self.best_plan = None
        self.best_key = None
        seen_failed = set()

        def visit(assigned, active_required, active_domains):
            if self.best_plan is not None and limit_one:
                return
            if not self.normalize_domains(
                    active_required, active_domains, assigned, forbidden):
                return
            if assigned.keys() >= active_required:
                key = self.score_and_key(assigned)
                if self.best_key is None or key < self.best_key:
                    self.best_key = key
                    self.best_plan = dict(assigned)
                return
            if optimize and self.best_key is not None:
                lower_score, lower_tie = self.lower_bound(
                    assigned, active_required, active_domains)
                if ((lower_score, lower_tie) >= self.best_key):
                    return
            name = min((name for name in active_required if name not in assigned),
                       key=lambda item: (len(active_domains[item]), item))
            candidates = sorted(active_domains[name],
                                key=lambda release: (
                                    self.local_cost(release),
                                    tuple(-part for part in release["key"])))
            for release in candidates:
                selected = self.select(name, release, assigned,
                                       active_required, active_domains)
                if selected is None:
                    continue
                new_assigned, new_required, new_domains = selected
                signature = (
                    tuple(sorted((item, rel["id"]) for item, rel in
                                 new_assigned.items())),
                    tuple(sorted(new_required)),
                )
                if signature in seen_failed:
                    continue
                before = self.best_key
                visit(new_assigned, new_required, new_domains)
                if optimize:
                    if self.best_plan is None:
                        seen_failed.add(signature)
                    elif before == self.best_key and self.best_plan is not None:
                        pass
                elif self.best_plan is not None:
                    return

        visit({}, required, dict(domains))
        return self.best_plan

    def solve(self, positions, optimize=True):
        if not any(position in self.install_rules for position in positions):
            return {}
        plan = self.search(tuple(positions), optimize, limit_one=not optimize)
        return plan

    def core(self):
        positions = self.request_positions
        full = self.solve(positions, optimize=False)
        if full is not None:
            return None
        memo = {frozenset(positions): False}

        def feasible(subset):
            key = frozenset(subset)
            if key not in memo:
                memo[key] = self.solve(subset, optimize=False) is not None
            return memo[key]

        for size in range(1, len(positions) + 1):
            for subset in itertools.combinations(positions, size):
                if not any(position in self.install_rules for position in subset):
                    continue
                if not feasible(subset):
                    return list(subset)
        return list(positions)


def answer(package_index, query):
    requests = query["requests"]
    grouped = {}
    for position, request in enumerate(requests):
        root = package_index.component.get(request["name"])
        if root is None:
            synthetic = ("missing", request["name"])
            grouped.setdefault(synthetic, []).append(position)
            continue
        grouped.setdefault(root, []).append(position)

    solvers = []
    for root, positions in grouped.items():
        if isinstance(root, tuple):
            positions = tuple(positions)
            missing_installs = [position for position in positions
                                if requests[position]["op"] == "install"]
            if missing_installs:
                solvers.append((root, None, positions))
            continue
        positions = tuple(sorted(positions))
        if any(requests[position]["op"] == "install" for position in positions):
            solvers.append((root, ComponentSolver(
                package_index, query, positions, root), positions))

    plans = []
    for root, solver, positions in solvers:
        if solver is None:
            plan = None
        else:
            plan = solver.solve(positions, optimize=True)
        if plan is None:
            candidates = []
            if solver is None:
                candidates.append([min(
                    position for position in positions
                    if requests[position]["op"] == "install")])
            else:
                candidates.append(solver.core())
            for candidate in candidates:
                if candidate is not None:
                    return_min = candidate
            break
        plans.append(plan)
    else:
        combined = {}
        for plan in plans:
            combined.update({name: release["version"] for name, release in plan.items()})
        changed = sum(query["locked"].get(name, version) != version
                      for name, version in combined.items())
        lag = 0
        for name, version in combined.items():
            release = next(item for item in package_index.releases[name]
                           if item["version"] == version)
            lag += release["lag"]
        return {"plan": {name: combined[name] for name in sorted(combined)},
                "score": [changed, lag, len(combined)]}

    core_options = []
    for root, solver, positions in solvers:
        if solver is None:
            core = [min(position for position in positions
                        if requests[position]["op"] == "install")]
        else:
            core = solver.core()
        if core is not None:
            core_options.append(core)
    best_core = min(core_options, key=lambda core: (len(core), core))
    return {"core": best_core}


def main():
    jobs = json.load(sys.stdin)
    output = []
    for job in jobs:
        package_index = PackageIndex(job["index"])
        output.append([answer(package_index, query) for query in job["queries"]])
    json.dump(output, sys.stdout)


if __name__ == "__main__":
    main()
