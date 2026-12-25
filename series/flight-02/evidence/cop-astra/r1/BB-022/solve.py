"""Resolve package requests with binary compatibility constraints."""

import json
import operator
import sys
from functools import lru_cache

OPS = {
    '=': operator.eq, '!=': operator.ne, '<': operator.lt,
    '<=': operator.le, '>': operator.gt, '>=': operator.ge,
}


@lru_cache(maxsize=8192)
def parse(version):
    return tuple(map(int, version.split('.')))


def holds(version, comparator):
    text = comparator.lstrip('<>=!^')
    op, bound = comparator[:-len(text)], parse(text)
    if op == '^':
        return bound <= version < (bound[0] + 1, 0, 0)
    return OPS[op](version, bound)


@lru_cache(maxsize=32768)
def matches(version, spec):
    if spec == '*':
        return True
    version = parse(version)
    return any(all(holds(version, item) for item in option.split())
               for option in spec.split(' || '))


def bits(mask):
    while mask:
        bit = mask & -mask
        yield bit.bit_length() - 1
        mask -= bit


class Resolver:
    def __init__(self, index, query):
        self.names = sorted(index)
        ids = {name: i for i, name in enumerate(self.names)}
        n = len(ids)
        releases = [sorted(index[name], key=lambda r: parse(r['version']), reverse=True)
                    for name in self.names]
        self.releases = releases
        self.edges = [{} for _ in self.names]
        self.domains = []
        self.costs = []
        self.memo = {}
        locked, overrides = query['locked'], query['overrides']
        # Digit zero denotes absence. The low n base-9 digits encode the
        # complete name-ordered tie break; the higher digits encode the score.
        self.unit = 9 ** n
        self.lag_base = 8 * n + 1
        for i, name in enumerate(self.names):
            domain = 1
            costs = [0]
            lag = 0
            for v, r in enumerate(releases[i], 1):
                changed = name in locked and locked[name] != r['version']
                if not r.get('yanked') or locked.get(name) == r['version']:
                    domain |= 1 << v
                score = (changed * self.lag_base + lag) * (n + 1) + 1
                costs.append(score * self.unit + v * 9 ** (n - i - 1))
                lag += not r.get('yanked')
            self.domains.append(domain)
            self.costs.append(costs)

        def matching(i, spec):
            return sum(1 << v for v, r in enumerate(releases[i], 1)
                       if matches(r['version'], spec))

        # For each value store the incompatible neighbor values in both
        # directions. A requirement also rules out the neighbor's absence.
        for i, versions in enumerate(releases):
            for v, r in enumerate(versions, 1):
                if not self.domains[i] & (1 << v):
                    continue
                for name in r['requires'].keys() | r['conflicts'].keys():
                    j = ids.get(name)
                    required = name in r['requires']
                    if j is None:
                        if required:
                            self.domains[i] &= ~(1 << v)
                        continue
                    bad = 0
                    if required:
                        spec = overrides.get(name, r['requires'][name])
                        bad = self.domains[j] & ~matching(j, spec)
                    if i == j:
                        self.domains[i] &= ~(bad & (1 << v))
                        continue
                    if name in r['conflicts']:
                        bad |= self.domains[j] & matching(j, r['conflicts'][name])
                    if bad:
                        self.edges[i].setdefault(j, [0] * len(self.costs[i]))[v] |= bad
                        reverse = self.edges[j].setdefault(i, [0] * len(self.costs[j]))
                        for w in bits(bad):
                            reverse[w] |= 1 << v

        self.requests = []
        for req in query['requests']:
            name = req['name']
            i = ids.get(name)
            install = req['op'] == 'install'
            spec = overrides.get(name, req['range']) if install else req['range']
            mask = matching(i, spec) if i is not None else 0
            self.requests.append((i, mask if install else ~mask))
        self.order = [sorted(range(len(c)), key=c.__getitem__) for c in self.costs]

    def propagate(self, domains, todo):
        while todo:
            i = todo.pop()
            mask = domains[i]
            for j in self.edges[i]:
                if j not in domains:
                    continue
                bad = self.edges[j][i]
                allowed = domains[j]
                for v in bits(domains[j]):
                    if not mask & ~bad[v]:
                        allowed &= ~(1 << v)
                if not allowed:
                    return False
                if allowed != domains[j]:
                    domains[j] = allowed
                    todo.add(j)
        return True

    def search(self, domains, todo, limit, first):
        if not self.propagate(domains, todo):
            return None
        fixed = lower = 0
        active = {}
        for i, mask in domains.items():
            if mask.bit_count() == 1:
                fixed += self.costs[i][mask.bit_length() - 1]
            else:
                active[i] = mask
                if not mask & 1:
                    lower += next(self.costs[i][v] for v in self.order[i] if mask & (1 << v))
        limit -= fixed
        if lower >= limit:
            return None
        if not lower:
            return fixed
        key = tuple(sorted(active.items()))
        if key in self.memo:
            cost = self.memo[key]
            return fixed + cost if cost < limit else None

        # Once a variable is fixed, propagation has already applied all its
        # restrictions. Solve disconnected remaining groups independently.
        groups = []
        unseen = set(active)
        while unseen:
            stack = [unseen.pop()]
            group = {}
            while stack:
                i = stack.pop()
                group[i] = active[i]
                for j, bad in self.edges[i].items():
                    if j in unseen and any(bad[v] & active[j] for v in bits(active[i])):
                        unseen.remove(j)
                        stack.append(j)
            if any(not m & 1 for m in group.values()):
                groups.append(group)

        if len(groups) > 1 or len(groups[0]) < len(active):
            best = 0
            for group in groups:
                cost = self.search(group, set(), limit - best, first)
                if cost is None:
                    return None
                best += cost
        else:
            i = min((i for i in active if not active[i] & 1),
                    key=lambda i: (active[i].bit_count(), -len(self.edges[i]), i))
            best = None
            for v in self.order[i]:
                if not active[i] & (1 << v):
                    continue
                branch = active.copy()
                branch[i] = 1 << v
                cost = self.search(branch, {i}, limit, first)
                if cost is not None:
                    best = limit = cost
                    if first or cost == lower:
                        break
            if best is None:
                return None
        if not first:
            self.memo[key] = best
        return fixed + best

    def solve(self, subset, first=False):
        domains = dict(enumerate(self.domains))
        for k in bits(subset):
            i, allowed = self.requests[k]
            if i is None:
                if not allowed:
                    return None
            else:
                domains[i] &= allowed
                if not domains[i]:
                    return None
        return self.search(domains, set(domains), sum(map(max, self.costs)) + 1, first)

    def core(self, full):
        best = list(bits(full))
        feasible = {full: False}

        def possible(mask):
            if mask not in feasible:
                feasible[mask] = self.solve(mask, first=True) is not None
            return feasible[mask]

        def visit(mask, required):
            nonlocal best
            if required.bit_count() > len(best) or possible(mask):
                return
            core = mask
            for k in reversed(list(bits(mask))):
                if not possible(core ^ (1 << k)):
                    core ^= 1 << k
            candidate = list(bits(core))
            if (len(candidate), candidate) < (len(best), best):
                best = candidate
            # Every other minimal core omits a member of this one. Partition
            # those subsets by the first omitted member to avoid repeats.
            for k in bits(core & ~required):
                visit(mask ^ (1 << k), required)
                required |= 1 << k

        visit(full, 0)
        return best

    def answer(self):
        full = (1 << len(self.requests)) - 1
        cost = self.solve(full)
        if cost is None:
            return {'core': self.core(full)}
        score, digits = divmod(cost, self.unit)
        score, size = divmod(score, len(self.names) + 1)
        changed, lag = divmod(score, self.lag_base)
        plan = {}
        for i in reversed(range(len(self.names))):
            digits, v = divmod(digits, 9)
            if v:
                plan[self.names[i]] = self.releases[i][v - 1]['version']
        return {'plan': plan, 'score': [changed, lag, size]}


if __name__ == '__main__':
    jobs = json.load(sys.stdin)
    json.dump([[Resolver(job['index'], q).answer() for q in job['queries']]
               for job in jobs], sys.stdout)
