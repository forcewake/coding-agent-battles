"""Exact dependency resolver and unsatisfiable-core reporter."""

import itertools
import json
import sys
from functools import lru_cache


@lru_cache(maxsize=None)
def version(text):
    return tuple(int(part) for part in text.split("."))


@lru_cache(maxsize=None)
def matches(text, spec):
    value = version(text)
    if spec == "*":
        return True
    for alternative in spec.split(" || "):
        ok = True
        for item in alternative.split():
            if item.startswith("<="):
                op, bound_text = "<=", item[2:]
            elif item.startswith(">="):
                op, bound_text = ">=", item[2:]
            elif item.startswith("!="):
                op, bound_text = "!=", item[2:]
            elif item.startswith("^"):
                op, bound_text = "^", item[1:]
            elif item.startswith("="):
                op, bound_text = "=", item[1:]
            elif item.startswith("<"):
                op, bound_text = "<", item[1:]
            elif item.startswith(">"):
                op, bound_text = ">", item[1:]
            else:
                ok = False
                break
            bound = version(bound_text)
            if op == "=":
                held = value == bound
            elif op == "!=":
                held = value != bound
            elif op == "<":
                held = value < bound
            elif op == "<=":
                held = value <= bound
            elif op == ">":
                held = value > bound
            elif op == ">=":
                held = value >= bound
            else:
                held = bound <= value < (bound[0] + 1, 0, 0)
            if not held:
                ok = False
                break
        if ok:
            return True
    return False


def score(plan, index, locked):
    changed = sum(name in locked and locked[name] != selected
                  for name, selected in plan.items())
    lag = 0
    for name, selected_text in plan.items():
        selected = version(selected_text)
        lag += sum(not release["yanked"] and
                   version(release["text"]) > selected
                   for release in index[name])
    return changed, lag, len(plan)


def compare(left, right, index, locked):
    left_score = score(left, index, locked)
    right_score = score(right, index, locked)
    if left_score != right_score:
        return -1 if left_score < right_score else 1
    for name in sorted(set(left) | set(right)):
        if name not in left:
            if name in right:
                return -1
        elif name not in right:
            return 1
        else:
            lv = version(left[name])
            rv = version(right[name])
            if lv != rv:
                return -1 if lv > rv else 1
    return 0


class Solver:
    def __init__(self, raw_index, query):
        self.query = query
        self.overrides = query["overrides"]
        self.locked = query["locked"]
        self.index = {}
        for name, raw_releases in raw_index.items():
            releases = []
            for raw in raw_releases:
                releases.append({
                    "text": raw["version"],
                    "requires": raw.get("requires", {}),
                    "conflicts": raw.get("conflicts", {}),
                    "yanked": bool(raw.get("yanked", False)),
                })
            releases.sort(key=lambda release: version(release["text"]),
                          reverse=True)
            self.index[name] = releases

    def forbidden(self, name, text, requests):
        for request in requests:
            if request["op"] == "forbid" and request["name"] == name:
                if matches(text, request["range"]):
                    return True
        return False

    def conflict(self, left_name, left, right_name, right):
        if left_name == right_name:
            return False
        left_range = left["conflicts"].get(right_name)
        if left_range is not None and matches(right["text"], left_range):
            return True
        right_range = right["conflicts"].get(left_name)
        if right_range is not None and matches(left["text"], right_range):
            return True
        return False

    def domain(self, name, specs, assignments, allowed, requests):
        if name not in allowed or name not in self.index:
            return []
        result = []
        for release in self.index[name]:
            text = release["text"]
            if release["yanked"] and not (
                name in self.locked and self.locked[name] == text
            ):
                continue
            if any(not matches(text, spec) for spec in specs):
                continue
            if self.forbidden(name, text, requests):
                continue
            if any(self.conflict(name, release, other_name, other)
                   for other_name, other in assignments.items()):
                continue
            result.append(release)
        return result

    def add_requirement(self, constraints, target, spec):
        constraints.setdefault(target, []).append(
            self.overrides.get(target, spec)
        )

    def valid_assigned(self, assignments, constraints, allowed, requests):
        for name, release in assignments.items():
            text = release["text"]
            if name not in allowed:
                return False
            if release["yanked"] and not (
                name in self.locked and self.locked[name] == text
            ):
                return False
            if any(not matches(text, spec)
                   for spec in constraints.get(name, ())):
                return False
            if self.forbidden(name, text, requests):
                return False
        names = list(assignments)
        for i, left_name in enumerate(names):
            for right_name in names[i + 1:]:
                if self.conflict(left_name, assignments[left_name],
                                 right_name, assignments[right_name]):
                    return False
        return True

    def state_key(self, assignments, constraints):
        return (
            tuple(sorted((name, release["text"])
                         for name, release in assignments.items())),
            tuple(sorted((name, tuple(sorted(set(specs))))
                         for name, specs in constraints.items()))
        )

    def roots(self, allowed, requests):
        result = {}
        for request in requests:
            if request["op"] == "install" and request["name"] in allowed:
                name = request["name"]
                result.setdefault(name, []).append(
                    self.overrides.get(name, request["range"])
                )
        return result

    def valid_component(self, allowed, requests):
        allowed = frozenset(allowed)
        roots = self.roots(allowed, requests)
        if not roots:
            return True
        memo = {}

        def search(assignments, constraints):
            key = self.state_key(assignments, constraints)
            if key in memo:
                return memo[key]
            if not self.valid_assigned(assignments, constraints,
                                       allowed, requests):
                memo[key] = False
                return False

            pending = None
            for name in sorted(constraints):
                if name not in assignments:
                    specs = tuple(sorted(set(constraints[name])))
                    domain = self.domain(name, specs, assignments,
                                         allowed, requests)
                    if not domain:
                        memo[key] = False
                        return False
                    if pending is None or len(domain) < len(pending[1]):
                        pending = (name, domain)

            if pending is None:
                memo[key] = True
                return True

            name, domain = pending
            domain.sort(key=lambda release: version(release["text"]),
                        reverse=True)
            for release in domain:
                new_assignments = dict(assignments)
                new_assignments[name] = release
                new_constraints = {
                    item: list(specs)
                    for item, specs in constraints.items()
                }
                for target, spec in release["requires"].items():
                    self.add_requirement(new_constraints, target, spec)
                if search(new_assignments, new_constraints):
                    memo[key] = True
                    return True
            memo[key] = False
            return False

        return search({}, roots)

    def best_component(self, allowed, requests):
        allowed = frozenset(allowed)
        roots = self.roots(allowed, requests)
        if not roots:
            return (0, 0, 0), {}

        memo = {}

        def search(assignments, constraints):
            key = self.state_key(assignments, constraints)
            if key in memo:
                return memo[key]
            if not self.valid_assigned(assignments, constraints,
                                       allowed, requests):
                memo[key] = None
                return None

            pending = {}
            for name in sorted(constraints):
                if name not in assignments:
                    specs = tuple(sorted(set(constraints[name])))
                    domain = self.domain(name, specs, assignments,
                                         allowed, requests)
                    if not domain:
                        memo[key] = None
                        return None
                    pending[name] = domain

            if not pending:
                plan = {name: release["text"]
                        for name, release in assignments.items()}
                result = (score(plan, self.index, self.locked), plan)
                memo[key] = result
                return result

            name = min(pending, key=lambda item: (len(pending[item]), item))
            domain = pending[name]

            def local_key(release):
                changed = int(name in self.locked and
                              self.locked[name] != release["text"])
                lag = sum(not candidate["yanked"] and
                          version(candidate["text"]) > version(release["text"])
                          for candidate in self.index[name])
                return changed, lag

            domain.sort(key=lambda release: (
                local_key(release),
                tuple(-part for part in version(release["text"])),
            ))

            best = None
            for release in domain:
                new_assignments = dict(assignments)
                new_assignments[name] = release
                new_constraints = {
                    item: list(specs)
                    for item, specs in constraints.items()
                }
                for target, spec in release["requires"].items():
                    self.add_requirement(new_constraints, target, spec)

                child = search(new_assignments, new_constraints)
                if child is not None:
                    if best is None or compare(child[1], best[1],
                                               self.index, self.locked) < 0:
                        best = child

            memo[key] = best
            return best

        return search({}, roots)


