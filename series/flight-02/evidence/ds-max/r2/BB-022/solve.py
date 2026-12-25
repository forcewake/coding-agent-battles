"""Exact dependency resolver with minimum unsatisfiable request cores."""

import itertools
import json
import sys
from collections import deque


# ---------- versions and ranges ----------

def parse_version(text):
    return tuple(int(part) for part in text.split("."))


_SPEC_CACHE = {}


def parse_spec(spec):
    if spec in _SPEC_CACHE:
        return _SPEC_CACHE[spec]
    if spec == "*":
        parsed = None
    else:
        parsed = []
        for option in spec.split(" || "):
            conjs = []
            for tok in option.split():
                if tok.startswith("^"):
                    op, ver = "^", tok[1:]
                elif tok.startswith(">="):
                    op, ver = ">=", tok[2:]
                elif tok.startswith("<="):
                    op, ver = "<=", tok[2:]
                elif tok.startswith("!="):
                    op, ver = "!=", tok[2:]
                elif tok.startswith("="):
                    op, ver = "=", tok[1:]
                elif tok.startswith(">"):
                    op, ver = ">", tok[1:]
                else:
                    op, ver = "<", tok[1:]
                conjs.append((op, parse_version(ver)))
            parsed.append(conjs)
    _SPEC_CACHE[spec] = parsed
    return parsed


def version_matches(ver, spec):
    parsed = parse_spec(spec)
    if parsed is None:
        return True
    for conjs in parsed:
        ok = True
        for op, bound in conjs:
            if op == "=":
                good = ver == bound
            elif op == "!=":
                good = ver != bound
            elif op == "<":
                good = ver < bound
            elif op == "<=":
                good = ver <= bound
            elif op == ">":
                good = ver > bound
            elif op == ">=":
                good = ver >= bound
            else:  # ^
                good = ver >= bound and ver < (bound[0] + 1, 0, 0)
            if not good:
                ok = False
                break
        if ok:
            return True
    return False


class Package:
    __slots__ = ("name", "versions", "tuples", "yanked", "requires",
                 "conflicts", "m", "lag")

    def __init__(self, name, releases):
        self.name = name
        rels = sorted(releases, key=lambda r: parse_version(r["version"]))
        self.versions = [r["version"] for r in rels]
        self.tuples = [parse_version(r["version"]) for r in rels]
        self.yanked = [bool(r.get("yanked", False)) for r in rels]
        self.requires = [dict(r.get("requires") or {}) for r in rels]
        self.conflicts = [
            {q: spec for q, spec in (r.get("conflicts") or {}).items() if q != name}
            for r in rels
        ]
        self.m = len(rels)
        lag = [0] * self.m
        suffix = 0
        for i in range(self.m - 1, -1, -1):
            lag[i] = suffix
            if not self.yanked[i]:
                suffix += 1
        self.lag = lag


