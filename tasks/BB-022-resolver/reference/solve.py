"""Exact dependency resolver.

Every objective, tie-break included, is folded into one integer weight per release,
so a plan's cost is a plain sum. The search then branches on required packages,
splits the rest into independent groups and memoizes each group.
"""

import json
import operator
import sys
from itertools import combinations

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


def bits(mask):
    while mask:
        low = mask & -mask
        yield low.bit_length() - 1
        mask ^= low


class Index:
    def __init__(self, raw):
        self.releases = {name: sorted(items, key=lambda r: parse(r["version"]), reverse=True)
                         for name, items in raw.items()}
        self.keys = {name: [parse(r["version"]) for r in items]
                     for name, items in self.releases.items()}
        self.names = sorted(raw)
        self.masks = {}

    def mask(self, name, spec):
        """Bit set of the releases of name, newest first, that match spec."""
        key = name, spec
        if key not in self.masks:
            options = [[]] if spec == "*" else [o.split() for o in spec.split(" || ")]
            self.masks[key] = sum(
                1 << i for i, version in enumerate(self.keys.get(name, []))
                if any(all(holds(version, c) for c in option) for option in options))
        return self.masks[key]


class Solver:
    """Shared by all request subsets of one query."""

    def __init__(self, index, overrides, locked):
        self.index, self.overrides = index, overrides
        self.full, self.cost, self.need = {}, {}, {}
        self.compat = {}  # compat[p][v][q]: releases of q that can sit beside p@v
        self.best_memo, self.sat_memo = {}, {}
        count = len(index.names)
        size_unit = 16 ** count
        lag_unit = size_unit * (count + 1)
        change_unit = lag_unit * (8 * count + 1)
        self.units = change_unit, lag_unit, size_unit
        everything = {n: (1 << len(index.releases[n])) - 1 for n in index.names}
        self.compat = {n: [{} for _ in index.releases[n]] for n in index.names}
        for rank, name in enumerate(index.names):
            usable, lag, costs, needs = 0, 0, [], []
            for i, release in enumerate(index.releases[name]):
                yanked = release.get("yanked", False)
                version = release["version"]
                changed = name in locked and locked[name] != version
                costs.append(changed * change_unit + lag * lag_unit + size_unit
                             + (i + 1) * 16 ** (count - 1 - rank))
                lag += not yanked
                good = not yanked or locked.get(name) == version
                need = set()
                for other, spec in release["requires"].items():
                    allowed = index.mask(other, overrides.get(other, spec))
                    if other == name:
                        good = good and allowed >> i & 1
                    elif not allowed:
                        good = False
                    else:
                        need.add(other)
                        self.restrict(name, i, other, allowed, everything[other])
                for other, spec in release["conflicts"].items():
                    if other != name and other in everything:
                        allowed = everything[other] & ~index.mask(other, spec)
                        self.restrict(name, i, other, allowed, everything[other])
                needs.append(need)
                if good:
                    usable |= 1 << i
            self.full[name], self.cost[name], self.need[name] = usable, costs, needs
        self.near = {n: set().union(*rows) if (rows := self.compat[n]) else set()
                     for n in index.names}

    def restrict(self, name, i, other, allowed, everything):
        row = self.compat[name][i]
        row[other] = row.get(other, everything) & allowed
        for j in bits(everything & ~allowed):
            back = self.compat[other][j]
            back[name] = back.get(name, (1 << len(self.compat[name])) - 1) & ~(1 << i)

    def start(self, requests):
        masks, pending = dict(self.full), set()
        for r in requests:
            name = r["name"]
            if r["op"] == "forbid":
                if name in masks:
                    masks[name] &= ~self.index.mask(name, r["range"])
            elif name not in masks:
                return None
            else:
                masks[name] &= self.index.mask(name, self.overrides.get(name, r["range"]))
                pending.add(name)
        return self.groups(masks, pending)

    def groups(self, masks, pending):
        """Propagate, then split what is left. None means no plan exists."""
        pending = set(pending)
        live, stack = set(pending), list(pending)
        while stack:
            name = stack.pop()
            for i in bits(masks[name]):
                for other in self.need[name][i]:
                    if other in masks and other not in live:
                        live.add(other)
                        stack.append(other)
        masks = {n: masks[n] for n in live}
        moving = True
        while moving:
            moving = False
            for name in live:
                old = new = masks[name]
                common = None
                for i in bits(old):
                    row, need = self.compat[name][i], self.need[name][i]
                    for other, allowed in row.items():
                        if other in masks and (other in pending or other in need) \
                                and not masks[other] & allowed:
                            new &= ~(1 << i)
                            break
                    else:
                        common = set(need) if common is None else common & need
                if new != old:
                    masks[name] = new
                    moving = True
                if name in pending:
                    if not new:
                        return None
                    extra = {n for n in common if n in masks} - pending
                    if extra:
                        pending |= extra
                        moving = True
        # Propagation can strand packages, so recompute what is still reachable.
        out, seen = [], set()
        reach, stack = set(pending), list(pending)
        while stack:
            name = stack.pop()
            for i in bits(masks[name]):
                for other in self.need[name][i]:
                    if other in masks and other not in reach:
                        reach.add(other)
                        stack.append(other)
        links = {n: set() for n in reach}
        for name in reach:
            for i in bits(masks[name]):
                for other, allowed in self.compat[name][i].items():
                    if other in reach and (other in self.need[name][i]
                                           or masks[other] & ~allowed):
                        links[name].add(other)
                        links[other].add(name)
        for name in sorted(reach):
            if name in seen:
                continue
            group, stack = {name}, [name]
            while stack:
                for other in links[stack.pop()] - group:
                    group.add(other)
                    stack.append(other)
            seen |= group
            state = tuple((n, masks[n], n in pending) for n in sorted(group))
            pick = min((n for n in group if n in pending),
                       key=lambda n: (masks[n].bit_count(), -len(links[n]), n))
            out.append((state, pick))
        return out

    def choose(self, state, pick, i):
        row = self.compat[pick][i]
        masks = {n: m & row.get(n, m) for n, m, _ in state if n != pick}
        pending = {n for n, _, p in state if p and n != pick}
        pending |= self.need[pick][i] & masks.keys()
        return self.groups(masks, pending)

    def best(self, groups):
        total, plan = 0, {}
        for state, pick in groups:
            found = self.best_group(state, pick)
            if found is None:
                return None
            total += found[0]
            plan |= found[1]
        return total, plan

    def cheapest(self, name, mask):
        return min(self.cost[name][i] for i in bits(mask))

    def best_group(self, state, pick):
        if state in self.best_memo:
            return self.best_memo[state]
        rest = sum(self.cheapest(n, m) for n, m, p in state if p and n != pick)
        mask = next(m for n, m, _ in state if n == pick)
        champion = None
        for i in sorted(bits(mask), key=self.cost[pick].__getitem__):
            own = self.cost[pick][i]
            if champion and own + rest >= champion[0]:
                break
            groups = self.choose(state, pick, i)
            if groups is None:
                continue
            if champion and own + sum(self.cheapest(n, m) for s, _ in groups
                                      for n, m, p in s if p) >= champion[0]:
                continue
            found = self.best(groups)
            if found and (champion is None or own + found[0] < champion[0]):
                champion = own + found[0], {pick: i, **found[1]}
        self.best_memo[state] = champion
        return champion

    def sat(self, groups):
        return groups is not None and all(self.sat_group(*g) for g in groups)

    def sat_group(self, state, pick):
        if state not in self.sat_memo:
            mask = next(m for n, m, _ in state if n == pick)
            self.sat_memo[state] = any(self.sat(self.choose(state, pick, i))
                                       for i in bits(mask))
        return self.sat_memo[state]


