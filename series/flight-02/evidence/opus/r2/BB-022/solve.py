"""Dependency resolver behind the package manager's install command.

Every package is a variable whose value 0 means absent and value j its j-th
newest release. Requirements and conflicts are pairwise constraints between
such variables. A cheapest consistent assignment never selects a package that
is not reachable from an install request, since leaving it out costs less, so
reachability needs no constraint of its own."""

import json
import sys
from itertools import combinations
from operator import add


def parse(version):
    return tuple(int(part) for part in version.split("."))


def holds(version, comparator):
    text = comparator.lstrip("<>=!^")
    op, bound = comparator[:-len(text)], parse(text)
    if op == "^":
        return bound <= version < (bound[0] + 1, 0, 0)
    if op == "=":
        return version == bound
    if op == "!=":
        return version != bound
    if op == "<":
        return version < bound
    if op == "<=":
        return version <= bound
    if op == ">":
        return version > bound
    return version >= bound


def bits(mask):
    while mask:
        low = mask & -mask
        yield low.bit_length() - 1
        mask ^= low


class Context:
    """Constraint tables of one index under one set of overrides."""

    def __init__(self, adj, bad):
        self.adj = adj
        self.bad = bad
        self.base = {}
        self.memo = {}


class Job:
    """An index, prepared once for all of its queries."""

    def __init__(self, index):
        self.names = names = sorted(index)
        self.ids = ids = {name: i for i, name in enumerate(names)}
        self.n = n = len(names)
        self.releases = [sorted(index[name], key=lambda r: parse(r["version"]), reverse=True)
                         for name in names]
        self.parsed = [[parse(r["version"]) for r in group] for group in self.releases]
        self.full = [(1 << len(group) + 1) - 1 for group in self.releases]
        self.masks = {}
        self.missing = [0] * n
        self.own = [[] for _ in range(n)]
        self.targets = [[()] for _ in range(n)]
        self.yanked = []
        self.requires, self.conflicts = {}, {}
        pairs = set()
        for p, group in enumerate(self.releases):
            for j, release in enumerate(group, 1):
                targets = []
                for name, spec in release["requires"].items():
                    q = ids.get(name)
                    if q is None:
                        self.missing[p] |= 1 << j
                    elif q == p:
                        self.own[p].append((j, spec))
                    else:
                        self.requires.setdefault((p, q), []).append((j, spec))
                        targets.append(q)
                        pairs.add((min(p, q), max(p, q)))
                self.targets[p].append(tuple(targets))
                for name, spec in release["conflicts"].items():
                    q = ids.get(name)
                    if q is not None and q != p:
                        mask = self.mask(q, spec)
                        if mask:
                            self.conflicts.setdefault((p, q), []).append((j, mask))
                            pairs.add((min(p, q), max(p, q)))
            self.yanked.append([(1 << j, r["version"]) for j, r in enumerate(group, 1)
                                if r.get("yanked")])
        self.pairs = sorted(pairs)
        self.edges = {}
        self.contexts = {}

        # A plan's cost packs changed, lag, size and the tie-break digits of
        # all packages into one integer, so costs add and never tie.
        width = max(map(len, self.releases), default=0).bit_length()
        self.width = width
        self.size_at = width * n
        self.lag_at = self.size_at + 16
        self.changed_at = self.lag_at + 24
        self.costs, self.orders = [], []
        for p, group in enumerate(self.releases):
            cost, newer = [0], 0
            for j, release in enumerate(group, 1):
                cost.append((newer << self.lag_at) + (1 << self.size_at)
                            + (j << width * (n - 1 - p)))
                newer += not release.get("yanked")
            self.costs.append(cost)
            self.orders.append(sorted(range(len(cost)), key=cost.__getitem__))

    def mask(self, p, spec):
        """Releases of a package in a range, as a bit mask of values."""
        found = self.masks.get((p, spec))
        if found is None:
            if spec == "*":
                found = self.full[p] & ~1
            else:
                options = [option.split() for option in spec.split(" || ")]
                found = 0
                for j, version in enumerate(self.parsed[p], 1):
                    if any(all(holds(version, item) for item in option) for option in options):
                        found |= 1 << j
            self.masks[p, spec] = found
        return found

    def edge(self, p, q, over_p, over_q):
        """Compatible values between two packages, seen from either side, as
        (other package, masks by value, union cache, intersection cache)."""
        key = p, q, over_p, over_q
        if key in self.edges:
            return self.edges[key]
        full = self.full[q]
        rows = [full] * (len(self.releases[p]) + 1)
        for j, spec in self.requires.get((p, q), ()):
            rows[j] &= self.mask(q, spec if over_q is None else over_q)
        for j, mask in self.conflicts.get((p, q), ()):
            rows[j] &= ~mask
        for i, spec in self.requires.get((q, p), ()):
            mask = self.mask(p, spec if over_p is None else over_p)
            for j in range(len(rows)):
                if not mask >> j & 1:
                    rows[j] &= ~(1 << i)
        for i, mask in self.conflicts.get((q, p), ()):
            for j in bits(mask):
                rows[j] &= ~(1 << i)
        result = None
        if any(row != full for row in rows):
            back = [sum(1 << j for j, row in enumerate(rows) if row >> i & 1)
                    for i in range(len(self.releases[q]) + 1)]
            result = (q, rows, {}, {}), (p, back, {}, {})
        self.edges[key] = result
        return result

    def context(self, overrides):
        over = [overrides.get(name) for name in self.names]
        key = tuple(over)
        found = self.contexts.get(key)
        if found is None:
            adj = [[] for _ in range(self.n)]
            for p, q in self.pairs:
                edge = self.edge(p, q, over[p], over[q])
                if edge:
                    adj[p].append(edge[0])
                    adj[q].append(edge[1])
            bad = list(self.missing)
            for p, own in enumerate(self.own):
                for j, spec in own:
                    if not self.mask(p, spec if over[p] is None else over[p]) >> j & 1:
                        bad[p] |= 1 << j
            found = self.contexts[key] = Context(adj, bad)
        return found


