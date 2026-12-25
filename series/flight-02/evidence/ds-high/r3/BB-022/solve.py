"""Exact package resolver with conflicts, overrides, locks and core extraction."""

import itertools
import json
import sys


def parse_version(text):
    return tuple(int(part) for part in text.split("."))


def version_matches(version, parsed):
    for alt in parsed:
        if alt is None:
            return True
        ok = True
        for op, bound in alt:
            if op == "=":
                good = version == bound
            elif op == "!=":
                good = version != bound
            elif op == "<":
                good = version < bound
            elif op == "<=":
                good = version <= bound
            elif op == ">":
                good = version > bound
            elif op == ">=":
                good = version >= bound
            else:  # ^
                upper = (bound[0] + 1, 0, 0)
                good = bound <= version < upper
            if not good:
                ok = False
                break
        if ok:
            return True
    return False


class Pkg:
    __slots__ = (
        "name", "k", "all_mask", "version_str", "version_tup", "yanked",
        "requires_orig", "conflicts_raw", "dead_mask", "lag", "min_lag",
        "conflict_map",
    )


class Job:
    def __init__(self, index):
        self.pkg_data = {}
        for name, releases in index.items():
            if not releases:
                continue
            ordered = sorted(releases,
                             key=lambda rel: parse_version(rel["version"]),
                             reverse=True)
            pd = Pkg()
            pd.name = name
            pd.k = len(ordered)
            pd.all_mask = (1 << pd.k) - 1
            pd.version_str = [rel["version"] for rel in ordered]
            pd.version_tup = [parse_version(rel["version"]) for rel in ordered]
            pd.yanked = [bool(rel.get("yanked", False)) for rel in ordered]
            pd.requires_orig = []
            pd.conflicts_raw = []
            pd.dead_mask = 0
            for r, rel in enumerate(ordered):
                reqs = []
                dead = False
                for dep, spec in rel.get("requires", {}).items():
                    if dep not in index or not index[dep]:
                        dead = True
                    else:
                        reqs.append((dep, spec))
                if dead:
                    pd.dead_mask |= 1 << r
                pd.requires_orig.append(reqs)
                pd.conflicts_raw.append(rel.get("conflicts", {}))
            pd.lag = [0] * pd.k
            for r in range(pd.k):
                vt = pd.version_tup[r]
                pd.lag[r] = sum(
                    1 for s in range(pd.k)
                    if not pd.yanked[s] and pd.version_tup[s] > vt
                )
            table = [0] * (1 << pd.k)
            for mask in range(1, 1 << pd.k):
                low = mask & -mask
                idx = low.bit_length() - 1
                prev = mask ^ low
                if prev == 0:
                    table[mask] = pd.lag[idx]
                else:
                    a = table[prev]
                    b = pd.lag[idx]
                    table[mask] = a if a < b else b
            pd.min_lag = table
            pd.conflict_map = [{} for _ in range(pd.k)]
            self.pkg_data[name] = pd

        self.parsed_cache = {}
        self.range_cache = {}

        # Build symmetric conflict masks between releases of different packages.
        for p, pd in self.pkg_data.items():
            for r in range(pd.k):
                for q, spec in pd.conflicts_raw[r].items():
                    if q == p or q not in self.pkg_data:
                        continue
                    m = self.range_mask(q, spec)
                    if not m:
                        continue
                    d = pd.conflict_map[r]
                    d[q] = d.get(q, 0) | m
                    qpd = self.pkg_data[q]
                    bits = m
                    while bits:
                        low = bits & -bits
                        s = low.bit_length() - 1
                        bits -= low
                        qd = qpd.conflict_map[s]
                        qd[p] = qd.get(p, 0) | (1 << r)

        # Static interaction components over active packages.
        names = list(self.pkg_data.keys())
        parent = {n: n for n in names}

        def find(x):
            while parent[x] != x:
                parent[x] = parent[parent[x]]
                x = parent[x]
            return x

        def union(a, b):
            ra, rb = find(a), find(b)
            if ra != rb:
                parent[rb] = ra

        for p, pd in self.pkg_data.items():
            for r in range(pd.k):
                if (pd.dead_mask >> r) & 1:
                    continue
                for dep, _ in pd.requires_orig[r]:
                    if dep in self.pkg_data:
                        union(p, dep)
                for dep in pd.conflicts_raw[r]:
                    if dep != p and dep in self.pkg_data:
                        union(p, dep)

        groups = {}
        for n in names:
            root = find(n)
            groups.setdefault(root, []).append(n)
        self.components = []
        self.comp_of = {}
        self.comp_static = []
        for root in groups:
            comp_names = sorted(groups[root])
            cid = len(self.components)
            self.components.append(comp_names)
            mapping = {n: i for i, n in enumerate(comp_names)}
            for n in comp_names:
                self.comp_of[n] = cid
            C = len(comp_names)
            pds = [self.pkg_data[n] for n in comp_names]
            weights = [10 ** (C - 1 - i) for i in range(C)]
            local_conflicts = []
            for n in comp_names:
                pd = self.pkg_data[n]
                maps = []
                for r in range(pd.k):
                    d = {}
                    for dep, m in pd.conflict_map[r].items():
                        li = mapping.get(dep)
                        if li is not None:
                            d[li] = m
                    maps.append(d)
                local_conflicts.append(maps)
            self.comp_static.append({
                "names": comp_names,
                "mapping": mapping,
                "pds": pds,
                "weights": weights,
                "conflicts": local_conflicts,
                "C": C,
            })

    def parse_spec(self, spec):
        cached = self.parsed_cache.get(spec)
        if cached is not None:
            return cached
        parsed = []
        for part in spec.split("||"):
            part = part.strip()
            if part == "*":
                parsed.append(None)
                continue
            comps = []
            wildcard = False
            for tok in part.split():
                if tok == "*":
                    wildcard = True
                    break
                if tok.startswith("<=") or tok.startswith(">=") or tok.startswith("!="):
                    op = tok[:2]
                    ver_text = tok[2:]
                else:
                    op = tok[0]
                    ver_text = tok[1:]
                comps.append((op, parse_version(ver_text)))
            if wildcard:
                parsed.append(None)
            elif comps:
                parsed.append(comps)
        self.parsed_cache[spec] = parsed
        return parsed

    def range_mask(self, pkg_name, spec):
        key = (pkg_name, spec)
        cached = self.range_cache.get(key)
        if cached is not None:
            return cached
        pd = self.pkg_data.get(pkg_name)
        if pd is None:
            return 0
        if spec.strip() == "*":
            mask = pd.all_mask
        else:
            parsed = self.parse_spec(spec)
            if any(alt is None for alt in parsed):
                mask = pd.all_mask
            else:
                mask = 0
                for r, v in enumerate(pd.version_tup):
                    if version_matches(v, parsed):
                        mask |= 1 << r
        self.range_cache[key] = mask
        return mask


