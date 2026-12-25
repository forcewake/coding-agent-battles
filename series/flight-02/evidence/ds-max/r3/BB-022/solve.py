"""Exact dependency resolver and request-core finder."""

from itertools import combinations
import json
import sys

_VERSION_CACHE = {}


def parse_version(text):
    value = _VERSION_CACHE.get(text)
    if value is None:
        a, b, c = text.split(".")
        value = (int(a), int(b), int(c))
        _VERSION_CACHE[text] = value
    return value


class JobIndex:
    def __init__(self, index):
        self.names = sorted(index.keys())
        self.name_to_idx = {name: i for i, name in enumerate(self.names)}
        P = len(self.names)
        self.P = P
        self.releases = []
        self.versions = []
        self.version_tuples = []
        self.yanked = []
        self.rel_reqs = []
        self.has_absent = []
        self.lag_cost = []
        self.lex_cost = []
        self.spec_cache = {}
        self.mask_cache = {}

        for p, name in enumerate(self.names):
            rels = sorted(index[name], key=lambda rel: parse_version(rel["version"]))
            self.releases.append(rels)
            vers = [rel["version"] for rel in rels]
            tuples = [parse_version(v) for v in vers]
            yank = [bool(rel.get("yanked", False)) for rel in rels]
            self.versions.append(vers)
            self.version_tuples.append(tuples)
            self.yanked.append(yank)

            req_lists = []
            absent_flags = []
            for rel in rels:
                reqs = rel.get("requires", {}) or {}
                out = []
                absent = False
                for dep_name, spec in reqs.items():
                    q = self.name_to_idx.get(dep_name)
                    if q is None:
                        absent = True
                    else:
                        out.append((q, spec))
                req_lists.append(out)
                absent_flags.append(absent)
            self.rel_reqs.append(req_lists)
            self.has_absent.append(absent_flags)

            lag = []
            for r in range(len(rels)):
                lag.append(sum(1 for j in range(r + 1, len(rels)) if not yank[j]))
            self.lag_cost.append(lag)

        base = 9
        for p in range(P):
            m = len(self.releases[p])
            weight = base ** (P - 1 - p)
            self.lex_cost.append([(m - r) * weight for r in range(m)])

        self.conflict_masks = [[{} for _ in rels] for rels in self.releases]
        for p, rels in enumerate(self.releases):
            for r, rel in enumerate(rels):
                conflicts = rel.get("conflicts", {}) or {}
                for qname, spec in conflicts.items():
                    if qname == self.names[p]:
                        continue
                    q = self.name_to_idx.get(qname)
                    if q is None:
                        continue
                    mask = self.match_mask(q, spec)
                    m = mask
                    while m:
                        bit = m & -m
                        s = bit.bit_length() - 1
                        m ^= bit
                        d = self.conflict_masks[p][r]
                        d[q] = d.get(q, 0) | bit
                        d2 = self.conflict_masks[q][s]
                        d2[p] = d2.get(p, 0) | (1 << r)

    def parse_spec(self, spec):
        if spec in self.spec_cache:
            return self.spec_cache[spec]
        if spec.strip() == "*":
            parsed = None
        else:
            parsed = []
            for part in spec.split("||"):
                comps = []
                for tok in part.strip().split():
                    if tok == "*":
                        comps.append(("*", None))
                    else:
                        if tok.startswith("<=") or tok.startswith(">=") or tok.startswith("!="):
                            op = tok[:2]
                            vtext = tok[2:]
                        else:
                            op = tok[0]
                            vtext = tok[1:]
                        comps.append((op, parse_version(vtext)))
                parsed.append(comps)
        self.spec_cache[spec] = parsed
        return parsed

    @staticmethod
    def matches_alts(version, alts):
        if alts is None:
            return True
        for comps in alts:
            good = True
            for op, bound in comps:
                if op == "*":
                    continue
                if op == "=":
                    ok = version == bound
                elif op == "!=":
                    ok = version != bound
                elif op == "<":
                    ok = version < bound
                elif op == "<=":
                    ok = version <= bound
                elif op == ">":
                    ok = version > bound
                elif op == ">=":
                    ok = version >= bound
                else:  # ^
                    ok = bound <= version < (bound[0] + 1, 0, 0)
                if not ok:
                    good = False
                    break
            if good:
                return True
        return False

    def match_mask(self, p, spec):
        key = (p, spec)
        cached = self.mask_cache.get(key)
        if cached is not None:
            return cached
        alts = self.parse_spec(spec)
        mask = 0
        if alts is None:
            mask = (1 << len(self.releases[p])) - 1
        else:
            for r, version in enumerate(self.version_tuples[p]):
                if self.matches_alts(version, alts):
                    mask |= 1 << r
        self.mask_cache[key] = mask
        return mask