class Job:
    def __init__(self, index):
        names = sorted(index.keys())
        self.names = names
        self.n = len(names)
        self.idx = {name: i for i, name in enumerate(names)}
        self.packages = [Package(name, index[name]) for name in names]
        self.full_masks = [(1 << (pkg.m + 1)) - 1 for pkg in self.packages]
        self.mask_cache = {}
        self.struct_cache = {}
        self.BASE = 10 ** self.n
        self.base_weights = [10 ** (self.n - 1 - p) for p in range(self.n)]
        self.W2 = self.n + 1
        self.W1 = 7 * self.n * self.W2 + self.n + 1

        pairs = set()
        for p, pkg in enumerate(self.packages):
            for i in range(pkg.m):
                for qname in pkg.requires[i]:
                    q = self.idx.get(qname)
                    if q is not None and q != p:
                        pairs.add((p, q) if p < q else (q, p))
                for qname in pkg.conflicts[i]:
                    q = self.idx.get(qname)
                    if q is not None and q != p:
                        pairs.add((p, q) if p < q else (q, p))
        self.potential_pairs = sorted(pairs)

    def range_mask(self, p, spec):
        key = (p, spec)
        cached = self.mask_cache.get(key)
        if cached is not None:
            return cached
        pkg = self.packages[p]
        if spec == "*":
            mask = ((1 << (pkg.m + 1)) - 1) & ~1
        else:
            mask = 0
            for i, ver in enumerate(pkg.tuples):
                if version_matches(ver, spec):
                    mask |= 1 << (i + 1)
        self.mask_cache[key] = mask
        return mask

    def structure(self, overrides):
        key = tuple(sorted(overrides.items()))
        cached = self.struct_cache.get(key)
        if cached is not None:
            return cached

        n = self.n
        pkgs = self.packages
        idx = self.idx
        masks = self.full_masks.copy()

        for p, pkg in enumerate(pkgs):
            for i in range(pkg.m):
                ok = True
                for qname, raw in pkg.requires[i].items():
                    eff = overrides.get(qname, raw)
                    q = idx.get(qname)
                    if q is None:
                        ok = False
                        break
                    rm = self.range_mask(q, eff)
                    if q == p:
                        if not ((rm >> (i + 1)) & 1):
                            ok = False
                            break
                    else:
                        if rm == 0:
                            ok = False
                            break
                if not ok:
                    masks[p] &= ~(1 << (i + 1))

        adj = [[] for _ in range(n)]
        for p, q in self.potential_pairs:
            pkgp = pkgs[p]
            pkgq = pkgs[q]
            mp, mq = pkgp.m, pkgq.m
            full_q = self.full_masks[q]

            q_req_p = [None] * (mq + 1)
            q_conf_p = [None] * (mq + 1)
            for b in range(1, mq + 1):
                spec = pkgq.requires[b - 1].get(pkgp.name)
                if spec is not None:
                    q_req_p[b] = self.range_mask(p, overrides.get(pkgp.name, spec))
                spec = pkgq.conflicts[b - 1].get(pkgp.name)
                if spec is not None:
                    q_conf_p[b] = self.range_mask(p, spec)

            rows_p = [0] * (mp + 1)
            for a in range(mp + 1):
                row = full_q
                if a:
                    spec = pkgp.requires[a - 1].get(pkgq.name)
                    if spec is not None:
                        row &= self.range_mask(q, overrides.get(pkgq.name, spec))
                    spec = pkgp.conflicts[a - 1].get(pkgq.name)
                    if spec is not None:
                        row &= ~self.range_mask(q, spec)
                for b in range(1, mq + 1):
                    bit_b = 1 << b
                    if not (row & bit_b):
                        continue
                    rmask = q_req_p[b]
                    if rmask is not None and not ((rmask >> a) & 1):
                        row &= ~bit_b
                        continue
                    cmask = q_conf_p[b]
                    if cmask is not None and ((cmask >> a) & 1):
                        row &= ~bit_b
                rows_p[a] = row

            vacuous = True
            for a in range(mp + 1):
                if rows_p[a] != full_q:
                    vacuous = False
                    break
            if vacuous:
                continue

            rows_q = [0] * (mq + 1)
            for a in range(mp + 1):
                row = rows_p[a]
                while row:
                    lsb = row & -row
                    b = lsb.bit_length() - 1
                    row -= lsb
                    rows_q[b] |= 1 << a

            adj[p].append([q, rows_p, {}])
            adj[q].append([p, rows_q, {}])

        st = {"masks": masks, "adj": adj, "key": key}
        self.struct_cache[key] = st
        return st


# ---------- query preparation ----------