def propagate(adj, dom, queue):
    """Make domains arc consistent. Return False if one empties."""
    while queue:
        p = queue.pop()
        dp = dom[p]
        for q, rows, unions, _ in adj[p]:
            support = unions.get(dp)
            if support is None:
                support = 0
                for j in bits(dp):
                    support |= rows[j]
                unions[dp] = support
            old = dom[q]
            new = old & support
            if new != old:
                if not new:
                    return False
                dom[q] = new
                queue.append(q)
    return True


def binding(edge, dp, dq):
    """Whether some pair of values left in the two domains is incompatible."""
    common = edge[3].get(dp)
    if common is None:
        common = -1
        for j in bits(dp):
            common &= edge[1][j]
        edge[3][dp] = common
    return dq & ~common


class Solver:
    def __init__(self, job, query):
        self.job = job
        locked = query["locked"]
        self.ctx = ctx = job.context(query["overrides"])
        self.adj = ctx.adj
        dom = []
        for p, name in enumerate(job.names):
            allowed = job.full[p] & ~ctx.bad[p]
            for bit, version in job.yanked[p]:
                if locked.get(name) != version:
                    allowed &= ~bit
            dom.append(allowed)
        key = tuple(dom)
        if key not in ctx.base:
            propagate(self.adj, dom, list(range(job.n)))
            ctx.base[key] = dom
        self.base = ctx.base[key]

        self.costs, self.orders = list(job.costs), list(job.orders)
        for name, version in locked.items():
            p = job.ids.get(name)
            if p is None:
                continue
            cost = list(job.costs[p])
            for j, release in enumerate(job.releases[p], 1):
                if release["version"] != version:
                    cost[j] += 1 << job.changed_at
            self.costs[p] = cost
            self.orders[p] = sorted(range(len(cost)), key=cost.__getitem__)

        # Each request narrows one package to a mask of values. Unknown
        # packages use -1 with a mask telling whether the request can hold.
        self.requests = []
        for request in query["requests"]:
            name, spec = request["name"], request["range"]
            p = job.ids.get(name)
            install = request["op"] == "install"
            if p is None:
                self.requests.append((-1, 0 if install else 1))
            elif install:
                self.requests.append((p, job.mask(p, query["overrides"].get(name, spec))))
            else:
                self.requests.append((p, job.full[p] & ~job.mask(p, spec)))

    # Feasibility

    def restrict(self, dom, items):
        """Domains narrowed by the given requests, or None if one empties."""
        dom = dom[:]
        queue = []
        for i in items:
            p, mask = self.requests[i]
            if p < 0:
                if not mask:
                    return None
                continue
            new = dom[p] & mask
            if not new:
                return None
            if new != dom[p]:
                dom[p] = new
                queue.append(p)
        return dom if propagate(self.adj, dom, queue) else None

    def satisfiable(self, dom):
        """Return a model of consistent domains, or None. Once every needed
        package is fixed, the remaining ones can all stay absent."""
        model = self.dive(dom)
        if model is None:
            found = self.search(dom, range(self.job.n))
            if found is None:
                return None
            model = [1] * self.job.n
            for p, bit in found.items():
                model[p] = bit
        return model

    def dive(self, dom):
        """Look for a model greedily, giving up at the first dead end."""
        adj, orders = self.adj, self.orders
        again = True
        while again:
            again = False
            for p in range(len(dom)):
                dp = dom[p]
                if dp & 1 or not dp & dp - 1:
                    continue
                again = True
                for j in orders[p]:
                    if dp >> j & 1:
                        trial = dom[:]
                        trial[p] = 1 << j
                        if propagate(adj, trial, [p]):
                            dom = trial
                            break
                else:
                    return None
        return [1 if dp & 1 else dp for dp in dom]

    def linked(self, dom, start, seen):
        """Undecided packages connected to start by constraints that still bind."""
        seen.add(start)
        group = [start]
        for p in group:
            dp = dom[p]
            for edge in self.adj[p]:
                q = edge[0]
                dq = dom[q]
                if q not in seen and dq & dq - 1 and binding(edge, dp, dq):
                    seen.add(q)
                    group.append(q)
        return group

    def search(self, dom, variables):
        """Complete search, treating unconnected groups independently."""
        adj, memo = self.adj, self.ctx.memo
        found = {}
        needed = []
        for p in variables:
            dp = dom[p]
            if not dp & 1:
                if dp & dp - 1:
                    needed.append(p)
                else:
                    found[p] = dp
        seen = set()
        groups = [sorted(self.linked(dom, p, seen)) for p in needed if p not in seen]
        groups.sort(key=len)
        for group in groups:
            key = tuple(group), tuple([dom[p] for p in group])
            if key in memo:
                result = memo[key]
            else:
                result = None
                p = min((p for p in group if not dom[p] & 1),
                        key=lambda p: (dom[p].bit_count(), -len(adj[p]), p))
                for j in self.orders[p]:
                    if dom[p] >> j & 1:
                        trial = dom[:]
                        trial[p] = 1 << j
                        if propagate(adj, trial, [p]):
                            result = self.search(trial, group)
                            if result is not None:
                                break
                memo[key] = result
            if result is None:
                return None
            found.update(result)
        return found

    # Smallest core

    def core(self):
        """A smallest core never spans independent parts of the index, so
        search the requests of each part alone and keep the best."""
        parts = {}
        label = {}
        seen = set()
        for i, (p, mask) in enumerate(self.requests):
            if p < 0:
                if not mask:
                    parts[~i] = [i]
                continue
            if p not in label:
                for q in self.linked(self.base, p, seen):
                    label[q] = p
            parts.setdefault(label[p], []).append(i)
        best = None
        for items in parts.values():
            found = self.smallest(items, min(len(best or items), len(items)))
            if found and (best is None or (len(found), found) < (len(best), best)):
                best = found
        return best

    def smallest(self, items, limit):
        """Walk subsets by size, then lexicographically, skipping the subsets
        of request sets already known to be satisfiable."""
        dom = self.restrict(self.base, items)
        if dom and self.satisfiable(dom):
            return None
        good = []
        for size in range(1, limit + 1):
            for subset in combinations(items, size):
                mask = 0
                for i in subset:
                    mask |= 1 << i
                for known in good:
                    if not mask & ~known:
                        break
                else:
                    dom = self.restrict(self.base, subset)
                    model = self.satisfiable(dom) if dom else None
                    if model is None:
                        return list(subset)
                    good.append(self.grow(items, dom, model, mask))
        return None

    def grow(self, items, dom, model, mask):
        """Extend a satisfiable request set as far as greedy models allow."""
        for i in items:
            if not mask >> i & 1:
                p, allowed = self.requests[i]
                if dom[p] & allowed:
                    trial = self.restrict(dom, (i,))
                    if trial:
                        found = model if model[p] & allowed else self.dive(trial)
                        if found:
                            dom, model = trial, found
                            mask |= 1 << i
        return mask

    # Optimisation

    def answer(self):
        dom = self.restrict(self.base, range(len(self.requests)))
        model = self.satisfiable(dom) if dom is not None else None
        if model is None:
            return {"core": self.core()}
        job = self.job
        total = self.optimum(dom, model)
        plan = {}
        for p, name in enumerate(job.names):
            j = total >> job.width * (job.n - 1 - p) & (1 << job.width) - 1
            if j:
                plan[name] = job.releases[p][j - 1]["version"]
        return {"plan": plan, "score": [total >> job.changed_at,
                                        total >> job.lag_at & (1 << 24) - 1,
                                        total >> job.size_at & (1 << 16) - 1]}

    def optimum(self, dom, model):
        """Cost of the best plan, which also spells out the plan itself."""
        job, adj, costs, orders = self.job, self.adj, self.costs, self.orders
        n = job.n
        upper = sum(costs[p][bit.bit_length() - 1] for p, bit in enumerate(model))
        reached = [not dp & 1 for dp in dom]
        stack = [p for p in range(n) if reached[p]]
        while stack:
            p = stack.pop()
            for j in bits(dom[p]):
                for q in job.targets[p][j]:
                    if not reached[q]:
                        reached[q] = True
                        stack.append(q)
        dom = [dp if reached[p] else 1 for p, dp in enumerate(dom)]
        lower = sum(costs[p][next(j for j in orders[p] if dp >> j & 1)]
                    for p, dp in enumerate(dom))
        if lower == upper:
            return upper
        self.dominate(dom)
        const = 0
        values = {}
        unary, binary = {}, {}
        for p, dp in enumerate(dom):
            if dp & dp - 1:
                values[p] = list(bits(dp))
                unary[p] = [costs[p][j] for j in values[p]]
                binary[p] = {}
            else:
                const += costs[p][dp.bit_length() - 1]
        minimiser = Minimiser(job.lag_at, job.changed_at)
        inf = minimiser.inf
        for p in values:
            for edge in adj[p]:
                q, rows = edge[:2]
                if q in values and binding(edge, dom[p], dom[q]):
                    binary[p][q] = [[0 if rows[j] >> i & 1 else inf for i in values[q]]
                                    for j in values[p]]
        return const + minimiser.solve(unary, binary, upper + 1 - const)

    def dominate(self, dom):
        """Drop values that a cheaper value of the package can always replace."""
        adj, orders = self.adj, self.orders
        todo = {p for p, dp in enumerate(dom) if dp & dp - 1}
        while todo:
            p = todo.pop()
            dp = dom[p]
            if not dp & dp - 1:
                continue
            near = [(rows, dom[q]) for q, rows, _, _ in adj[p] if dom[q] & dom[q] - 1]
            kept, keep = [], 0
            for j in orders[p]:
                if dp >> j & 1:
                    allowed = [rows[j] & dq for rows, dq in near]
                    for other in kept:
                        if all(not a & ~b for a, b in zip(allowed, other)):
                            break
                    else:
                        kept.append(allowed)
                        keep |= 1 << j
            if keep != dp:
                before = dom[:]
                dom[p] = keep
                propagate(adj, dom, [p])
                for q, old in enumerate(before):
                    if dom[q] != old:
                        todo.add(q)
                        todo.update(edge[0] for edge in adj[q])


