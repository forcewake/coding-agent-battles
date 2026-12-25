"""Dependency resolver behind the package manager's install command.

Exact search: each package is a variable whose domain is a bitmask (bit 0 is
"absent", bit j+1 is the j-th newest release). Constraints are propagated to
arc consistency, the remaining problem is split into independent components,
and each component is solved by memoised branch and bound.
"""

import json
import sys
from itertools import combinations

sys.setrecursionlimit(100000)

INF = 1 << 62
CHANGED = 1 << 40
LAG = 1 << 20
LOW = LAG - 1
OPS = (">=", "<=", "!=", "=", "<", ">", "^")


def parse(version):
    return tuple(int(part) for part in version.split("."))


def compile_range(spec):
    if spec.strip() == "*":
        return None
    options = []
    for option in spec.split("||"):
        comps = []
        for item in option.split():
            for op in OPS:
                if item.startswith(op):
                    comps.append((op, parse(item[len(op):])))
                    break
            else:
                comps.append(("=", parse(item)))
        options.append(comps)
    return options


def holds(v, op, b):
    if op == "=":
        return v == b
    if op == "!=":
        return v != b
    if op == "<":
        return v < b
    if op == "<=":
        return v <= b
    if op == ">":
        return v > b
    if op == ">=":
        return v >= b
    return b <= v < (b[0] + 1, 0, 0)


def matches(v, options):
    if options is None:
        return True
    for comps in options:
        for op, b in comps:
            if not holds(v, op, b):
                break
        else:
            return True
    return False


class Job:
    def __init__(self, index):
        self.names = sorted(index)
        self.idx = {name: i for i, name in enumerate(self.names)}
        n = self.n = len(self.names)
        self.rels, self.vers, self.vstr = [], [], []
        self.full, self.yank, self.lag = [], [], []
        for name in self.names:
            rels = sorted(index[name], key=lambda r: parse(r["version"]), reverse=True)
            self.rels.append(rels)
            self.vers.append([parse(r["version"]) for r in rels])
            self.vstr.append([r["version"] for r in rels])
            self.full.append((1 << (len(rels) + 1)) - 1)
            yank, lag, newer = 0, [0], 0
            for j, r in enumerate(rels):
                lag.append(newer)
                if r.get("yanked"):
                    yank |= 1 << (j + 1)
                else:
                    newer += 1
            self.yank.append(yank)
            self.lag.append(lag)
        self.compiled = {}
        self.rcache = {}
        self.models = {}
        self.contexts = {}
        # conf[i][b]: package -> releases of it that conflict with release b of i,
        # whichever side declared the conflict.
        self.conf = [[{} for _ in range(len(self.rels[i]) + 1)] for i in range(n)]
        for i in range(n):
            for j, r in enumerate(self.rels[i]):
                b = j + 1
                for name, spec in (r.get("conflicts") or {}).items():
                    q = self.idx.get(name)
                    if q is None or q == i:
                        continue
                    m = self.mask(q, spec)
                    if not m:
                        continue
                    mine = self.conf[i][b]
                    mine[q] = mine.get(q, 0) | m
                    t, rest = 1, m >> 1
                    while rest:
                        if rest & 1:
                            theirs = self.conf[q][t]
                            theirs[i] = theirs.get(i, 0) | (1 << b)
                        rest >>= 1
                        t += 1

    def mask(self, i, spec):
        """Release bits of package i matched by a range."""
        key = (i, spec)
        m = self.rcache.get(key)
        if m is None:
            if spec in self.compiled:
                options = self.compiled[spec]
            else:
                options = self.compiled[spec] = compile_range(spec)
            m = 0
            for j, v in enumerate(self.vers[i]):
                if matches(v, options):
                    m |= 1 << (j + 1)
            self.rcache[key] = m
        return m

    def context(self, overrides, locked):
        okey = tuple(sorted(overrides.items()))
        key = (okey, tuple(sorted(locked.items())))
        ctx = self.contexts.get(key)
        if ctx is None:
            model = self.models.get(okey)
            if model is None:
                model = self.models[okey] = Model(self, overrides)
            ctx = self.contexts[key] = Context(self, model, locked)
        return ctx