class QueryContext:
    def __init__(self, job, query):
        self.job = job
        self.overrides = dict(query.get("overrides") or {})
        self.locked = dict(query.get("locked") or {})
        requests = list(query.get("requests") or [])
        self.requests = requests
        st = job.structure(self.overrides)
        self.st = st
        self.adj = st["adj"]

        base_doms = []
        for p, pkg in enumerate(job.packages):
            dm = st["masks"][p]
            locked_ver = self.locked.get(pkg.name)
            for i in range(pkg.m):
                if pkg.yanked[i] and locked_ver != pkg.versions[i]:
                    dm &= ~(1 << (i + 1))
            base_doms.append(dm)
        self.base_doms = base_doms

        contrib = []
        for p, pkg in enumerate(job.packages):
            arr = [0] * (pkg.m + 1)
            weight = job.base_weights[p]
            locked_ver = self.locked.get(pkg.name)
            is_locked = pkg.name in self.locked
            for i in range(pkg.m):
                changed = 1 if (is_locked and locked_ver != pkg.versions[i]) else 0
                code_cost = changed * job.W1 + pkg.lag[i] * job.W2 + 1
                digit = pkg.m - i
                arr[i + 1] = code_cost * job.BASE + digit * weight
            contrib.append(arr)
        self.contrib = contrib

        R = len(requests)
        self.R = R
        self.req_pkg = [-1] * R
        self.req_keep = [0] * R
        self.fail_bits = 0
        self.install_bits = 0
        for r, req in enumerate(requests):
            op = req["op"]
            name = req["name"]
            if op == "install":
                self.install_bits |= 1 << r
                p = job.idx.get(name)
                if p is None:
                    self.fail_bits |= 1 << r
                else:
                    eff = self.overrides.get(name, req["range"])
                    mask = job.range_mask(p, eff)
                    self.req_pkg[r] = p
                    self.req_keep[r] = mask
            else:  # forbid
                p = job.idx.get(name)
                if p is not None:
                    fm = job.range_mask(p, req["range"])
                    keep = job.full_masks[p] & ~fm
                    self.req_pkg[r] = p
                    self.req_keep[r] = keep

    def apply_requests(self, mask):
        doms = self.base_doms.copy()
        mm = mask
        while mm:
            lsb = mm & -mm
            r = lsb.bit_length() - 1
            mm -= lsb
            p = self.req_pkg[r]
            if p < 0:
                continue
            d = doms[p] & self.req_keep[r]
            if d == 0:
                return None
            doms[p] = d
        return doms


# ---------- optimization local solver ----------

