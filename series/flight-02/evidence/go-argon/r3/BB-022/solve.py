"""Exact dependency resolver and smallest-core failure explainer."""

import json
import operator
import sys

OPS = {
    "=": operator.eq,
    "!=": operator.ne,
    "<": operator.lt,
    "<=": operator.le,
    ">": operator.gt,
    ">=": operator.ge,
}

MASK_STATES = [
    tuple(s for s in range(9) if (m >> s) & 1)
    for m in range(512)
]

INF = 1 << 60


def parse_ver(version: str) -> tuple[int, int, int]:
    a, b, c = version.split(".")
    return (int(a), int(b), int(c))


def holds(version: tuple[int, int, int], comparator: str) -> bool:
    text = comparator.lstrip("<>=!^")
    op = comparator[: len(comparator) - len(text)]
    bound = parse_ver(text)
    if op == "^":
        return bound <= version < (bound[0] + 1, 0, 0)
    return OPS[op](version, bound)


class JobIndex:
    def __init__(self, raw_index: dict):
        self.pkg_names = sorted(raw_index.keys())
        self.num_pkgs = len(self.pkg_names)
        self.pkg_id = {name: i for i, name in enumerate(self.pkg_names)}

        self.releases = []
        self.ver_tuples = []
        self.ver_strs = []
        self.num_rels = []
        self.yanked_mask = []
        self.lags = []
        self._match_cache: dict[tuple[int, str], int] = {}

        for p, name in enumerate(self.pkg_names):
            rels = sorted(
                raw_index[name],
                key=lambda r: parse_ver(r["version"]),
                reverse=True,
            )
            self.releases.append(rels)
            k = len(rels)
            self.num_rels.append(k)
            vt = [parse_ver(r["version"]) for r in rels]
            vs = [r["version"] for r in rels]
            self.ver_tuples.append(vt)
            self.ver_strs.append(vs)

            ym = 0
            non_yanked_so_far = 0
            p_lags = []
            for v, r in enumerate(rels):
                p_lags.append(non_yanked_so_far)
                if r.get("yanked"):
                    ym |= 1 << (v + 1)
                else:
                    non_yanked_so_far += 1
            self.yanked_mask.append(ym)
            self.lags.append(p_lags)

        # Precompute conflicts (unaffected by overrides)
        self.conflict_disallow: list[dict[int, list[int]]] = [
            {} for _ in range(self.num_pkgs)
        ]
        for p, rels in enumerate(self.releases):
            p_name = self.pkg_names[p]
            k_p = self.num_rels[p]
            for v, r in enumerate(rels):
                s_p = v + 1
                for q_name, c_spec in r["conflicts"].items():
                    if q_name == p_name:
                        continue
                    q = self.pkg_id.get(q_name)
                    if q is None:
                        continue
                    bad_q = self.match_mask(q, c_spec)
                    if bad_q:
                        tbl = self.conflict_disallow[p].get(q)
                        if tbl is None:
                            tbl = [0] * (k_p + 1)
                            self.conflict_disallow[p][q] = tbl
                        tbl[s_p] |= bad_q

    def match_mask(self, p: int, spec: str) -> int:
        key = (p, spec)
        cached = self._match_cache.get(key)
        if cached is not None:
            return cached
        k = self.num_rels[p]
        if spec == "*":
            res = ((1 << k) - 1) << 1
            self._match_cache[key] = res
            return res
        options = [opt.split() for opt in spec.split(" || ")]
        res = 0
        for v, vt in enumerate(self.ver_tuples[p]):
            if any(all(holds(vt, item) for item in opt) for opt in options):
                res |= 1 << (v + 1)
        self._match_cache[key] = res
        return res


