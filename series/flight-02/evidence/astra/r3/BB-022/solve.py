"""Exact package resolution with finite domains and binary constraints."""
import json
import operator
import sys
from functools import lru_cache

OPS = {"=": operator.eq, "!=": operator.ne, "<": operator.lt,
       "<=": operator.le, ">": operator.gt, ">=": operator.ge}


@lru_cache(maxsize=8192)
def parse(version):
    return tuple(map(int, version.split(".")))


def holds(version, comparator):
    text = comparator.lstrip("<>=!^")
    op, bound = comparator[:-len(text)], parse(text)
    if op == "^":
        return bound <= version < (bound[0] + 1, 0, 0)
    return OPS[op](version, bound)


def matches(version, spec):
    return spec == "*" or any(all(holds(version, item) for item in option.split())
                              for option in spec.split(" || "))


def bits(mask):
    while mask:
        bit = mask & -mask
        yield bit
        mask ^= bit


def positions(mask):
    return [b.bit_length() - 1 for b in bits(mask)]


def smallest_core(requests, feasible):
    # Branch on omissions from a known failing set. Every better core
    # must omit one of its members. Force earlier members to avoid overlap.
    full = (1 << len(requests)) - 1
    best = positions(full)

    def visit(allowed, forced):
        nonlocal best
        if forced.bit_count() >= len(best):
            candidate = positions(forced)
            if len(candidate) == len(best) and candidate < best and not feasible(forced):
                best = candidate
            return
        if allowed != full and feasible(allowed):
            return

        core = allowed
        necessary = forced
        for bit in reversed(list(bits(allowed ^ forced))):
            if not feasible(core ^ bit):
                core ^= bit
            elif core == allowed:
                # Even with all other available requests this omission works.
                necessary |= bit
        candidate = positions(core)
        if (len(candidate), candidate) < (len(best), best):
            best = candidate
        for bit in bits(core ^ necessary):
            if necessary.bit_count() > len(best):
                break
            visit(allowed ^ bit, necessary)
            necessary |= bit

    visit(full, 0)
    return best


class Arc:
    """Union of compatible neighbor values for each encountered domain."""
    def __init__(self, rows):
        self.rows = rows
        self.support = {}

    def allowed(self, domain):
        result = self.support.get(domain)
        if result is None:
            result = 0
            for bit in bits(domain):
                result |= self.rows[bit.bit_length() - 1]
            self.support[domain] = result
        return result


class Index:
    def __init__(self, index):
        self.names = sorted(index)
        self.ids = {name: i for i, name in enumerate(self.names)}
        self.releases = [sorted(index[name], key=lambda r: parse(r["version"]), reverse=True)
                         for name in self.names]
        # Bit zero represents absence. Other bits run from newest to oldest.
        self.full = [(2 << len(group)) - 1 for group in self.releases]
        self.ranges = {}
        self.graphs = {}

    def matching(self, i, spec):
        key = (i, spec)
        if key not in self.ranges:
            self.ranges[key] = sum(1 << k for k, r in enumerate(self.releases[i], 1)
                                   if matches(parse(r["version"]), spec))
        return self.ranges[key]

    def graph(self, overrides):
        key = tuple(sorted(overrides.items()))
        if key in self.graphs:
            return self.graphs[key]
        domains = self.full.copy()
        tables = [{} for _ in domains]
        for i, group in enumerate(self.releases):
            for k, release in enumerate(group, 1):
                for kind in ("requires", "conflicts"):
                    required = kind == "requires"
                    for name, spec in release[kind].items():
                        j = self.ids.get(name)
                        if j is None:
                            if required:
                                domains[i] &= ~(1 << k)
                            continue
                        if required:
                            allowed = self.matching(j, overrides.get(name, spec))
                        else:
                            if i == j:
                                continue
                            allowed = self.full[j] ^ self.matching(j, spec)
                        if i == j:
                            if not allowed & (1 << k):
                                domains[i] &= ~(1 << k)
                            continue
                        if allowed == self.full[j]:
                            continue
                        if j not in tables[i]:
                            tables[i][j] = [self.full[j]] * (len(group) + 1)
                            tables[j][i] = [self.full[i]] * (len(self.releases[j]) + 1)
                        tables[i][j][k] &= allowed
                        for b in bits(self.full[j] ^ allowed):
                            tables[j][i][b.bit_length() - 1] &= ~(1 << k)
        graph = [{j: Arc(rows) for j, rows in neighbors.items()} for neighbors in tables]
        if len(self.graphs) >= 3:
            self.graphs.clear()
        self.graphs[key] = domains, graph
        return domains, graph


