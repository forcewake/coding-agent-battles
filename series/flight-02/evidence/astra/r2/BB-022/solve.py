"""Finite-domain package solver. Domain bit zero means absent."""

import json
import operator
import sys
from functools import lru_cache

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
    return spec == "*" or any(all(holds(parse(version), item) for item in alt.split())
                              for alt in spec.split(" || "))


def bits(mask):
    while mask:
        bit = mask & -mask
        yield bit.bit_length() - 1
        mask ^= bit


def answer(index, query):
    names = sorted(index)
    ids = {name: i for i, name in enumerate(names)}
    n = len(names)
    releases = [sorted(index[name], key=lambda r: parse(r["version"]), reverse=True)
                for name in names]
    full = [(2 << len(rs)) - 1 for rs in releases]
    initial = full.copy()
    locks, overrides = query["locked"], query["overrides"]
    edges = [{} for _ in names]
    costs = []
    # Base-9 digits encode the ASCII tie break, with no carries between packages.
    unit = 9 ** n

    @lru_cache(None)
    def allowed(i, spec):
        return sum(1 << v for v, r in enumerate(releases[i], 1)
                   if matches(r["version"], spec))

    def restrict(i, v, j, mask):
        if i == j:
            if not mask & (1 << v):
                initial[i] &= ~(1 << v)
            return
        if mask == full[j]:
            return
        if j not in edges[i]:
            edges[i][j] = [full[j]] * (len(releases[i]) + 1)
            edges[j][i] = [full[i]] * (len(releases[j]) + 1)
        edges[i][j][v] &= mask
        for w in bits(full[j] & ~mask):
            edges[j][i][w] &= ~(1 << v)

    for i, rs in enumerate(releases):
        name = names[i]
        lag = 0
        costs.append([0])
        for v, r in enumerate(rs, 1):
            version = r["version"]
            changed = locks.get(name, version) != version
            score = ((changed * (8*n + 1) + lag) * (n + 1) + 1)
            costs[i].append(score * unit + v * 9 ** (n - 1 - i))
            if r.get("yanked"):
                if locks.get(name) != version:
                    initial[i] &= ~(1 << v)
            else:
                lag += 1
            for other, spec in r["requires"].items():
                if other not in ids:
                    initial[i] &= ~(1 << v)
                else:
                    j = ids[other]
                    restrict(i, v, j, allowed(j, overrides.get(other, spec)))
            for other, spec in r["conflicts"].items():
                if other != name and other in ids:
                    j = ids[other]
                    restrict(i, v, j, full[j] ^ allowed(j, spec))

    def propagate(dom, pending):
        while pending:
            i = pending.pop()
            for j in edges[i]:
                if j not in dom:
                    continue
                support = edges[j][i]
                old = new = dom[j]
                for w in bits(old):
                    if not support[w] & dom[i]:
                        new ^= 1 << w
                if not new:
                    return False
                if new != old:
                    dom[j] = new
                    pending.add(j)
        return True

    base = dict(enumerate(initial))
    propagate(base, set(base))
    order = [sorted(range(len(c)), key=c.__getitem__) for c in costs]

    def minimum(i, mask):
        return next(costs[i][v] for v in order[i] if mask & (1 << v))

    @lru_cache(50000)
    def search(state, optimize):
        dom = dict(state)
        fixed = 0
        active = set()
        for i, mask in state:
            if mask & (mask - 1):
                active.add(i)
            else:
                fixed += costs[i][mask.bit_length() - 1]
        # An optional-only component always admits the all-absent solution.
        # Fixed variables have already propagated all their constraints.
        groups = []
        while active:
            start = active.pop()
            group = [start]
            for i in group:
                for j, table in edges[i].items():
                    if j in active and any(dom[j] & ~table[v] for v in bits(dom[i])):
                        active.remove(j)
                        group.append(j)
            if any(not dom[i] & 1 for i in group):
                groups.append(sorted(group))
        if not groups:
            return fixed
        if len(groups) > 1 or len(groups[0]) < len(state):
            total = fixed
            for group in groups:
                value = search(tuple((i, dom[i]) for i in group), optimize)
                if value is None:
                    return None
                total += value
            return total

        # Branch only on forced installations. Optional packages become
        # mandatory through requirements. Dropping unreachable packages
        # preserves validity and strictly improves the score.
        i = min((i for i in dom if not dom[i] & 1),
                key=lambda i: (dom[i].bit_count(), -len(edges[i]), i))
        best = None
        lower = sum(minimum(j, mask) for j, mask in state if j != i)
        for v in order[i]:
            if not dom[i] & (1 << v):
                continue
            if best is not None and lower + costs[i][v] >= best:
                break
            child = dom.copy()
            child[i] = 1 << v
            if not propagate(child, {i}):
                continue
            if best is not None and sum(minimum(j, m) for j, m in child.items()) >= best:
                continue
            value = search(tuple(child.items()), optimize)
            if value is not None:
                if not optimize:
                    return value
                best = value if best is None else min(best, value)
        return best

    rules = []
    for req in query["requests"]:
        name = req["name"]
        i = ids.get(name)
        install = req["op"] == "install"
        if i is None:
            mask = 0 if install else 1
        elif install:
            mask = allowed(i, overrides.get(name, req["range"]))
        else:
            mask = full[i] ^ allowed(i, req["range"])
        rules.append((i, mask))

    def solve(subset, optimize=False):
        dom = base.copy()
        changed = set()
        for k in bits(subset):
            i, mask = rules[k]
            if not mask:
                return None
            if i is not None:
                dom[i] &= mask
                if not dom[i]:
                    return None
                changed.add(i)
        if propagate(dom, changed):
            return search(tuple(dom.items()), optimize)
        return None

    all_rules = (1 << len(rules)) - 1
    value = solve(all_rules, True)
    if value is not None:
        score, digits = divmod(value, unit)
        rest, size = divmod(score, n + 1)
        changed, lag = divmod(rest, 8*n + 1)
        plan = {}
        for i in reversed(range(n)):
            digits, v = divmod(digits, 9)
            if v:
                plan[names[i]] = releases[i][v-1]["version"]
        return {"plan": plan, "score": [changed, lag, size]}

    # Every failing subset must omit at least one request outside any
    # satisfiable subset. Explore deletions once, pruning feasible subtrees.
    best = list(range(len(rules)))

    @lru_cache(None)
    def fails(mask):
        return solve(mask) is None

    def shrink(mask, movable):
        nonlocal best
        candidate = list(bits(mask))
        if (len(candidate), candidate) < (len(best), best):
            best = candidate
        while movable:
            fixed = mask ^ movable
            if fixed.bit_count() >= len(best):
                if fixed.bit_count() == len(best) and fails(fixed):
                    best = min(best, list(bits(fixed)))
                return
            bit = 1 << (movable.bit_length() - 1)
            movable ^= bit
            if fails(mask ^ bit):
                shrink(mask ^ bit, movable)

    shrink(all_rules, all_rules)
    return {"core": best}


def main():
    jobs = json.load(sys.stdin)
    json.dump([[answer(job["index"], q) for q in job["queries"]] for job in jobs], sys.stdout)


if __name__ == "__main__":
    main()
