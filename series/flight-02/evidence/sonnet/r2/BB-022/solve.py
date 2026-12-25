"""Dependency resolver behind the package manager's install command.

Every rule is a unary or binary constraint over "which release (or none) does
each package take", so resolution is a small weighted constraint problem. It is
solved by branch and bound with arc consistency, dominance pruning, independent
component splitting and memoisation. The best plan of the relaxed problem never
selects unreachable packages, because dropping them always shrinks the plan.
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


def matches(version, spec):
    if spec == "*":
        return True
    return any(all(holds(version, item) for item in option.split())
               for option in spec.split(" || "))


def bits(mask):
    while mask:
        low = mask & -mask
        yield low.bit_length() - 1
        mask ^= low


class Index:
    def __init__(self, index):
        self.names = sorted(index)
        self.ids = {name: i for i, name in enumerate(self.names)}
        self.releases = [sorted(index[name], key=lambda r: parse(r["version"]), reverse=True)
                         for name in self.names]
        self.parsed = [[parse(r["version"]) for r in rels] for rels in self.releases]
        self.full = [(1 << (len(rels) + 1)) - 1 for rels in self.releases]
        self.lags = []
        for rels in self.releases:
            newer, lags = 0, [0]
            for release in rels:
                lags.append(newer)
                newer += not release.get("yanked")
            self.lags.append(lags)
        self.masks = {}
        self.graphs = {}
        self.conflicts = {}
        for u, rels in enumerate(self.releases):
            for a, release in enumerate(rels, 1):
                for name, spec in release["conflicts"].items():
                    v = self.ids.get(name)
                    if v is None or v == u:
                        continue
                    bad = self.mask(v, spec)
                    if bad:
                        self.exclude(self.conflicts, u, a, v, bad)

    def mask(self, v, spec):
        """Bit b+1 is set when the b-th newest release of v is in the range."""
        key = (v, spec)
        found = self.masks.get(key)
        if found is None:
            found = 0
            for b, version in enumerate(self.parsed[v], 1):
                if matches(version, spec):
                    found |= 1 << b
            self.masks[key] = found
        return found

    def exclude(self, pairs, u, a, v, bad):
        forward = pairs.get((u, v))
        if forward is None:
            forward = pairs[u, v] = [self.full[v]] * (len(self.releases[u]) + 1)
        backward = pairs.get((v, u))
        if backward is None:
            backward = pairs[v, u] = [self.full[u]] * (len(self.releases[v]) + 1)
        forward[a] &= ~bad
        for b in bits(bad):
            backward[b] &= ~(1 << a)

    def graph(self, overrides):
        """Adjacency lists and per-package releases that can never be used."""
        key = tuple(sorted(overrides.items()))
        if key not in self.graphs:
            pairs = {edge: row[:] for edge, row in self.conflicts.items()}
            broken = [0] * len(self.names)
            needs = []
            for u, rels in enumerate(self.releases):
                wanted = [0]
                for a, release in enumerate(rels, 1):
                    targets = []
                    for name, spec in release["requires"].items():
                        spec = overrides.get(name, spec)
                        v = self.ids.get(name)
                        if v is None:
                            broken[u] |= 1 << a
                        elif v == u:
                            if not self.mask(u, spec) >> a & 1:
                                broken[u] |= 1 << a
                        else:
                            targets.append(v)
                            self.exclude(pairs, u, a, v, self.full[v] & ~self.mask(v, spec))
                    wanted.append(targets)
                needs.append(wanted)
            adjacent = [[] for _ in self.names]
            for (u, v), row in sorted(pairs.items()):
                adjacent[u].append((v, row, {}, {}))
            self.graphs[key] = adjacent, broken, needs
        return self.graphs[key]


class Search:
    """Minimise a sum of per-value costs subject to the pairwise constraints."""

    def __init__(self, adjacent, cost, first=False):
        self.adjacent = adjacent
        self.cost = cost
        self.first = first
        self.memo = {}

    def propagate(self, dom, queue, dirty):
        adjacent, cost = self.adjacent, self.cost
        while True:
            while queue:
                u = queue.pop()
                here = dom[u]
                dirty.add(u)
                for v, row, union, _ in adjacent[u]:
                    support = union.get(here)
                    if support is None:
                        support = 0
                        for a in bits(here):
                            support |= row[a]
                        union[here] = support
                    dirty.add(v)
                    narrowed = dom[v] & support
                    if narrowed != dom[v]:
                        if not narrowed:
                            return False
                        dom[v] = narrowed
                        queue.append(v)
            if not dirty:
                return True
            u = dirty.pop()
            here = dom[u]
            if not here & (here - 1):
                continue
            # Drop a value when a cheaper one is compatible with at least as much.
            price = cost[u]
            order = sorted(bits(here), key=price.__getitem__)
            kept = here
            for position in range(len(order) - 1, 0, -1):
                a = order[position]
                for b in order[:position]:
                    for v, row, _, _ in adjacent[u]:
                        if row[a] & dom[v] & ~row[b]:
                            break
                    else:
                        kept &= ~(1 << a)
                        break
            if kept != here:
                dom[u] = kept
                queue.append(u)

    def split(self, dom, scope):
        """Fixed cost, plus the still interacting groups of open variables."""
        fixed = 0
        open_vars = set()
        settled = []
        for u in scope:
            here = dom[u]
            if here & (here - 1):
                open_vars.add(u)
            else:
                fixed += self.cost[u][here.bit_length() - 1]
                settled.append(u)
        groups = []
        for start in sorted(open_vars):
            if start not in open_vars:
                continue
            open_vars.discard(start)
            group, tree = [start], [None]
            for position, u in enumerate(group):
                for v, row, _, inter in self.adjacent[u]:
                    if v not in open_vars:
                        continue
                    here = dom[u]
                    common = inter.get(here)
                    if common is None:
                        common = -1
                        for a in bits(here):
                            common &= row[a]
                        inter[here] = common
                    if dom[v] & ~common:
                        open_vars.discard(v)
                        group.append(v)
                        tree.append((position, row))
            if len(group) == 1:
                here = dom[start]
                best = min(bits(here), key=self.cost[start].__getitem__)
                dom[start] = 1 << best
                fixed += self.cost[start][best]
                settled.append(start)
            else:
                groups.append((group, tree))
        return fixed, settled, groups

    def bound(self, dom, group, tree):
        """Exact optimum over a spanning tree of the group: a lower bound."""
        totals = [{a: self.cost[u][a] for a in bits(dom[u])} for u in group]
        for position in range(len(group) - 1, 0, -1):
            parent, row = tree[position]
            child = totals[position]
            here = dom[group[position]]
            ranked = sorted(child, key=child.__getitem__)
            table = totals[parent]
            for a in table:
                allowed = row[a] & here
                for b in ranked:
                    if allowed >> b & 1:
                        table[a] += child[b]
                        break
        return min(totals[0].values())

    def assign(self, dom, scope, limit, prepared=None):
        """Best completion of already-propagated domains costing under limit."""
        if prepared is None:
            prepared = self.split(dom, scope)
        fixed, settled, groups = prepared
        floors = [self.bound(dom, group, tree) for group, tree in groups]
        pending = fixed + sum(floors)
        if limit is not None and pending >= limit:
            return None
        chosen = {u: dom[u].bit_length() - 1 for u in settled}
        for (group, tree), floor in zip(groups, floors):
            rest = pending - floor
            found = self.solve(dom, group, floor, None if limit is None else limit - rest)
            if found is None:
                return None
            pending = rest + found[0]
            chosen.update(found[1])
        return pending, chosen

    def solve(self, dom, group, floor, limit):
        key = 0
        for u in group:
            key |= dom[u] << (10 * u)
        known = self.memo.get(key)
        if known is not None:
            exact, value, chosen = known
            if exact:
                return (value, chosen) if limit is None or value < limit else None
            if value is None or (limit is not None and value >= limit):
                return None
        inside = set(group)
        pivot = max(group, key=lambda u: (
            sum(v in inside for v, _, _, _ in self.adjacent[u]) / bin(dom[u]).count("1"), -u))
        price = self.cost[pivot]
        best, best_chosen = limit, None
        for a in sorted(bits(dom[pivot]), key=price.__getitem__):
            child = dom[:]
            child[pivot] = 1 << a
            if not self.propagate(child, [pivot], set()):
                continue
            found = self.assign(child, group, best)
            if found is not None:
                best, best_chosen = found
                if self.first:
                    break
        if best_chosen is None:
            self.memo[key] = (False, limit, None)
            return None
        self.memo[key] = (True, best, best_chosen)
        return best, best_chosen


class Query:
    def __init__(self, index, query):
        self.index = index
        self.requests = query["requests"]
        self.overrides = query["overrides"]
        self.locked = query["locked"]
        self.adjacent, broken, self.needs = index.graph(self.overrides)
        self.base = []
        for u, name in enumerate(index.names):
            allowed = 1
            for a, release in enumerate(index.releases[u], 1):
                if not release.get("yanked") or self.locked.get(name) == release["version"]:
                    allowed |= 1 << a
            self.base.append(allowed & ~broken[u])
        size = len(index.names)
        self.plain = [[a for a in range(len(rels) + 1)] for rels in index.releases]
        self.weights = []
        for u, name in enumerate(index.names):
            row = [0]
            for a, release in enumerate(index.releases[u], 1):
                changed = self.locked.get(name, release["version"]) != release["version"]
                primary = changed * 1_000_000 + index.lags[u][a] * 1000 + 1
                row.append((primary << (4 * size)) + (a << (4 * (size - 1 - u))))
            self.weights.append(row)

    def run(self, selected, search):
        """Map package id to value for the requests at these positions."""
        index = self.index
        dom = self.base[:]
        roots = []
        for position in selected:
            request = self.requests[position]
            name = request["name"]
            u = index.ids.get(name)
            if request["op"] == "install":
                if u is None:
                    return None
                dom[u] &= index.mask(u, self.overrides.get(name, request["range"]))
                roots.append(u)
            elif u is not None:
                dom[u] &= ~index.mask(u, request["range"])
        if not all(dom):
            return None
        reached = set(roots)
        while roots:
            u = roots.pop()
            for a in bits(dom[u] & ~1):
                for v in self.needs[u][a]:
                    if v not in reached:
                        reached.add(v)
                        roots.append(v)
        everything = range(len(dom))
        for u in everything:
            if u not in reached:
                dom[u] &= 1
                if not dom[u]:
                    return None
        if not search.propagate(dom, list(everything), set()):
            return None
        found = search.assign(dom, everything, None)
        return None if found is None else found[1]

    def satisfied(self, values):
        index, result = self.index, 0
        for position, request in enumerate(self.requests):
            name = request["name"]
            u = index.ids.get(name)
            a = 0 if u is None else values[u]
            if request["op"] == "install":
                spec = self.overrides.get(name, request["range"])
                good = a > 0 and index.mask(u, spec) >> a & 1
            else:
                good = not (a > 0 and index.mask(u, request["range"]) >> a & 1)
            if good:
                result |= 1 << position
        return result

    def core(self):
        """Smallest, then lexicographically first, unsatisfiable request set."""
        count = len(self.requests)
        search = Search(self.adjacent, self.plain, first=True)
        corrections = []
        for size in range(1, count + 1):
            for chosen in combinations(range(count), size):
                mask = sum(1 << i for i in chosen)
                if any(not mask & missing for missing in corrections):
                    continue
                values = self.run(chosen, search)
                if values is None:
                    return list(chosen)
                grown = mask | self.satisfied(values)
                for i in range(count):
                    if not grown >> i & 1:
                        values = self.run(list(bits(grown | 1 << i)), search)
                        if values is not None:
                            grown |= 1 << i | self.satisfied(values)
                corrections.append(((1 << count) - 1) & ~grown)
        return list(range(count))

    def answer(self):
        values = self.run(range(len(self.requests)), Search(self.adjacent, self.weights))
        if values is None:
            return {"core": self.core()}
        index = self.index
        plan, changed, lag = {}, 0, 0
        for u, name in enumerate(index.names):
            a = values[u]
            if a:
                version = index.releases[u][a - 1]["version"]
                plan[name] = version
                changed += self.locked.get(name, version) != version
                lag += index.lags[u][a]
        return {"plan": plan, "score": [changed, lag, len(plan)]}


def main():
    jobs = json.load(sys.stdin)
    results = []
    for job in jobs:
        index = Index(job["index"])
        results.append([Query(index, query).answer() for query in job["queries"]])
    json.dump(results, sys.stdout)


if __name__ == "__main__":
    main()
