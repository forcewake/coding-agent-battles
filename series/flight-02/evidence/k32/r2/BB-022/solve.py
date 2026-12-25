"""Dependency resolver behind the package manager's install command."""

import heapq
import itertools
import json
import sys


def parse_version(v):
    return tuple(int(part) for part in v.split("."))


def compile_spec(spec):
    if spec == "*":
        return None
    compiled = []
    for alt in spec.split(" || "):
        comps = []
        for item in alt.split():
            i = 0
            while i < len(item) and item[i] in "<>=!^":
                i += 1
            op = item[:i]
            bound = tuple(int(x) for x in item[i:].split("."))
            comps.append((op, bound))
        compiled.append(tuple(comps))
    return tuple(compiled)


def spec_holds(vt, compiled):
    if compiled is None:
        return True
    for alt in compiled:
        ok = True
        for op, b in alt:
            if op == "=":
                if vt != b:
                    ok = False
                    break
            elif op == "!=":
                if vt == b:
                    ok = False
                    break
            elif op == "<":
                if not vt < b:
                    ok = False
                    break
            elif op == "<=":
                if not vt <= b:
                    ok = False
                    break
            elif op == ">":
                if not vt > b:
                    ok = False
                    break
            elif op == ">=":
                if not vt >= b:
                    ok = False
                    break
            else:
                if not (b <= vt < (b[0] + 1, 0, 0)):
                    ok = False
                    break
        if ok:
            return True
    return False


