"""Finite-domain dependency resolution with optional package values."""
import json
import operator
import sys
from functools import lru_cache
from itertools import combinations

OPS = {"=": operator.eq, "!=": operator.ne, "<": operator.lt,
       "<=": operator.le, ">": operator.gt, ">=": operator.ge}


@lru_cache(None)
def parse(version):
    return tuple(map(int, version.split(".")))


def holds(version, item):
    text = item.lstrip("<>=!^")
    op, bound = item[:-len(text)], parse(text)
    if op == "^":
        return version >= bound and version[0] == bound[0]
    return OPS[op](version, bound)


@lru_cache(None)
def matches(version, spec):
    return any(option == "*" or all(holds(parse(version), item)
                                     for item in option.split())
               for option in spec.split(" || "))


def bits(mask):
    while mask:
        bit = mask & -mask
        yield bit
        mask ^= bit


@lru_cache(None)
def subsets(n):
    # Bit positions enumerate candidate cores by cardinality, then lexically.
    order = [sum(1 << i for i in group)
             for k in range(1, n + 1) for group in combinations(range(n), k)]
    columns = [bytearray((len(order) + 7) // 8) for _ in range(n)]
    for pos, subset in enumerate(order):
        for bit in bits(subset):
            columns[bit.bit_length() - 1][pos // 8] |= 1 << (pos % 8)
    return order, [int.from_bytes(column, "little") for column in columns]


def minimum_core(rules, solve):
    n = len(rules)
    order, columns = subsets(n)
    candidates = (1 << len(order)) - 1
    while candidates:
        subset = order[(candidates & -candidates).bit_length() - 1]
        plan = solve(subset, True)
        if plan is None:
            return [b.bit_length() - 1 for b in bits(subset)]
        # Grow a satisfiable set. Every unsatisfiable subset must contain
        # at least one request outside it. A witness can cover many at once.
        outside = 0
        for i, (name, mask) in enumerate(rules):
            if subset & (1 << i):
                continue
            if not (plan.get(name, 1) & mask):
                other = solve(subset | (1 << i), True)
                if other is None:
                    outside |= columns[i]
                    continue
                plan = other
            subset |= 1 << i
        candidates &= outside


def answer(index, query):
    locked, overrides = query["locked"], query["overrides"]
    names = sorted(index)
    # Value bit 0 means absent. Higher bits denote releases newest first.
    releases = {x: sorted(index[x], key=lambda r: parse(r["version"]), reverse=True)
                for x in names}
    full = {x: (2 << len(releases[x])) - 1 for x in names}
    domains = full.copy()
    edges = {x: {} for x in names}
    costs = {}
    # Mixed radix encodes changed, lag, size, then one digit per name.
    unit = 9 ** len(names)
    size_base = len(names) + 1
    lag_base = 8 * len(names) + 1

    @lru_cache(None)
    def matching(name, spec):
        return sum(1 << i for i, r in enumerate(releases.get(name, ()), 1)
                   if matches(r["version"], spec))

    for pos, x in enumerate(names):
        costs[x] = {1: 0}
        lag = 0
        digit = 9 ** (len(names) - pos - 1)
        for i, r in enumerate(releases[x], 1):
            bit = 1 << i
            version = r["version"]
            changed = x in locked and locked[x] != version
            costs[x][bit] = ((changed * lag_base + lag) * size_base + 1) * unit + i * digit
            if not r.get("yanked"):
                lag += 1
            elif locked.get(x) != version:
                domains[x] &= ~bit
                continue
            for y in r["requires"].keys() | r["conflicts"].keys():
                allowed = full.get(y, 1)
                if y in r["requires"]:
                    allowed &= matching(y, overrides.get(y, r["requires"][y]))
                if y in r["conflicts"] and y != x:
                    allowed &= ~matching(y, r["conflicts"][y])
                if not allowed or (x == y and not allowed & bit):
                    domains[x] &= ~bit
                    break
                if x == y or allowed == full.get(y, 1):
                    continue
                if y not in edges[x]:
                    edges[x][y] = [full[y]] * (len(releases[x]) + 1)
                    edges[y][x] = [full[x]] * (len(releases[y]) + 1)
                edges[x][y][i] &= allowed
                for bad in bits(full[y] & ~allowed):
                    edges[y][x][bad.bit_length() - 1] &= ~bit

    rules = []
    for req in query["requests"]:
        x, spec = req["name"], req["range"]
        if req["op"] == "install":
            mask = matching(x, overrides.get(x, spec))
        else:
            mask = full.get(x, 1) & ~matching(x, spec)
        rules.append((x, mask))

    @lru_cache(65536)
    def support(x, y, mask):
        rows = edges[x][y]
        result = 0
        for b in bits(mask):
            result |= rows[b.bit_length() - 1]
            if result == full[y]:
                break
        return result

    def propagate(state, queue):
        while queue:
            x = queue.pop()
            for y in edges[x]:
                if y not in state:
                    continue
                reduced = state[y] & support(x, y, state[x])
                if not reduced:
                    return False
                if reduced != state[y]:
                    state[y] = reduced
                    queue.append(y)
        return True

    propagate(domains, list(names))
    choices = {x: sorted(costs[x], key=costs[x].get) for x in names}

    def cheapest(x, mask):
        return next(b for b in choices[x] if b & mask)

    def search(state, feasible):
        # Singleton constraints have already been propagated. Components
        # disconnected by fixing them now have independent optimal plans.
        fixed = {x: m for x, m in state.items() if m.bit_count() == 1}
        free = state.keys() - fixed.keys()
        total = sum(costs[x][m] for x, m in fixed.items())
        while free:
            root = free.pop()
            component = [root]
            for x in component:
                for y in edges[x]:
                    if y in free:
                        free.remove(y)
                        component.append(y)
            if all(state[x] & 1 for x in component):
                continue
            result = branch(tuple(sorted((x, state[x]) for x in component)), feasible)
            if result is None:
                return None
            value, selected = result
            total += value
            fixed.update(selected)
        return total, fixed

    @lru_cache(16384)
    def branch(items, feasible):
        state = dict(items)
        x = min((x for x, m in items if not m & 1),
                key=lambda x: (state[x].bit_count(), -len(edges[x])))
        best = None
        for bit in choices[x]:
            if not state[x] & bit:
                continue
            trial = state.copy()
            trial[x] = bit
            if not propagate(trial, [x]):
                continue
            if best is not None:
                lower = sum(costs[y][cheapest(y, m)] for y, m in trial.items())
                if lower >= best[0]:
                    continue
            result = search(trial, feasible)
            if result is not None and (best is None or result[0] < best[0]):
                best = result
                if feasible:
                    break
        return best

    def solve(subset, feasible):
        state = domains.copy()
        changed = []
        for b in bits(subset):
            x, mask = rules[b.bit_length() - 1]
            reduced = state.get(x, 1) & mask
            if not reduced:
                return None
            if x in state and reduced != state[x]:
                state[x] = reduced
                changed.append(x)
        if not propagate(state, changed):
            return None
        result = search(state, feasible)
        return None if result is None else result[1]

    all_rules = (1 << len(rules)) - 1
    if solve(all_rules, True) is None:
        return {"core": minimum_core(rules, solve)}
    selected = solve(all_rules, False)
    plan = {x: releases[x][b.bit_length() - 2]["version"]
            for x, b in selected.items() if b != 1}
    score = sum(costs[x][b] for x, b in selected.items()) // unit
    combined, size = divmod(score, size_base)
    changed, lag = divmod(combined, lag_base)
    return {"plan": plan, "score": [changed, lag, size]}


if __name__ == "__main__":
    json.dump([[answer(job["index"], q) for q in job["queries"]]
               for job in json.load(sys.stdin)], sys.stdout)