class QueryContext:
    def __init__(self, job, query):
        self.job = job
        self.overrides = query.get("overrides", {}) or {}
        self.locked = query.get("locked", {}) or {}
        P = job.P
        self.base_valid = [None] * P
        self.reqs = [None] * P
        self.conflict_masks = job.conflict_masks
        self.costs = []
        for p in range(P):
            name = job.names[p]
            in_locked = name in self.locked
            locked_ver = self.locked.get(name)
            arr = []
            for r in range(len(job.releases[p])):
                changed = 1 if (in_locked and job.versions[p][r] != locked_ver) else 0
                arr.append((changed, job.lag_cost[p][r], 1, job.lex_cost[p][r]))
            self.costs.append(arr)

    def ensure(self, p):
        if self.base_valid[p] is not None:
            return
        job = self.job
        pname = job.names[p]
        locked_ver = self.locked.get(pname)
        in_locked = pname in self.locked
        bv = 0
        reqp = [None] * len(job.releases[p])
        for r, rel in enumerate(job.releases[p]):
            ok = True
            if job.yanked[p][r]:
                if not (in_locked and locked_ver == job.versions[p][r]):
                    ok = False
            reqlist = []
            if ok:
                if job.has_absent[p][r]:
                    ok = False
                else:
                    for q, orig_spec in job.rel_reqs[p][r]:
                        qname = job.names[q]
                        eff = self.overrides.get(qname, orig_spec)
                        mask = job.match_mask(q, eff)
                        if q == p:
                            if not (mask & (1 << r)):
                                ok = False
                                break
                        else:
                            if mask == 0:
                                ok = False
                                break
                            reqlist.append((q, mask))
            if ok:
                bv |= 1 << r
                reqp[r] = reqlist
            else:
                reqp[r] = []
        self.base_valid[p] = bv
        self.reqs[p] = reqp

    def build_components(self, roots):
        closure = set()
        order = []
        adj = {}
        queue = []

        def add_node(p):
            if p not in closure:
                closure.add(p)
                order.append(p)
                adj.setdefault(p, set())

        for p in sorted(roots):
            self.ensure(p)
            if p not in closure:
                add_node(p)
                queue.append(p)

        qi = 0
        while qi < len(queue):
            p = queue[qi]
            qi += 1
            bv = self.base_valid[p]
            m = bv
            while m:
                bit = m & -m
                r = bit.bit_length() - 1
                m ^= bit
                for q, reqmask in self.reqs[p][r]:
                    self.ensure(q)
                    if self.base_valid[q] & reqmask:
                        if q not in closure:
                            add_node(q)
                            queue.append(q)
                        adj[p].add(q)
                        adj[q].add(p)

        for p in order:
            bv = self.base_valid[p]
            m = bv
            while m:
                bit = m & -m
                r = bit.bit_length() - 1
                m ^= bit
                for q, cmask in self.conflict_masks[p][r].items():
                    if q in closure and q != p and (self.base_valid[q] & cmask):
                        adj[p].add(q)
                        adj[q].add(p)

        visited = set()
        comps = []
        comp_of = {}
        for p in order:
            if p in visited:
                continue
            stack = [p]
            visited.add(p)
            comp = []
            while stack:
                x = stack.pop()
                comp.append(x)
                for y in adj.get(x, ()):
                    if y not in visited:
                        visited.add(y)
                        stack.append(y)
            comp_set = set(comp)
            comp = [x for x in order if x in comp_set]
            ci = len(comps)
            comps.append(comp)
            for x in comp:
                comp_of[x] = ci
        return closure, comps, comp_of