class CompContext:
    def __init__(self, qs, cid):
        self.qs = qs
        self.job = qs.job
        st = qs.job.comp_static[cid]
        self.names = st["names"]
        self.mapping = st["mapping"]
        self.pds = st["pds"]
        self.weights = st["weights"]
        self.conflicts = st["conflicts"]
        self.C = st["C"]
        self.lag = [pd.lag for pd in self.pds]
        self.min_lag = [pd.min_lag for pd in self.pds]

        reqs_local = []
        for name in self.names:
            prep = qs.get_prep_reqs(name)
            loc = []
            for r in range(self.job.pkg_data[name].k):
                lst = []
                for dep, eff_mask in prep[r]:
                    li = self.mapping.get(dep)
                    if li is not None:
                        lst.append((li, eff_mask))
                loc.append(lst)
            reqs_local.append(loc)
        self.reqs = reqs_local

        zero_masks = []
        locked = qs.locked
        for name, pd in zip(self.names, self.pds):
            if name not in locked:
                zero_masks.append(pd.all_mask)
            else:
                lock_version = locked[name]
                zm = 0
                for r, ver in enumerate(pd.version_str):
                    if ver == lock_version:
                        zm |= 1 << r
                zero_masks.append(zm)
        self.zero_changed = zero_masks
        self.base_masks = None

    def choose_release(self, sel, dom, q, r):
        sel[q] = r
        dom[q] = 0
        base = self.base_masks
        for dep, eff in self.reqs[q][r]:
            s = sel[dep]
            if s != -1:
                if not ((eff >> s) & 1):
                    return False
            else:
                bm = base[dep] & eff
                if bm == 0:
                    return False
                dd = dom[dep]
                if dd == 0:
                    dom[dep] = bm
                else:
                    nd = dd & eff
                    if nd == 0:
                        return False
                    dom[dep] = nd
        return True

    def propagate(self, sel, dom):
        C = self.C
        base = self.base_masks
        conflicts = self.conflicts
        reqs = self.reqs
        while True:
            changed = False
            for q in range(C):
                if sel[q] != -1:
                    continue
                old_dm = dom[q]
                if old_dm == 0:
                    continue
                dm = old_dm
                for p in range(C):
                    sp = sel[p]
                    if sp != -1:
                        cm = conflicts[p][sp].get(q, 0)
                        if cm:
                            dm &= ~cm
                if dm == 0:
                    return False
                newdm = dm
                bits = dm
                req_q = reqs[q]
                while bits:
                    low = bits & -bits
                    r = low.bit_length() - 1
                    bits -= low
                    ok = True
                    for dep, eff in req_q[r]:
                        s = sel[dep]
                        if s != -1:
                            if not ((eff >> s) & 1):
                                ok = False
                                break
                        else:
                            dd = dom[dep]
                            if dd == 0:
                                if (base[dep] & eff) == 0:
                                    ok = False
                                    break
                            elif (dd & eff) == 0:
                                ok = False
                                break
                    if not ok:
                        newdm &= ~low
                if newdm == 0:
                    return False
                if newdm != old_dm:
                    dom[q] = newdm
                    changed = True
                if (newdm & (newdm - 1)) == 0:
                    r = newdm.bit_length() - 1
                    if not self.choose_release(sel, dom, q, r):
                        return False
                    changed = True
                    break
            if not changed:
                return True

    def _init_roots(self, base_masks, roots):
        self.base_masks = base_masks
        C = self.C
        sel = [-1] * C
        dom = [0] * C
        for rloc in roots:
            bm = base_masks[rloc]
            if bm == 0:
                return None
            if dom[rloc] == 0:
                dom[rloc] = bm
            else:
                dom[rloc] &= bm
                if dom[rloc] == 0:
                    return None
        if not self.propagate(sel, dom):
            return None
        return sel, dom

    def feasible(self, base_masks, roots):
        init = self._init_roots(base_masks, roots)
        if init is None:
            return False
        sel0, dom0 = init
        C = self.C

        def dfs(sel, dom):
            bestq = -1
            bestcnt = 999
            for q in range(C):
                dm = dom[q]
                if dm:
                    cnt = dm.bit_count()
                    if cnt < bestcnt:
                        bestcnt = cnt
                        bestq = q
            if bestq == -1:
                return True
            dm = dom[bestq]
            bits = dm
            while bits:
                low = bits & -bits
                r = low.bit_length() - 1
                bits -= low
                sel2 = sel.copy()
                dom2 = dom.copy()
                if self.choose_release(sel2, dom2, bestq, r):
                    if self.propagate(sel2, dom2):
                        if dfs(sel2, dom2):
                            return True
            return False

        return dfs(sel0, dom0)

    def optimize(self, base_masks, roots):
        init = self._init_roots(base_masks, roots)
        if init is None:
            return None
        sel0, dom0 = init
        C = self.C
        lag = self.lag
        min_lag = self.min_lag
        weights = self.weights
        zero_changed = self.zero_changed
        reqs = self.reqs
        best_obj = [None]
        best_sel = [None]

        def lower_bound(sel, dom):
            lbc = 0
            lbl = 0
            lbt = 0
            lbs = 0
            for i in range(C):
                s = sel[i]
                if s != -1:
                    lbs += 1
                    if not ((zero_changed[i] >> s) & 1):
                        lbc += 1
                    lbl += lag[i][s]
                    lbt += (s + 1) * weights[i]
                else:
                    dm = dom[i]
                    if dm:
                        lbs += 1
                        if not (dm & zero_changed[i]):
                            lbc += 1
                        lbl += min_lag[i][dm]
                        low = dm & -dm
                        lbt += low.bit_length() * weights[i]
            return (lbc, lbl, lbs, lbt)

        def dfs(sel, dom):
            obj = lower_bound(sel, dom)
            bo = best_obj[0]
            if bo is not None and obj >= bo:
                return
            bestq = -1
            bestcnt = 999
            for q in range(C):
                dm = dom[q]
                if dm:
                    cnt = dm.bit_count()
                    if cnt < bestcnt:
                        bestcnt = cnt
                        bestq = q
            if bestq == -1:
                best_obj[0] = obj
                best_sel[0] = sel.copy()
                return
            dm = dom[bestq]
            cands = []
            bits = dm
            while bits:
                low = bits & -bits
                r = low.bit_length() - 1
                bits -= low
                ch = 0 if ((zero_changed[bestq] >> r) & 1) else 1
                extra = 0
                for dep, eff in reqs[bestq][r]:
                    if sel[dep] == -1 and dom[dep] == 0:
                        extra += 1
                cands.append((ch, lag[bestq][r], extra, r))
            cands.sort()
            for _, _, _, r in cands:
                sel2 = sel.copy()
                dom2 = dom.copy()
                if self.choose_release(sel2, dom2, bestq, r):
                    if self.propagate(sel2, dom2):
                        dfs(sel2, dom2)

        dfs(sel0, dom0)
        if best_sel[0] is None:
            return None
        return best_sel[0], best_obj[0]