class Minimiser:
    """Exact minimum of a sum of unary and binary cost tables.

    Variables with at most two neighbours are eliminated. What remains is
    split into independent components, each eliminated outright when that is
    cheap and branched on otherwise, with results remembered. Methods taking
    `upper` return the minimum if it is below upper, else a lower bound that
    is at least upper."""

    effort = 1000

    def __init__(self, lag_at, changed_at):
        self.inf = 1 << changed_at + 24
        self.gaps = [1 << lag_at, 4 << lag_at, 16 << lag_at, 64 << lag_at,
                     1 << changed_at, 4 << changed_at, 16 << changed_at]
        self.memo = {}

    def project(self, unary, binary, x, y):
        """Move what an edge costs in any case into the unary tables."""
        inf = self.inf
        rows = binary[x][y]
        low = list(map(min, rows))
        if any(low):
            unary[x] = list(map(add, unary[x], low))
            rows = [[v - m if v < inf else inf for v in row] if m else row
                    for m, row in zip(low, rows)]
        cols = list(zip(*rows))
        low = list(map(min, cols))
        if any(low):
            unary[y] = list(map(add, unary[y], low))
            cols = [tuple([v - m if v < inf else inf for v in col]) if m else col
                    for m, col in zip(low, cols)]
            rows = list(zip(*cols))
        if any(map(any, rows)):
            binary[x][y] = rows
            binary[y][x] = cols
        else:
            del binary[x][y], binary[y][x]

    def settle(self, unary, binary, todo):
        """Reduce in place. Return the cost split off, or None if infeasible."""
        inf = self.inf
        const = 0
        while todo:
            x = todo.pop()
            own = unary.get(x)
            if own is None:
                continue
            near = binary[x]
            if max(own) >= inf:
                keep = [i for i, v in enumerate(own) if v < inf]
                if not keep:
                    return None
                unary[x] = [own[i] for i in keep]
                for y in near:
                    near[y] = [near[y][i] for i in keep]
                    binary[y][x] = [[row[i] for i in keep] for row in binary[y][x]]
                todo.add(x)
                for y in list(near):
                    self.project(unary, binary, x, y)
                    todo.add(y)
                continue
            if len(near) > 2:
                continue
            if not near:
                const += min(own)
            elif len(near) == 1:
                y, = near
                unary[y] = [v + min(map(add, own, row))
                            for v, row in zip(unary[y], binary[y].pop(x))]
                todo.add(y)
            else:
                y, z = near
                rows, others = binary[y].pop(x), binary[z].pop(x)
                table = []
                for row in rows:
                    part = list(map(add, own, row))
                    table.append([min(inf, min(map(add, part, other))) for other in others])
                old = binary[y].get(z)
                if old:
                    table = [[min(inf, a + b) for a, b in zip(r, s)] for r, s in zip(table, old)]
                binary[y][z] = table
                binary[z][y] = None
                self.project(unary, binary, y, z)
                todo.add(y)
                todo.add(z)
            del unary[x], binary[x]
        return const

    def relax(self, unary, binary):
        """Lower bound: when stuck, forget all but two edges of a variable."""
        unary = dict(unary)
        binary = {x: dict(near) for x, near in binary.items()}
        total, todo = 0, set()
        while True:
            const = self.settle(unary, binary, todo)
            if const is None:
                return self.inf
            total += const
            if not unary:
                return total
            x = min(unary, key=lambda v: (len(binary[v]), v))
            own, near = unary[x], binary[x]
            ranked = sorted(near, key=lambda y: (-sum(
                [min(map(add, own, row)) for row in binary[y][x]]), y))
            for y in ranked[2:]:
                del near[y], binary[y][x]
                todo.add(y)
            todo.add(x)

    def solve(self, unary, binary, upper):
        const = self.settle(unary, binary, set(unary))
        if const is None:
            return self.inf
        return self.finish(unary, binary, const, upper, self.deepen)

    def finish(self, unary, binary, const, upper, method):
        """Minimise a settled problem, using up its tables."""
        inf = self.inf
        pruned = False
        while unary:
            for x, own in unary.items():
                low = min(own)
                if low:
                    const += low
                    unary[x] = [v - low for v in own]
            if const >= upper:
                return upper if pruned else const
            limit = upper - const
            todo = set()
            for x, own in unary.items():
                if max(own) >= limit:
                    unary[x] = [v if v < limit else inf for v in own]
                    todo.add(x)
            if not todo:
                break
            pruned = True
            more = self.settle(unary, binary, todo)
            if more is None:
                return upper
            const += more
        seen, groups = set(), []
        for start in sorted(unary):
            if start not in seen:
                seen.add(start)
                group = [start]
                for x in group:
                    for y in binary[x]:
                        if y not in seen:
                            seen.add(y)
                            group.append(y)
                groups.append(sorted(group))
        groups.sort(key=len)
        for group in groups:
            const += method(group, unary, binary, upper - const)
            if const >= upper:
                break
        return min(const, upper) if pruned else const

    def deepen(self, group, unary, binary, upper):
        """Raise the limit step by step, which keeps searches near the bound."""
        low = self.component(group, unary, binary, min(upper, 1))
        if low < 1 or low >= upper:
            return low
        for gap in self.gaps + [upper]:
            limit = min(upper, low + gap)
            cost = self.finish({x: unary[x] for x in group},
                               {x: dict(binary[x]) for x in group}, 0, limit, self.component)
            if cost < limit or limit == upper:
                return cost
            low = max(low, cost)
        return low

    def component(self, group, unary, binary, upper):
        key = tuple([(x, tuple(unary[x]),
                      tuple([(y, tuple(map(tuple, binary[x][y])))
                             for y in sorted(binary[x]) if y > x]))
                     for x in group])
        known = self.memo.get(key)
        if known:
            if known[1] or known[0] >= upper:
                return known[0]
        else:
            low = self.relax({x: unary[x] for x in group}, {x: binary[x] for x in group})
            known = self.memo[key] = low, False
            if low >= upper:
                return low
        order = self.plan(group, unary, binary)
        if order:
            best = self.eliminate(order, unary, binary, upper)
        else:
            best = self.branch(group, unary, binary, upper)
        self.memo[key] = known = max(best, known[0]), best < upper
        return known[0]

    def plan(self, group, unary, binary):
        """Order for eliminating the whole component, or None if too costly."""
        size = {x: len(unary[x]) for x in group}
        near = {x: set(binary[x]) for x in group}
        budget = self.effort * len(group)
        order = []

        def weight(x):
            total = 1
            for y in near[x]:
                total *= size[y]
            return total

        weights = {x: weight(x) for x in group}
        while weights:
            x = min(weights, key=lambda v: (weights[v], v))
            budget -= weights.pop(x)
            if budget < 0:
                return None
            around = near.pop(x)
            order.append((x, sorted(around)))
            for y in around:
                near[y] |= around
                near[y] -= {x, y}
            for y in around:
                weights[y] = weight(y)
        return order

    def eliminate(self, order, unary, binary, upper):
        inf = self.inf
        const = 0
        position = {x: i for i, (x, _) in enumerate(order)}
        # Tables wait at their first variable to go, as (other variables,
        # {their values: costs per value of that variable}).
        waiting = {x: [] for x, _ in order}
        for x, _ in order:
            for y in binary[x]:
                if position[y] > position[x]:
                    waiting[x].append(((y,), {(j,): row for j, row in enumerate(binary[y][x])}))
        for x, scope in order:
            own = unary[x]
            place = {y: i for i, y in enumerate(scope)}
            due = [[] for _ in scope]
            for others, table in waiting.pop(x):
                if others:
                    spots = [place[y] for y in others]
                    due[max(spots)].append((spots, table))
                else:
                    own = list(map(add, own, table[()]))
            limit = upper - const
            if min(own) >= limit:
                return upper
            states = [((), own)]
            for y, tables in zip(scope, due):
                grown = []
                for chosen, costs in states:
                    for j in range(len(unary[y])):
                        picked = chosen + (j,)
                        total = costs
                        for spots, table in tables:
                            row = table.get(tuple([picked[i] for i in spots]))
                            if row is None:
                                break
                            total = list(map(add, total, row))
                        else:
                            if min(total) < limit:
                                grown.append((picked, total))
                states = grown
            if not states:
                return upper
            low = min([min(costs) for _, costs in states])
            const += low
            if scope:
                first = min(scope, key=position.__getitem__)
                at = place[first]
                blank = [inf] * len(unary[first])
                table = {}
                for picked, costs in states:
                    rest = picked[:at] + picked[at + 1:]
                    row = table.get(rest)
                    if row is None:
                        row = table[rest] = blank[:]
                    row[picked[at]] = min(costs) - low
                waiting[first].append((scope[:at] + scope[at + 1:], table))
        return const

    def branch(self, group, unary, binary, upper):
        x = min(group, key=lambda v: (-len(binary[v]) / len(unary[v]), v))
        children = []
        for i, cost in enumerate(unary[x]):
            sub = {y: unary[y] for y in group if y != x}
            for y, rows in binary[x].items():
                sub[y] = list(map(add, sub[y], rows[i]))
            links = {y: {z: t for z, t in binary[y].items() if z != x} for y in sub}
            const = self.settle(sub, links, set(binary[x]))
            if const is not None:
                children.append((cost + const + sum(map(min, sub.values())),
                                 i, cost + const, sub, links))
        children.sort(key=lambda child: child[:2])
        best = upper
        for low, _, const, sub, links in children:
            if low >= best:
                break
            best = min(best, self.finish(sub, links, const, best, self.component))
        return best


def run(job):
    prepared = Job(job["index"])
    return [Solver(prepared, query).answer() for query in job["queries"]]


def main():
    sys.setrecursionlimit(10000)
    json.dump([run(job) for job in json.load(sys.stdin)], sys.stdout)


if __name__ == "__main__":
    main()
