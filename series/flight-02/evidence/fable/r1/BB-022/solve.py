"""Dependency resolver behind the package manager's install command.

Every package is a variable whose value is "absent" or one of its releases.
Requests become unary restrictions, requirements and conflicts become binary
constraints, and the plan ranking becomes one additive integer cost, so the
best plan is an exact minimum-cost solution found with propagation,
decomposition into independent components, elimination and branch and bound.
"""

import json
import sys
from itertools import combinations

MISSING = object()


def parse(version):
    return tuple(int(part) for part in version.split("."))


def parse_spec(spec):
    """Return None for a match-all range, else a list of comparator lists."""
    spec = spec.strip()
    if spec == "*":
        return None
    options = []
    for part in spec.split("||"):
        items = []
        for token in part.split():
            if token == "*":
                continue
            if token[:2] in ("<=", ">=", "!="):
                op, rest = token[:2], token[2:]
            else:
                op, rest = token[:1], token[1:]
            bound = parse(rest)
            if op == "^":
                items.append((">=", bound))
                items.append(("<", (bound[0] + 1, 0, 0)))
            else:
                items.append((op, bound))
        options.append(items)
    return options


def holds(version, op, bound):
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


def meet(allow, cache, dp):
    """Values of the neighbour compatible with every value in dp."""
    inter = -1
    x = dp
    a = 0
    while x:
        if x & 1:
            inter &= allow[a]
        x >>= 1
        a += 1
    cache[dp] = inter
    return inter


class Net:
    """Binary constraints shared by all queries with the same overrides."""

    __slots__ = ("pairs", "fmemo", "fix")

    def __init__(self, n):
        self.pairs = [None] * n
        self.fmemo = {}
        self.fix = {}