class ComponentSolver:
    def __init__(self, ctx, active):
        self.ctx = ctx
        self.job = ctx.job
        self.active = active
        self.costs = ctx.costs
        self.reqs = ctx.reqs
        self.conflicts = ctx.conflict_masks
        self.min_cache = {}

    def propagate(self, dom, forced, resolved):
        active = self.active
        reqs = self.reqs
        conflicts = self.conflicts
        changed = True
        while changed:
            changed = False
            for p in active:
                bitp = 1 << p
                if resolved & bitp:
                    continue
                mask = dom[p]
                if mask == 0:
                    if forced & bitp:
                        return False, forced, resolved
                    continue
                newmask = mask
                m = mask
                rp = reqs[p]
                while m:
                    bit = m & -m
                    r = bit.bit_length() - 1
                    m ^= bit
                    ok = True
                    for q, reqmask in rp[r]:
                        if resolved & (1 << q):
                            continue
                        if (dom[q] & reqmask) == 0:
                            ok = False
                            break
                    if ok:
                        for q, cmask in conflicts[p][r].items():
                            if (forced & (1 << q)) and ((dom[q] & ~cmask) == 0):
                                ok = False
                                break
                    if not ok:
                        newmask ^= bit
                if newmask != mask:
                    dom[p] = newmask
                    changed = True
                    if (forced & bitp) and newmask == 0:
                        return False, forced, resolved

            for p in active:
                bitp = 1 << p
                if (forced & bitp) and dom[p]:
                    m = dom[p]
                    if (m & (m - 1)) == 0:
                        r = m.bit_length() - 1
                        for q, reqmask in reqs[p][r]:
                            bitq = 1 << q
                            if resolved & bitq:
                                continue
                            old = dom[q]
                            new = old & reqmask
                            if new != old:
                                dom[q] = new
                                changed = True
                            if not (forced & bitq):
                                forced |= bitq
                                changed = True
                            if dom[q] == 0:
                                return False, forced, resolved
                        for q, cmask in conflicts[p][r].items():
                            bitq = 1 << q
                            if resolved & bitq:
                                continue
                            old = dom[q]
                            if old & cmask:
                                new = old & ~cmask
                                dom[q] = new
                                changed = True
                                if new == 0 and (forced & bitq):
                                    return False, forced, resolved
        return True, forced, resolved

    def exists_plan(self, init_dom, init_forced):
        active = self.active
        dead = set()

        def rec(dom, forced, resolved):
            ok, forced, resolved = self.propagate(dom, forced, resolved)
            if not ok:
                return False
            any_multi = False
            for p in active:
                bitp = 1 << p
                if forced & bitp:
                    m = dom[p]
                    if (m & (m - 1)) == 0:
                        forced &= ~bitp
                        resolved |= bitp
                        dom[p] = 0
                    else:
                        any_multi = True
            if not any_multi:
                return True
            key = (bytes(dom), forced, resolved)
            if key in dead:
                return False
            bestp = -1
            bestcnt = 99
            for p in active:
                if forced & (1 << p):
                    cnt = dom[p].bit_count()
                    if cnt < bestcnt:
                        bestcnt = cnt
                        bestp = p
            bits = []
            m = dom[bestp]
            while m:
                bit = m & -m
                bits.append(bit.bit_length() - 1)
                m ^= bit
            bits.sort(key=lambda r: self.costs[bestp][r])
            for r in bits:
                dom2 = dom[:]
                dom2[bestp] = 1 << r
                if rec(dom2, forced, resolved):
                    return True
            dead.add(key)
            return False

        return rec(init_dom[:], init_forced, 0)

    def solve_opt(self, init_dom, init_forced):
        active = self.active
        costs = self.costs
        memo = {}

        def min_cost(p, mask):
            key = (p, mask)
            val = self.min_cache.get(key)
            if val is not None:
                return val
            best = None
            m = mask
            while m:
                bit = m & -m
                r = bit.bit_length() - 1
                m ^= bit
                c = costs[p][r]
                if best is None or c < best:
                    best = c
            self.min_cache[key] = best
            return best

        def add(a, b):
            return (a[0] + b[0], a[1] + b[1], a[2] + b[2], a[3] + b[3])

        def rec(dom, forced, resolved):
            ok, forced, resolved = self.propagate(dom, forced, resolved)
            if not ok:
                return None
            base_cost = (0, 0, 0, 0)
            base_plan = {}
            any_multi = False
            for p in active:
                bitp = 1 << p
                if forced & bitp:
                    m = dom[p]
                    if (m & (m - 1)) == 0:
                        r = m.bit_length() - 1
                        c = costs[p][r]
                        base_cost = (
                            base_cost[0] + c[0],
                            base_cost[1] + c[1],
                            base_cost[2] + c[2],
                            base_cost[3] + c[3],
                        )
                        base_plan[p] = r
                        forced &= ~bitp
                        resolved |= bitp
                        dom[p] = 0
                    else:
                        any_multi = True
            if not any_multi:
                return base_cost, base_plan
            key = (bytes(dom), forced, resolved)
            if key in memo:
                cached = memo[key]
                if cached is None:
                    return None
                sc, sp = cached
                merged = dict(base_plan)
                merged.update(sp)
                return add(base_cost, sc), merged

            bestp = -1
            bestcnt = 99
            for p in active:
                if forced & (1 << p):
                    cnt = dom[p].bit_count()
                    if cnt < bestcnt:
                        bestcnt = cnt
                        bestp = p
            other_lb = (0, 0, 0, 0)
            for q in active:
                if q != bestp and (forced & (1 << q)):
                    other_lb = add(other_lb, min_cost(q, dom[q]))
            bits = []
            m = dom[bestp]
            while m:
                bit = m & -m
                bits.append(bit.bit_length() - 1)
                m ^= bit
            bits.sort(key=lambda r: costs[bestp][r])

            best_result = None
            best_cost = None
            for r in bits:
                lb = add(other_lb, costs[bestp][r])
                if best_cost is not None and lb > best_cost:
                    continue
                dom2 = dom[:]
                dom2[bestp] = 1 << r
                child = rec(dom2, forced, resolved)
                if child is None:
                    continue
                cc, cp = child
                if best_result is None or cc < best_cost:
                    best_result = child
                    best_cost = cc
            if best_result is None:
                memo[key] = None
                return None
            memo[key] = best_result
            sc, sp = best_result
            merged = dict(base_plan)
            merged.update(sp)
            return add(base_cost, sc), merged

        return rec(init_dom[:], init_forced, 0)