class LocalOptimizer:
    def __init__(self, orig_vars, global_doms, contrib, global_adj):
        self.K = len(orig_vars)
        self.orig = orig_vars
        mp = {g: i for i, g in enumerate(orig_vars)}
        self.contrib = [contrib[g] for g in orig_vars]
        self.shifts = [4 * g for g in orig_vars]
        self.dom0 = [global_doms[g] for g in orig_vars]
        local_adj = []
        for g in orig_vars:
            row = []
            for v, rows, cache in global_adj[g]:
                j = mp.get(v)
                if j is not None:
                    row.append((j, rows, cache))
            local_adj.append(row)
        self.adj = local_adj
        self.fullmask = (1 << self.K) - 1
        self.vals_cache = [{} for _ in range(self.K)]
        self.min_cache = [{} for _ in range(self.K)]

    def vals(self, u, mask):
        cache = self.vals_cache[u]
        res = cache.get(mask)
        if res is None:
            arr = []
            mm = mask
            while mm:
                lsb = mm & -mm
                arr.append(lsb.bit_length() - 1)
                mm -= lsb
            res = tuple(arr)
            cache[mask] = res
        return res

    def mincost(self, u, mask):
        cache = self.min_cache[u]
        res = cache.get(mask)
        if res is None:
            arr = self.contrib[u]
            res = min(arr[x] for x in self.vals(u, mask))
            cache[mask] = res
        return res

    def propagate(self, doms, varmask, seeds):
        queue = deque()
        inq = set()
        for u in seeds:
            if (varmask >> u) & 1 and u not in inq:
                queue.append(u)
                inq.add(u)
        while queue:
            u = queue.popleft()
            inq.discard(u)
            du = doms[u]
            if du == 0:
                return False
            for v, rows, cache in self.adj[u]:
                if not ((varmask >> v) & 1):
                    continue
                sup = cache.get(du)
                if sup is None:
                    sup = 0
                    mm = du
                    while mm:
                        lsb = mm & -mm
                        a = lsb.bit_length() - 1
                        mm -= lsb
                        sup |= rows[a]
                    cache[du] = sup
                old = doms[v]
                new = old & sup
                if new != old:
                    if new == 0:
                        return False
                    doms[v] = new
                    if v not in inq:
                        queue.append(v)
                        inq.add(v)
        return True

    def edge_active(self, u, v, rows, doms):
        dv = doms[v]
        for a in self.vals(u, doms[u]):
            if (rows[a] & dv) != dv:
                return True
        return False

    def lower_bound(self, varmask, doms):
        total = 0
        mm = varmask
        while mm:
            lsb = mm & -mm
            u = lsb.bit_length() - 1
            mm -= lsb
            total += self.mincost(u, doms[u])
        return total

    def best_single(self, u, dom):
        best_obj = None
        best_val = 0
        arr = self.contrib[u]
        for val in self.vals(u, dom):
            obj = arr[val]
            if best_obj is None or obj < best_obj:
                best_obj = obj
                best_val = val
        return best_obj, best_val << self.shifts[u]

    def components(self, active_mask, doms):
        comps = []
        unvis = active_mask
        adj = self.adj
        while unvis:
            seed = unvis & -unvis
            unvis ^= seed
            comp = seed
            stack = [seed.bit_length() - 1]
            while stack:
                u = stack.pop()
                for v, rows, cache in adj[u]:
                    bit = 1 << v
                    if unvis & bit:
                        if self.edge_active(u, v, rows, doms):
                            unvis ^= bit
                            comp |= bit
                            stack.append(v)
            comps.append(comp)
        return comps

    def plan_elimination(self, comp_mask, doms):
        comp_list = []
        mm = comp_mask
        while mm:
            lsb = mm & -mm
            comp_list.append(lsb.bit_length() - 1)
            mm -= lsb
        comp_set = set(comp_list)
        adjm = {u: set() for u in comp_list}
        for u in comp_list:
            for v, rows, cache in self.adj[u]:
                if v in comp_set and u < v:
                    if self.edge_active(u, v, rows, doms):
                        adjm[u].add(v)
                        adjm[v].add(u)
        domcnt = {u: doms[u].bit_count() for u in comp_list}
        active = set(comp_list)
        order = []
        estimate = 0
        max_width = 4
        budget = 20000
        while active:
            best_u = None
            best_key = None
            for u in active:
                deg = len(adjm[u])
                if deg > max_width:
                    continue
                nl = list(adjm[u])
                fill = 0
                for i in range(len(nl)):
                    ai = nl[i]
                    nai = adjm[ai]
                    for j in range(i + 1, len(nl)):
                        if nl[j] not in nai:
                            fill += 1
                key = (fill, deg, u)
                if best_key is None or key < best_key:
                    best_key = key
                    best_u = u
            if best_u is None:
                return None
            u = best_u
            order.append(u)
            nl = list(adjm[u])
            prod = domcnt[u]
            for v in nl:
                prod *= domcnt[v]
            estimate += prod
            if estimate > budget:
                return None
            for i in range(len(nl)):
                a = nl[i]
                na = adjm[a]
                for j in range(i + 1, len(nl)):
                    b = nl[j]
                    if b not in na:
                        na.add(b)
                        adjm[b].add(a)
            for a in nl:
                adjm[a].discard(u)
            adjm[u].clear()
            active.remove(u)
        return order

    def bucket_solve(self, comp_mask, doms, order):
        orderpos = {u: i for i, u in enumerate(order)}
        buckets = {u: [] for u in order}

        def add_factor(scope, table):
            earliest = min(scope, key=lambda x: orderpos[x])
            buckets[earliest].append((scope, table))

        for u in order:
            table = {}
            for val in self.vals(u, doms[u]):
                table[(val,)] = (self.contrib[u][val], val << self.shifts[u])
            add_factor((u,), table)

        comp_list = [u for u in range(self.K) if (comp_mask >> u) & 1]
        for u in comp_list:
            for v, rows, cache in self.adj[u]:
                if v <= u or not ((comp_mask >> v) & 1):
                    continue
                if not self.edge_active(u, v, rows, doms):
                    continue
                du = doms[u]
                dv = doms[v]
                table = {}
                for a in self.vals(u, du):
                    allowed_b = rows[a] & dv
                    if allowed_b == 0:
                        continue
                    for b in self.vals(v, allowed_b):
                        table[(a, b)] = (0, (a << self.shifts[u]) | (b << self.shifts[v]))
                add_factor((u, v), table)

        const_obj = 0
        const_bits = 0
        for v in order:
            bucket = buckets[v]
            if not bucket:
                u = v
                obj, bts = self.best_single(u, doms[u])
                const_obj += obj
                const_bits |= bts
                continue
            union_set = set()
            for scope, table in bucket:
                union_set.update(scope)
            union_scope = tuple(sorted(union_set))
            rest_scope = tuple(x for x in union_scope if x != v)
            posmap = {x: i for i, x in enumerate(union_scope)}
            vpos = posmap[v]
            val_lists = [self.vals(x, doms[x]) for x in union_scope]
            fac_info = []
            for scope, table in bucket:
                positions = [posmap[x] for x in scope]
                fac_info.append((positions, table))
            result = {}
            for assign in itertools.product(*val_lists):
                obj = 0
                bits = 0
                valid = True
                for positions, table in fac_info:
                    if len(positions) == 1:
                        key = (assign[positions[0]],)
                    else:
                        key = tuple(assign[i] for i in positions)
                    ent = table.get(key)
                    if ent is None:
                        valid = False
                        break
                    obj += ent[0]
                    bits |= ent[1]
                if valid:
                    rkey = assign[:vpos] + assign[vpos + 1:]
                    prev = result.get(rkey)
                    if prev is None or obj < prev[0]:
                        result[rkey] = (obj, bits)
            if not result:
                return None
            if rest_scope:
                earliest = min(rest_scope, key=lambda x: orderpos[x])
                buckets[earliest].append((rest_scope, result))
            else:
                ent = result.get(())
                if ent is None:
                    return None
                const_obj += ent[0]
                const_bits |= ent[1]
        return const_obj, const_bits

    def dfs(self, varmask, doms, cutoff):
        if varmask == 0:
            if cutoff is not None and 0 >= cutoff:
                return None
            return (0, 0)
        lb = self.lower_bound(varmask, doms)
        if cutoff is not None and lb >= cutoff:
            return None

        fixed_cost = 0
        fixed_bits = 0
        active_mask = 0
        mm = varmask
        while mm:
            lsb = mm & -mm
            u = lsb.bit_length() - 1
            mm -= lsb
            d = doms[u]
            if d == 0:
                return None
            if (d & (d - 1)) == 0:
                val = d.bit_length() - 1
                fixed_cost += self.contrib[u][val]
                fixed_bits |= val << self.shifts[u]
            else:
                active_mask |= lsb

        if active_mask == 0:
            if cutoff is not None and fixed_cost >= cutoff:
                return None
            return (fixed_cost, fixed_bits)

        comps = self.components(active_mask, doms)
        if len(comps) == 1 and comps[0] == active_mask and active_mask.bit_count() > 1:
            best_u = None
            best_key = None
            mm = active_mask
            while mm:
                lsb = mm & -mm
                u = lsb.bit_length() - 1
                mm -= lsb
                deg = 0
                for v, rows, cache in self.adj[u]:
                    if ((active_mask >> v) & 1) and self.edge_active(u, v, rows, doms):
                        deg += 1
                key = (doms[u].bit_count(), -deg, u)
                if best_key is None or key < best_key:
                    best_key = key
                    best_u = u
            vals = sorted(self.vals(best_u, doms[best_u]),
                          key=lambda x: self.contrib[best_u][x])
            best_res = None
            cur_cut = cutoff
            for val in vals:
                d2 = doms.copy()
                d2[best_u] = 1 << val
                if not self.propagate(d2, varmask, [best_u]):
                    continue
                res = self.dfs(varmask, d2, cur_cut)
                if res is not None:
                    if best_res is None or res[0] < best_res[0]:
                        best_res = res
                        cur_cut = res[0]
            return best_res

        total = fixed_cost
        bits = fixed_bits
        comp_lbs = []
        for comp in comps:
            if (comp & (comp - 1)) == 0:
                u = comp.bit_length() - 1
                clb = self.mincost(u, doms[u])
            else:
                clb = self.lower_bound(comp, doms)
            comp_lbs.append(clb)
        rem_lb = sum(comp_lbs)
        for comp, clb in zip(comps, comp_lbs):
            rem_lb -= clb
            cut_comp = None if cutoff is None else cutoff - total - rem_lb
            if (comp & (comp - 1)) == 0:
                u = comp.bit_length() - 1
                obj, bts = self.best_single(u, doms[u])
                if cut_comp is not None and obj >= cut_comp:
                    return None
                total += obj
                bits |= bts
            else:
                res = self.dfs(comp, doms, cut_comp)
                if res is None:
                    return None
                total += res[0]
                bits |= res[1]
            if cutoff is not None and total + rem_lb >= cutoff:
                return None
        if cutoff is not None and total >= cutoff:
            return None
        return (total, bits)

    def solve(self):
        if self.K == 0:
            return (0, 0)
        doms = self.dom0.copy()
        for d in doms:
            if d == 0:
                return None
        if not self.propagate(doms, self.fullmask, list(range(self.K))):
            return None

        fixed_cost = 0
        fixed_bits = 0
        active_mask = 0
        for u in range(self.K):
            d = doms[u]
            if d & (d - 1) == 0:
                val = d.bit_length() - 1
                fixed_cost += self.contrib[u][val]
                fixed_bits |= val << self.shifts[u]
            else:
                active_mask |= 1 << u
        if active_mask == 0:
            return (fixed_cost, fixed_bits)

        comps = self.components(active_mask, doms)
        total = fixed_cost
        bits = fixed_bits
        for comp in comps:
            if (comp & (comp - 1)) == 0:
                u = comp.bit_length() - 1
                obj, bts = self.best_single(u, doms[u])
                total += obj
                bits |= bts
            else:
                order = self.plan_elimination(comp, doms)
                if order is not None:
                    res = self.bucket_solve(comp, doms, order)
                else:
                    res = self.dfs(comp, doms.copy(), None)
                if res is None:
                    return None
                total += res[0]
                bits |= res[1]
        return (total, bits)


