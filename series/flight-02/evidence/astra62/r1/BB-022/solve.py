"""Resolve finite package domains with propagation and component-wise search."""
import json
import operator
import sys
from collections import deque
from functools import lru_cache
from itertools import combinations

OPS = {"=": operator.eq, "!=": operator.ne, "<": operator.lt, "<=": operator.le,
       ">": operator.gt, ">=": operator.ge}


@lru_cache(None)
def version(text):
    return tuple(map(int, text.split(".")))


@lru_cache(None)
def matches(text, spec):
    if spec == "*":
        return True
    v = version(text)
    for alternative in spec.split(" || "):
        for item in alternative.split():
            bound = item.lstrip("!<>=^")
            op, other = item[:-len(bound)], version(bound)
            if op == "^":
                ok = v >= other and v[0] == other[0]
            else:
                ok = OPS[op](v, other)
            if not ok:
                break
        else:
            return True
    return False


def bits(mask):
    while mask:
        bit = mask & -mask
        yield bit.bit_length() - 1
        mask ^= bit


def answer(index, query):
    requests, locks, overrides = query["requests"], query["locked"], query["overrides"]
    # Only dependencies can make another package reachable.
    reachable = set()
    todo = [r["name"] for r in requests if r["op"] == "install"]
    while todo:
        name = todo.pop()
        if name in reachable:
            continue
        reachable.add(name)
        for release in index.get(name, ()):
            todo.extend(release["requires"])
    names = sorted(reachable)
    positions = {name: i for i, name in enumerate(names)}
    n = len(names)
    releases = [sorted(index.get(name, ()), key=lambda r: version(r["version"]), reverse=True)
                for name in names]
    full = [(2 << len(rs)) - 1 for rs in releases]  # bit zero means absent
    initial = full.copy()
    scale = 16 ** n
    costs = []
    unary = []
    edges = [dict() for _ in names]

    @lru_cache(None)
    def matching(i, spec):
        return sum(1 << k for k, r in enumerate(releases[i], 1) if matches(r["version"], spec))

    def restrict(i, k, j, allowed):
        if i == j:
            if not allowed & (1 << k):
                initial[i] &= ~(1 << k)
            return
        if j not in edges[i]:
            edges[i][j] = [full[j]] * (1 + len(releases[i]))
            edges[j][i] = [full[i]] * (1 + len(releases[j]))
        edges[i][j][k] &= allowed
        for b in bits(full[j] & ~allowed):
            edges[j][i][b] &= ~(1 << k)

    for i, (name, rs) in enumerate(zip(names, releases)):
        lag = 0
        row = [0]
        for k, r in enumerate(rs, 1):
            changed = name in locks and locks[name] != r["version"]
            priority = (changed * (8 * n + 1) + lag) * (n + 1) + 1
            row.append(priority * scale + (k << (4 * (n - 1 - i))))
            if not r.get("yanked"):
                lag += 1
            elif locks.get(name) != r["version"]:
                initial[i] &= ~(1 << k)
            for dep, spec in r["requires"].items():
                j = positions[dep]
                restrict(i, k, j, matching(j, overrides.get(dep, spec)))
            for dep, spec in r["conflicts"].items():
                if dep in positions and dep != name:
                    j = positions[dep]
                    restrict(i, k, j, full[j] & ~matching(j, spec))
        costs.append(row)
    for r in requests:
        name = r["name"]
        i = positions.get(name)
        if i is None:
            unary.append((None, 0))
        elif r["op"] == "install":
            unary.append((i, matching(i, overrides.get(name, r["range"]))))
        else:
            unary.append((i, full[i] & ~matching(i, r["range"])))

    def propagate(dom):
        queue = deque(dom)
        while queue:
            i = queue.popleft()
            if not dom[i]:
                return False
            for j, allowed in edges[i].items():
                if j not in dom:
                    continue
                union = 0
                for k in bits(dom[i]):
                    union |= allowed[k]
                    if dom[j] & ~union == 0:
                        break
                smaller = dom[j] & union
                if smaller != dom[j]:
                    if not smaller:
                        return False
                    dom[j] = smaller
                    queue.append(j)
        return True

    def minimum(i, mask):
        return min(costs[i][k] for k in bits(mask))

    @lru_cache(12000)
    def solve(state, optimize):
        dom = dict(state)
        if not propagate(dom):
            return None
        fixed = 0
        for i, mask in list(dom.items()):
            if mask.bit_count() == 1:
                fixed += costs[i][mask.bit_length() - 1]
                del dom[i]
        required = [i for i in dom if not dom[i] & 1]
        if not required:
            return fixed
        pivot = min(required, key=lambda i: (dom[i].bit_count(), -len(edges[i])))
        # Disconnected choices have additive objective values. An edge whose
        # remaining pairs are all compatible no longer couples its endpoints.
        group = {pivot}
        stack = [pivot]
        while stack:
            i = stack.pop()
            for j, allowed in edges[i].items():
                if j in dom and j not in group and any(dom[j] & ~allowed[k] for k in bits(dom[i])):
                    group.add(j)
                    stack.append(j)
        if len(group) < len(dom):
            for part in (group, dom.keys() - group):
                result = solve(tuple((i, dom[i]) for i in sorted(part)), optimize)
                if result is None:
                    return None
                fixed += result
            return fixed
        lower = sum(minimum(i, dom[i]) for i in required if i != pivot)
        best = None
        for k in sorted(bits(dom[pivot]), key=costs[pivot].__getitem__):
            if best is not None and lower + costs[pivot][k] >= best:
                break
            dom[pivot] = 1 << k
            result = solve(tuple(dom.items()), optimize)
            if result is not None:
                if not optimize:
                    return fixed + result
                best = result if best is None else min(best, result)
        return None if best is None else fixed + best

    @lru_cache(None)
    def attempt(mask, optimize=False):
        dom = initial.copy()
        for p in bits(mask):
            i, allowed = unary[p]
            if i is not None:
                dom[i] &= allowed
                if not dom[i]:
                    return None
        return solve(tuple(enumerate(dom)), optimize)

    all_requests = (1 << len(requests)) - 1
    result = attempt(all_requests, True)
    if result is not None:
        priority, ranking = divmod(result, scale)
        penalty, size = divmod(priority, n + 1)
        changed, lag = divmod(penalty, 8 * n + 1)
        plan = {}
        for i, name in enumerate(names):
            k = (ranking >> (4 * (n - 1 - i))) & 15
            if k:
                plan[name] = releases[i][k - 1]["version"]
        return {"plan": plan, "score": [changed, lag, size]}

    # Every subset of a satisfiable request set is satisfiable: remove
    # packages that lose reachability. Grow each witness to skip its subsets.
    satisfied = []
    for size in range(1, len(requests) + 1):
        for subset in combinations(range(len(requests)), size):
            mask = sum(1 << p for p in subset)
            if any(mask & ~known == 0 for known in satisfied):
                continue
            if attempt(mask) is None:
                return {"core": list(subset)}
            for p in bits(all_requests ^ mask):
                enlarged = mask | (1 << p)
                if attempt(enlarged) is not None:
                    mask = enlarged
            satisfied.append(mask)


if __name__ == "__main__":
    json.dump([[answer(job["index"], q) for q in job["queries"]] for job in json.load(sys.stdin)],
              sys.stdout)