def smallest_core(solver, requests):
    """Try subsets by size, skipping those inside a known satisfiable set."""
    count = len(requests)
    satisfiable = []

    def feasible(chosen):
        return solver.sat(solver.start([requests[i] for i in sorted(chosen)]))

    for size in range(1, count + 1):
        for chosen in combinations(range(count), size):
            current = set(chosen)
            if any(current <= known for known in satisfiable):
                continue
            if not feasible(current):
                return list(chosen)
            for i in range(count):
                if i not in current and feasible(current | {i}):
                    current.add(i)
            satisfiable.append(current)
    raise AssertionError("the full request list was satisfiable")


def answer(index, query):
    solver = Solver(index, query["overrides"], query["locked"])
    groups = solver.start(query["requests"])
    found = solver.best(groups) if groups is not None else None
    if found is None:
        return {"core": smallest_core(solver, query["requests"])}
    total, plan = found
    change_unit, lag_unit, size_unit = solver.units
    return {
        "plan": {n: index.releases[n][i]["version"] for n, i in sorted(plan.items())},
        "score": [total // change_unit, total % change_unit // lag_unit,
                  total % lag_unit // size_unit],
    }


def main():
    out = []
    for job in json.load(sys.stdin):
        index = Index(job["index"])
        out.append([answer(index, query) for query in job["queries"]])
    json.dump(out, sys.stdout)


if __name__ == "__main__":
    main()