def resolve(index, query):
    locked = query["locked"]
    overrides = query["overrides"]
    requests = query["requests"]
    constraints = []
    for r in requests:
        name = r["name"]
        i = index.ids.get(name)
        install = r["op"] == "install"
        if i is None:
            if install:
                constraints.append((None, 0))
            else:
                constraints.append((None, 1))
            continue
        spec = overrides.get(name, r["range"]) if install else r["range"]
        mask = index.matching(i, spec)
        constraints.append((i, mask if install else index.full[i] ^ mask))

    initial, graph = index.graph(overrides)
    n = len(initial)
    # Pack the additive objective into an integer. Four bits per package
    # encode the final tie-break, with earlier names more significant.
    unit = 1 << (4 * n)
    lag_unit = (n + 1) * unit
    change_unit = (7 * n + 1) * lag_unit
    costs = []
    base = dict(enumerate(initial))
    for i, group in enumerate(index.releases):
        lock = locked.get(index.names[i])
        lag = 0
        values = {1: 0}
        for k, r in enumerate(group, 1):
            if r.get("yanked") and lock != r["version"]:
                base[i] &= ~(1 << k)
            changed = lock is not None and lock != r["version"]
            values[1 << k] = (changed * change_unit + lag * lag_unit + unit
                              + (k << (4 * (n - i - 1))))
            if not r.get("yanked"):
                lag += 1
        costs.append(values)

    def propagate(domains, dirty):
        while dirty:
            i = dirty.pop()
            domain = domains[i]
            for j, arc in graph[i].items():
                if j not in domains:
                    continue
                old = domains[j]
                new = old & arc.allowed(domain)
                if new != old:
                    if not new:
                        return False
                    domains[j] = new
                    dirty.add(j)
        return True

    propagate(base, set(base))

    @lru_cache(maxsize=8192)
    def minimum(i, domain):
        if domain & 1:
            return 0
        return min(costs[i][bit] for bit in bits(domain))

    def search(domains, dirty, optimize):
        if not propagate(domains, dirty):
            return None
        # After propagation a singleton cannot restrict its neighbors further.
        fixed = 0
        free = {}
        for i, domain in domains.items():
            if domain & (domain - 1):
                free[i] = domain
            else:
                fixed += costs[i][domain]
        # An entirely optional component always has the empty solution.
        # Extra unreachable packages can only worsen the positive objective.
        for root, mask in domains.items():
            if mask & 1 or root not in free:
                continue
            component = []
            stack = [root]
            while stack:
                i = stack.pop()
                if i not in free:
                    continue
                component.append((i, free.pop(i)))
                stack.extend(j for j in graph[i] if j in free)
            result = branch(tuple(sorted(component)), optimize)
            if result is None:
                return None
            fixed += result
        return fixed

    @lru_cache(maxsize=16384)
    def branch(state, optimize):
        domains = dict(state)
        mandatory = [i for i, mask in state if not mask & 1]
        i = min(mandatory, key=lambda j: (domains[j].bit_count(), -len(graph[j]), j))
        lower = sum(minimum(j, domains[j]) for j in mandatory if j != i)
        best = None
        for bit in sorted(bits(domains[i]), key=costs[i].get):
            if best is not None and lower + costs[i][bit] >= best:
                break
            trial = domains.copy()
            trial[i] = bit
            result = search(trial, {i}, optimize)
            if result is not None:
                if not optimize:
                    return result
                if best is None or result < best:
                    best = result
        return best

    def solve(subset, optimize):
        domains = base.copy()
        dirty = set()
        for bit in bits(subset):
            i, allowed = constraints[bit.bit_length() - 1]
            if i is None:
                if not allowed:
                    return None
                continue
            domains[i] &= allowed
            if not domains[i]:
                return None
            dirty.add(i)
        return search(domains, dirty, optimize)

    @lru_cache(maxsize=None)
    def feasible(subset):
        return solve(subset, False) is not None

    value = solve((1 << len(requests)) - 1, True)
    if value is None:
        return {"core": smallest_core(requests, feasible)}
    changed, rest = divmod(value, change_unit)
    lag, rest = divmod(rest, lag_unit)
    size, digits = divmod(rest, unit)
    plan = {}
    for i, name in enumerate(index.names):
        rank = (digits >> (4 * (n - i - 1))) & 15
        if rank:
            plan[name] = index.releases[i][rank - 1]["version"]
    return {"plan": plan, "score": [changed, lag, size]}


def job_answers(job):
    index = Index(job["index"])
    return [resolve(index, query) for query in job["queries"]]


if __name__ == "__main__":
    json.dump([job_answers(job) for job in json.load(sys.stdin)], sys.stdout)