def optimize(ctx, domains):
    n = ctx.job.n
    adj = ctx.adj
    contrib = ctx.contrib
    visited = [False] * n
    total = 0
    bits = 0
    for start in range(n):
        if visited[start]:
            continue
        # structural component
        comp = []
        stack = [start]
        visited[start] = True
        while stack:
            u = stack.pop()
            comp.append(u)
            for v, rows, cache in adj[u]:
                if not visited[v]:
                    visited[v] = True
                    stack.append(v)
        if len(comp) == 1 and not adj[comp[0]]:
            g = comp[0]
            dom = domains[g]
            if dom == 0:
                return None
            arr = contrib[g]
            best_obj = None
            best_val = 0
            mm = dom
            while mm:
                lsb = mm & -mm
                val = lsb.bit_length() - 1
                mm -= lsb
                obj = arr[val]
                if best_obj is None or obj < best_obj:
                    best_obj = obj
                    best_val = val
            total += best_obj
            bits |= best_val << (4 * g)
        else:
            comp.sort()
            solver = LocalOptimizer(comp, domains, contrib, adj)
            res = solver.solve()
            if res is None:
                return None
            total += res[0]
            bits |= res[1]
    return (total, bits)


# ---------- decision solver for cores ----------

class SatEngine:
    def __init__(self, n, adj):
        self.N = n
        self.adj = adj
        self.fullmask = (1 << n) - 1
        self.vals_cache = [{} for _ in range(n)]

    def vals(self, u, mask):
        cache = self.vals_cache[u]
        res = cache.get(mask)
        if res is None:
            arr = []
            mm = mask
            while mm:
                lsb = mm & -mm
                arr.append(lsb.bit_length() - 1)
                mm -= lsb
            res = tuple(arr)
            cache[mask] = res
        return res

    def propagate(self, doms, varmask, seeds):
        queue = deque()
        inq = set()
        for u in seeds:
            if ((varmask >> u) & 1) and u not in inq:
                queue.append(u)
                inq.add(u)
        while queue:
            u = queue.popleft()
            inq.discard(u)
            du = doms[u]
            if du == 0:
                return False
            for v, rows, cache in self.adj[u]:
                if not ((varmask >> v) & 1):
                    continue
                sup = cache.get(du)
                if sup is None:
                    sup = 0
                    mm = du
                    while mm:
                        lsb = mm & -mm
                        a = lsb.bit_length() - 1
                        mm -= lsb
                        sup |= rows[a]
                    cache[du] = sup
                old = doms[v]
                new = old & sup
                if new != old:
                    if new == 0:
                        return False
                    doms[v] = new
                    if v not in inq:
                        queue.append(v)
                        inq.add(v)
        return True

    def edge_active(self, u, v, rows, doms):
        dv = doms[v]
        for a in self.vals(u, doms[u]):
            if (rows[a] & dv) != dv:
                return True
        return False

    def components(self, active_mask, doms):
        comps = []
        unvis = active_mask
        adj = self.adj
        while unvis:
            seed = unvis & -unvis
            unvis ^= seed
            comp = seed
            stack = [seed.bit_length() - 1]
            while stack:
                u = stack.pop()
                for v, rows, cache in adj[u]:
                    bit = 1 << v
                    if unvis & bit:
                        if self.edge_active(u, v, rows, doms):
                            unvis ^= bit
                            comp |= bit
                            stack.append(v)
            comps.append(comp)
        return comps

    def search(self, varmask, doms):
        active_mask = 0
        mm = varmask
        while mm:
            lsb = mm & -mm
            u = lsb.bit_length() - 1
            mm -= lsb
            d = doms[u]
            if d == 0:
                return False
            if d & (d - 1):
                active_mask |= lsb
        if active_mask == 0:
            return True
        comps = self.components(active_mask, doms)
        if len(comps) > 1:
            for comp in comps:
                if not self.search(comp, doms):
                    return False
            return True
        comp = comps[0]
        if (comp & (comp - 1)) == 0:
            return True
        best_u = None
        best_key = None
        mm = comp
        while mm:
            lsb = mm & -mm
            u = lsb.bit_length() - 1
            mm -= lsb
            deg = 0
            for v, rows, cache in self.adj[u]:
                if ((comp >> v) & 1) and self.edge_active(u, v, rows, doms):
                    deg += 1
            key = (doms[u].bit_count(), -deg, u)
            if best_key is None or key < best_key:
                best_key = key
                best_u = u
        for val in self.vals(best_u, doms[best_u]):
            d2 = doms.copy()
            d2[best_u] = 1 << val
            if self.propagate(d2, comp, [best_u]) and self.search(comp, d2):
                return True
        return False

    def sat(self, doms):
        for d in doms:
            if d == 0:
                return False
        if self.N == 0:
            return True
        if not self.propagate(doms, self.fullmask, list(range(self.N))):
            return False
        return self.search(self.fullmask, doms)


