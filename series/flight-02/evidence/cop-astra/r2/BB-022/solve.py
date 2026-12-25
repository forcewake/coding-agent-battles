"""Resolve package domains with binary constraints and exact plan costs."""

import json
import operator
import sys
from functools import cache, lru_cache
from itertools import combinations

OPS = {
    "=": operator.eq, "!=": operator.ne, "<": operator.lt,
    "<=": operator.le, ">": operator.gt, ">=": operator.ge,
}


def parse(version):
    return tuple(int(part) for part in version.split('.'))


def holds(version, comparator):
    text = comparator.lstrip('<>=!^')
    op, bound = comparator[:-len(text)], parse(text)
    if op == '^':
        return bound <= version < (bound[0] + 1, 0, 0)
    return OPS[op](version, bound)


def bits(mask):
    while mask:
        bit = mask & -mask
        yield bit
        mask ^= bit


class Index:
    def __init__(self, index):
        self.names = sorted(index)
        self.ids = {name: i for i, name in enumerate(self.names)}
        self.rows = [sorted(index[name], key=lambda r: parse(r['version']), reverse=True)
                     for name in self.names]
        # Bit zero means absent. Higher bits are versions, newest first.
        self.full = [(2 << len(rows)) - 1 for rows in self.rows]
        self.ranges = {}
        self.constraints = lru_cache(maxsize=4)(self.compile)

    def mask(self, i, spec):
        if spec == '*':
            return self.full[i] ^ 1
        key = i, spec
        if key not in self.ranges:
            options = [option.split() for option in spec.split(' || ')]
            result = 0
            for k, row in enumerate(self.rows[i], 1):
                version = parse(row['version'])
                if any(all(holds(version, c) for c in option) for option in options):
                    result |= 1 << k
            self.ranges[key] = result
        return self.ranges[key]

    def compile(self, overrides):
        overrides = dict(overrides)
        domains = self.full.copy()
        edges = [{} for _ in self.names]

        def table(i, j):
            if j not in edges[i]:
                edges[i][j] = [self.full[j]] * (len(self.rows[i]) + 1)
            return edges[i][j]

        for i, rows in enumerate(self.rows):
            for k, row in enumerate(rows, 1):
                bit = 1 << k
                for name in row['requires'].keys() | row['conflicts'].keys():
                    j = self.ids.get(name)
                    if j is None:
                        if name in row['requires']:
                            domains[i] &= ~bit
                        continue
                    allowed = self.full[j]
                    if name in row['requires']:
                        allowed = self.mask(j, overrides.get(name, row['requires'][name]))
                    if i == j:
                        if not allowed & bit:
                            domains[i] &= ~bit
                        continue
                    if name in row['conflicts']:
                        allowed &= ~self.mask(j, row['conflicts'][name])
                    if allowed != self.full[j]:
                        table(i, j)[k] &= allowed
                        reverse = table(j, i)
                        for bad in bits(self.full[j] ^ allowed):
                            reverse[bad.bit_length() - 1] &= ~bit
        return domains, edges