class QueryContext:
    def __init__(self, idx: JobIndex, query: dict):
        self.idx = idx
        n = idx.num_pkgs
        overrides = query["overrides"]
        locked = query["locked"]
        requests = query["requests"]

        self.base_dom = [0] * n
        self.req_out = [[0] * (idx.num_rels[p] + 1) for p in range(n)]
        self.costs = [[0] * (idx.num_rels[p] + 1) for p in range(n)]
        self.min_cost_table = [[] for _ in range(n)]

        dir_allow: list[dict[int, list[int]]] = [{} for _ in range(n)]
        pair_set: set[tuple[int, int]] = set()

        for p in range(n):
            p_name = idx.pkg_names[p]
            k_p = idx.num_rels[p]
            full_p = (1 << (k_p + 1)) - 1

            ym = idx.yanked_mask[p]
            locked_ver = locked.get(p_name)
            if locked_ver is not None:
                for v, vs in enumerate(idx.ver_strs[p]):
                    if vs == locked_ver:
                        ym &= ~(1 << (v + 1))
                        break
            dom_p = full_p & ~ym

            for q, c_tbl in idx.conflict_disallow[p].items():
                full_q = (1 << (idx.num_rels[q] + 1)) - 1
                dir_allow[p][q] = [full_q & ~c_tbl[s] for s in range(k_p + 1)]
                pair_set.add((p, q) if p < q else (q, p))

            for v, r in enumerate(idx.releases[p]):
                s_p = v + 1
                if not ((dom_p >> s_p) & 1):
                    continue
                possible = True
                out_mask = 0
                for q_name, r_spec in r["requires"].items():
                    eff_spec = overrides.get(q_name, r_spec)
                    q = idx.pkg_id.get(q_name)
                    if q is None:
                        possible = False
                        break
                    m_q = idx.match_mask(q, eff_spec)
                    if q == p:
                        if not ((m_q >> s_p) & 1):
                            possible = False
                            break
                    else:
                        if m_q == 0:
                            possible = False
                            break
                        out_mask |= 1 << q
                        tbl = dir_allow[p].get(q)
                        if tbl is None:
                            full_q = (1 << (idx.num_rels[q] + 1)) - 1
                            tbl = [full_q] * (k_p + 1)
                            dir_allow[p][q] = tbl
                            pair_set.add((p, q) if p < q else (q, p))
                        tbl[s_p] &= m_q
                if not possible:
                    dom_p &= ~(1 << s_p)
                else:
                    self.req_out[p][s_p] = out_mask

            self.base_dom[p] = dom_p

            p_costs = self.costs[p]
            p_costs[0] = 0
            p_lags = idx.lags[p]
            p_vs = idx.ver_strs[p]
            is_locked_pkg = locked_ver is not None
            for v in range(k_p):
                chg = 1 if (is_locked_pkg and p_vs[v] != locked_ver) else 0
                p_costs[v + 1] = chg * 32000 + p_lags[v] * 64 + 1

            mc = [0] * (full_p + 1)
            for m in range(1, full_p + 1):
                mc[m] = min(p_costs[s] for s in MASK_STATES[m])
            self.min_cost_table[p] = mc

        self.neighbors: list[list[tuple[int, list[int]]]] = [[] for _ in range(n)]
        self.adj_mask = [0] * n

        for p, q in pair_set:
            k_p = idx.num_rels[p]
            k_q = idx.num_rels[q]
            full_p = (1 << (k_p + 1)) - 1
            full_q = (1 << (k_q + 1)) - 1
            da_pq = dir_allow[p].get(q)
            da_qp = dir_allow[q].get(p)

            comp_pq = [0] * (k_p + 1)
            comp_qp = [0] * (k_q + 1)
            non_trivial = False
            for s_p in range(k_p + 1):
                allow_q = da_pq[s_p] if da_pq is not None else full_q
                for s_q in range(k_q + 1):
                    allow_p = da_qp[s_q] if da_qp is not None else full_p
                    if ((allow_q >> s_q) & 1) and ((allow_p >> s_p) & 1):
                        comp_pq[s_p] |= 1 << s_q
                        comp_qp[s_q] |= 1 << s_p
                    else:
                        non_trivial = True

            if non_trivial:
                self.neighbors[p].append((q, comp_pq))
                self.neighbors[q].append((p, comp_qp))
                self.adj_mask[p] |= 1 << q
                self.adj_mask[q] |= 1 << p

        self.num_reqs = len(requests)
        self.req_impossible = [False] * self.num_reqs
        self.req_pkg = [-1] * self.num_reqs
        self.req_mask = [0] * self.num_reqs

        for i, r in enumerate(requests):
            name = r["name"]
            p = idx.pkg_id.get(name)
            if r["op"] == "install":
                if p is None:
                    self.req_impossible[i] = True
                else:
                    eff_spec = overrides.get(name, r["range"])
                    self.req_pkg[i] = p
                    self.req_mask[i] = idx.match_mask(p, eff_spec)
            else:
                if p is not None:
                    full_p = (1 << (idx.num_rels[p] + 1)) - 1
                    bad = idx.match_mask(p, r["range"])
                    self.req_pkg[i] = p
                    self.req_mask[i] = full_p & ~bad

        self.sat_memo: dict[tuple, bool] = {}

    def propagate(self, active_mask: int, active_vars: list[int], dom: list[int], changed_seeds: list[int]) -> bool:
        neighbors = self.neighbors
        req_out = self.req_out

        in_q = 0
        queue = []
        for u in changed_seeds:
            bit = 1 << u
            if (active_mask & bit) and not (in_q & bit):
                in_q |= bit
                queue.append(u)

        while queue:
            x = queue.pop()
            in_q &= ~(1 << x)
            dx = dom[x]
            states_x = MASK_STATES[dx]
            for y, compat_xy in neighbors[x]:
                y_bit = 1 << y
                if not (active_mask & y_bit):
                    continue
                sup = 0
                for sx in states_x:
                    sup |= compat_xy[sx]
                dy = dom[y]
                ndy = dy & sup
                if ndy == 0:
                    return False
                if ndy != dy:
                    dom[y] = ndy
                    if not (in_q & y_bit):
                        in_q |= y_bit
                        queue.append(y)

        reach_mask = 0
        bfs_q = []
        for x in active_vars:
            if (dom[x] & 1) == 0:
                reach_mask |= 1 << x
                bfs_q.append(x)

        while bfs_q:
            x = bfs_q.pop()
            out_x = 0
            for sx in MASK_STATES[dom[x]]:
                out_x |= req_out[x][sx]
            newly = out_x & active_mask & ~reach_mask
            while newly:
                lsb = newly & -newly
                newly ^= lsb
                reach_mask |= lsb
                bfs_q.append(lsb.bit_length() - 1)

        unreach = active_mask & ~reach_mask
        while unreach:
            lsb = unreach & -unreach
            unreach ^= lsb
            dom[lsb.bit_length() - 1] = 1

        return True

    def split_components(self, comp_vars: list[int], dom: list[int]):
        adj_mask = self.adj_mask
        fixed_pairs = []
        unfixed_mask = 0
        for x in comp_vars:
            dx = dom[x]
            if (dx & (dx - 1)) == 0:
                fixed_pairs.append((x, dx.bit_length() - 1))
            else:
                unfixed_mask |= 1 << x

        sub_comps = []
        rem = unfixed_mask
        while rem:
            seed = rem & -rem
            cm = seed
            rem ^= seed
            front = seed
            while front:
                lsb = front & -front
                front ^= lsb
                nxt = adj_mask[lsb.bit_length() - 1] & rem
                if nxt:
                    cm |= nxt
                    rem ^= nxt
                    front |= nxt
            cv = []
            tmp = cm
            while tmp:
                lsb = tmp & -tmp
                tmp ^= lsb
                cv.append(lsb.bit_length() - 1)
            sub_comps.append((cm, cv))

        return fixed_pairs, sub_comps

    def choose_branch_var(self, comp_mask: int, comp_vars: list[int], dom: list[int]) -> int:
        adj_mask = self.adj_mask
        mid = len(comp_vars) >> 1
        best_p = -1
        best_key = None
        for pos, x in enumerate(comp_vars):
            dx = dom[x]
            if (dx & 1) == 0:
                cnt = dx.bit_count()
                deg = (adj_mask[x] & comp_mask).bit_count()
                diff = pos - mid if pos >= mid else mid - pos
                key = (cnt, -deg, diff)
                if best_key is None or key < best_key:
                    best_key = key
                    best_p = x
        if best_p >= 0:
            return best_p
        return comp_vars[mid]

    def solve_optimal_all(self):
        n = self.idx.num_pkgs
        dom = self.base_dom[:]
        for i in range(self.num_reqs):
            if self.req_impossible[i]:
                return None
            p = self.req_pkg[i]
            if p >= 0:
                dom[p] &= self.req_mask[i]
                if dom[p] == 0:
                    return None

        if n == 0:
            return {"plan": {}, "score": [0, 0, 0]}

        all_vars = list(range(n))
        all_mask = (1 << n) - 1
        if not self.propagate(all_mask, all_vars, dom, all_vars):
            return None

        fixed_pairs, sub_comps = self.split_components(all_vars, dom)
        final_states = [0] * n
        total_cost = 0
        costs = self.costs
        min_cost_table = self.min_cost_table

        for x, sx in fixed_pairs:
            final_states[x] = sx
            total_cost += costs[x][sx]

        opt_memo: dict[tuple, tuple[bool, int, tuple[int, ...] | None]] = {}
        scratch = [0] * n

        def solve_comp(comp_mask: int, comp_vars: list[int], cur_dom: list[int], limit: int):
            key = (comp_mask, tuple(cur_dom[x] for x in comp_vars))
            cached = opt_memo.get(key)
            if cached is not None:
                exact, val, ans = cached
                if exact:
                    return (val, ans) if val <= limit else (INF, None)
                if val > limit:
                    return (INF, None)

            lb = 0
            for x in comp_vars:
                lb += min_cost_table[x][cur_dom[x]]
            if lb > limit:
                return (INF, None)

            p = self.choose_branch_var(comp_mask, comp_vars, cur_dom)
            p_costs = costs[p]
            candidates = sorted(MASK_STATES[cur_dom[p]], key=lambda s: (p_costs[s], s))

            cur_limit = limit
            best_c = INF
            best_tuple = None

            for s in candidates:
                if p_costs[s] > cur_limit:
                    continue
                ndom = cur_dom[:]
                ndom[p] = 1 << s
                if not self.propagate(comp_mask, comp_vars, ndom, [p]):
                    continue

                fp, scs = self.split_components(comp_vars, ndom)
                fc = 0
                for fx, fs in fp:
                    fc += costs[fx][fs]
                if fc > cur_limit:
                    continue

                sc_lbs = []
                rem_lb = 0
                for _, cv in scs:
                    slb = 0
                    for x in cv:
                        slb += min_cost_table[x][ndom[x]]
                    sc_lbs.append(slb)
                    rem_lb += slb

                if fc + rem_lb > cur_limit:
                    continue

                solved_subs = []
                ok = True
                acc_c = fc
                rem_after = rem_lb
                for idx_sc, (cm, cv) in enumerate(scs):
                    rem_after -= sc_lbs[idx_sc]
                    sub_lim = cur_limit - acc_c - rem_after
                    sc_c, sc_ans = solve_comp(cm, cv, ndom, sub_lim)
                    if sc_c >= INF:
                        ok = False
                        break
                    acc_c += sc_c
                    solved_subs.append((cv, sc_ans))

                if not ok:
                    continue

                for fx, fs in fp:
                    scratch[fx] = fs
                for cv, sc_ans in solved_subs:
                    for ux, us in zip(cv, sc_ans):
                        scratch[ux] = us
                cand_tuple = tuple(scratch[ux] for ux in comp_vars)

                if acc_c < best_c or (acc_c == best_c and cand_tuple < best_tuple):
                    best_c = acc_c
                    best_tuple = cand_tuple
                    cur_limit = best_c

            if best_c <= limit:
                opt_memo[key] = (True, best_c, best_tuple)
                return (best_c, best_tuple)

            prev_lb = cached[1] if cached is not None else 0
            new_lb = limit + 1 if limit + 1 > prev_lb else prev_lb
            opt_memo[key] = (False, new_lb, None)
            return (INF, None)

        for cm, cv in sub_comps:
            sc_c, sc_ans = solve_comp(cm, cv, dom, INF - 1)
            if sc_c >= INF:
                return None
            total_cost += sc_c
            for ux, us in zip(cv, sc_ans):
                final_states[ux] = us

        plan = {}
        for p in range(n):
            s = final_states[p]
            if s > 0:
                plan[self.idx.pkg_names[p]] = self.idx.ver_strs[p][s - 1]

        changed, rem = divmod(total_cost, 32000)
        lag, size = divmod(rem, 64)
        return {"plan": plan, "score": [changed, lag, size]}

    def is_sat(self, active_req_mask: int) -> bool:
        if active_req_mask == 0:
            return True
        n = self.idx.num_pkgs
        dom = self.base_dom[:]
        tmp = active_req_mask
        while tmp:
            lsb = tmp & -tmp
            tmp ^= lsb
            i = lsb.bit_length() - 1
            if self.req_impossible[i]:
                return False
            p = self.req_pkg[i]
            if p >= 0:
                dom[p] &= self.req_mask[i]
                if dom[p] == 0:
                    return False

        if n == 0:
            return True

        all_vars = list(range(n))
        all_mask = (1 << n) - 1
        if not self.propagate(all_mask, all_vars, dom, all_vars):
            return False

        _, sub_comps = self.split_components(all_vars, dom)
        sat_memo = self.sat_memo

        def sat_comp(comp_mask: int, comp_vars: list[int], cur_dom: list[int]) -> bool:
            key = (comp_mask, tuple(cur_dom[x] for x in comp_vars))
            cached = sat_memo.get(key)
            if cached is not None:
                return cached

            p = self.choose_branch_var(comp_mask, comp_vars, cur_dom)
            for s in MASK_STATES[cur_dom[p]]:
                ndom = cur_dom[:]
                ndom[p] = 1 << s
                if not self.propagate(comp_mask, comp_vars, ndom, [p]):
                    continue
                _, scs = self.split_components(comp_vars, ndom)
                ok = True
                for cm, cv in scs:
                    if not sat_comp(cm, cv, ndom):
                        ok = False
                        break
                if ok:
                    sat_memo[key] = True
                    return True

            sat_memo[key] = False
            return False

        for cm, cv in sub_comps:
            if not sat_comp(cm, cv, dom):
                return False
        return True

    def find_smallest_core(self) -> list[int]:
        R = self.num_reqs
        all_mask = (1 << R) - 1
        mcs_list: list[int] = []

        def add_mcs(m: int):
            for existing in mcs_list:
                if (existing & m) == existing:
                    return
            mcs_list[:] = [e for e in mcs_list if (e & m) != m]
            mcs_list.append(m)
            mcs_list.sort(key=int.bit_count)

        def grow(seed_mask: int) -> int:
            cur = seed_mask
            for r in range(R):
                bit = 1 << r
                if not (cur & bit):
                    if self.is_sat(cur | bit):
                        cur |= bit
            mcs = all_mask ^ cur
            add_mcs(mcs)
            return mcs

        grow(0)

        for k in range(1, R + 1):
            found_core: list[int] | None = None

            def search_hs(idx: int, picked_cnt: int, picked_mask: int, uncovered: list[int]) -> bool:
                nonlocal found_core
                rem_need = k - picked_cnt
                if not uncovered and rem_need == 0:
                    if not self.is_sat(picked_mask):
                        found_core = [r for r in range(R) if (picked_mask >> r) & 1]
                        return True
                    grow(picked_mask)
                    return False

                if rem_need == 0 or R - idx < rem_need:
                    return False

                avail_tail = ((1 << (R - idx)) - 1) << idx
                used_bits = 0
                disjoint_cnt = 0
                for m in uncovered:
                    if not (m & avail_tail):
                        return False
                    if not (m & used_bits):
                        disjoint_cnt += 1
                        if disjoint_cnt > rem_need:
                            return False
                        used_bits |= m

                bit = 1 << idx
                next_uncovered = [m for m in uncovered if not (m & bit)]
                if search_hs(idx + 1, picked_cnt + 1, picked_mask | bit, next_uncovered):
                    return True

                updated_uncovered = [m for m in mcs_list if not (m & picked_mask)]
                return search_hs(idx + 1, picked_cnt, picked_mask, updated_uncovered)

            if search_hs(0, 0, 0, list(mcs_list)):
                return found_core

        return list(range(R))


def solve_job(job: dict) -> list[dict]:
    idx = JobIndex(job["index"])
    out = []
    for q in job["queries"]:
        ctx = QueryContext(idx, q)
        ans = ctx.solve_optimal_all()
        if ans is not None:
            out.append(ans)
        else:
            out.append({"core": ctx.find_smallest_core()})
    return out


def main():
    jobs = json.load(sys.stdin)
    json.dump([solve_job(job) for job in jobs], sys.stdout)


if __name__ == "__main__":
    main()