def init_state(ctx, comp_pkgs, indices, descs):
    forbid = {}
    install = {}
    for i in indices:
        desc = descs[i]
        t = desc[0]
        if t == "forbid":
            p, mask = desc[1], desc[2]
            forbid[p] = forbid.get(p, 0) | mask
        elif t == "install":
            p, mask = desc[1], desc[2]
            if p in install:
                install[p] &= mask
            else:
                install[p] = mask
    P = ctx.job.P
    dom = [0] * P
    forced = 0
    for p in comp_pkgs:
        d = ctx.base_valid[p] & ~forbid.get(p, 0)
        if p in install:
            d &= install[p]
            forced |= 1 << p
        dom[p] = d
    return dom, forced


def feasible_subset(ctx, comp_pkgs, combo, descs):
    dom, forced = init_state(ctx, comp_pkgs, combo, descs)
    solver = ComponentSolver(ctx, comp_pkgs)
    return solver.exists_plan(dom, forced)


def solve_query(job, query):
    ctx = QueryContext(job, query)
    requests = query.get("requests", []) or []
    descs = []
    roots = set()
    absent_install = []
    for i, req in enumerate(requests):
        op = req["op"]
        name = req["name"]
        rng = req.get("range", "*")
        if op == "install":
            p = job.name_to_idx.get(name)
            if p is None:
                descs.append(("install_absent",))
                absent_install.append(i)
            else:
                eff = ctx.overrides.get(name, rng)
                mask = job.match_mask(p, eff)
                descs.append(("install", p, mask))
                roots.add(p)
        else:
            p = job.name_to_idx.get(name)
            if p is None:
                descs.append(("noop",))
            else:
                mask = job.match_mask(p, rng)
                descs.append(("forbid", p, mask))

    closure, comps, comp_of = ctx.build_components(roots)
    comp_reqs = [[] for _ in comps]
    req_group = [-1] * len(requests)
    for i, desc in enumerate(descs):
        t = desc[0]
        if t == "install_absent":
            req_group[i] = -2
        elif t == "install" or t == "forbid":
            p = desc[1]
            if p in comp_of:
                ci = comp_of[p]
                req_group[i] = ci
                comp_reqs[ci].append(i)

    if absent_install:
        for i, desc in enumerate(descs):
            t = desc[0]
            if t == "install_absent":
                return {"core": [i]}
            if t == "install":
                ci = req_group[i]
                if not feasible_subset(ctx, comps[ci], (i,), descs):
                    return {"core": [i]}
        return {"core": [absent_install[0]]}

    plan_map = {}
    total_cost = (0, 0, 0, 0)
    comp_status = {}
    valid = True
    for ci, comp in enumerate(comps):
        dom, forced = init_state(ctx, comp, comp_reqs[ci], descs)
        solver = ComponentSolver(ctx, comp)
        result = solver.solve_opt(dom, forced)
        if result is None:
            valid = False
            comp_status[ci] = False
            break
        comp_status[ci] = True
        c, p = result
        total_cost = (
            total_cost[0] + c[0],
            total_cost[1] + c[1],
            total_cost[2] + c[2],
            total_cost[3] + c[3],
        )
        plan_map.update(p)

    if valid:
        plan = {
            job.names[p]: job.versions[p][r]
            for p, r in sorted(plan_map.items())
        }
        return {
            "plan": plan,
            "score": [total_cost[0], total_cost[1], total_cost[2]],
        }

    unsat_groups = []
    for ci in range(len(comps)):
        status = comp_status.get(ci)
        if status is True:
            continue
        if status is False:
            unsat_groups.append(ci)
            continue
        if not feasible_subset(ctx, comps[ci], tuple(comp_reqs[ci]), descs):
            unsat_groups.append(ci)

    relevant = []
    group_of = {}
    for ci in unsat_groups:
        for i in comp_reqs[ci]:
            relevant.append(i)
            group_of[i] = ci
    relevant.sort()

    for k in range(1, len(relevant) + 1):
        for combo in combinations(relevant, k):
            gs = {group_of[i] for i in combo}
            if len(gs) != 1:
                continue
            if not any(descs[i][0] == "install" for i in combo):
                continue
            ci = next(iter(gs))
            if not feasible_subset(ctx, comps[ci], combo, descs):
                return {"core": list(combo)}
    return {"core": list(range(len(requests)))}


def main():
    jobs = json.load(sys.stdin)
    answers = []
    for job_data in jobs:
        job = JobIndex(job_data["index"])
        answers.append([solve_query(job, q) for q in job_data["queries"]])
    json.dump(answers, sys.stdout)


if __name__ == "__main__":
    main()