class CDCL:
    def __init__(self, n_real, capacity):
        self.n_real = n_real
        self.capacity = capacity
        self.n_vars = n_real
        self.off = capacity + 2
        self.watches = [[] for _ in range(2 * self.off + 2)]
        self.vals = [0] * (2 * self.off + 2)
        self.level = [0] * (capacity + 1)
        self.reason = [None] * (capacity + 1)
        self.clauses = []
        self.root_units = []
        self.root_done = 0
        self.trail = []
        self.trail_lim = []
        self.qhead = 0
        self.activity = [0.0] * (n_real + 1)
        self.var_inc = 1.0
        self.phase = [0] + list(range(1, n_real + 1))
        self.heap = [(-0.0, v) for v in range(1, n_real + 1)]
        heapq.heapify(self.heap)
        self.pb_list = []

    def new_selector(self):
        self.n_vars += 1
        return self.n_vars

    def add_clause(self, c):
        ci = len(self.clauses)
        self.clauses.append(c)
        n = len(c)
        if n == 1:
            self.root_units.append((c[0], ci))
        elif n >= 2:
            off = self.off
            self.watches[c[0] + off].append(ci)
            self.watches[c[1] + off].append(ci)
        return ci

    def enqueue(self, lit, ci):
        v = lit if lit > 0 else -lit
        off = self.off
        self.vals[lit + off] = 1
        self.vals[-lit + off] = -1
        self.level[v] = len(self.trail_lim)
        self.reason[v] = ci
        self.trail.append(lit)
        if v <= self.n_real:
            self.phase[v] = lit

    def cancel_until(self, lvl):
        tl = self.trail_lim
        L = len(tl)
        if L <= lvl:
            return
        cut = tl[lvl]
        trail = self.trail
        vals = self.vals
        off = self.off
        reason = self.reason
        level = self.level
        for i in range(len(trail) - 1, cut - 1, -1):
            t = trail[i]
            vals[t + off] = 0
            vals[-t + off] = 0
            v = t if t > 0 else -t
            reason[v] = None
            level[v] = 0
        del trail[cut:]
        del tl[lvl:]
        if self.qhead > cut:
            self.qhead = cut

    def process_root_units(self):
        vals = self.vals
        off = self.off
        while self.root_done < len(self.root_units):
            u, ci = self.root_units[self.root_done]
            self.root_done += 1
            uv = vals[u + off]
            if uv == -1:
                return False
            if uv == 0:
                self.enqueue(u, ci)
        return True

    def prop_pbs(self):
        vals = self.vals
        off = self.off
        for pb in self.pb_list:
            s = pb[0]
            if vals[s + off] != 1:
                continue
            lits = pb[1]
            ws = pb[2]
            K = pb[3]
            sum_true = 0
            true_lits = []
            for i in range(len(lits)):
                l = lits[i]
                if vals[l + off] == 1:
                    sum_true += ws[i]
                    true_lits.append(l)
            if sum_true > K:
                c = [-s] + [-tl for tl in true_lits]
                return self.add_clause(c)
            slack = K - sum_true
            did = False
            for i in range(len(lits)):
                l = lits[i]
                if ws[i] > slack and vals[l + off] == 0:
                    c = [-l, -s] + [-tl for tl in true_lits]
                    ci = self.add_clause(c)
                    self.enqueue(-l, ci)
                    did = True
            if did:
                return -2
        return -1

    def propagate(self):
        vals = self.vals
        off = self.off
        trail = self.trail
        watches = self.watches
        clauses = self.clauses
        enqueue = self.enqueue
        while True:
            while self.qhead < len(trail):
                p = trail[self.qhead]
                self.qhead += 1
                fl = -p
                wi = fl + off
                ws = watches[wi]
                new_ws = []
                for pos in range(len(ws)):
                    ci = ws[pos]
                    c = clauses[ci]
                    if c[0] == fl:
                        other = c[1]
                        fpos = 0
                    else:
                        other = c[0]
                        fpos = 1
                    if vals[other + off] == 1:
                        new_ws.append(ci)
                        continue
                    found = False
                    for k2 in range(2, len(c)):
                        lk = c[k2]
                        if vals[lk + off] != -1:
                            c[fpos] = lk
                            c[k2] = fl
                            watches[lk + off].append(ci)
                            found = True
                            break
                    if found:
                        continue
                    new_ws.append(ci)
                    oval = vals[other + off]
                    if oval == -1:
                        new_ws.extend(ws[pos + 1:])
                        watches[wi] = new_ws
                        return ci
                    enqueue(other, ci)
                watches[wi] = new_ws
            if self.pb_list:
                pr = self.prop_pbs()
                if pr == -2:
                    continue
                if pr != -1:
                    return pr
            return None

    def analyze(self, confl_ci):
        L = len(self.trail_lim)
        trail = self.trail
        level = self.level
        reason = self.reason
        clauses = self.clauses
        added = set()
        active = set()
        learnt = []
        pathC = 0
        idx = len(trail) - 1
        c = clauses[confl_ci]
        cur_lit = 0
        while True:
            for q in c:
                v = q if q > 0 else -q
                if v in added:
                    continue
                lv = level[v]
                if lv == 0:
                    continue
                added.add(v)
                if lv == L:
                    active.add(v)
                    pathC += 1
                else:
                    learnt.append(q)
            tv = 0
            t = 0
            while idx >= 0:
                t = trail[idx]
                idx -= 1
                tv = t if t > 0 else -t
                if tv in active:
                    break
            active.discard(tv)
            pathC -= 1
            cur_lit = -t
            if pathC <= 0:
                break
            rci = reason[tv]
            if rci is None:
                break
            c = clauses[rci]
        lc = [cur_lit] + learnt
        bt = 0
        if learnt:
            best_i = 0
            best_lv = level[learnt[0] if learnt[0] > 0 else -learnt[0]]
            for i in range(1, len(learnt)):
                lv = level[learnt[i] if learnt[i] > 0 else -learnt[i]]
                if lv > best_lv:
                    best_lv = lv
                    best_i = i
            bt = best_lv
            if best_i != 0:
                learnt[0], learnt[best_i] = learnt[best_i], learnt[0]
        return lc, bt

    def pick_branch_lit(self):
        h = self.heap
        vals = self.vals
        off = self.off
        act = self.activity
        n_real = self.n_real
        while True:
            while h:
                na, v = h[0]
                if vals[v + off] != 0 or -na != act[v]:
                    heapq.heappop(h)
                    continue
                heapq.heappop(h)
                return self.phase[v]
            found = False
            for v in range(1, n_real + 1):
                if vals[v + off] == 0:
                    h.append((-act[v], v))
                    found = True
            if not found:
                return None
            heapq.heapify(h)

    def solve(self, assumptions):
        self.cancel_until(0)
        if not self.process_root_units():
            return False
        assump_list = []
        seen_a = set()
        for a in assumptions:
            if a in seen_a:
                continue
            if -a in seen_a:
                return False
            seen_a.add(a)
            assump_list.append(a)
        aset = set(assump_list)
        self.pb_list = [pb for pb in self.pb_list if pb[0] in aset]

        vals = self.vals
        off = self.off
        n_real = self.n_real
        trail_lim = self.trail_lim
        trail = self.trail
        conflicts = 0
        next_restart = 100

        while True:
            confl = self.propagate()
            if confl is not None:
                L = len(trail_lim)
                if L == 0:
                    return False
                lc, bt = self.analyze(confl)
                if not lc:
                    return False
                self.var_inc *= 1.0526315789473684
                if self.var_inc > 1e100:
                    self.var_inc *= 1e-100
                    for v in range(1, n_real + 1):
                        self.activity[v] *= 1e-100
                    self.heap = [(-self.activity[v], v)
                                 for v in range(1, n_real + 1) if vals[v + off] == 0]
                    heapq.heapify(self.heap)
                inc = self.var_inc
                for l in lc:
                    v = l if l > 0 else -l
                    if v <= n_real:
                        nv = self.activity[v] + inc
                        self.activity[v] = nv
                        heapq.heappush(self.heap, (-nv, v))
                ci = self.add_clause(lc)
                if len(lc) == 1:
                    self.cancel_until(0)
                else:
                    self.cancel_until(bt)
                u = lc[0]
                uv = vals[u + off]
                if uv == -1:
                    return False
                if uv == 0:
                    self.enqueue(u, ci)
                conflicts += 1
                if conflicts >= next_restart:
                    self.cancel_until(0)
                    next_restart = int(next_restart * 1.6) + 50
                continue

            d = len(trail_lim)
            if d < len(assump_list):
                a = assump_list[d]
                va = vals[a + off]
                if va == -1:
                    return False
                trail_lim.append(len(trail))
                if va == 0:
                    self.enqueue(a, None)
                continue

            dec = self.pick_branch_lit()
            if dec is None:
                return True
            trail_lim.append(len(trail))
            self.enqueue(dec, None)