class QuerySolver:
    def __init__(self, job, query):
        self.job = job
        self.requests = query.get("requests", [])
        self.overrides = query.get("overrides", {}) or {}
        self.locked = query.get("locked", {}) or {}
        self.contexts = {}
        self.base0_cache = {}
        self.prep_cache = {}

        nreq = len(self.requests)
        self.req_effect = [None] * nreq
        self.req_install_name = [None] * nreq
        self.req_absent_install = [False] * nreq
        for idx, req in enumerate(self.requests):
            op = req["op"]
            name = req["name"]
            if op == "install":
                self.req_install_name[idx] = name
                if name not in job.pkg_data:
                    self.req_absent_install[idx] = True
                else:
                    spec = self.overrides.get(name, req["range"])
                    mask = job.range_mask(name, spec)
                    self.req_effect[idx] = (name, True, mask)
            else:  # forbid
                if name in job.pkg_data:
                    mask = job.range_mask(name, req["range"])
                    self.req_effect[idx] = (name, False, mask)

    def get_base0(self, name):
        cached = self.base0_cache.get(name)
        if cached is not None:
            return cached
        pd = self.job.pkg_data[name]
        mask = pd.all_mask & ~pd.dead_mask
        locked = self.locked
        keep = 0
        has_lock = name in locked
        lock_version = locked.get(name)
        for r in range(pd.k):
            if not pd.yanked[r] or (has_lock and pd.version_str[r] == lock_version):
                keep |= 1 << r
        mask &= keep
        if name in self.overrides:
            mask &= self.job.range_mask(name, self.overrides[name])
        self.base0_cache[name] = mask
        return mask

    def get_prep_reqs(self, name):
        cached = self.prep_cache.get(name)
        if cached is not None:
            return cached
        pd = self.job.pkg_data[name]
        overrides = self.overrides
        arr = []
        for r in range(pd.k):
            if (pd.dead_mask >> r) & 1:
                arr.append([])
            else:
                lst = []
                for dep, spec in pd.requires_orig[r]:
                    eff_spec = overrides.get(dep, spec)
                    lst.append((dep, self.job.range_mask(dep, eff_spec)))
                arr.append(lst)
        self.prep_cache[name] = arr
        return arr

    def get_context(self, cid):
        ctx = self.contexts.get(cid)
        if ctx is None:
            ctx = CompContext(self, cid)
            self.contexts[cid] = ctx
        return ctx

    def compute_base_masks(self, ctx, subset):
        base = [self.get_base0(name) for name in ctx.names]
        mapping = ctx.mapping
        for idx in subset:
            eff = self.req_effect[idx]
            if eff is None:
                continue
            name, is_install, mask = eff
            li = mapping.get(name)
            if li is not None:
                if is_install:
                    base[li] &= mask
                else:
                    base[li] &= ~mask
        return base

    def is_satisfiable_subset(self, subset):
        for idx in subset:
            if self.req_absent_install[idx]:
                return False
        roots_by_comp = {}
        for idx in subset:
            name = self.req_install_name[idx]
            if name is not None:
                cid = self.job.comp_of.get(name)
                if cid is None:
                    return False
                roots_by_comp.setdefault(cid, set()).add(name)
        if not roots_by_comp:
            return True
        for cid, root_names in roots_by_comp.items():
            ctx = self.get_context(cid)
            base = self.compute_base_masks(ctx, subset)
            roots = [ctx.mapping[n] for n in root_names]
            if not ctx.feasible(base, roots):
                return False
        return True

    def solve_plan(self):
        for idx in range(len(self.requests)):
            if self.req_absent_install[idx]:
                return None
        roots_by_comp = {}
        for idx in range(len(self.requests)):
            name = self.req_install_name[idx]
            if name is not None:
                cid = self.job.comp_of.get(name)
                if cid is None:
                    return None
                roots_by_comp.setdefault(cid, set()).add(name)
        if not roots_by_comp:
            return {}, [0, 0, 0]
        subset = range(len(self.requests))
        plan = {}
        total_changed = 0
        total_lag = 0
        total_size = 0
        for cid, root_names in roots_by_comp.items():
            ctx = self.get_context(cid)
            base = self.compute_base_masks(ctx, subset)
            roots = [ctx.mapping[n] for n in root_names]
            res = ctx.optimize(base, roots)
            if res is None:
                return None
            sel, obj = res
            total_changed += obj[0]
            total_lag += obj[1]
            total_size += obj[2]
            for li, name in enumerate(ctx.names):
                r = sel[li]
                if r != -1:
                    plan[name] = ctx.pds[li].version_str[r]
        return plan, [total_changed, total_lag, total_size]

    def component_feasible(self, ctx, subset):
        roots = set()
        has_install = False
        for idx in subset:
            name = self.req_install_name[idx]
            if name is not None:
                has_install = True
                li = ctx.mapping.get(name)
                if li is None:
                    return False
                roots.add(li)
        if not has_install:
            return True
        base = self.compute_base_masks(ctx, subset)
        return ctx.feasible(base, list(roots))

    def find_core(self):
        nreq = len(self.requests)
        for idx in range(nreq):
            if not self.is_satisfiable_subset((idx,)):
                return [idx]

        comp_rel = {}
        for idx, req in enumerate(self.requests):
            cid = self.job.comp_of.get(req["name"])
            if cid is not None:
                comp_rel.setdefault(cid, []).append(idx)

        best = None
        for cid, rel in comp_rel.items():
            ctx = self.get_context(cid)
            n = len(rel)
            install_bits = 0
            for pos, idx in enumerate(rel):
                if self.req_install_name[idx] is not None:
                    install_bits |= 1 << pos
            if install_bits == 0:
                continue
            cache = {}

            def is_unsat(mask):
                val = cache.get(mask)
                if val is not None:
                    return val
                if (mask & install_bits) == 0:
                    cache[mask] = False
                    return False
                subset = [rel[pos] for pos in range(n) if (mask >> pos) & 1]
                res = not self.component_feasible(ctx, subset)
                cache[mask] = res
                return res

            full = (1 << n) - 1
            if not is_unsat(full):
                continue
            upper = n + 1
            for order in (list(range(n)), list(reversed(range(n)))):
                cur = full
                for pos in order:
                    cand = cur & ~(1 << pos)
                    if is_unsat(cand):
                        cur = cand
                cnt = cur.bit_count()
                if cnt < upper:
                    upper = cnt
            found = None
            for k in range(1, upper + 1):
                for comb in itertools.combinations(range(n), k):
                    mask = 0
                    for pos in comb:
                        mask |= 1 << pos
                    if (mask & install_bits) == 0:
                        continue
                    if is_unsat(mask):
                        found = [rel[pos] for pos in comb]
                        break
                if found is not None:
                    break
            if found is not None:
                key = (len(found), tuple(found))
                if best is None or key < best[0]:
                    best = (key, found)
        if best is None:
            return list(range(nreq))
        return best[1]


def answer_query(job, query):
    qs = QuerySolver(job, query)
    result = qs.solve_plan()
    if result is not None:
        plan, score = result
        return {"plan": plan, "score": score}
    return {"core": qs.find_core()}


def main():
    jobs = json.load(sys.stdin)
    out = []
    for item in jobs:
        job = Job(item["index"])
        out.append([answer_query(job, query) for query in item["queries"]])
    json.dump(out, sys.stdout)


if __name__ == "__main__":
    main()