class Job:
    """Index data shared by every query of a job.

    Values of a package are bit positions: bit 0 is "absent" and bit i is the
    i-th newest release.
    """

    def __init__(self, index):
        names = sorted(index)
        n = len(names)
        idx = {name: i for i, name in enumerate(names)}
        self.names = names
        self.n = n
        self.idx = idx
        self.vers = []
        self.pv = []
        self.verbit = []
        self.full = []
        self.live = []
        self.lag = []
        self.reqd = []
        self.confd = []
        self.selfreq = []
        self.missing = []
        radj = [set() for _ in range(n)]
        nbrs = [set() for _ in range(n)]
        maxk = 1
        total = 0
        for p, name in enumerate(names):
            rels = sorted(index[name], key=lambda r: parse(r["version"]), reverse=True)
            k = len(rels)
            total += k
            if k > maxk:
                maxk = k
            self.vers.append([r["version"] for r in rels])
            self.pv.append([parse(r["version"]) for r in rels])
            self.verbit.append({r["version"]: i + 1 for i, r in enumerate(rels)})
            self.full.append((2 << k) - 1)
            live = 0
            lag = [0]
            newer = 0
            reqd = [None]
            confd = [None]
            selfreq = [None]
            missing = 0
            for i, r in enumerate(rels):
                a = i + 1
                lag.append(newer)
                if not r.get("yanked"):
                    live |= 1 << a
                    newer += 1
                rq = {}
                sr = None
                for dep, spec in (r.get("requires") or {}).items():
                    q = idx.get(dep)
                    if q is None:
                        missing |= 1 << a
                    elif q == p:
                        sr = spec
                    else:
                        rq[q] = spec
                        radj[p].add(q)
                        nbrs[p].add(q)
                        nbrs[q].add(p)
                cf = {}
                for dep, spec in (r.get("conflicts") or {}).items():
                    q = idx.get(dep)
                    if q is None or q == p:
                        continue
                    cf[q] = spec
                    nbrs[p].add(q)
                    nbrs[q].add(p)
                reqd.append(rq)
                confd.append(cf)
                selfreq.append(sr)
            self.live.append(live)
            self.lag.append(lag)
            self.reqd.append(reqd)
            self.confd.append(confd)
            self.selfreq.append(selfreq)
            self.missing.append(missing)
        self.radj = [sorted(s) for s in radj]
        self.nbrs = [sorted(s) for s in nbrs]
        compid = [-1] * n
        for s in range(n):
            if compid[s] < 0:
                compid[s] = s
                stack = [s]
                while stack:
                    p = stack.pop()
                    for q in self.nbrs[p]:
                        if compid[q] < 0:
                            compid[q] = s
                            stack.append(q)
        self.compid = compid
        self.sh = max(9, maxk + 1)
        self.low = (1 << self.sh) - 1
        # One integer cost: changed, then lag, then size, then the name-order
        # tie-break (absent first, then newer) as base-2^tw digits.
        tw = max(4, maxk.bit_length())
        self.size_w = 1 << (tw * n)
        self.lag_w = (n + 1) * self.size_w
        self.ch_w = (total + 1) * self.lag_w
        self.inf = (total + 2) * (n + 2) * self.ch_w
        base_cost = []
        for p in range(n):
            shift = tw * (n - 1 - p)
            lag = self.lag[p]
            row = [0]
            for a in range(1, len(lag)):
                row.append(lag[a] * self.lag_w + self.size_w + (a << shift))
            base_cost.append(row)
        self.base_cost = base_cost
        self.spec_cache = {}
        self.range_cache = {}
        self.valid_cache = {}
        self.pair_cache = {}
        self.reach_cache = {}
        self.nets = {}
        self.dem = [dict() for _ in range(n)]

    def rmask(self, p, spec):
        """Bit mask of the releases of package p matching a range."""
        key = (p, spec)
        m = self.range_cache.get(key)
        if m is None:
            options = self.spec_cache.get(spec, MISSING)
            if options is MISSING:
                options = self.spec_cache[spec] = parse_spec(spec)
            m = 0
            bit = 2
            for v in self.pv[p]:
                if options is None:
                    m |= bit
                else:
                    for items in options:
                        for op, bound in items:
                            if not holds(v, op, bound):
                                break
                        else:
                            m |= bit
                            break
                bit <<= 1
            self.range_cache[key] = m
        return m

    def valid(self, p, ovp):
        """Releases whose requirements on missing packages or themselves hold."""
        key = (p, ovp)
        m = self.valid_cache.get(key)
        if m is None:
            m = 0
            selfreq = self.selfreq[p]
            missing = self.missing[p]
            for a in range(1, len(selfreq)):
                if (missing >> a) & 1:
                    continue
                sr = selfreq[a]
                if sr is not None:
                    spec = ovp if ovp is not None else sr
                    if not (self.rmask(p, spec) >> a) & 1:
                        continue
                m |= 1 << a
            self.valid_cache[key] = m
        return m

    def forward(self, p, q, ovq):
        fq = self.full[q]
        out = [fq]
        reqd = self.reqd[p]
        confd = self.confd[p]
        for a in range(1, len(reqd)):
            m = fq
            spec = reqd[a].get(q)
            if spec is not None:
                m &= self.rmask(q, ovq if ovq is not None else spec)
            spec = confd[a].get(q)
            if spec is not None:
                m &= ~self.rmask(q, spec)
            out.append(m)
        return out

    def pair(self, p, q, ovp, ovq):
        """Compatibility masks for p < q in both directions, or False."""
        key = (p, q, ovp, ovq)
        r = self.pair_cache.get(key)
        if r is None:
            fwd_p = self.forward(p, q, ovq)
            fwd_q = self.forward(q, p, ovp)
            kp = len(fwd_p)
            kq = len(fwd_q)
            allow_pq = [0] * kp
            allow_qp = [0] * kq
            for a in range(kp):
                m = fwd_p[a]
                bit_a = 1 << a
                acc = 0
                for b in range(kq):
                    if (m >> b) & 1 and fwd_q[b] & bit_a:
                        acc |= 1 << b
                        allow_qp[b] |= bit_a
                allow_pq[a] = acc
            fq = self.full[q]
            fp = self.full[p]
            rp = 0
            for a in range(kp):
                if allow_pq[a] != fq:
                    rp |= 1 << a
            rq = 0
            for b in range(kq):
                if allow_qp[b] != fp:
                    rq |= 1 << b
            if not rp:
                r = False
            else:
                r = (allow_pq, {}, {}, rp, allow_qp, {}, {}, rq)
            self.pair_cache[key] = r
        return r

    def reach(self, roots):
        """Packages reachable from the roots through requirements, with depth."""
        r = self.reach_cache.get(roots)
        if r is None:
            depth = [0] * self.n
            order = sorted(roots)
            seen = set(order)
            i = 0
            radj = self.radj
            while i < len(order):
                p = order[i]
                i += 1
                for q in radj[p]:
                    if q not in seen:
                        seen.add(q)
                        depth[q] = depth[p] + 1
                        order.append(q)
            r = self.reach_cache[roots] = (order, depth)
        return r


