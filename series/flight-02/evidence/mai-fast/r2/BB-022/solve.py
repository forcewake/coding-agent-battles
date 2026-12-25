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


def holds(version, comparator):
    text = comparator.lstrip("<>=!^")
    op = comparator[:len(comparator) - len(text)]
    bound = parse(text)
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
    requests = query["requests"]
    overrides = query["overrides"]
    locked = query["locked"]

    requirements = {}
    forbids = {}
    for request in requests:
        name = request["name"]
        if request["op"] == "install":
            requirements.setdefault(name, []).append(
                overrides.get(name, request["range"])
            )
        else:
            forbids.setdefault(name, []).append(request["range"])

    releases = {
        name: sorted(items, key=lambda item: parse(item["version"]), reverse=True)
        for name, items in index.items()
    }

    def forbidden(name, release):
        version = release["version"]
        if release.get("yanked"):
            if name not in locked or locked[name] != version:
                return True
        return any(matches(version, spec) for spec in forbids.get(name, ())
                   )

    def conflicts_with_selected(name, release, selected):
        version = release["version"]
        for target, spec in release.get("conflicts", {}).items():
            if target != name and target in selected:
                if matches(selected[target]["version"], spec):
                    return True
        for owner, selected_release in selected.items():
            if owner == name:
                continue
            for target, spec in selected_release.get("conflicts", {}).items():
                if target == name and matches(version, spec):
                    return True
        return False

    def candidates(name, selected, reqs):
        if name not in releases:
            return []
        result = []
        specs = reqs.get(name, ())
        for release in releases[name]:
            version = release["version"]
            if forbidden(name, release):
                continue
            if not all(matches(version, spec) for spec in specs):
                continue
            if conflicts_with_selected(name, release, selected):
                continue
            result.append(release)
        return result

    def changed_score(selected):
        return sum(name in locked and locked[name] != release["version"]
                   for name, release in selected.items())

    def lag_score(selected):
        total = 0
        for name, release in selected.items():
            version = parse(release["version"])
            total += sum(not item.get("yanked")
                         and parse(item["version"]) > version
                         for item in index[name])
        return total

    def release_lag(name, release):
        version = parse(release["version"])
        return sum(not item.get("yanked")
                   and parse(item["version"]) > version
                   for item in index[name])

    def selected_valid(selected, reqs):
        for name, release in selected.items():
            if forbidden(name, release):
                return False
            if name in reqs:
                if not all(matches(release["version"], spec)
                           for spec in reqs[name]):
                    return False

        names = list(selected)
        for i, name in enumerate(names):
            left = selected[name]
            for right_name in names[i + 1:]:
                right = selected[right_name]
                if any(target == right_name
                       and matches(right["version"], spec)
                       for target, spec in left.get("conflicts", {}).items()
                       if target != name):
                    return False
                if any(target == name
                       and matches(left["version"], spec)
                       for target, spec in right.get("conflicts", {}).items()
                       if target != right_name):
                    return False
        return True

    def better_tie(candidate, incumbent):
        for name in sorted(set(candidate) | set(incumbent)):
            left = candidate.get(name)
            right = incumbent.get(name)
            if left is None and right is None:
                continue
            if left is None:
                return True
            if right is None:
                return False
            left_version = parse(left)
            right_version = parse(right)
            if left_version != right_version:
                return left_version > right_version
        return False

    best_plan = None
    best_score = None
    seen = set()

    def search(selected, reqs):
        nonlocal best_plan, best_score

        state = (
            tuple(sorted((name, release["version"])
                         for name, release in selected.items())),
            tuple(sorted((name, tuple(sorted(specs)))
                         for name, specs in reqs.items())),
        )
        if state in seen:
            return
        seen.add(state)

        if not selected_valid(selected, reqs):
            return

        unresolved = [name for name in reqs if name not in selected]
        if not unresolved:
            plan = {name: release["version"]
                    for name, release in selected.items()}
            score = [changed_score(selected), lag_score(selected), len(selected)]
            score_tuple = tuple(score)
            if (best_score is None
                    or score_tuple < best_score
                    or (score_tuple == best_score
                        and better_tie(plan, best_plan))):
                best_plan = plan
                best_score = score_tuple
            return

        domains = {}
        lower_changed = changed_score(selected)
        lower_lag = lag_score(selected)
        for name in unresolved:
            domain = candidates(name, selected, reqs)
            if not domain:
                return
            domains[name] = domain
            if name in locked:
                lower_changed += min(
                    1 if locked[name] != release["version"] else 0
                    for release in domain
                )
            lower_lag += min(release_lag(name, release)
                             for release in domain)

        lower_score = (lower_changed, lower_lag,
                       len(selected) + len(unresolved))
        if best_score is not None and lower_score > best_score:
            return

        name = min(unresolved, key=lambda item: (len(domains[item]), item))
        for release in domains[name]:
            next_selected = dict(selected)
            next_selected[name] = release
            next_reqs = {key: list(value) for key, value in reqs.items()}

            for target, spec in release.get("requires", {}).items():
                effective = overrides.get(target, spec)
                next_reqs.setdefault(target, []).append(effective)

            search(next_selected, next_reqs)

    search({}, requirements)

    if best_plan is None:
        return None
    return {"plan": best_plan, "score": list(best_score)}


def answer(index, query):
    full = resolve(index, query)
    if full is not None:
        return full

    requests = query["requests"]
    cache = {}

    def subset_resolve(indices):
        indices = tuple(indices)
        if indices not in cache:
            subset = dict(query)
            subset["requests"] = [requests[i] for i in indices]
            cache[indices] = resolve(index, subset)
        return cache[indices]

    for size in range(1, len(requests) + 1):
        for indices in itertools.combinations(range(len(requests)), size):
            if subset_resolve(indices) is None:
                return {"core": list(indices)}

    return {"core": list(range(len(requests)))}


def main():
    jobs = json.load(sys.stdin)
    json.dump([[answer(job["index"], query) for query in job["queries"]]
               for job in jobs], sys.stdout)


if __name__ == "__main__":
    main()
