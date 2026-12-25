"""Dependency resolver behind the package manager's install command.

Each query is a binary constraint problem over packages: a package is either
absent or at one release, requirements and conflicts relate pairs of packages,
and the objective is additive.  The solver keeps domains arc consistent,
splits the open part into independent components and memoises each component.
Sparse components are bounded and guided by a spanning-forest relaxation,
dense ones by plain branch and bound.
"""

import json
import operator
import sys
from itertools import combinations
from operator import itemgetter

OPS = {
    "=": operator.eq, "==": operator.eq, "!=": operator.ne, "<": operator.lt,
    "<=": operator.le, ">": operator.gt, ">=": operator.ge,
}
BY_COST = itemgetter(1)
SPARSE = 12  # average neighbour count up to which the forest relaxation is used


def parse(version):
    return tuple(int(part) for part in version.split("."))


def holds(version, comparator):
    if comparator == "*":
        return True
    text = comparator.lstrip("<>=!^")
    op, bound = comparator[:len(comparator) - len(text)], parse(text)
    if op == "^":
        return bound <= version < (bound[0] + 1, 0, 0)
    return OPS[op or "="](version, bound)


def compile_range(spec):
    """Predicate over parsed versions, or None when everything matches."""
    if spec.strip() == "*":
        return None
    options = [option.split() for option in spec.split("||")]
    return lambda version: any(all(holds(version, item) for item in option)
                               for option in options)


class Tables:
    """Pair tables for one set of overrides, with the solvers built on them."""

    __slots__ = ("usable", "entries", "nb", "tadj", "feas", "opt", "base")