class Model:
    """Binary constraints of the index under one set of overrides."""

    def __init__(self, job, overrides):
        n = job.n
        self.nbl, self.nbd, self.alive = [], [], []
        self.rev = [[] for _ in range(n)]
        self.uc = [{} for _ in range(n)]
        for i in range(n):
            lists, dicts, alive = [()], [{}], 0
            for j, r in enumerate(job.rels[i]):
                b = j + 1
                cm, dead = {}, False
                for name, spec in (r.get("requires") or {}).items():
                    q = job.idx.get(name)
                    if q is None:
                        dead = True
                        break
                    if name in overrides:
                        spec = overrides[name]
                    m = job.mask(q, spec)
                    if q == i:
                        if not m >> b & 1:
                            dead = True
                            break
                        continue
                    if not m:
                        dead = True
                        break
                    cm[q] = m
                if not dead:
                    for q, forb in job.conf[i][b].items():
                        c = cm.get(q, job.full[q]) & ~forb
                        if not c:
                            dead = True
                            break
                        cm[q] = c
                if dead:
                    lists.append(())
                    dicts.append({})
                    continue
                cm = {q: c for q, c in cm.items() if c != job.full[q]}
                alive |= 1 << b
                lists.append(tuple(cm.items()))
                dicts.append(cm)
                for q, c in cm.items():
                    self.rev[q].append((i, 1 << b, c))
            self.nbl.append(lists)
            self.nbd.append(dicts)
            self.alive.append(alive)

    def unions(self, v, d):
        """Packages that the releases in domain d of v may require / may conflict with."""
        e = self.uc[v].get(d)
        if e is None:
            req, con = set(), set()
            rest, b = d >> 1, 1
            lists = self.nbl[v]
            while rest:
                if rest & 1:
                    for q, cm in lists[b]:
                        if cm & 1:
                            con.add(q)
                        else:
                            req.add(q)
                rest >>= 1
                b += 1
            e = self.uc[v][d] = (tuple(req), tuple(con))
        return e


class Context:
    """A model plus lock-dependent costs; owns the memo tables."""

    def __init__(self, job, model, locked):
        self.job = job
        self.model = model
        self.n = job.n
        self.allvars = tuple(range(job.n))
        self.cost, self.order, self.usable = [], [], []
        for i in range(job.n):
            name = job.names[i]
            lv = None
            if name in locked:
                try:
                    lv = parse(locked[name])
                except (ValueError, AttributeError):
                    lv = ()
            costs = [0]
            usable = model.alive[i]
            for j, v in enumerate(job.vers[i]):
                b = j + 1
                changed = 1 if (lv is not None and lv != v) else 0
                costs.append(changed * CHANGED + job.lag[i][b] * LAG + 1)
                if job.yank[i] >> b & 1 and lv != v:
                    usable &= ~(1 << b)
            self.cost.append(costs)
            self.order.append(sorted(range(1, len(costs)), key=lambda b, c=costs: (c[b], b)))
            self.usable.append(usable)
        self.memo = {}
        self.fmemo = {}

    def mincost(self, v, d):
        c = self.cost[v]
        for b in self.order[v]:
            if d >> b & 1:
                return c[b]
        return 0

    def propagate(self, dom, stack):
        nbl, nbd, rev = self.model.nbl, self.model.nbd, self.model.rev
        while stack:
            x = stack.pop()
            dx = dom[x]
            if not dx & 1:
                if dx & (dx - 1):
                    acc = None
                    rest = dx
                    dicts = nbd[x]
                    while rest:
                        low = rest & -rest
                        rest ^= low
                        cur = dicts[low.bit_length() - 1]
                        if acc is None:
                            acc = dict(cur)
                        else:
                            acc = {q: m | cur[q] for q, m in acc.items() if q in cur}
                        if not acc:
                            break
                    items = acc.items() if acc else ()
                else:
                    items = nbl[x][dx.bit_length() - 1]
                for q, cm in items:
                    dq = dom[q]
                    nq = dq & cm
                    if nq != dq:
                        if not nq:
                            return False
                        dom[q] = nq
                        stack.append(q)
            for p, bm, cm in rev[x]:
                dp = dom[p]
                if dp & bm and not cm & dx:
                    dp ^= bm
                    if not dp:
                        return False
                    dom[p] = dp
                    stack.append(p)
        return True

    def finish(self, dom, scope, budget, anyone):
        """Best completion over `scope` after propagation, or None if above budget."""
        cost = self.cost
        base = 0
        codes = []
        pending = []
        for v in scope:
            d = dom[v]
            if d & 1:
                continue
            if d & (d - 1):
                pending.append(v)
            else:
                b = d.bit_length() - 1
                base += cost[v][b]
                codes.append(b - (v << 10))
        if base > budget:
            return None
        if not pending:
            codes.sort(reverse=True)
            return (base, tuple(codes))

        unions = self.model.unions
        parent = {v: v for v in pending}

        def find(x):
            while parent[x] != x:
                parent[x] = parent[parent[x]]
                x = parent[x]
            return x

        stack = list(pending)
        while stack:
            v = stack.pop()
            for q in unions(v, dom[v])[0]:
                dq = dom[q]
                if not dq & 1 and not dq & (dq - 1):
                    continue
                if q in parent:
                    a, c = find(v), find(q)
                    if a != c:
                        parent[a] = c
                else:
                    parent[q] = find(v)
                    stack.append(q)
        for v in list(parent):
            for q in unions(v, dom[v])[1]:
                if q in parent:
                    a, c = find(v), find(q)
                    if a != c:
                        parent[a] = c
        groups = {}
        for v in parent:
            groups.setdefault(find(v), []).append(v)

        mincost = self.mincost
        comps = []
        waiting = 0
        for members in groups.values():
            members.sort()
            lb = 0
            for v in members:
                d = dom[v]
                if not d & 1:
                    lb += mincost(v, d)
            comps.append((len(members), lb, tuple(members)))
            waiting += lb
        if base + waiting > budget:
            return None
        comps.sort()
        total = base
        for _, lb, members in comps:
            waiting -= lb
            r = self.solve_comp(members, dom, budget - total - waiting, anyone)
            if r is None:
                return None
            total += r[0]
            codes.extend(r[1])
        codes.sort(reverse=True)
        return (total, tuple(codes))

    def solve_comp(self, comp, dom, budget, anyone):
        memo = self.fmemo if anyone else self.memo
        key = (comp, tuple([dom[v] for v in comp]))
        e = memo.get(key)
        if e is not None:
            if e[0]:
                r = e[1]
                return r if r[0] <= budget else None
            if e[1] >= budget:
                return None
        mincost = self.mincost
        u, usize, lb = -1, 1 << 30, 0
        for v in comp:
            d = dom[v]
            if d & 1:
                continue
            lb += mincost(v, d)
            s = d.bit_count()
            if s < usize:
                usize, u = s, v
        if lb > budget:
            memo[key] = (False, budget)
            return None
        du = dom[u]
        cu = self.cost[u]
        rest = lb - mincost(u, du)
        best = None
        lim = budget
        for b in self.order[u]:
            if not du >> b & 1:
                continue
            if cu[b] + rest > lim:
                break
            nd = dom[:]
            nd[u] = 1 << b
            if not self.propagate(nd, [u]):
                continue
            r = self.finish(nd, comp, lim, anyone)
            if r is None:
                continue
            if best is None or r < best:
                best = r
                lim = r[0]
            if anyone:
                break
        if best is None:
            memo[key] = (False, budget)
            return None
        memo[key] = (True, best)
        return best

    def run(self, reqs, subset, anyone):
        """Solve with only the requests in `subset`; returns (cost, codes) or None."""
        dom = [u | 1 for u in self.usable]
        pos = 0
        for inst, i, m in reqs:
            if subset >> pos & 1:
                if inst:
                    if i is None:
                        return None
                    dom[i] &= m
                elif i is not None:
                    dom[i] &= ~m
            pos += 1
        for d in dom:
            if not d:
                return None
        if not self.propagate(dom, list(self.allvars)):
            return None
        return self.finish(dom, self.allvars, INF, anyone)