def answer(index, query):
    overrides, locked = query['overrides'], query['locked']
    initial, edges = index.constraints(tuple(sorted(overrides.items())))
    domains = dict(enumerate(initial))
    n = len(index.names)
    # Additive mixed-radix score. Each name owns a single tie-break digit.
    size_unit = 1 << (4 * n)
    lag_unit = (n + 1) * size_unit
    change_unit = (8 * n + 1) * lag_unit
    costs = []
    for i, name in enumerate(index.names):
        cost = {1: 0}
        lag = 0
        for k, row in enumerate(index.rows[i], 1):
            bit = 1 << k
            changed = name in locked and locked[name] != row['version']
            cost[bit] = (changed * change_unit + lag * lag_unit + size_unit
                         + (k << (4 * (n - i - 1))))
            if not row.get('yanked'):
                lag += 1
            elif locked.get(name) != row['version']:
                domains[i] &= ~bit
        costs.append(cost)

    requests = []
    for r in query['requests']:
        name = r['name']
        i = index.ids.get(name)
        install = r['op'] == 'install'
        if i is None:
            requests.append((None, not install))
        elif install:
            requests.append((i, index.mask(i, overrides.get(name, r['range']))))
        else:
            requests.append((i, ~index.mask(i, r['range'])))

    def propagate(state, changed):
        todo = set(changed)
        while todo:
            i = todo.pop()
            for j, support in edges[i].items():
                if j not in state:
                    continue
                allowed = 0
                for bit in bits(state[i]):
                    allowed |= support[bit.bit_length() - 1]
                    if allowed & state[j] == state[j]:
                        break
                else:
                    state[j] &= allowed
                    if not state[j]:
                        return False
                    todo.add(j)
        return True

    propagate(domains, domains)

    @cache
    def choices(i, mask):
        return sorted(bits(mask), key=costs[i].get)

    def minimum(i, mask):
        return costs[i][choices(i, mask)[0]]

    # After propagation fixed packages have no remaining influence. Reuse
    # solutions for identical residual problems, even across core searches.
    solved = {}
    infinity = (n + 1) * change_unit

    def search(state, limit, first=False):
        fixed = 0
        free = {}
        required = []
        for i, mask in state.items():
            if mask & (mask - 1):
                free[i] = mask
                if not mask & 1:
                    required.append(i)
            else:
                fixed += costs[i][mask]
        if fixed >= limit:
            return infinity
        # Never branch on optional packages: absence is always cheaper, and
        # each selected release must have been forced by a root or dependency.
        if not required:
            return fixed
        key = tuple(sorted(free.items()))
        if key in solved:
            value = solved[key]
            return fixed + value if fixed + value < limit else infinity
        limit -= fixed
        lower = sum(minimum(i, free[i]) for i in required)
        if lower >= limit:
            return infinity

        # Split the remaining constraint graph, ignoring optional-only islands.
        unseen = set(free)
        groups = []
        for root in required:
            if root not in unseen:
                continue
            unseen.remove(root)
            todo = [root]
            group = {}
            while todo:
                i = todo.pop()
                group[i] = free[i]
                for j in edges[i]:
                    if j in unseen:
                        unseen.remove(j)
                        todo.append(j)
            groups.append(group)
        if len(groups) > 1:
            best = 0
            for group in groups:
                value = search(group, limit - best, first)
                if value == infinity:
                    best = infinity
                    break
                best += value
        else:
            i = min(required, key=lambda p: (free[p].bit_count(), -len(edges[p])))
            best = infinity
            rest = lower - minimum(i, free[i])
            for bit in choices(i, free[i]):
                bound = min(best, limit)
                if rest + costs[i][bit] >= bound:
                    break
                branch = groups[0].copy()
                branch[i] = bit
                if propagate(branch, [i]):
                    best = min(best, search(branch, bound, first))
                    if best == lower or (first and best < infinity):
                        break
        if best < infinity:
            if not first:
                solved[key] = best
            return fixed + best
        if limit >= infinity - (n * change_unit + change_unit - 1):
            # Cache infeasibility only when no possible score was cut off.
            if limit > sum(max(costs[i].values()) for i in free):
                solved[key] = infinity
        return infinity

    def solve(selected, first):
        state = domains.copy()
        changed = []
        for pos in selected:
            i, allowed = requests[pos]
            if i is None:
                if not allowed:
                    return infinity
                continue
            state[i] &= allowed
            if not state[i]:
                return infinity
            changed.append(i)
        if not propagate(state, changed):
            return infinity
        return search(state, infinity, first)

    all_requests = tuple(range(len(requests)))
    result = solve(all_requests, False)
    if result < infinity:
        changed, result = divmod(result, change_unit)
        lag, result = divmod(result, lag_unit)
        size, digits = divmod(result, size_unit)
        plan = {}
        for i, name in enumerate(index.names):
            k = (digits >> (4 * (n - i - 1))) & 15
            if k:
                plan[name] = index.rows[i][k - 1]['version']
        return {'plan': plan, 'score': [changed, lag, size]}

    @cache
    def impossible(subset):
        return solve(subset, True) == infinity

    # Shrink an unsatisfiable set, then cover all other minimal cores by
    # excluding one member of this core at a time. Supersets need no search.
    best = all_requests
    visited = set()

    def explore(subset):
        nonlocal best
        if subset in visited or len(best) <= 2:
            return
        visited.add(subset)
        if subset != all_requests and not impossible(subset):
            return
        core = subset
        for p in reversed(subset):
            trial = tuple(x for x in core if x != p)
            if impossible(trial):
                core = trial
        best = min(best, core, key=lambda c: (len(c), c))
        for p in core:
            explore(tuple(x for x in subset if x != p))

    explore(all_requests)
    if len(best) <= 2:
        for size in range(1, len(best) + 1):
            for candidate in combinations(all_requests, size):
                if candidate == best or impossible(candidate):
                    return {'core': candidate}
    return {'core': best}


def job(data):
    index = Index(data['index'])
    return [answer(index, query) for query in data['queries']]


if __name__ == '__main__':
    json.dump([job(data) for data in json.load(sys.stdin)], sys.stdout)