class Solver:
    """Exact minimiser for one set of pair tables and one cost table.

    A domain is a bit mask over a package's releases, newest first, plus the
    ABS bit while the package may still be absent.
    """

    def __init__(self, job, tables, cost, order):
        self.nb = tables.nb
        self.tadj = tables.tadj
        self.deg = job.deg
        self.reqt = job.reqt
        self.tg = job.tg
        self.A = job.A
        self.ABS = job.ABS
        self.dead = job.INF
        self.cost = cost
        self.order = order
        self.mc = [{} for _ in range(job.n)]
        self.memo = {}

    def propagate(self, D, queue):
        """Arc consistency from the queued packages; False on a wipe-out."""
        nb = self.nb
        while queue:
            p = queue.pop()
            dp = D[p]
            for q, table, cache, _ in nb[p]:
                allowed = cache.get(dp)
                if allowed is None:
                    allowed = 0
                    m = dp
                    while m:
                        low = m & -m
                        allowed |= table[low.bit_length() - 1]
                        m ^= low
                    cache[dp] = allowed
                dq = D[q]
                nq = dq & allowed
                if nq != dq:
                    if not nq:
                        return False
                    D[q] = nq
                    queue.append(q)
        return True

    def mincost(self, p, d):
        cache = self.mc[p]
        c = cache.get(d)
        if c is None:
            cost = self.cost[p]
            c = None
            m = d
            while m:
                low = m & -m
                x = cost[low.bit_length() - 1]
                if c is None or x < c:
                    c = x
                m ^= low
            cache[d] = c
        return c

    def targets(self, p, d):
        """Packages required by some release of p that is still in d."""
        cache = self.tg[p]
        t = cache.get(d)
        if t is None:
            found = set()
            reqt = self.reqt[p]
            for a in range(len(reqt)):
                if d >> a & 1:
                    found.update(reqt[a])
            t = cache[d] = tuple(found)
        return t

    def settle(self, D):
        """Mark packages nothing can require as absent."""
        ABS = self.ABS
        stack = [v for v, d in enumerate(D) if d < ABS and d & (d - 1)]
        seen = set(stack)
        while stack:
            p = stack.pop()
            for q in self.targets(p, D[p]):
                if q not in seen and D[q] > ABS:
                    seen.add(q)
                    stack.append(q)
        for v, d in enumerate(D):
            if d > ABS and v not in seen:
                D[v] = ABS

    def split(self, C, D):
        """Cost and picks of settled packages, plus the open components."""
        ABS = self.ABS
        cost = self.cost
        fixed = 0
        plan = []
        U = []
        for v in C:
            d = D[v]
            if d < ABS:
                if d & (d - 1):
                    U.append(v)
                else:
                    a = d.bit_length() - 1
                    fixed += cost[v][a]
                    plan.append((v, a))
        if not U:
            return fixed, plan, ()
        seen = set(U)
        stack = list(U)
        while stack:
            p = stack.pop()
            for q in self.targets(p, D[p]):
                if q not in seen and D[q] > ABS:
                    seen.add(q)
                    stack.append(q)
        if len(U) == 1:
            return fixed, plan, (tuple(sorted(seen)),)
        comps = []
        nb = self.nb
        while seen:
            s = seen.pop()
            comp = [s]
            stack = [s]
            while stack and seen:
                x = stack.pop()
                dx = D[x]
                for y, table, _, cache in nb[x]:
                    if y in seen:
                        common = cache.get(dx)
                        if common is None:
                            common = -1
                            m = dx
                            while m:
                                low = m & -m
                                common &= table[low.bit_length() - 1]
                                m ^= low
                            cache[dx] = common
                        if D[y] & ~common:
                            seen.discard(y)
                            comp.append(y)
                            stack.append(y)
            comp.sort()
            comps.append(tuple(comp))
        comps.sort()
        return fixed, plan, comps

    def bound(self, c, D):
        ABS = self.ABS
        mc = self.mc
        lb = 0
        for v in c:
            d = D[v]
            if d < ABS:
                x = mc[v].get(d)
                lb += self.mincost(v, d) if x is None else x
        return lb

    def solve_set(self, C, D, ub):
        """Minimum over the packages in C, or None when it is not below ub."""
        if self.bound(C, D) >= ub:
            return None
        fixed, plan, comps = self.split(C, D)
        if not comps:
            return fixed, plan
        if len(comps) == 1:
            r = self.solve_comp(comps[0], D, ub - fixed)
            if r is None:
                return None
            plan.extend(r[1])
            return fixed + r[0], plan
        lbs = [self.bound(c, D) for c in comps]
        acc = fixed + sum(lbs)
        for c, lb in zip(comps, lbs):
            r = self.solve_comp(c, D, ub - acc + lb)
            if r is None:
                return None
            acc += r[0] - lb
            plan.extend(r[1])
        return acc, plan

    def relax(self, c, cset, D, root):
        """Optimum of c when only its spanning-forest constraints are kept."""
        tadj = self.tadj
        cost = self.cost
        par = {}
        order = []
        for s in (c if root is None else (root,) + c):
            if s in par:
                continue
            par[s] = None
            stack = [s]
            while stack:
                x = stack.pop()
                order.append(x)
                for y, table in tadj[x]:
                    if y in cset and y not in par:
                        par[y] = (x, table)
                        stack.append(y)
        h = {}
        for x in c:
            row = cost[x]
            m = D[x]
            hx = {}
            while m:
                low = m & -m
                a = low.bit_length() - 1
                hx[a] = row[a]
                m ^= low
            h[x] = hx
        choice = {}
        dead = self.dead
        for y in reversed(order):
            link = par[y]
            if link is None:
                continue
            x, table = link
            items = sorted(h[y].items(), key=BY_COST)
            hx = h[x]
            pick = {}
            for b in hx:
                allowed = table[b]
                for a, val in items:
                    if allowed >> a & 1:
                        hx[b] += val
                        pick[b] = a
                        break
                else:
                    hx[b] += dead
                    pick[b] = items[0][0]
            choice[y] = pick
        total = 0
        assign = {}
        for x in order:
            link = par[x]
            if link is None:
                hx = h[x]
                a = min(hx, key=hx.get)
                total += hx[a]
            else:
                a = choice[x][assign[link[0]]]
            assign[x] = a
        return total, assign, h

    def solve_comp(self, c, D, ub):
        """Exact optimum of one component, or None when it is not below ub."""
        key = (c, tuple(map(D.__getitem__, c)))
        memo = self.memo
        e = memo.get(key)
        if e is not None:
            if e[1] is not None:
                return e if e[0] < ub else None
            if e[0] >= ub:
                return None
        ABS = self.ABS
        deg = self.deg
        lb = 0
        bv = -1
        bk = None
        load = 0
        for v in c:
            d = D[v]
            load += deg[v]
            if d < ABS:
                lb += self.mincost(v, d)
                if d & (d - 1):
                    k = (d.bit_count(), -deg[v])
                    if bk is None or k < bk:
                        bk = k
                        bv = v
        if lb >= ub:
            return None
        if load <= SPARSE * len(c):
            cset = set(c)
            total, assign, _ = self.relax(c, cset, D, None)
            if total >= ub:
                memo[key] = (total, None)
                return None
            clash = None
            nb = self.nb
            for x in c:
                ax = assign[x]
                for y, table, _, _ in nb[x]:
                    if y > x and y in cset and not table[ax] >> assign[y] & 1:
                        clash = (x, y)
                        break
                if clash:
                    break
            if clash is None:
                A = self.A
                best = (total, tuple((x, a) for x, a in assign.items() if a != A))
                memo[key] = best
                return best
            x, y = clash
            bv = x if D[x].bit_count() <= D[y].bit_count() else y
            cv = self.relax(c, cset, D, bv)[2][bv]
            base = total - min(cv.values())
            values = sorted(cv, key=cv.get)
        else:
            dv = D[bv]
            cv = self.cost[bv]
            base = lb - self.mincost(bv, dv)
            values = [a for a in self.order[bv] if dv >> a & 1]
        best = None
        cur = ub
        for a in values:
            if base + cv[a] >= cur:
                break
            D2 = D.copy()
            D2[bv] = 1 << a
            if not self.propagate(D2, [bv]):
                continue
            r = self.solve_set(c, D2, cur)
            if r is not None:
                best = r
                cur = r[0]
        if best is None:
            memo[key] = (ub, None)
            return None
        best = (best[0], tuple(best[1]))
        memo[key] = best
        return best