def decode(codes):
    out = []
    for code in codes:
        neg = -code
        v = (neg + 1023) >> 10
        out.append((v, (v << 10) - neg))
    return out


def answer(job, query):
    overrides = query.get("overrides") or {}
    locked = query.get("locked") or {}
    requests = query.get("requests") or []
    ctx = job.context(overrides, locked)
    reqs = []
    for r in requests:
        name = r["name"]
        i = job.idx.get(name)
        if r["op"] == "install":
            spec = overrides.get(name, r["range"])
            reqs.append((True, i, job.mask(i, spec) if i is not None else 0))
        else:
            reqs.append((False, i, job.mask(i, r["range"]) if i is not None else 0))
    n = len(reqs)
    res = ctx.run(reqs, (1 << n) - 1, False)
    if res is not None:
        total, codes = res
        plan = {job.names[v]: job.vstr[v][b - 1] for v, b in decode(codes)}
        return {"plan": plan, "score": [total >> 40, (total >> 20) & LOW, total & LOW]}

    # Smallest unsatisfiable request set: walk subsets by size, then lexicographically,
    # skipping every subset already covered by a plan found for another subset.
    known = []
    for size in range(1, n + 1):
        for combo in combinations(range(n), size):
            m = 0
            for p in combo:
                m |= 1 << p
            for s in known:
                if not m & ~s:
                    break
            else:
                r = ctx.run(reqs, m, True)
                if r is None:
                    return {"core": list(combo)}
                chosen = dict(decode(r[1]))
                sat = m
                for pos, (inst, i, rm) in enumerate(reqs):
                    b = chosen.get(i) if i is not None else None
                    if inst:
                        if b is not None and rm >> b & 1:
                            sat |= 1 << pos
                    elif b is None or not rm >> b & 1:
                        sat |= 1 << pos
                known.append(sat)
    return {"core": list(range(n))}


def main():
    jobs = json.load(sys.stdin)
    out = []
    for data in jobs:
        job = Job(data["index"])
        out.append([answer(job, query) for query in data["queries"]])
    json.dump(out, sys.stdout)


if __name__ == "__main__":
    main()