class Query:
    def __init__(self, job, query):
        self.job = job
        n = job.n
        idx = job.idx
        self.sh = job.sh
        ov = [None] * n
        for name, spec in (query.get("overrides") or {}).items():
            p = idx.get(name)
            if p is not None:
                ov[p] = spec
        self.ov = ov
        sig = tuple(ov)
        net = job.nets.get(sig)
        if net is None:
            net = job.nets[sig] = Net(n)
        self.pairs = net.pairs
        self.fmemo = net.fmemo
        locked = query.get("locked") or {}
        self.locked = locked
        cost = job.base_cost
        lockbits = [0] * n
        copied = False
        ch_w = job.ch_w
        for name in locked:
            p = idx.get(name)
            if p is None:
                continue
            bit = job.verbit[p].get(locked[name], 0)
            if not copied:
                cost = list(cost)
                copied = True
            row = job.base_cost[p]
            cost[p] = [0] + [row[a] + (0 if a == bit else ch_w)
                             for a in range(1, len(row))]
            if bit:
                lockbits[p] = 1 << bit
        self.cost = cost
        valid = job.valid
        live = job.live
        base = tuple(1 | (valid(p, ov[p]) & (live[p] | lockbits[p])) for p in range(n))
        # Arc-consistent starting domains with nothing installed yet.
        fix = net.fix.get(base)
        if fix is None:
            for p in range(n):
                if self.pairs[p] is None:
                    self.build(p)
            fix = list(base)
            self.propagate(fix, list(range(n)))
            net.fix[base] = fix
        self.base = fix
        reqs = []
        for r in query.get("requests") or []:
            p = idx.get(r["name"])
            if r["op"] == "install":
                if p is None:
                    reqs.append((2, -1, 0))
                else:
                    spec = ov[p] if ov[p] is not None else r["range"]
                    reqs.append((1, p, job.rmask(p, spec)))
            elif p is None:
                reqs.append((0, -1, 0))
            else:
                reqs.append((0, p, job.rmask(p, r["range"])))
        self.reqs = reqs
        self.depth = None
        self.mc = {}
        self.bd = {}
        self.mxc = {}
        self.ordc = {}
        self.omemo = {}
        self.known = {}
        self.bad = []
        self.grow_on = True

    # ----- constraint network -----

    def build(self, p):
        job = self.job
        ov = self.ov
        out = []
        for q in job.nbrs[p]:
            if p < q:
                r = job.pair(p, q, ov[p], ov[q])
                if r:
                    out.append((q, r[0], r[1], r[2], r[3]))
            else:
                r = job.pair(q, p, ov[q], ov[p])
                if r:
                    out.append((q, r[4], r[5], r[6], r[7]))
        self.pairs[p] = out

    def setup(self, sub):
        """Domains after applying the requests in the mask, or None."""
        reqs = self.reqs
        roots = []
        act = []
        i = 0
        x = sub
        while x:
            if x & 1:
                item = reqs[i]
                if item[0] == 2:
                    return None
                if item[1] >= 0:
                    act.append(item)
                    if item[0] == 1:
                        roots.append(item[1])
            x >>= 1
            i += 1
        order, depth = self.job.reach(frozenset(roots))
        d = [1] * self.job.n
        base = self.base
        for v in order:
            d[v] = base[v]
        touched = set()
        for kind, p, m in act:
            old = d[p]
            if kind == 1:
                d[p] = old & m
            else:
                d[p] = old & ~m
            if d[p] != old:
                touched.add(p)
        if 0 in d:
            return None
        self.depth = depth
        if touched and not self.propagate(d, list(touched)):
            return None
        return d, order

    def propagate(self, d, queue):
        """Arc consistency from the queued packages; False on a wipe-out."""
        pairs = self.pairs
        inq = set(queue)
        while queue:
            p = queue.pop()
            inq.discard(p)
            dp = d[p]
            for q, allow, sc, _, restr in pairs[p]:
                if not dp & restr:
                    continue
                dq = d[q]
                if not dq & (dq - 1) and q not in inq:
                    continue
                s = sc.get(dp)
                if s is None:
                    s = 0
                    x = dp
                    a = 0
                    while x:
                        if x & 1:
                            s |= allow[a]
                        x >>= 1
                        a += 1
                    sc[dp] = s
                nd = dq & s
                if nd != dq:
                    if not nd:
                        return False
                    d[q] = nd
                    if q not in inq:
                        inq.add(q)
                        queue.append(q)
        return True

    def split(self, d, vs):
        """Close settled packages, drop undemanded ones, return components."""
        job = self.job
        dem = job.dem
        vset = set(vs)
        seen = set()
        stack = []
        for v in vs:
            if not d[v] & 1:
                seen.add(v)
                stack.append(v)
        while stack:
            p = stack.pop()
            dp = d[p]
            cache = dem[p]
            t = cache.get(dp)
            if t is None:
                acc = set()
                reqd = job.reqd[p]
                x = dp >> 1
                a = 1
                while x:
                    if x & 1:
                        acc.update(reqd[a])
                    x >>= 1
                    a += 1
                t = cache[dp] = tuple(acc)
            for q in t:
                if q not in seen and q in vset:
                    seen.add(q)
                    stack.append(q)
        closed = []
        olist = []
        for v in vs:
            dv = d[v]
            if v in seen:
                if dv & (dv - 1):
                    olist.append(v)
                elif dv != 1:
                    closed.append((v, dv.bit_length() - 1))
            elif dv != 1:
                d[v] = 1
        comps = []
        if len(olist) == 1:
            comps.append(olist)
        elif olist:
            pairs = self.pairs
            left = set(olist)
            for s in olist:
                if s not in left:
                    continue
                left.discard(s)
                comp = [s]
                i = 0
                while left and i < len(comp):
                    p = comp[i]
                    i += 1
                    dp = d[p]
                    for q, allow, _, ic, restr in pairs[p]:
                        if q in left and dp & restr:
                            inter = ic.get(dp)
                            if inter is None:
                                inter = meet(allow, ic, dp)
                            if d[q] & ~inter:
                                left.discard(q)
                                comp.append(q)
                comps.append(comp)
        return closed, comps

    def adj_of(self, p, d, cset):
        """Neighbours of p inside a component that still constrain it."""
        dp = d[p]
        out = []
        for q, allow, _, ic, restr in self.pairs[p]:
            if q in cset and dp & restr:
                inter = ic.get(dp)
                if inter is None:
                    inter = meet(allow, ic, dp)
                if d[q] & ~inter:
                    out.append((q, allow))
        return out

    def choose(self, comp, d):
        depth = self.depth
        pairs = self.pairs
        best = -1
        bk = None
        for v in comp:
            dv = d[v]
            if not dv & 1:
                k = (depth[v], dv.bit_count(), -len(pairs[v]), v)
                if bk is None or k < bk:
                    bk = k
                    best = v
        return best

    # ----- feasibility -----

    def feas_comp(self, comp, d):
        sh = self.sh
        key = frozenset([(v << sh) | d[v] for v in comp])
        memo = self.fmemo
        r = memo.get(key, MISSING)
        if r is not MISSING:
            return r
        v = self.choose(comp, d)
        res = None
        x = d[v] >> 1
        a = 1
        while x:
            if x & 1:
                d2 = d[:]
                d2[v] = 1 << a
                if self.propagate(d2, [v]):
                    sol, comps = self.split(d2, comp)
                    comps.sort(key=len)
                    for c in comps:
                        s = self.feas_comp(c, d2)
                        if s is None:
                            sol = None
                            break
                        sol.extend(s)
                    if sol is not None:
                        res = tuple(sol)
                        break
            x >>= 1
            a += 1
        memo[key] = res
        return res

    def check(self, sub):
        """Return a feasible superset of the request mask, or None."""
        known = self.known
        r = known.get(sub, MISSING)
        if r is not MISSING:
            return r
        for b in self.bad:
            if not b & ~sub:
                known[sub] = None
                return None
        res = None
        st = self.setup(sub)
        if st is not None:
            d, order = st
            closed, comps = self.split(d, order)
            plan = dict(closed)
            comps.sort(key=len)
            ok = True
            for c in comps:
                s = self.feas_comp(c, d)
                if s is None:
                    ok = False
                    break
                plan.update(s)
            if ok:
                res = sub
                for i, (kind, p, m) in enumerate(self.reqs):
                    if kind == 2:
                        continue
                    if kind == 1:
                        a = plan.get(p)
                        if a and (m >> a) & 1:
                            res |= 1 << i
                    else:
                        a = plan.get(p) if p >= 0 else None
                        if not a or not (m >> a) & 1:
                            res |= 1 << i
        if res is None:
            self.bad.append(sub)
        known[sub] = res
        return res

    # ----- optimisation -----

    def mincost(self, k):
        v = k >> self.sh
        dv = k & self.job.low
        row = self.cost[v]
        best = None
        second = None
        ba = 0
        mx = 0
        x = dv
        a = 0
        while x:
            if x & 1:
                c = row[a]
                if best is None or c < best:
                    second = best
                    best = c
                    ba = a
                elif second is None or c < second:
                    second = c
                if c > mx:
                    mx = c
            x >>= 1
            a += 1
        self.mc[k] = best
        self.bd[k] = (ba, self.job.inf if second is None else second - best)
        self.mxc[k] = mx
        return best

    def order(self, k):
        r = self.ordc.get(k)
        if r is None:
            v = k >> self.sh
            dv = k & self.job.low
            row = self.cost[v]
            r = [a for a in range(1, len(row)) if (dv >> a) & 1]
            r.sort(key=row.__getitem__)
            self.ordc[k] = r
        return r

    def reducible(self, comp, d):
        """Elimination order using only packages with at most two neighbours.

        Returns (order, adjacency) or None when the component is too tangled.
        """
        n = len(comp)
        cset = set(comp)
        limit = 4 * n - 6
        adj = {}
        tot = 0
        for u in comp:
            lst = self.adj_of(u, d, cset)
            tot += len(lst)
            if tot > limit and n > 1:
                return None
            adj[u] = lst
        nb = {u: {q for q, _ in adj[u]} for u in comp}
        stack = [u for u in comp if len(nb[u]) <= 2]
        order = []
        done = set()
        while stack:
            u = stack.pop()
            if u in done:
                continue
            s = nb[u]
            if len(s) > 2:
                continue
            done.add(u)
            ns = tuple(s)
            order.append((u, ns))
            for q in ns:
                nb[q].discard(u)
            if len(ns) == 2:
                nb[ns[0]].add(ns[1])
                nb[ns[1]].add(ns[0])
            for q in ns:
                if len(nb[q]) <= 2:
                    stack.append(q)
        if len(order) != n:
            return None
        return order, adj

    def eliminate(self, comp, adj, d, order):
        """Exact min-cost assignment by eliminating low-degree packages."""
        cost = self.cost
        U = {}
        for u in comp:
            row = cost[u]
            t = {}
            a = 0
            x = d[u]
            while x:
                if x & 1:
                    t[a] = row[a]
                x >>= 1
                a += 1
            U[u] = t
        hard = {u: dict(adj[u]) for u in comp}
        soft = {}
        args = []
        total = None
        for x, ns in order:
            Ux = U[x]
            if not ns:
                if not Ux:
                    return None
                a = min(Ux, key=Ux.get)
                total = Ux[a]
                args.append((x, 0, a))
            elif len(ns) == 1:
                y = ns[0]
                Uy = U[y]
                hx = hard[x].get(y)
                sx = soft.get((x, y))
                arg = {}
                for b in list(Uy):
                    best = None
                    ba = None
                    for a, ca in Ux.items():
                        if hx is not None and not (hx[a] >> b) & 1:
                            continue
                        if sx is not None:
                            w = sx.get((a, b))
                            if w is None:
                                continue
                            ca = ca + w
                        if best is None or ca < best:
                            best = ca
                            ba = a
                    if best is None:
                        del Uy[b]
                    else:
                        Uy[b] += best
                        arg[b] = ba
                if not Uy:
                    return None
                args.append((x, 1, y, arg))
            else:
                y, z = ns
                Uy = U[y]
                Uz = U[z]
                hxy = hard[x].get(y)
                sxy = soft.get((x, y))
                hxz = hard[x].get(z)
                sxz = soft.get((x, z))
                hyz = hard[y].get(z)
                syz = soft.get((y, z))
                Mz = {}
                for c in Uz:
                    mcd = {}
                    for a in Ux:
                        if hxz is not None and not (hxz[a] >> c) & 1:
                            continue
                        w = 0
                        if sxz is not None:
                            w = sxz.get((a, c))
                            if w is None:
                                continue
                        mcd[a] = w
                    if mcd:
                        Mz[c] = mcd
                new = {}
                newr = {}
                arg = {}
                for b in Uy:
                    Lb = []
                    for a, ca in Ux.items():
                        if hxy is not None and not (hxy[a] >> b) & 1:
                            continue
                        if sxy is not None:
                            w = sxy.get((a, b))
                            if w is None:
                                continue
                            ca = ca + w
                        Lb.append((a, ca))
                    if not Lb:
                        continue
                    hb = hyz[b] if hyz is not None else -1
                    for c, mcd in Mz.items():
                        if not (hb >> c) & 1:
                            continue
                        old = 0
                        if syz is not None:
                            old = syz.get((b, c))
                            if old is None:
                                continue
                        best = None
                        ba = None
                        for a, ca in Lb:
                            w = mcd.get(a)
                            if w is None:
                                continue
                            t = ca + w
                            if best is None or t < best:
                                best = t
                                ba = a
                        if best is None:
                            continue
                        best += old
                        new[(b, c)] = best
                        newr[(c, b)] = best
                        arg[(b, c)] = ba
                soft[(y, z)] = new
                soft[(z, y)] = newr
                args.append((x, 2, y, z, arg))
        val = {}
        for item in reversed(args):
            if item[1] == 0:
                val[item[0]] = item[2]
            elif item[1] == 1:
                val[item[0]] = item[3][val[item[2]]]
            else:
                val[item[0]] = item[4][(val[item[2]], val[item[3]])]
        return total, [(u, a) for u, a in val.items() if a]

    def solve_rest(self, d2, comp, cur):
        """Split and solve; return (total, sol) with total < cur, else None."""
        sol, comps = self.split(d2, comp)
        cost = self.cost
        mc = self.mc
        sh = self.sh
        total = 0
        for u, b in sol:
            total += cost[u][b]
        if total >= cur:
            return None
        lbs = []
        for c in comps:
            low = 0
            for u in c:
                k = (u << sh) | d2[u]
                x = mc.get(k)
                if x is None:
                    x = self.mincost(k)
                low += x
            lbs.append(low)
            total += low
        if total >= cur:
            return None
        for i in sorted(range(len(comps)), key=lambda j: len(comps[j])):
            low = lbs[i]
            r = self.opt_comp(comps[i], d2, cur - total + low)
            if r is None:
                return None
            total += r[1] - low
            sol.extend(r[2])
        return total, sol

    def opt_comp(self, comp, d, ub):
        """Exact optimum of a component if below ub, else None."""
        sh = self.sh
        ks = [(v << sh) | d[v] for v in comp]
        key = frozenset(ks)
        memo = self.omemo
        m = memo.get(key)
        if m is not None:
            if m[0]:
                return m if m[1] < ub else None
            if m[1] >= ub:
                return None
        inf = self.job.inf
        red = self.reducible(comp, d)
        if red is not None:
            r = self.eliminate(comp, red[1], d, red[0])
            if r is None:
                memo[key] = (False, inf)
                return None
            res = (True, r[0], tuple(r[1]))
            memo[key] = res
            return res if r[0] < ub else None
        mc = self.mc
        lb = 0
        for k in ks:
            c = mc.get(k)
            if c is None:
                c = self.mincost(k)
            lb += c
        if lb >= ub:
            return None
        ext = {}
        cost = self.cost
        if ub < inf:
            # Disjoint pairs whose cheapest values clash each force a detour.
            bd = self.bd
            info = {}
            for u, k in zip(comp, ks):
                info[u] = bd[k]
            pairs = self.pairs
            for u in comp:
                if u in ext:
                    continue
                au, du = info[u]
                for q, allow, _, _, restr in pairs[u]:
                    if not (restr >> au) & 1:
                        continue
                    t = info.get(q)
                    if t is None or q in ext:
                        continue
                    if not (allow[au] >> t[0]) & 1:
                        w = du if du < t[1] else t[1]
                        ext[u] = w
                        ext[q] = w
                        lb += w
                        break
            if lb >= ub:
                return None
            # Drop values that cannot fit under the bound, then re-propagate.
            slack = ub - lb
            mxc = self.mxc
            d2 = None
            changed = []
            for u, k in zip(comp, ks):
                s = slack + mc[k]
                e = ext.get(u)
                if e is not None:
                    s += e
                if mxc[k] >= s:
                    row = cost[u]
                    nd = d[u]
                    x = nd >> 1
                    a = 1
                    while x:
                        if x & 1 and row[a] >= s:
                            nd ^= 1 << a
                        x >>= 1
                        a += 1
                    if d2 is None:
                        d2 = d[:]
                    d2[u] = nd
                    changed.append(u)
            if d2 is not None:
                r = None
                if self.propagate(d2, changed):
                    r = self.solve_rest(d2, comp, ub)
                if r is None:
                    if m is None or m[1] < ub:
                        memo[key] = (False, ub)
                    return None
                res = (True, r[0], tuple(r[1]))
                memo[key] = res
                return res
        v = self.choose(comp, d)
        kv = (v << sh) | d[v]
        rest = lb - mc[kv] - ext.get(v, 0)
        costv = cost[v]
        cur = ub
        best = None
        for a in self.order(kv):
            if rest + costv[a] >= cur:
                break
            d2 = d[:]
            d2[v] = 1 << a
            if not self.propagate(d2, [v]):
                continue
            r = self.solve_rest(d2, comp, cur)
            if r is not None:
                cur, best = r
        if best is None:
            if m is None or m[1] < ub:
                memo[key] = (False, ub)
            return None
        res = (True, cur, tuple(best))
        memo[key] = res
        return res

    def optimize(self):
        st = self.setup((1 << len(self.reqs)) - 1)
        if st is None:
            return None
        d, order = st
        sol, comps = self.split(d, order)
        inf = self.job.inf
        for c in comps:
            r = self.opt_comp(c, d, inf)
            if r is None:
                return None
            sol.extend(r[2])
        return sol

    # ----- unsatisfiable cores -----

    def add(self, s, cand):
        """Grow a feasible request mask with as many candidates as fit."""
        cand = [i for i in cand if not (s >> i) & 1]
        if not cand:
            return s
        m = s
        for i in cand:
            m |= 1 << i
        r = self.check(m)
        if r is not None:
            return r | s
        if len(cand) == 1:
            return s
        half = len(cand) // 2
        s = self.add(s, cand[:half])
        return self.add(s, cand[half:])

    @staticmethod
    def floor(feas, gm):
        """Lower bound on a core's size: it must hit every disjoint gap."""
        used = 0
        count = 0
        for f in feas:
            gap = gm & ~f
            if gap and not gap & used:
                used |= gap
                count += 1
        return count

    def min_core(self, group, limit):
        """Smallest, then lexicographically first, infeasible subset."""
        feas = []
        gm = 0
        for i in group:
            gm |= 1 << i
        for k in range(len(group) + 1):
            if limit is not None and k > limit:
                return None
            if k < self.floor(feas, gm):
                continue
            for combo in combinations(group, k):
                m = 0
                for i in combo:
                    m |= 1 << i
                for f in feas:
                    if not m & ~f:
                        break
                else:
                    s = self.check(m)
                    if s is None:
                        return list(combo)
                    if self.grow_on:
                        s = self.add(s, group)
                        if (s & gm).bit_count() * 10 < len(group) * 6:
                            self.grow_on = False
                    feas.append(s)
                    if k < self.floor(feas, gm):
                        break
        return None

    def core(self):
        reqs = self.reqs
        self.bad.append((1 << len(reqs)) - 1)
        groups = {}
        compid = self.job.compid
        for i, (kind, p, _) in enumerate(reqs):
            if kind == 2:
                groups[("x", i)] = [i]
            elif p >= 0:
                groups.setdefault(compid[p], []).append(i)
        best = None
        for group in groups.values():
            gm = 0
            for i in group:
                gm |= 1 << i
            if self.check(gm) is not None:
                continue
            c = self.min_core(group, None if best is None else len(best))
            if c is not None and (best is None or (len(c), c) < (len(best), best)):
                best = c
        if best is None:
            best = self.min_core(list(range(len(reqs))), None)
        return best

    def answer(self):
        sol = self.optimize()
        if sol is None:
            return {"core": self.core()}
        job = self.job
        locked = self.locked
        plan = {}
        changed = 0
        lag = 0
        for v, a in sorted(sol):
            name = job.names[v]
            version = job.vers[v][a - 1]
            plan[name] = version
            if name in locked and locked[name] != version:
                changed += 1
            lag += job.lag[v][a]
        return {"plan": plan, "score": [changed, lag, len(plan)]}


def run(job_data):
    job = Job(job_data.get("index") or {})
    return [Query(job, query).answer() for query in job_data.get("queries") or []]


def main():
    sys.setrecursionlimit(20000)
    jobs = json.load(sys.stdin)
    json.dump([run(job) for job in jobs], sys.stdout)


if __name__ == "__main__":
    main()