class Job:
    """One index, compiled once and shared by all of its queries."""

    def __init__(self, index):
        names = sorted(index)
        self.names = names
        self.idx = {name: i for i, name in enumerate(names)}
        self.n = n = len(names)
        rels = [sorted(index[name], key=lambda r: parse(r["version"]), reverse=True)
                for name in names]
        self.A = A = max([8] + [len(rs) for rs in rels])
        self.ABS = 1 << A
        self.parsed = [[parse(r["version"]) for r in rs] for rs in rels]
        self.vstr = [[r["version"] for r in rs] for rs in rels]
        self.vpos = [{r["version"]: j for j, r in enumerate(rs)} for rs in rels]
        self.full = [(1 << len(rs)) - 1 for rs in rels]
        self.live = []
        self.lag = []
        for rs in rels:
            live = newer = 0
            lag = []
            for j, r in enumerate(rs):
                lag.append(newer)
                if not r.get("yanked"):
                    live |= 1 << j
                    newer += 1
            self.live.append(live)
            self.lag.append(lag)
        self.match_cache = {}
        self.req = []
        self.selfreq = []
        self.broken = []
        self.reqt = []
        self.reqpairs = set()
        self.conf = conf = {}
        adj = [set() for _ in names]
        for p, rs in enumerate(rels):
            reqs, selfs, targets = [], [], []
            broken = 0
            for j, r in enumerate(rs):
                wants = {}
                own = None
                for qname, spec in (r.get("requires") or {}).items():
                    q = self.idx.get(qname)
                    if q is None:
                        broken |= 1 << j
                    elif q == p:
                        own = spec
                    else:
                        wants[q] = spec
                        adj[p].add(q)
                        adj[q].add(p)
                        self.reqpairs.add((p, q))
                reqs.append(wants)
                selfs.append(own)
                targets.append(tuple(wants))
                for qname, spec in (r.get("conflicts") or {}).items():
                    q = self.idx.get(qname)
                    if q is None or q == p:
                        continue
                    m = self.match(q, spec)
                    if not m:
                        continue
                    conf.setdefault((p, q), [0] * A)[j] |= m
                    back = conf.setdefault((q, p), [0] * A)
                    while m:
                        low = m & -m
                        back[low.bit_length() - 1] |= 1 << j
                        m ^= low
                    adj[p].add(q)
                    adj[q].add(p)
            self.req.append(reqs)
            self.selfreq.append(selfs)
            self.broken.append(broken)
            self.reqt.append(targets)
        self.adj = [sorted(s) for s in adj]
        self.deg = [len(s) for s in adj]
        self.tg = [{} for _ in names]
        self.allvars = tuple(range(n))
        # A plan's cost is one integer: changed, lag and size in the high
        # digits, then one tie-break digit per package in name order.
        self.digit = (A + 1).bit_length()
        self.top = self.digit * n
        self.lag_base = n * A + 1
        self.size_base = n + 1
        self.INF = 1 << (self.top + 80)
        self.table_cache = {}

    def match(self, p, spec):
        """Mask of the releases of package p inside the range."""
        key = (p, spec)
        m = self.match_cache.get(key)
        if m is None:
            test = compile_range(spec)
            if test is None:
                m = self.full[p]
            else:
                m = 0
                for j, version in enumerate(self.parsed[p]):
                    if test(version):
                        m |= 1 << j
            self.match_cache[key] = m
        return m

    def build_pair(self, p, q, ov):
        """For each value of p the compatible values of q, and the reverse."""
        A, ABS, names = self.A, self.ABS, self.names
        fullq = self.full[q] | ABS
        tpq = [0] * (A + 1)
        cpq = self.conf.get((p, q))
        reqp = self.req[p]
        size = len(reqp)
        ovq = ov.get(names[q])
        for a in range(size):
            m = fullq
            spec = reqp[a].get(q)
            if spec is not None:
                m &= self.match(q, spec if ovq is None else ovq)
            if cpq:
                m &= ~cpq[a]
            tpq[a] = m
        tpq[A] = fullq
        ovp = ov.get(names[p])
        for b, wants in enumerate(self.req[q]):
            spec = wants.get(p)
            if spec is None:
                continue
            ok = self.match(p, spec if ovp is None else ovp)
            keep = ~(1 << b)
            for a in range(size):
                if not ok >> a & 1:
                    tpq[a] &= keep
            tpq[A] &= keep
        tqp = [0] * (A + 1)
        for a in (*range(size), A):
            m = tpq[a]
            bit = 1 << a
            while m:
                low = m & -m
                tqp[low.bit_length() - 1] |= bit
                m ^= low
        return tpq, tqp

    def tables(self, overrides):
        key = tuple(sorted((k, v) for k, v in overrides.items() if k in self.idx))
        t = self.table_cache.get(key)
        if t is not None:
            return t
        ov = dict(key)
        n, A, ABS = self.n, self.A, self.ABS
        if not key:
            entries = {}
            for p in range(n):
                for q in self.adj[p]:
                    if p < q:
                        tpq, tqp = self.build_pair(p, q, ov)
                        entries[(p, q)] = (q, tpq, {}, {})
                        entries[(q, p)] = (p, tqp, {}, {})
        else:
            entries = dict(self.tables({}).entries)
            done = set()
            for name in ov:
                q = self.idx[name]
                for p in self.adj[q]:
                    if (p, q) not in self.reqpairs:
                        continue
                    x, y = (p, q) if p < q else (q, p)
                    if (x, y) in done:
                        continue
                    done.add((x, y))
                    txy, tyx = self.build_pair(x, y, ov)
                    entries[(x, y)] = (y, txy, {}, {})
                    entries[(y, x)] = (x, tyx, {}, {})
        t = Tables()
        t.entries = entries
        t.nb = [[entries[(p, q)] for q in self.adj[p]] for p in range(n)]
        # Spanning forest of the tightest constraints, for the relaxation.
        edges = []
        for (p, q), entry in entries.items():
            if p < q:
                table = entry[1]
                fullq = self.full[q] | ABS
                sizes = (len(self.vstr[p]) + 1) * (len(self.vstr[q]) + 1)
                banned = sum((fullq & ~table[a]).bit_count() for a in (*range(len(self.vstr[p])), A))
                edges.append((-banned / sizes, p, q))
        edges.sort()
        group = list(range(n))

        def find(x):
            while group[x] != x:
                group[x] = group[group[x]]
                x = group[x]
            return x

        tadj = [[] for _ in range(n)]
        for _, p, q in edges:
            rp, rq = find(p), find(q)
            if rp != rq:
                group[rp] = rq
                tadj[p].append((q, entries[(p, q)][1]))
                tadj[q].append((p, entries[(q, p)][1]))
        t.tadj = tadj
        usable = []
        for p in range(n):
            m = self.full[p] & ~self.broken[p]
            ovp = ov.get(self.names[p])
            for a, spec in enumerate(self.selfreq[p]):
                if spec is not None and not self.match(p, spec if ovp is None else ovp) >> a & 1:
                    m &= ~(1 << a)
            usable.append(m)
        t.usable = usable
        t.feas = None
        t.opt = {}
        t.base = {}
        self.table_cache[key] = t
        return t

    def optimiser(self, t, lock_key):
        solver = t.opt.get(lock_key)
        if solver is None:
            locked = dict(lock_key)
            n, A, top, digit = self.n, self.A, self.top, self.digit
            cost, order = [], []
            for p in range(n):
                was = locked.get(self.names[p])
                shift = digit * (n - 1 - p)
                row = [0] * (A + 1)
                for a, version in enumerate(self.vstr[p]):
                    changed = 1 if was is not None and was != version else 0
                    head = (changed * self.lag_base + self.lag[p][a]) * self.size_base + 1
                    row[a] = (head << top) | ((a + 1) << shift)
                cost.append(row)
                order.append(sorted(range(len(self.vstr[p])), key=row.__getitem__))
            solver = t.opt[lock_key] = Solver(self, t, cost, order)
        return solver

    def checker(self, t):
        """Zero-cost solver: its optimum exists exactly when a plan does."""
        if t.feas is None:
            cost = [[0] * (self.A + 1) for _ in range(self.n)]
            order = [list(range(len(v))) for v in self.vstr]
            t.feas = Solver(self, t, cost, order)
        return t.feas

    def answer(self, query):
        requests = query.get("requests") or []
        overrides = query.get("overrides") or {}
        locked = query.get("locked") or {}
        t = self.tables(overrides)
        n, ABS = self.n, self.ABS
        lock_key = tuple(sorted((k, v) for k, v in locked.items() if k in self.idx))
        base = t.base.get(lock_key)
        if base is None:
            base = [t.usable[p] & self.live[p] for p in range(n)]
            for name, version in lock_key:
                p = self.idx[name]
                j = self.vpos[p].get(version)
                if j is not None:
                    base[p] |= t.usable[p] & (1 << j)
            base = t.base[lock_key] = [m | ABS for m in base]
        compiled = []
        for r in requests:
            name = r["name"]
            p = self.idx.get(name, -1)
            if r["op"] == "install":
                compiled.append((True, p, self.match(p, overrides.get(name, r["range"])) if p >= 0 else 0))
            else:
                compiled.append((False, p, self.match(p, r["range"]) if p >= 0 else 0))

        def domains(chosen):
            D = base.copy()
            for i in chosen:
                install, p, m = compiled[i]
                if install:
                    if p < 0:
                        return None
                    D[p] &= m
                elif p >= 0:
                    D[p] &= ~m
            return None if 0 in D else D

        def run(solver, chosen, ub):
            D = domains(chosen)
            if D is None or not solver.propagate(D, list(self.allvars)):
                return None
            solver.settle(D)
            return solver.solve_set(self.allvars, D, ub)

        count = len(requests)
        result = run(self.optimiser(t, lock_key), range(count), self.INF)
        if result is not None:
            plan = {}
            changed = lag = 0
            for v, a in sorted(result[1]):
                name, version = self.names[v], self.vstr[v][a]
                plan[name] = version
                lag += self.lag[v][a]
                changed += name in locked and locked[name] != version
            return {"plan": plan, "score": [changed, lag, len(plan)]}

        checker = self.checker(t)
        known = {}

        def sat(mask):
            ok = known.get(mask)
            if ok is None:
                ok = run(checker, [i for i in range(count) if mask >> i & 1], 1) is not None
                known[mask] = ok
            return ok

        # Smallest unsatisfiable subset: the first minimum hitting set of the
        # correction sets found so far that is itself unsatisfiable.
        everything = (1 << count) - 1
        corrections = []
        k = 0
        combos = combinations(range(count), 0)
        cand = next(combos)
        while True:
            while True:
                mask = 0
                for i in cand:
                    mask |= 1 << i
                if all(mask & c for c in corrections):
                    break
                cand = next(combos, None)
                while cand is None:
                    k += 1
                    combos = combinations(range(count), k)
                    cand = next(combos, None)
            if not sat(mask):
                return {"core": list(cand)}
            grown = mask
            for i in range(count):
                if not grown >> i & 1 and sat(grown | 1 << i):
                    grown |= 1 << i
            corrections.append(everything & ~grown)


def main():
    sys.setrecursionlimit(20000)
    jobs = json.load(sys.stdin)
    out = []
    for job in jobs:
        solver = Job(job["index"])
        out.append([solver.answer(query) for query in job["queries"]])
    json.dump(out, sys.stdout)


if __name__ == "__main__":
    main()