def graph(raw_index):
    nodes = set(raw_index)
    edges = {name: set() for name in nodes}
    for name, releases in raw_index.items():
        edges.setdefault(name, set())
        for release in releases:
            for target in release.get("requires", {}):
                nodes.add(target)
                edges.setdefault(target, set())
                edges[name].add(target)
                edges[target].add(name)
            for target in release.get("conflicts", {}):
                if target != name:
                    nodes.add(target)
                    edges.setdefault(target, set())
                    edges[name].add(target)
                    edges[target].add(name)
    for node in nodes:
        edges.setdefault(node, set())

    components = []
    unseen = set(nodes)
    while unseen:
        start = min(unseen)
        unseen.remove(start)
        stack = [start]
        component = set()
        while stack:
            node = stack.pop()
            component.add(node)
            for neighbor in edges[node]:
                if neighbor in unseen:
                    unseen.remove(neighbor)
                    stack.append(neighbor)
        components.append(frozenset(component))
    return components


def lookup(components):
    result = {}
    for component in components:
        for name in component:
            result[name] = component
    return result


def resolve(raw_index, query):
    solver = Solver(raw_index, query)
    components = graph(raw_index)
    owner = lookup(components)

    roots = {request["name"] for request in query["requests"]
             if request["op"] == "install"}
    if not roots:
        return {"plan": {}, "score": [0, 0, 0]}

    combined = {}
    seen = set()
    for root in roots:
        allowed = owner.get(root, frozenset({root}))
        if allowed in seen:
            continue
        seen.add(allowed)
        result = solver.best_component(allowed, query["requests"])
        if result is None:
            return None
        result_score, plan = result
        combined.update(plan)

    combined_score = score(combined, solver.index, solver.locked)
    return {"plan": combined, "score": list(combined_score)}


def core(raw_index, query):
    solver = Solver(raw_index, query)
    components = graph(raw_index)
    owner = lookup(components)
    requests = query["requests"]
    cache = {}

    def valid(mask):
        if mask in cache:
            return cache[mask]
        subset = [requests[i] for i in range(len(requests))
                  if mask & (1 << i)]
        roots = [request for request in subset
                 if request["op"] == "install"]
        if not roots:
            cache[mask] = True
            return True
        seen = set()
        for request in roots:
            allowed = owner.get(request["name"],
                                frozenset({request["name"]}))
            if allowed in seen:
                continue
            seen.add(allowed)
            if not solver.valid_component(allowed, subset):
                cache[mask] = False
                return False
        cache[mask] = True
        return True

    for size in range(1, len(requests) + 1):
        for positions in itertools.combinations(range(len(requests)), size):
            mask = sum(1 << position for position in positions)
            if not valid(mask):
                return {"core": list(positions)}
    return {"core": list(range(len(requests)))}


def answer(raw_index, query):
    result = resolve(raw_index, query)
    return core(raw_index, query) if result is None else result


def main():
    jobs = json.load(sys.stdin)
    output = []
    for job in jobs:
        output.append([answer(job["index"], query)
                       for query in job["queries"]])
    json.dump(output, sys.stdout)


if __name__ == "__main__":
    main()
