"""Resolve release domains with binary constraints and exact additive costs."""
import json
import operator
import sys
from functools import cache

OPS = {'=': operator.eq, '!=': operator.ne, '<': operator.lt,
       '<=': operator.le, '>': operator.gt, '>=': operator.ge}
INF = float('inf')


@cache
def parse(version):
    return tuple(map(int, version.split('.')))


def holds(version, comparator):
    text = comparator.lstrip('<>=!^')
    op, bound = comparator[:-len(text)], parse(text)
    if op == '^':
        return bound <= version < (bound[0] + 1, 0, 0)
    return OPS[op](version, bound)


@cache
def matches(version, spec):
    return spec == '*' or any(all(holds(parse(version), item) for item in option.split())
                              for option in spec.split(' || '))


def bits(mask):
    while mask:
        bit = mask & -mask
        yield bit.bit_length() - 1
        mask -= bit


class Index:
    def __init__(self, index):
        self.names = sorted(index)
        self.ids = {name: i for i, name in enumerate(self.names)}
        self.releases = [sorted(index[name], key=lambda r: parse(r['version']), reverse=True)
                         for name in self.names]
        # Bit zero denotes absence. The remaining bits run newest to oldest.
        self.full = [(2 << len(rs)) - 1 for rs in self.releases]
        self.ranges = {}
        self.graphs = {}

    def mask(self, i, spec):
        key = i, spec
        if key not in self.ranges:
            self.ranges[key] = sum(1 << k for k, r in enumerate(self.releases[i], 1)
                                   if matches(r['version'], spec))
        return self.ranges[key]

    def constraints(self, overrides):
        key = tuple(sorted(overrides.items()))
        if key in self.graphs:
            return self.graphs[key]
        domains = self.full.copy()
        edges = [{} for _ in self.names]
        for i, releases in enumerate(self.releases):
            for k, release in enumerate(releases, 1):
                allowed = {}
                for name, spec in release['requires'].items():
                    if name not in self.ids:
                        domains[i] &= ~(1 << k)
                        break
                    j = self.ids[name]
                    allowed[j] = self.mask(j, overrides.get(name, spec))
                if not domains[i] & (1 << k):
                    continue
                if not allowed.pop(i, self.full[i]) & (1 << k):
                    domains[i] &= ~(1 << k)
                    continue
                for name, spec in release['conflicts'].items():
                    j = self.ids.get(name)
                    if j is not None and j != i:
                        allowed[j] = allowed.get(j, self.full[j]) & ~self.mask(j, spec)
                for j, mask in allowed.items():
                    if mask == self.full[j]:
                        continue
                    if j not in edges[i]:
                        edges[i][j] = [self.full[j]] * (len(releases) + 1)
                        edges[j][i] = [self.full[i]] * (len(self.releases[j]) + 1)
                    edges[i][j][k] &= mask
                    for v in bits(self.full[j] ^ mask):
                        edges[j][i][v] &= ~(1 << k)
        self.graphs[key] = domains, edges
        return domains, edges


