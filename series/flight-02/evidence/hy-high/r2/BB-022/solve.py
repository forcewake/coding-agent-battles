"""Exact dependency resolver: optimal plan and minimum unsatisfiable core."""

import json
import operator
import sys

OPS = {
    "=": operator.eq, "!=": operator.ne, "<": operator.lt,
    "<=": operator.le, ">": operator.gt, ">=": operator.ge,
}


def parse(version):
    return tuple(int(part) for part in version.split("."))


def compile_range(spec):
    if spec == "*":
        return ()
    alts = []
    for option in spec.split(" || "):
        comps = []
        for tok in option.split():
            if tok[:2] in ("!=", "<=", ">="):
                op, vs = tok[:2], tok[2:]
            else:
                op, vs = tok[:1], tok[1:]
            comps.append((op, parse(vs)))
        alts.append(tuple(comps))
    return tuple(alts)


def comp_holds(version, op, bound):
    if op == "^":
        return bound <= version < (bound[0] + 1, 0, 0)
    return OPS[op](version, bound)


def bits(mask):
    while mask:
        low = mask & -mask
        yield low.bit_length() - 1
        mask ^= low


class Resolver:
    def __init__(self, index, overrides, locked, range_cache, compiled_cache):
        self.overrides = overrides
        self.range_cache = range_cache
        self.compiled_cache = compiled_cache
        self.names = sorted(index)
        self.n = len(self.names)
        self.idx = {name: i for i, name in enumerate(self.names)}
        self.locked = {name: parse(v) for name, v in locked.items()}

        self.releases = []
        self.versions = []
        self.nrel = []
        self.absent = []
        self.rel_mask = []
        self.all_vals = []
        self.lag = []
        self.changed = []
        self.req_masks = []
        self.conf_masks = []
        self.base_dom = []

        for name in self.names:
            rels = sorted(index[name], key=lambda r: parse(r["version"]))
            vers = [parse(r["version"]) for r in rels]
            nr = len(rels)
            self.releases.append(rels)
            self.versions.append(vers)
            self.nrel.append(nr)
            self.absent.append(nr)
            self.rel_mask.append((1 << nr) - 1)
            self.all_vals.append((1 << (nr + 1)) - 1)
            suffix = [0] * (nr + 1)
            for v in range(nr - 1, -1, -1):
                suffix[v] = suffix[v + 1] + (not rels[v].get("yanked"))
            self.lag.append(suffix[1:])
            lockv = self.locked.get(name)
            self.changed.append([int(lockv is not None and vers[v] != lockv) for v in range(nr)])
            self.req_masks.append([{} for _ in range(nr)])
            self.conf_masks.append([{} for _ in range(nr)])

        for i, name in enumerate(self.names):
            vers = self.versions[i]
            lockv = self.locked.get(name)
            dom = 0
            for v, rel in enumerate(self.releases[i]):
                ok = (not rel.get("yanked")) or vers[v] == lockv
                if ok:
                    for qname, rng in rel.get("requires", {}).items():
                        eff = overrides.get(qname, rng)
                        if qname not in self.idx:
                            ok = False
                            break
                        j = self.idx[qname]
                        m = self.mask(j, eff)
                        if qname == name:
                            if not (m & (1 << v)):
                                ok = False
                                break
                        else:
                            self.req_masks[i][v][j] = m
                    if ok:
                        for qname, rng in rel.get("conflicts", {}).items():
                            if qname == name or qname not in self.idx:
                                continue
                            j = self.idx[qname]
                            self.conf_masks[i][v][j] = self.mask(j, rng)
                if ok:
                    dom |= 1 << v
            self.base_dom.append(dom)

        # Local consistency on requires.
        changed_any = True
        while changed_any:
            changed_any = False
            for i in range(self.n):
                dom = self.base_dom[i]
                for v in list(bits(dom)):
                    for j, m in self.req_masks[i][v].items():
                        if not (m & self.base_dom[j]):
                            dom &= ~(1 << v)
                            changed_any = True
                            break
                self.base_dom[i] = dom

        # Constraint graph.
        self.neighbors = [set() for _ in range(self.n)]
        for i in range(self.n):
            for v in bits(self.base_dom[i]):
                for j in self.req_masks[i][v]:
                    self.neighbors[i].add(j)
                    self.neighbors[j].add(i)
                for j in self.conf_masks[i][v]:
                    self.neighbors[i].add(j)
                    self.neighbors[j].add(i)

        # Pairwise compatibility tables.
        self.compat = {}
        for i in range(self.n):
            for j in self.neighbors[i]:
                if (i, j) in self.compat:
                    continue
                self._build_compat(i, j)
                self._build_compat(j, i)

        # Connected components and arc lists.
        seen = set()
        self.components = []
        self.var_comp = [-1] * self.n
        for start in range(self.n):
            if start in seen:
                continue
            stack = [start]
            seen.add(start)
            comp = []
            while stack:
                u = stack.pop()
                comp.append(u)
                for w in self.neighbors[u]:
                    if w not in seen:
                        seen.add(w)
                        stack.append(w)
            comp.sort()
            cid = len(self.components)
            self.components.append(comp)
            for u in comp:
                self.var_comp[u] = cid

        self.arcs = {}
        for cid, comp in enumerate(self.components):
            cset = set(comp)
            self.arcs[cid] = [(u, w) for u in comp for w in sorted(self.neighbors[u] & cset)]

    def _build_compat(self, i, j):
        table = []
        all_j = self.all_vals[j]
        for vi in range(self.nrel[i] + 1):
            if vi == self.absent[i]:
                m = all_j
            else:
                m = all_j
                req = self.req_masks[i][vi].get(j)
                if req is not None:
                    m &= req
                conf = self.conf_masks[i][vi].get(j)
                if conf is not None:
                    m &= ~conf
            table.append(m)
        for vj in range(self.nrel[j]):
            req = self.req_masks[j][vj].get(i)
            if req is not None:
                bad = self.all_vals[i] & ~req
                bj = 1 << vj
                for vi in bits(bad):
                    table[vi] &= ~bj
            conf = self.conf_masks[j][vj].get(i)
            if conf:
                bj = 1 << vj
                for vi in bits(conf):
                    table[vi] &= ~bj
        self.compat[(i, j)] = table

    def mask(self, j, spec):
        key = (j, spec)
        m = self.range_cache.get(key)
        if m is not None:
            return m
        alts = self.compiled_cache.get(spec)
        if alts is None:
            alts = compile_range(spec)
            self.compiled_cache[spec] = alts
        m = 0
        vers = self.versions[j]
        if not alts:
            m = self.rel_mask[j]
        else:
            for v, ver in enumerate(vers):
                if any(all(comp_holds(ver, op, bound) for op, bound in alt)
                       for alt in alts):
                    m |= 1 << v
        self.range_cache[key] = m
        return m

    def ac3(self, doms, arcs, queue=None):
        queue = list(arcs) if queue is None else list(queue)
        compat = self.compat
        while queue:
            i, j = queue.pop()
            sup = 0
            table = compat[(j, i)]
            for vj in bits(doms[j]):
                sup |= table[vj]
            nd = doms[i] & sup
            if nd != doms[i]:
                if not nd:
                    return False
                doms[i] = nd
                for k in self.neighbors[i]:
                    if k != j:
                        queue.append((k, i))
        return True

    def base_doms_for(self, subset_mask, requests):
        forced = set()
        unknown = False
        for r in bits(subset_mask):
            req = requests[r]
            name = req["name"]
            if name not in self.idx:
                if req["op"] == "install":
                    unknown = True
                continue
            if req["op"] == "install":
                forced.add(self.idx[name])
        if unknown:
            return None, forced
        doms = {}
        by_name = {}
        for r in bits(subset_mask):
            req = requests[r]
            by_name.setdefault(req["name"], []).append(req)
        for i, name in enumerate(self.names):
            d = self.base_dom[i]
            for req in by_name.get(name, ()):
                if req["op"] == "install":
                    eff = self.overrides.get(name, req["range"])
                    d &= self.mask(i, eff)
                else:
                    d &= ~self.mask(i, req["range"])
            if i in forced:
                if not d:
                    return None, forced
            else:
                d |= 1 << self.absent[i]
            doms[i] = d
        return doms, forced

    def lower_bound(self, comp, doms):
        ch = lag = sz = 0
        changed = self.changed
        lags = self.lag
        for i in comp:
            d = doms[i]
            if d & (1 << self.absent[i]):
                continue
            best_c = best_l = 10 ** 9
            ci, li = changed[i], lags[i]
            for v in bits(d):
                if ci[v] < best_c:
                    best_c = ci[v]
                if li[v] < best_l:
                    best_l = li[v]
            ch += best_c
            lag += best_l
            sz += 1
        return ch, lag, sz

    def tie_order(self, i, d):
        absent = self.absent[i]
        out = []
        if d & (1 << absent):
            out.append(absent)
        for v in range(self.nrel[i] - 1, -1, -1):
            if d & (1 << v):
                out.append(v)
        return out

    def value_cost(self, i, v):
        if v == self.absent[i]:
            return 0, 0, 0
        return self.changed[i][v], self.lag[i][v], 1

    def solve_sat_comp(self, comp, cid, doms):
        arcs = self.arcs[cid]
        if not self.ac3(doms, arcs):
            return False
        compat = self.compat

        def rec(cur):
            var = -1
            best_sz = 99
            for i in comp:
                sz = cur[i].bit_count()
                if 1 < sz < best_sz:
                    best_sz = sz
                    var = i
            if var < 0:
                return True
            scored = []
            for v in bits(cur[var]):
                score = 0
                for j in self.neighbors[var]:
                    score |= compat[(var, j)][v]
                scored.append((-score.bit_count(), v))
            scored.sort()
            for _, v in scored:
                nd = cur.copy()
                nd[var] = 1 << v
                if self.ac3(nd, arcs):
                    if rec(nd):
                        return True
            return False

        return rec(doms)

    def is_sat(self, subset_mask, requests):
        doms, forced = self.base_doms_for(subset_mask, requests)
        if doms is None:
            return False
        done = set()
        for i in forced:
            cid = self.var_comp[i]
            if cid in done:
                continue
            done.add(cid)
            cdoms = {u: doms[u] for u in self.components[cid]}
            if not self.solve_sat_comp(self.components[cid], cid, cdoms):
                return False
        return True

    def solve_opt_comp(self, comp, cid, doms):
        arcs = self.arcs[cid]
        if not self.ac3(doms, arcs):
            return None
        best = [None]

        def bb(cur):
            lb = self.lower_bound(comp, cur)
            if best[0] is not None and lb >= best[0]:
                return
            var = -1
            best_sz = 99
            for i in comp:
                sz = cur[i].bit_count()
                if 1 < sz < best_sz:
                    best_sz = sz
                    var = i
            if var < 0:
                best[0] = lb
                return
            vals = []
            for v in bits(cur[var]):
                vc = self.value_cost(var, v)
                tb = (0, 0) if v == self.absent[var] else (1, -v)
                vals.append((vc + tb, v))
            vals.sort()
            for _, v in vals:
                nd = cur.copy()
                nd[var] = 1 << v
                if self.ac3(nd, arcs):
                    bb(nd)

        bb(doms)
        target = best[0]
        if target is None:
            return None

        result = [None]
        order = sorted(comp)

        def lex_dfs(pos, cur, assign):
            if self.lower_bound(comp, cur) > target:
                return False
            if pos == len(order):
                result[0] = assign.copy()
                return True
            i = order[pos]
            for v in self.tie_order(i, cur[i]):
                nd = cur.copy()
                nd[i] = 1 << v
                if self.ac3(nd, arcs):
                    assign[i] = v
                    if lex_dfs(pos + 1, nd, assign):
                        return True
            return False

        lex_dfs(0, doms, {})
        return result[0]

    def solve_optimal(self, requests):
        full = (1 << len(requests)) - 1
        doms, forced = self.base_doms_for(full, requests)
        if doms is None:
            return None
        plan = {}
        done = set()
        for i in forced:
            cid = self.var_comp[i]
            if cid in done:
                continue
            done.add(cid)
            comp = self.components[cid]
            cdoms = {u: doms[u] for u in comp}
            assign = self.solve_opt_comp(comp, cid, cdoms)
            if assign is None:
                return None
            for u, v in assign.items():
                if v != self.absent[u]:
                    plan[self.names[u]] = self.releases[u][v]["version"]
        return plan

    def minimum_core(self, requests):
        n = len(requests)
        sat_cache = []
        unsat_cache = []

        def sat(mask):
            for u in unsat_cache:
                if (mask & u) == u:
                    return False
            for s in sat_cache:
                if (s & mask) == mask:
                    return True
            res = self.is_sat(mask, requests)
            (sat_cache if res else unsat_cache).append(mask)
            return res

        all_mask = (1 << n) - 1
        for k in range(1, n + 1):
            chosen = []

            def dfs(pos, mask):
                if len(chosen) == k:
                    return None if sat(mask) else list(chosen)
                if pos >= n:
                    return None
                suffix = all_mask ^ ((1 << pos) - 1)
                if sat(mask | suffix):
                    return None
                need = k - len(chosen)
                for i in range(pos, n - need + 1):
                    chosen.append(i)
                    res = dfs(i + 1, mask | (1 << i))
                    if res is not None:
                        return res
                    chosen.pop()
                return None

            found = dfs(0, 0)
            if found is not None:
                return found
        return list(range(n))


def answer(index, query, range_cache, compiled_cache):
    requests = query["requests"]
    res = Resolver(index, query["overrides"], query["locked"], range_cache, compiled_cache)
    plan = res.solve_optimal(requests)
    if plan is None:
        return {"core": res.minimum_core(requests)}
    changed = sum(int(query["locked"].get(name) != version)
                  for name, version in plan.items() if name in query["locked"])
    lag = 0
    for name, version in plan.items():
        i = res.idx[name]
        v = res.versions[i].index(parse(version))
        lag += res.lag[i][v]
    return {"plan": plan, "score": [changed, lag, len(plan)]}


def main():
    jobs = json.load(sys.stdin)
    compiled_cache = {}
    out = []
    for job in jobs:
        index = job["index"]
        range_cache = {}
        out.append([answer(index, q, range_cache, compiled_cache) for q in job["queries"]])
    json.dump(out, sys.stdout)


if __name__ == "__main__":
    main()