class ResolverJob:
    def __init__(self, index, queries):
        self.index = index
        self.queries = queries
        self.pkg_names = sorted(p for p in index if index[p])

        self.releases = {}
        self.rel_versions = {}
        self.rel_vt = {}
        self.ver_idx = {}
        self.lag_vals = {}
        self.x_var = {}
        self.var_to_pr = [None]

        for p in self.pkg_names:
            rels = sorted(index[p], key=lambda r: parse_version(r["version"]))
            self.releases[p] = rels
            vers = [r["version"] for r in rels]
            vts = [parse_version(v) for v in vers]
            self.rel_versions[p] = vers
            self.rel_vt[p] = vts
            self.ver_idx[p] = {v: i for i, v in enumerate(vers)}
            non_yanked_vts = [parse_version(r["version"]) for r in index[p]
                              if not r.get("yanked")]
            self.lag_vals[p] = [
                sum(1 for nvt in non_yanked_vts if nvt > vt) for vt in vts
            ]
            self.x_var[p] = []

        n_real = 0
        for p in self.pkg_names:
            for r in range(len(self.releases[p])):
                n_real += 1
                self.x_var[p].append(n_real)
                self.var_to_pr.append((p, r))
        self.n_real = n_real

        max_req = sum(len(q["requests"]) for q in queries)
        capacity = n_real + max_req + len(queries) * 60 + 200
        self.solver = CDCL(n_real, capacity)
        self.match_cache = {}
        self.spec_cache = {}

        for p in self.pkg_names:
            xv = self.x_var[p]
            n = len(xv)
            for i in range(n):
                for j in range(i + 1, n):
                    self.solver.add_clause([-xv[i], -xv[j]])

        seen_conf = set()
        for p in self.pkg_names:
            xv = self.x_var[p]
            for r, rel in enumerate(self.releases[p]):
                conf = rel.get("conflicts") or {}
                if not conf:
                    continue
                vx = xv[r]
                for dep, rng in conf.items():
                    if dep == p:
                        continue
                    dep_vars = self.x_var.get(dep)
                    if not dep_vars:
                        continue
                    for ri in self.match_releases(dep, rng):
                        vb = dep_vars[ri]
                        pair = (vx, vb) if vx < vb else (vb, vx)
                        if pair not in seen_conf:
                            seen_conf.add(pair)
                            self.solver.add_clause([-pair[0], -pair[1]])

        self.yank_entries = []
        for p in self.pkg_names:
            for r, rel in enumerate(self.releases[p]):
                if rel.get("yanked"):
                    self.yank_entries.append((self.x_var[p][r], p, self.rel_versions[p][r]))

        self.ov_selectors = {}
        self.q_cache = {}

    def match_releases(self, p, spec):
        key = (p, spec)
        res = self.match_cache.get(key)
        if res is not None:
            return res
        vts = self.rel_vt.get(p)
        if not vts:
            res = ()
        else:
            if spec not in self.spec_cache:
                self.spec_cache[spec] = compile_spec(spec)
            comp = self.spec_cache[spec]
            res = tuple(r for r, vt in enumerate(vts) if spec_holds(vt, comp))
        self.match_cache[key] = res
        return res

    def get_overrides_selector(self, overrides):
        key = tuple(sorted(overrides.items()))
        s = self.ov_selectors.get(key)
        if s is not None:
            return s
        s = self.solver.new_selector()
        self.ov_selectors[key] = s
        for p in self.pkg_names:
            xv = self.x_var[p]
            for r, rel in enumerate(self.releases[p]):
                req = rel.get("requires") or {}
                if not req:
                    continue
                vx = xv[r]
                for dep, drng in req.items():
                    eff = overrides.get(dep, drng)
                    if dep in self.x_var:
                        ml = [self.x_var[dep][ri] for ri in self.match_releases(dep, eff)]
                    else:
                        ml = []
                    if vx in ml:
                        continue
                    self.solver.add_clause([-s, -vx] + ml)
        return s

    def prepare_query_context(self, query):
        overrides = query["overrides"]
        requests = query["requests"]
        locked = query["locked"]
        s_ov = self.get_overrides_selector(overrides)

        req_sels = []
        for req in requests:
            s = self.solver.new_selector()
            req_sels.append(s)
            name = req["name"]
            rng = req["range"]
            if req["op"] == "install":
                eff = overrides.get(name, rng)
                if name in self.x_var:
                    ml = [self.x_var[name][ri] for ri in self.match_releases(name, eff)]
                else:
                    ml = []
                self.solver.add_clause([-s] + ml)
            else:
                if name in self.x_var:
                    for ri in self.match_releases(name, rng):
                        self.solver.add_clause([-s, -self.x_var[name][ri]])

        base = [s_ov]
        dis_yanked = [-v for v, p, ver in self.yank_entries if locked.get(p) != ver]
        if dis_yanked:
            s_y = self.solver.new_selector()
            for lv in dis_yanked:
                self.solver.add_clause([-s_y, lv])
            base.append(s_y)
        return req_sels, base

    def extract(self, locked):
        vals = self.solver.vals
        off = self.solver.off
        plan = {}
        ch = 0
        lag = 0
        for v in range(1, self.n_real + 1):
            if vals[v + off] == 1:
                p, r = self.var_to_pr[v]
                ver = self.rel_versions[p][r]
                plan[p] = ver
                if locked.get(p, ver) != ver:
                    ch += 1
                lag += self.lag_vals[p][r]
        return plan, ch, lag, len(plan)

    def make_pb(self, lits, ws, bound):
        s = self.solver.new_selector()
        self.solver.pb_list.append((s, lits, ws, bound))
        return s

    def optimize(self, base, req_sels_all, locked):
        solver = self.solver
        base_assumps = base + req_sels_all
        best = self.extract(locked)
        stage_assumps = []

        ch_lits = []
        ch_ws = []
        for v in range(1, self.n_real + 1):
            p, r = self.var_to_pr[v]
            ver = self.rel_versions[p][r]
            if locked.get(p, ver) != ver:
                ch_lits.append(v)
                ch_ws.append(1)
        if best[1] > 0 and ch_lits:
            lo, hi = 0, best[1]
            while lo < hi:
                mid = (lo + hi) // 2
                sel = self.make_pb(ch_lits, ch_ws, mid)
                if solver.solve(base_assumps + stage_assumps + [sel]):
                    best = self.extract(locked)
                    hi = best[1]
                else:
                    lo = mid + 1
        if ch_lits:
            sel = self.make_pb(ch_lits, ch_ws, best[1])
            stage_assumps.append(sel)

        lag_lits = []
        lag_ws = []
        for v in range(1, self.n_real + 1):
            p, r = self.var_to_pr[v]
            w = self.lag_vals[p][r]
            if w > 0:
                lag_lits.append(v)
                lag_ws.append(w)
        if best[2] > 0 and lag_lits:
            lo, hi = 0, best[2]
            while lo < hi:
                mid = (lo + hi) // 2
                sel = self.make_pb(lag_lits, lag_ws, mid)
                if solver.solve(base_assumps + stage_assumps + [sel]):
                    best = self.extract(locked)
                    hi = best[2]
                else:
                    lo = mid + 1
        if lag_lits:
            sel = self.make_pb(lag_lits, lag_ws, best[2])
            stage_assumps.append(sel)

        all_lits = list(range(1, self.n_real + 1))
        all_ws = [1] * self.n_real
        if best[3] > 0 and self.n_real > 0:
            lo, hi = 0, best[3]
            while lo < hi:
                mid = (lo + hi) // 2
                sel = self.make_pb(all_lits, all_ws, mid)
                if solver.solve(base_assumps + stage_assumps + [sel]):
                    best = self.extract(locked)
                    hi = best[3]
                else:
                    lo = mid + 1
        if self.n_real > 0:
            sel = self.make_pb(all_lits, all_ws, best[3])
            stage_assumps.append(sel)

        s_tie = solver.new_selector()
        stage_assumps.append(s_tie)
        for p in self.pkg_names:
            pv = self.x_var[p]
            n = len(pv)
            if p in best[0]:
                cur_rank = n - self.ver_idx[p][best[0][p]]
            else:
                cur_rank = 0
            if cur_rank > 0:
                lo, hi = 0, cur_rank
                while lo < hi:
                    mid = (lo + hi) // 2
                    probe = [-v for v in pv[:n - mid]]
                    if solver.solve(base_assumps + stage_assumps + probe):
                        best = self.extract(locked)
                        if p in best[0]:
                            hi = n - self.ver_idx[p][best[0][p]]
                        else:
                            hi = 0
                    else:
                        lo = mid + 1
                min_rank = lo
            else:
                min_rank = 0
            if min_rank == 0:
                for v in pv:
                    solver.add_clause([-s_tie, -v])
            else:
                v_star = pv[n - min_rank]
                solver.add_clause([-s_tie, v_star])

        return {"plan": best[0], "score": [best[1], best[2], best[3]]}

    def find_core(self, n_req, base, req_sels):
        solver = self.solver
        memo = {0: False}

        def is_unsat(mask):
            if mask in memo:
                return memo[mask]
            ass = list(base)
            m = mask
            while m:
                lb = m & -m
                i = lb.bit_length() - 1
                ass.append(req_sels[i])
                m ^= lb
            res = not solver.solve(ass)
            memo[mask] = res
            return res

        M = list(range(n_req))
        for i in range(n_req):
            cand = 0
            for j in M:
                if j != i:
                    cand |= 1 << j
            if is_unsat(cand):
                M.remove(i)

        m = len(M)
        m_mask = 0
        for i in M:
            m_mask |= 1 << i
        memo[m_mask] = True
        sat_masks = [k for k, val in memo.items() if not val and k != 0]
        BITS = [1 << i for i in range(n_req)]

        for k in range(1, m + 1):
            rel_sat = [sm for sm in sat_masks if sm.bit_count() >= k] if k >= 2 else []
            rel_sat = rel_sat[:256]
            for comb in itertools.combinations(range(n_req), k):
                cm = 0
                for i in comb:
                    cm |= BITS[i]
                if cm in memo:
                    if memo[cm]:
                        return list(comb)
                    continue
                skip = False
                for sm in rel_sat:
                    if sm & cm == cm:
                        skip = True
                        break
                if skip:
                    memo[cm] = False
                    continue
                if is_unsat(cm):
                    return list(comb)
                sat_masks.append(cm)
        return sorted(M)

    def answer(self, q_idx, query):
        requests = query["requests"]
        if not requests:
            return {"plan": {}, "score": [0, 0, 0]}

        key = (
            tuple((r["op"], r["name"], r["range"]) for r in requests),
            tuple(sorted(query["overrides"].items())),
            tuple(sorted(query["locked"].items())),
        )
        if key in self.q_cache:
            return self.q_cache[key]

        req_sels, base = self.prepare_query_context(query)
        n_req = len(requests)
        if self.solver.solve(base + req_sels):
            ans = self.optimize(base, req_sels, query["locked"])
        else:
            core = self.find_core(n_req, base, req_sels)
            ans = {"core": core}
        self.q_cache[key] = ans
        return ans

    def run(self):
        return [self.answer(i, q) for i, q in enumerate(self.queries)]


def solve_job(job):
    return ResolverJob(job["index"], job["queries"]).run()


def main():
    jobs = json.load(sys.stdin)
    json.dump([solve_job(job) for job in jobs], sys.stdout)


if __name__ == "__main__":
    main()