class Resolver:
    def __init__(self, index, query):
        self.index = index
        overrides = query['overrides']
        locked = query['locked']
        domains, self.edges = index.constraints(overrides)
        self.initial = domains.copy()
        self.requests = []
        for r in query['requests']:
            name = r['name']
            i = index.ids.get(name)
            install = r['op'] == 'install'
            spec = overrides.get(name, r['range']) if install else r['range']
            mask = 0 if i is None else index.mask(i, spec)
            self.requests.append((i, mask if install else ~mask))

        # Pack the lexicographic score into an additive integer. A plan has
        # at most 60 entries, lag <= 420 and one 4-bit digit per package.
        self.shift = 4 * len(index.names)
        self.costs = []
        self.order = []
        for i, releases in enumerate(index.releases):
            lock = locked.get(index.names[i])
            costs = [0]
            lag = 0
            for k, release in enumerate(releases, 1):
                changed = lock is not None and lock != release['version']
                score = (changed << 15) + (lag << 6) + 1
                costs.append((score << self.shift) + (k << (self.shift - 4 * (i + 1))))
                if release.get('yanked'):
                    if lock != release['version']:
                        self.initial[i] &= ~(1 << k)
                else:
                    lag += 1
            self.costs.append(costs)
            self.order.append(sorted(range(len(costs)), key=costs.__getitem__))
        self.memo = {}
        self.first_only = False

    def solve(self, subset):
        domains = self.initial.copy()
        for pos in bits(subset):
            i, mask = self.requests[pos]
            if i is None:
                if not mask:
                    return INF
                continue
            domains[i] &= mask
            if not domains[i]:
                return INF
        return self.search(dict(enumerate(domains)), INF)

    def search(self, domains, limit):
        # Propagate in both directions, including across dependency cycles.
        todo = set(domains)
        while todo:
            i = todo.pop()
            choices = tuple(bits(domains[i]))
            for j, rows in self.edges[i].items():
                if j not in domains:
                    continue
                supported = 0
                for v in choices:
                    supported |= rows[v]
                    if supported & domains[j] == domains[j]:
                        break
                else:
                    domains[j] &= supported
                    if not domains[j]:
                        return INF
                    todo.add(j)

        fixed = 0
        live = {}
        for i, mask in domains.items():
            if mask.bit_count() == 1:
                fixed += self.costs[i][mask.bit_length() - 1]
            else:
                live[i] = mask
        if fixed >= limit:
            return INF
        # Optional packages alone can all be absent. Branching only on
        # mandatory packages prevents adding unreachable dependency islands.
        if all(mask & 1 for mask in live.values()):
            return fixed
        key = tuple(sorted(live.items()))
        if key in self.memo:
            result = self.memo[key]
        else:
            result = self.optimize(live, limit - fixed)
            if result != INF or limit == INF:
                self.memo[key] = result
        return fixed + result if fixed + result < limit else INF

    def optimize(self, domains, limit):
        cheapest = {i: next(v for v in self.order[i] if mask & (1 << v))
                    for i, mask in domains.items()}
        lower = sum(self.costs[i][v] for i, v in cheapest.items())
        if lower >= limit:
            return INF
        graph = {i: [] for i in domains}
        valid = True
        for i, mask in domains.items():
            for j, rows in self.edges[i].items():
                if j not in domains or j <= i:
                    continue
                if not rows[cheapest[i]] & (1 << cheapest[j]):
                    valid = False
                if any(domains[j] & ~rows[v] for v in bits(mask)):
                    graph[i].append(j)
                    graph[j].append(i)
        if valid:
            return lower

        # Fixed versions and constraints satisfied by all remaining pairs
        # no longer couple the optimization of the two sides.
        unseen = set(domains)
        components = []
        while unseen:
            stack = [unseen.pop()]
            component = {}
            while stack:
                i = stack.pop()
                component[i] = domains[i]
                for j in graph[i]:
                    if j in unseen:
                        unseen.remove(j)
                        stack.append(j)
            components.append(component)
        if len(components) > 1:
            result = 0
            for component in components:
                result += self.search(component, limit - result)
                if result == INF:
                    return INF
            return result

        i = min((i for i in domains if not domains[i] & 1),
                key=lambda i: (domains[i].bit_count(), -len(graph[i]), i))
        best = limit
        for v in self.order[i]:
            if not domains[i] & (1 << v):
                continue
            if lower - self.costs[i][cheapest[i]] + self.costs[i][v] >= best:
                break
            branch = domains.copy()
            branch[i] = 1 << v
            result = self.search(branch, best)
            if result < best:
                best = result
                if self.first_only:
                    break
        return best if best < limit else INF

    def core(self, full):
        self.first_only = True
        best = list(bits(full))

        @cache
        def impossible(mask):
            return mask == full or self.solve(mask) == INF

        def shrink(allowed, required):
            nonlocal best
            if required.bit_count() > len(best) or not impossible(allowed):
                return
            candidate = allowed
            for p in reversed(list(bits(allowed & ~required))):
                if impossible(candidate ^ (1 << p)):
                    candidate ^= 1 << p
            indices = list(bits(candidate))
            if (len(indices), indices) < (len(best), best):
                best = indices
            # Any better core must omit a member of this one. Partition
            # by the first omitted member to avoid revisiting subsets.
            for p in bits(candidate & ~required):
                if required.bit_count() >= len(best):
                    break
                shrink(allowed ^ (1 << p), required)
                required |= 1 << p

        shrink(full, 0)
        return best

    def answer(self):
        full = (1 << len(self.requests)) - 1
        result = self.solve(full)
        if result == INF:
            return {'core': self.core(full)}
        score = result >> self.shift
        plan = {}
        for i, name in enumerate(self.index.names):
            v = (result >> (self.shift - 4 * (i + 1))) & 15
            if v:
                plan[name] = self.index.releases[i][v - 1]['version']
        return {'plan': plan, 'score': [score >> 15, (score >> 6) & 511, score & 63]}


def run(job):
    index = Index(job['index'])
    return [Resolver(index, query).answer() for query in job['queries']]


if __name__ == '__main__':
    json.dump([run(job) for job in json.load(sys.stdin)], sys.stdout)