def find_core(ctx):
    R = ctx.R
    full = (1 << R) - 1
    engine = SatEngine(ctx.job.n, ctx.adj)
    sat_cache = {0: True}

    def is_sat(mask):
        res = sat_cache.get(mask)
        if res is not None:
            return res
        if (mask & ctx.install_bits) == 0:
            sat_cache[mask] = True
            return True
        if mask & ctx.fail_bits:
            sat_cache[mask] = False
            return False
        doms = ctx.apply_requests(mask)
        if doms is None:
            sat_cache[mask] = False
            return False
        res = engine.sat(doms)
        sat_cache[mask] = res
        return res

    core = full
    for i in range(R):
        bit = 1 << i
        if core & bit:
            trial = core ^ bit
            if not is_sat(trial):
                core = trial

    def to_tuple(mask):
        return tuple(i for i in range(R) if (mask >> i) & 1)

    best_tuple = to_tuple(core)
    best_size = len(best_tuple)

    def rec(included, undecided):
        nonlocal best_tuple, best_size
        k = included.bit_count()
        if k > best_size:
            return
        allowed = included | undecided
        if is_sat(allowed):
            return
        if k > 0 and not is_sat(included):
            t = to_tuple(included)
            if k < best_size or (k == best_size and t < best_tuple):
                best_size = k
                best_tuple = t
            return
        if k + 1 > best_size:
            return
        if not undecided:
            return
        bit = undecided & -undecided
        rest = undecided ^ bit
        rec(included | bit, rest)
        rec(included, rest)

    rec(0, full)
    return list(best_tuple)


def answer(job, query):
    ctx = QueryContext(job, query)
    R = ctx.R
    full = (1 << R) - 1
    if R == 0 or ctx.install_bits == 0:
        return {"plan": {}, "score": [0, 0, 0]}
    if not (full & ctx.fail_bits):
        doms = ctx.apply_requests(full)
        if doms is not None:
            res = optimize(ctx, doms)
            if res is not None:
                _, bits = res
                plan = {}
                changed = 0
                lag = 0
                for p, pkg in enumerate(job.packages):
                    val = (bits >> (4 * p)) & 15
                    if val:
                        ver = pkg.versions[val - 1]
                        plan[pkg.name] = ver
                        if pkg.name in ctx.locked and ctx.locked[pkg.name] != ver:
                            changed += 1
                        lag += pkg.lag[val - 1]
                return {"plan": plan, "score": [changed, lag, len(plan)]}
    return {"core": find_core(ctx)}


def main():
    jobs = json.load(sys.stdin)
    out = []
    for job in jobs:
        j = Job(job["index"])
        out.append([answer(j, query) for query in job["queries"]])
    json.dump(out, sys.stdout)


if __name__ == "__main__":
    main()
