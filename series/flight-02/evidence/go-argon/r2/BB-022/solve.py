"""Exact dependency resolver and smallest unsatisfiable request core finder."""

from collections import deque
import json
import sys

INF = 10**12
SCALE_LAG = 64
SCALE_CHANGED = 64 * 512


def parse_ver(version):
    a, b, c = version.split(".")
    return (int(a), int(b), int(c))


def parse_comparator(comp):
    if comp == "*":
        return ("*", None, None)
    if comp.startswith((">=", "<=", "!=")):
        op = comp[:2]
        bound = parse_ver(comp[2:])
    else:
        op = comp[0]
        bound = parse_ver(comp[1:])
    if op == "^":
        return ("^", bound, (bound[0] + 1, 0, 0))
    return (op, bound, None)


def parse_spec(spec):
    if spec == "*":
        return None
    options = []
    for option in spec.split(" || "):
        options.append([parse_comparator(item) for item in option.split()])
    return options


def ver_holds(ver, parsed_comp):
    op, bound, upper = parsed_comp
    if op == "=":
        return ver == bound
    if op == "!=":
        return ver != bound
    if op == "<":
        return ver < bound
    if op == "<=":
        return ver <= bound
    if op == ">":
        return ver > bound
    if op == ">=":
        return ver >= bound
    if op == "^":
        return bound <= ver < upper
    return True


def iter_bits(mask):
    while mask:
        lsb = mask & -mask
        yield lsb.bit_length() - 1
        mask ^= lsb


def bits_to_list(mask):
    out = []
    while mask:
        lsb = mask & -mask
        out.append(lsb.bit_length() - 1)
        mask ^= lsb
    return out


class JobSolver:
    def __init__(self, index):
        self.pkg_names = sorted(index.keys())
        self.P = len(self.pkg_names)
        self.name_to_id = {name: i for i, name in enumerate(self.pkg_names)}

        self.dom_sizes = [1] * self.P
        self.versions = []
        self.ver_tuples = []
        self.yanked = []
        self.lags = []
        self.requires_raw = []
        self.conflicts_raw = []

        for p, name in enumerate(self.pkg_names):
            rels = sorted(
                index[name],
                key=lambda r: parse_ver(r["version"]),
                reverse=True,
            )
            self.dom_sizes[p] = len(rels) + 1
            vers = []
            vtups = []
            ynk = []
            lags = [0]
            reqs = []
            confs = []
            newer_non_yanked = 0
            for rel in rels:
                v_str = rel["version"]
                vt = parse_ver(v_str)
                is_y = bool(rel.get("yanked", False))
                vers.append(v_str)
                vtups.append(vt)
                ynk.append(is_y)
                lags.append(newer_non_yanked)
                if not is_y:
                    newer_non_yanked += 1
                reqs.append(rel["requires"])
                confs.append(rel["conflicts"])
            self.versions.append(vers)
            self.ver_tuples.append(vtups)
            self.yanked.append(ynk)
            self.lags.append(lags)
            self.requires_raw.append(reqs)
            self.conflicts_raw.append(confs)

        self._spec_cache = {}
        self._match_cache = {}

        # Precompute static conflict masks and static adjacency across index packages.
        static_adj = [set() for _ in range(self.P)]
        self.conflict_pairs = {}  # (p, q) -> list[int] mask of forbidden q states for each s_p

        for p in range(self.P):
            p_name = self.pkg_names[p]
            for s_p in range(1, self.dom_sizes[p]):
                for q_name in self.requires_raw[p][s_p - 1]:
                    q = self.name_to_id.get(q_name)
                    if q is not None and q != p:
                        static_adj[p].add(q)
                        static_adj[q].add(p)
                for q_name, c_spec in self.conflicts_raw[p][s_p - 1].items():
                    if q_name == p_name:
                        continue
                    q = self.name_to_id.get(q_name)
                    if q is None:
                        continue
                    static_adj[p].add(q)
                    static_adj[q].add(p)
                    bad_q = self.match_mask(q, c_spec)
                    if bad_q:
                        tbl_pq = self.conflict_pairs.get((p, q))
                        if tbl_pq is None:
                            tbl_pq = [0] * self.dom_sizes[p]
                            self.conflict_pairs[(p, q)] = tbl_pq
                        tbl_pq[s_p] |= bad_q

                        tbl_qp = self.conflict_pairs.get((q, p))
                        if tbl_qp is None:
                            tbl_qp = [0] * self.dom_sizes[q]
                            self.conflict_pairs[(q, p)] = tbl_qp
                        for s_q in iter_bits(bad_q):
                            tbl_qp[s_q] |= 1 << s_p

        # Connected components of the static graph.
        self.static_comp = [-1] * self.P
        cid = 0
        for p in range(self.P):
            if self.static_comp[p] != -1:
                continue
            self.static_comp[p] = cid
            dq = deque([p])
            while dq:
                u = dq.popleft()
                for v in static_adj[u]:
                    if self.static_comp[v] == -1:
                        self.static_comp[v] = cid
                        dq.append(v)
            cid += 1

    def match_mask(self, p, spec):
        key = (p, spec)
        res = self._match_cache.get(key)
        if res is not None:
            return res
        if spec == "*":
            res = (1 << self.dom_sizes[p]) - 2
            self._match_cache[key] = res
            return res
        parsed = self._spec_cache.get(spec)
        if parsed is None:
            parsed = parse_spec(spec)
            self._spec_cache[spec] = parsed
        mask = 0
        for idx, vt in enumerate(self.ver_tuples[p], start=1):
            if any(all(ver_holds(vt, comp) for comp in opt) for opt in parsed):
                mask |= 1 << idx
        self._match_cache[key] = mask
        return mask

    def solve_query(self, query):
        requests = query["requests"]
        overrides = query["overrides"]
        locked = query["locked"]
        P = self.P

        # Build base unary domains, unary weights, and effective requires targets per state.
        base_dom = [1] * P
        unary_weight = []
        req_targets = [[() for _ in range(self.dom_sizes[p])] for p in range(P)]
        interacting_pairs = set()

        for (p, q) in self.conflict_pairs:
            if p < q:
                interacting_pairs.add((p, q))
            else:
                interacting_pairs.add((q, p))

        for p in range(P):
            p_name = self.pkg_names[p]
            locked_ver = locked.get(p_name)
            has_lock = p_name in locked
            dom_p = 1
            weights_p = [0] * self.dom_sizes[p]
            lags_p = self.lags[p]
            vers_p = self.versions[p]
            ynk_p = self.yanked[p]
            reqs_p = self.requires_raw[p]

            for s in range(1, self.dom_sizes[p]):
                v_str = vers_p[s - 1]
                chg = 1 if (has_lock and locked_ver != v_str) else 0
                weights_p[s] = chg * SCALE_CHANGED + lags_p[s] * SCALE_LAG + 1

                if ynk_p[s - 1] and locked_ver != v_str:
                    continue
                req_map = reqs_p[s - 1]
                ok = True
                t_list = []
                for q_name, r_spec in req_map.items():
                    q = self.name_to_id.get(q_name)
                    if q is None:
                        ok = False
                        break
                    eff_spec = overrides.get(q_name, r_spec)
                    m_q = self.match_mask(q, eff_spec)
                    if q == p:
                        if not ((m_q >> s) & 1):
                            ok = False
                            break
                    else:
                        if m_q == 0:
                            ok = False
                            break
                        t_list.append((q, m_q))
                if ok:
                    dom_p |= 1 << s
                    req_targets[p][s] = tuple(t_list)
                    for q, _ in t_list:
                        if p < q:
                            interacting_pairs.add((p, q))
                        else:
                            interacting_pairs.add((q, p))

            base_dom[p] = dom_p
            unary_weight.append(weights_p)

        # Build symmetric binary compatibility masks for interacting pairs.
        base_adj = [set() for _ in range(P)]
        base_compat = {}
        for p, q in interacting_pairs:
            dp = self.dom_sizes[p]
            dq = self.dom_sizes[q]
            all_q = (1 << dq) - 1
            all_p = (1 << dp) - 1

            # Allowed q states from p's side.
            p_allows_q = [all_q] * dp
            conf_pq = self.conflict_pairs.get((p, q))
            for s_p in range(1, dp):
                mq = all_q
                if conf_pq is not None:
                    mq &= ~conf_pq[s_p]
                for qt, req_mq in req_targets[p][s_p]:
                    if qt == q:
                        mq &= req_mq
                p_allows_q[s_p] = mq

            # Allowed p states from q's side.
            q_allows_p = [all_p] * dq
            conf_qp = self.conflict_pairs.get((q, p))
            for s_q in range(1, dq):
                mp = all_p
                if conf_qp is not None:
                    mp &= ~conf_qp[s_q]
                for pt, req_mp in req_targets[q][s_q]:
                    if pt == p:
                        mp &= req_mp
                q_allows_p[s_q] = mp

            comp_pq = [0] * dp
            comp_qp = [0] * dq
            nontrivial = False
            full_pair_q = all_q
            for s_p in range(dp):
                paq = p_allows_q[s_p]
                row = 0
                for s_q in range(dq):
                    if ((paq >> s_q) & 1) and ((q_allows_p[s_q] >> s_p) & 1):
                        row |= 1 << s_q
                        comp_qp[s_q] |= 1 << s_p
                comp_pq[s_p] = row
                if row != full_pair_q:
                    nontrivial = True

            if nontrivial:
                base_adj[p].add(q)
                base_adj[q].add(p)
                base_compat[(p, q)] = tuple(comp_pq)
                base_compat[(q, p)] = tuple(comp_qp)

        # Parse requests.
        M = len(requests)
        req_pkg = [0] * M
        req_allow = [0] * M
        req_is_install = [False] * M

        for i, req in enumerate(requests):
            op = req["op"]
            name = req["name"]
            rng = req["range"]
            p = self.name_to_id.get(name)
            if op == "install":
                req_is_install[i] = True
                if p is None:
                    req_pkg[i] = -1
                    req_allow[i] = 0
                else:
                    eff_rng = overrides.get(name, rng)
                    req_pkg[i] = p
                    req_allow[i] = self.match_mask(p, eff_rng)
            else:
                req_is_install[i] = False
                if p is None:
                    req_pkg[i] = -2
                    req_allow[i] = 0
                else:
                    bad = self.match_mask(p, rng)
                    if (bad & base_dom[p]) == 0:
                        req_pkg[i] = -2
                        req_allow[i] = 0
                    else:
                        req_pkg[i] = p
                        req_allow[i] = ((1 << self.dom_sizes[p]) - 1) & ~bad

        # Try solving the full query for the optimal plan.
        plan_res = self._solve_best_plan(
            base_dom, unary_weight, req_targets, base_adj, base_compat,
            req_pkg, req_allow, req_is_install, locked
        )
        if plan_res is not None:
            return plan_res

        # Otherwise find the exact smallest, lexicographically first UNSAT core.
        core = self._find_smallest_core(
            base_dom, req_targets, base_adj, base_compat,
            req_pkg, req_allow, req_is_install
        )
        return {"core": core}

    def _prepare_domains(
        self, req_indices, base_dom, req_targets, base_adj, base_compat,
        req_pkg, req_allow, req_is_install
    ):
        dom = list(base_dom)
        install_roots = []
        for i in req_indices:
            p = req_pkg[i]
            if p == -1:
                return None
            if p >= 0:
                dom[p] &= req_allow[i]
                if dom[p] == 0:
                    return None
                if req_is_install[i]:
                    install_roots.append(p)

        if not install_roots:
            return [1] * self.P

        # Potential reachability BFS from install roots.
        reachable = [False] * self.P
        dq = deque()
        for r in install_roots:
            if not reachable[r]:
                reachable[r] = True
                dq.append(r)
        while dq:
            u = dq.popleft()
            for s_u in iter_bits(dom[u] & ~1):
                for v, _ in req_targets[u][s_u]:
                    if not reachable[v]:
                        reachable[v] = True
                        dq.append(v)

        for p in range(self.P):
            if not reachable[p]:
                dom[p] = 1

        # Global AC-3 propagation.
        ac_q = deque(range(self.P))
        in_q = [True] * self.P
        while ac_q:
            u = ac_q.popleft()
            in_q[u] = False
            du = dom[u]
            for v in base_adj[u]:
                dv = dom[v]
                comp_uv = base_compat[(u, v)]
                supp = 0
                for s_u in iter_bits(du):
                    supp |= comp_uv[s_u]
                ndv = dv & supp
                if ndv != dv:
                    if ndv == 0:
                        return None
                    dom[v] = ndv
                    if not in_q[v]:
                        in_q[v] = True
                        ac_q.append(v)
        return dom

    def _solve_best_plan(
        self, base_dom, unary_weight, req_targets, base_adj, base_compat,
        req_pkg, req_allow, req_is_install, locked
    ):
        dom = self._prepare_domains(
            range(len(req_pkg)), base_dom, req_targets, base_adj, base_compat,
            req_pkg, req_allow, req_is_install
        )
        if dom is None:
            return None

        final_state = [0] * self.P
        multi_vars = []
        for p in range(self.P):
            dp = dom[p]
            if dp & (dp - 1):
                multi_vars.append(p)
            else:
                final_state[p] = dp.bit_length() - 1

        if multi_vars:
            multi_set = set(multi_vars)
            visited = set()
            for start in multi_vars:
                if start in visited:
                    continue
                comp = []
                dq = deque([start])
                visited.add(start)
                while dq:
                    u = dq.popleft()
                    comp.append(u)
                    for v in base_adj[u]:
                        if v in multi_set and v not in visited:
                            visited.add(v)
                            dq.append(v)
                comp.sort()

                # Build initial WCSP structures for component `comp`.
                comp_set = set(comp)
                init_dom = {u: dom[u] for u in comp}
                init_cost1 = {u: list(unary_weight[u]) for u in comp}
                init_adj = {u: (base_adj[u] & comp_set) for u in comp}
                init_ec = {}
                init_compat = {}
                for u in comp:
                    for v in init_adj[u]:
                        if u < v:
                            cpq = base_compat[(u, v)]
                            cqp = base_compat[(v, u)]
                            init_compat[(u, v)] = cpq
                            init_compat[(v, u)] = cqp
                            du_sz = self.dom_sizes[u]
                            dv_sz = self.dom_sizes[v]
                            tab_uv = [
                                [0 if ((cpq[su] >> sv) & 1) else INF for sv in range(dv_sz)]
                                for su in range(du_sz)
                            ]
                            tab_vu = [
                                [0 if ((cqp[sv] >> su) & 1) else INF for su in range(du_sz)]
                                for sv in range(dv_sz)
                            ]
                            init_ec[(u, v)] = tab_uv
                            init_ec[(v, u)] = tab_vu

                w_star, witness = self._solve_wcsp(
                    set(comp), dict(init_dom),
                    {u: list(init_cost1[u]) for u in comp},
                    {u: set(init_adj[u]) for u in comp},
                    dict(init_ec), dict(init_compat), INF
                )
                if w_star >= INF:
                    return None

                # ASCII lexicographical tie-break polishing in ascending package ID order.
                cur_dom = dict(init_dom)
                cur_wit = witness
                for u in comp:
                    best_s = cur_wit[u]
                    if best_s > 0:
                        for cand_s in range(best_s):
                            if not ((cur_dom[u] >> cand_s) & 1):
                                continue
                            test_dom = dict(cur_dom)
                            test_dom[u] = 1 << cand_s
                            w_cand, wit_cand = self._solve_wcsp(
                                set(comp), test_dom,
                                {x: list(init_cost1[x]) for x in comp},
                                {x: set(init_adj[x]) for x in comp},
                                dict(init_ec), dict(init_compat), w_star + 1
                            )
                            if w_cand == w_star:
                                best_s = cand_s
                                cur_wit = wit_cand
                                break
                    cur_dom[u] = 1 << best_s
                    # Quick local AC-3 propagation on cur_dom to prune incompatible choices early.
                    lq = deque([u])
                    while lq:
                        x = lq.popleft()
                        dx = cur_dom[x]
                        for y in init_adj[x]:
                            dy = cur_dom[y]
                            cxy = init_compat[(x, y)]
                            supp = 0
                            for sx in iter_bits(dx):
                                supp |= cxy[sx]
                            ndy = dy & supp
                            if ndy != dy:
                                cur_dom[y] = ndy
                                lq.append(y)

                for u in comp:
                    final_state[u] = cur_wit[u]

        plan = {}
        changed = 0
        lag = 0
        for p, s in enumerate(final_state):
            if s > 0:
                name = self.pkg_names[p]
                ver = self.versions[p][s - 1]
                plan[name] = ver
                if name in locked and locked[name] != ver:
                    changed += 1
                lag += self.lags[p][s]

        return {"plan": plan, "score": [changed, lag, len(plan)]}

    def _solve_wcsp(self, active, dom_mask, cost1, adj, edge_cost, compat, ub):
        base_cost = 0
        elim_stack = []

        # Reduction fixpoint: AC-3 + cost filtering + singletons + degree <= 2 elimination.
        while active:
            # 1. Compute unary lower bound, cost filter, and Bitmask AC-3.
            min_c = {}
            sum_min = 0
            for u in active:
                du = dom_mask[u]
                if du == 0:
                    return (INF, None)
                cu = cost1[u]
                mc = min(cu[s] for s in iter_bits(du))
                min_c[u] = mc
                sum_min += mc

            if base_cost + sum_min >= ub:
                return (INF, None)

            ac_q = deque()
            in_q = set()
            slack = ub - 1 - (base_cost + sum_min)
            for u in active:
                du = dom_mask[u]
                cu = cost1[u]
                mc = min_c[u]
                ndu = du
                for s in iter_bits(du):
                    if cu[s] - mc > slack:
                        ndu ^= 1 << s
                if ndu != du:
                    dom_mask[u] = ndu
                    ac_q.append(u)
                    in_q.add(u)

            while ac_q:
                u = ac_q.popleft()
                in_q.discard(u)
                du = dom_mask[u]
                for v in adj[u]:
                    dv = dom_mask[v]
                    cuv = compat[(u, v)]
                    supp = 0
                    for su in iter_bits(du):
                        supp |= cuv[su]
                    ndv = dv & supp
                    if ndv != dv:
                        if ndv == 0:
                            return (INF, None)
                        dom_mask[v] = ndv
                        cv = cost1[v]
                        new_mc = min(cv[s] for s in iter_bits(ndv))
                        if new_mc != min_c[v]:
                            sum_min += new_mc - min_c[v]
                            min_c[v] = new_mc
                            if base_cost + sum_min >= ub:
                                return (INF, None)
                        if v not in in_q:
                            in_q.add(v)
                            ac_q.append(v)

            # 2. Eliminate singletons.
            singletons = [u for u in active if (dom_mask[u] & (dom_mask[u] - 1)) == 0]
            if singletons:
                for u in singletons:
                    if u not in active:
                        continue
                    du = dom_mask[u]
                    if du == 0:
                        return (INF, None)
                    su = du.bit_length() - 1
                    base_cost += cost1[u][su]
                    if base_cost >= ub:
                        return (INF, None)
                    elim_stack.append((0, u, su))
                    for v in list(adj[u]):
                        dom_mask[v] &= compat[(u, v)][su]
                        if dom_mask[v] == 0:
                            return (INF, None)
                        ec_row = edge_cost[(u, v)][su]
                        if any(ec_row[sv] > 0 for sv in iter_bits(dom_mask[v])):
                            cv = list(cost1[v])
                            for sv in iter_bits(dom_mask[v]):
                                cv[sv] += ec_row[sv]
                            cost1[v] = cv
                        adj[v].remove(u)
                        del edge_cost[(u, v)]
                        del edge_cost[(v, u)]
                        del compat[(u, v)]
                        del compat[(v, u)]
                    adj[u].clear()
                    active.remove(u)
                continue

            # 3. Eliminate one degree-0, degree-1, or degree-2 variable if present.
            elim_u = None
            best_deg = 3
            for u in active:
                deg = len(adj[u])
                if deg < best_deg:
                    best_deg = deg
                    elim_u = u
                    if deg == 0:
                        break

            if elim_u is None:
                break

            u = elim_u
            if best_deg == 0:
                cu = cost1[u]
                best_s = -1
                best_c = INF
                for s in iter_bits(dom_mask[u]):
                    if cu[s] < best_c:
                        best_c = cu[s]
                        best_s = s
                base_cost += best_c
                if base_cost >= ub:
                    return (INF, None)
                elim_stack.append((0, u, best_s))
                active.remove(u)

            elif best_deg == 1:
                v = next(iter(adj[u]))
                ec = edge_cost[(u, v)]
                cu = cost1[u]
                cv = list(cost1[v])
                u_states = bits_to_list(dom_mask[u])
                dv_sz = self.dom_sizes[v]
                back = [0] * dv_sz
                ndv = 0
                for sv in iter_bits(dom_mask[v]):
                    best_c = INF
                    best_su = 0
                    for su in u_states:
                        val = ec[su][sv]
                        if val < INF:
                            tot = cu[su] + val
                            if tot < best_c:
                                best_c = tot
                                best_su = su
                    if best_c < INF:
                        ndv |= 1 << sv
                        cv[sv] += best_c
                        back[sv] = best_su
                if ndv == 0:
                    return (INF, None)
                dom_mask[v] = ndv
                cost1[v] = cv
                adj[v].remove(u)
                adj[u].clear()
                del edge_cost[(u, v)]
                del edge_cost[(v, u)]
                del compat[(u, v)]
                del compat[(v, u)]
                elim_stack.append((1, u, v, back))
                active.remove(u)

            else:  # best_deg == 2
                a, b = tuple(adj[u])
                eca = edge_cost[(u, a)]
                ecb = edge_cost[(u, b)]
                cu = cost1[u]
                u_states = bits_to_list(dom_mask[u])
                a_states = bits_to_list(dom_mask[a])
                b_states = bits_to_list(dom_mask[b])
                da_sz = self.dom_sizes[a]
                db_sz = self.dom_sizes[b]
                existing_ab = edge_cost.get((a, b))

                tab_ab = [[INF] * db_sz for _ in range(da_sz)]
                tab_ba = [[INF] * da_sz for _ in range(db_sz)]
                comp_ab = [0] * da_sz
                comp_ba = [0] * db_sz
                back = [[0] * db_sz for _ in range(da_sz)]
                valid_a = 0
                valid_b = 0

                for sa in a_states:
                    for sb in b_states:
                        if existing_ab is not None and existing_ab[sa][sb] >= INF:
                            continue
                        base_ab = 0 if existing_ab is None else existing_ab[sa][sb]
                        best_c = INF
                        best_su = 0
                        for su in u_states:
                            va = eca[su][sa]
                            if va >= INF:
                                continue
                            vb = ecb[su][sb]
                            if vb >= INF:
                                continue
                            tot = cu[su] + va + vb
                            if tot < best_c:
                                best_c = tot
                                best_su = su
                        if best_c < INF:
                            tot_ab = base_ab + best_c
                            tab_ab[sa][sb] = tot_ab
                            tab_ba[sb][sa] = tot_ab
                            comp_ab[sa] |= 1 << sb
                            comp_ba[sb] |= 1 << sa
                            back[sa][sb] = best_su
                            valid_a |= 1 << sa
                            valid_b |= 1 << sb

                if valid_a == 0 or valid_b == 0:
                    return (INF, None)

                dom_mask[a] &= valid_a
                dom_mask[b] &= valid_b

                # Shift row and column minima of tab_ab into cost1[a] and cost1[b].
                ca_new = list(cost1[a])
                for sa in iter_bits(dom_mask[a]):
                    m = min(tab_ab[sa][sb] for sb in iter_bits(comp_ab[sa] & dom_mask[b]))
                    if m > 0:
                        ca_new[sa] += m
                        for sb in iter_bits(comp_ab[sa]):
                            tab_ab[sa][sb] -= m
                            tab_ba[sb][sa] -= m
                cost1[a] = ca_new

                cb_new = list(cost1[b])
                for sb in iter_bits(dom_mask[b]):
                    m = min(tab_ba[sb][sa] for sa in iter_bits(comp_ba[sb] & dom_mask[a]))
                    if m > 0:
                        cb_new[sb] += m
                        for sa in iter_bits(comp_ba[sb]):
                            tab_ba[sb][sa] -= m
                            tab_ab[sa][sb] -= m
                cost1[b] = cb_new

                adj[a].remove(u)
                adj[b].remove(u)
                adj[a].add(b)
                adj[b].add(a)
                adj[u].clear()
                del edge_cost[(u, a)]
                del edge_cost[(a, u)]
                del edge_cost[(u, b)]
                del edge_cost[(b, u)]
                del compat[(u, a)]
                del compat[(a, u)]
                del compat[(u, b)]
                del compat[(b, u)]
                edge_cost[(a, b)] = tab_ab
                edge_cost[(b, a)] = tab_ba
                compat[(a, b)] = tuple(comp_ab)
                compat[(b, a)] = tuple(comp_ba)
                elim_stack.append((2, u, a, b, back))
                active.remove(u)

        # Base case: all variables eliminated!
        if not active:
            assign = {}
            for item in reversed(elim_stack):
                kind = item[0]
                if kind == 0:
                    assign[item[1]] = item[2]
                elif kind == 1:
                    _, u, v, back = item
                    assign[u] = back[assign[v]]
                else:
                    _, u, a, b, back = item
                    assign[u] = back[assign[a]][assign[b]]
            return (base_cost, assign)

        # Check if remaining active graph split into multiple connected components.
        rem_ub = ub - base_cost
        comps = []
        seen = set()
        for start in active:
            if start in seen:
                continue
            cset = set()
            dq = deque([start])
            seen.add(start)
            while dq:
                x = dq.popleft()
                cset.add(x)
                for y in adj[x]:
                    if y not in seen:
                        seen.add(y)
                        dq.append(y)
            comps.append(cset)

        if len(comps) > 1:
            comps.sort(key=len)
            lbs = [
                sum(min(cost1[u][s] for s in iter_bits(dom_mask[u])) for u in cset)
                for cset in comps
            ]
            if sum(lbs) >= rem_ub:
                return (INF, None)
            rem_tail = sum(lbs)
            spent = 0
            merged_assign = {}
            for idx, cset in enumerate(comps):
                rem_tail -= lbs[idx]
                sub_ub = rem_ub - spent - rem_tail
                sub_dom = {u: dom_mask[u] for u in cset}
                sub_c1 = {u: list(cost1[u]) for u in cset}
                sub_adj = {u: set(adj[u]) for u in cset}
                sub_ec = {}
                sub_comp = {}
                for u in cset:
                    for v in sub_adj[u]:
                        sub_ec[(u, v)] = edge_cost[(u, v)]
                        sub_comp[(u, v)] = compat[(u, v)]
                cw, ca = self._solve_wcsp(cset, sub_dom, sub_c1, sub_adj, sub_ec, sub_comp, sub_ub)
                if cw >= sub_ub or cw >= INF:
                    return (INF, None)
                spent += cw
                merged_assign.update(ca)

            for item in reversed(elim_stack):
                kind = item[0]
                if kind == 0:
                    merged_assign[item[1]] = item[2]
                elif kind == 1:
                    _, u, v, back = item
                    merged_assign[u] = back[merged_assign[v]]
                else:
                    _, u, a, b, back = item
                    merged_assign[u] = back[merged_assign[a]][merged_assign[b]]
            return (base_cost + spent, merged_assign)

        # Branch on MRV (smallest domain), tie-breaking by highest degree, then smallest pkg ID.
        branch_v = min(
            active,
            key=lambda u: (dom_mask[u].bit_count(), -len(adj[u]), u),
        )
        choices = sorted(
            bits_to_list(dom_mask[branch_v]),
            key=lambda s: (cost1[branch_v][s], s),
        )

        best_rem = rem_ub
        best_sub_assign = None
        for s in choices:
            if cost1[branch_v][s] >= best_rem:
                continue
            sub_dom = dict(dom_mask)
            sub_dom[branch_v] = 1 << s
            sub_c1 = {u: list(cost1[u]) for u in active}
            sub_adj = {u: set(adj[u]) for u in active}
            sub_ec = dict(edge_cost)
            sub_comp = dict(compat)
            cw, ca = self._solve_wcsp(
                set(active), sub_dom, sub_c1, sub_adj, sub_ec, sub_comp, best_rem
            )
            if cw < best_rem:
                best_rem = cw
                best_sub_assign = ca

        if best_sub_assign is None:
            return (INF, None)

        assign = dict(best_sub_assign)
        for item in reversed(elim_stack):
            kind = item[0]
            if kind == 0:
                assign[item[1]] = item[2]
            elif kind == 1:
                _, u, v, back = item
                assign[u] = back[assign[v]]
            else:
                _, u, a, b, back = item
                assign[u] = back[assign[a]][assign[b]]
        return (base_cost + best_rem, assign)

    def _is_sat_mask(
        self, req_mask, base_dom, req_targets, base_adj, base_compat,
        req_pkg, req_allow, req_is_install
    ):
        dom = self._prepare_domains(
            iter_bits(req_mask), base_dom, req_targets, base_adj, base_compat,
            req_pkg, req_allow, req_is_install
        )
        if dom is None:
            return False

        multi_vars = [p for p in range(self.P) if dom[p] & (dom[p] - 1)]
        if not multi_vars:
            return True

        multi_set = set(multi_vars)
        visited = set()
        for start in multi_vars:
            if start in visited:
                continue
            comp = set()
            dq = deque([start])
            visited.add(start)
            while dq:
                u = dq.popleft()
                comp.add(u)
                for v in base_adj[u]:
                    if v in multi_set and v not in visited:
                        visited.add(v)
                        dq.append(v)

            sub_dom = {u: dom[u] for u in comp}
            sub_adj = {u: (base_adj[u] & comp) for u in comp}
            sub_compat = {}
            for u in comp:
                for v in sub_adj[u]:
                    sub_compat[(u, v)] = base_compat[(u, v)]
            if not self._solve_sat_comp(comp, sub_dom, sub_adj, sub_compat):
                return False
        return True

    def _solve_sat_comp(self, active, dom_mask, adj, compat):
        while active:
            # Bitmask AC-3
            ac_q = deque(active)
            in_q = set(active)
            while ac_q:
                u = ac_q.popleft()
                in_q.discard(u)
                du = dom_mask[u]
                for v in adj[u]:
                    dv = dom_mask[v]
                    cuv = compat[(u, v)]
                    supp = 0
                    for su in iter_bits(du):
                        supp |= cuv[su]
                    ndv = dv & supp
                    if ndv != dv:
                        if ndv == 0:
                            return False
                        dom_mask[v] = ndv
                        if v not in in_q:
                            in_q.add(v)
                            ac_q.append(v)

            singletons = [u for u in active if (dom_mask[u] & (dom_mask[u] - 1)) == 0]
            if singletons:
                for u in singletons:
                    if u not in active:
                        continue
                    du = dom_mask[u]
                    if du == 0:
                        return False
                    su = du.bit_length() - 1
                    for v in list(adj[u]):
                        dom_mask[v] &= compat[(u, v)][su]
                        if dom_mask[v] == 0:
                            return False
                        adj[v].remove(u)
                        del compat[(u, v)]
                        del compat[(v, u)]
                    adj[u].clear()
                    active.remove(u)
                continue

            elim_u = None
            best_deg = 3
            for u in active:
                deg = len(adj[u])
                if deg < best_deg:
                    best_deg = deg
                    elim_u = u
                    if deg == 0:
                        break

            if elim_u is None:
                break

            u = elim_u
            if best_deg == 0:
                active.remove(u)
            elif best_deg == 1:
                v = next(iter(adj[u]))
                cuv = compat[(u, v)]
                supp = 0
                for su in iter_bits(dom_mask[u]):
                    supp |= cuv[su]
                dom_mask[v] &= supp
                if dom_mask[v] == 0:
                    return False
                adj[v].remove(u)
                adj[u].clear()
                del compat[(u, v)]
                del compat[(v, u)]
                active.remove(u)
            else:
                a, b = tuple(adj[u])
                da_sz = self.dom_sizes[a]
                db_sz = self.dom_sizes[b]
                cau = compat[(a, u)]
                cub = compat[(u, b)]
                existing_ab = compat.get((a, b))
                new_ab = [0] * da_sz
                new_ba = [0] * db_sz
                valid_a = 0
                valid_b = 0
                du = dom_mask[u]
                db = dom_mask[b]
                for sa in iter_bits(dom_mask[a]):
                    mu = du & cau[sa]
                    supp_b = 0
                    for su in iter_bits(mu):
                        supp_b |= cub[su]
                    supp_b &= db
                    if existing_ab is not None:
                        supp_b &= existing_ab[sa]
                    if supp_b:
                        new_ab[sa] = supp_b
                        valid_a |= 1 << sa
                        valid_b |= supp_b
                        for sb in iter_bits(supp_b):
                            new_ba[sb] |= 1 << sa
                if valid_a == 0 or valid_b == 0:
                    return False
                dom_mask[a] &= valid_a
                dom_mask[b] &= valid_b
                adj[a].remove(u)
                adj[b].remove(u)
                adj[a].add(b)
                adj[b].add(a)
                adj[u].clear()
                del compat[(u, a)]
                del compat[(a, u)]
                del compat[(u, b)]
                del compat[(b, u)]
                compat[(a, b)] = tuple(new_ab)
                compat[(b, a)] = tuple(new_ba)
                active.remove(u)

        if not active:
            return True

        # Connected component split if disconnected.
        comps = []
        seen = set()
        for start in active:
            if start in seen:
                continue
            cset = set()
            dq = deque([start])
            seen.add(start)
            while dq:
                x = dq.popleft()
                cset.add(x)
                for y in adj[x]:
                    if y not in seen:
                        seen.add(y)
                        dq.append(y)
            comps.append(cset)

        if len(comps) > 1:
            comps.sort(key=len)
            for cset in comps:
                sub_dom = {u: dom_mask[u] for u in cset}
                sub_adj = {u: set(adj[u]) for u in cset}
                sub_comp = {}
                for u in cset:
                    for v in sub_adj[u]:
                        sub_comp[(u, v)] = compat[(u, v)]
                if not self._solve_sat_comp(cset, sub_dom, sub_adj, sub_comp):
                    return False
            return True

        branch_v = min(active, key=lambda u: (dom_mask[u].bit_count(), -len(adj[u]), u))
        for s in iter_bits(dom_mask[branch_v]):
            sub_dom = dict(dom_mask)
            sub_dom[branch_v] = 1 << s
            sub_adj = {u: set(adj[u]) for u in active}
            sub_comp = dict(compat)
            if self._solve_sat_comp(set(active), sub_dom, sub_adj, sub_comp):
                return True
        return False

    def _find_smallest_core(
        self, base_dom, req_targets, base_adj, base_compat,
        req_pkg, req_allow, req_is_install
    ):
        M = len(req_pkg)
        sat_cache = {0: True}

        def is_sat(mask):
            res = sat_cache.get(mask)
            if res is not None:
                return res
            res = self._is_sat_mask(
                mask, base_dom, req_targets, base_adj, base_compat,
                req_pkg, req_allow, req_is_install
            )
            sat_cache[mask] = res
            return res

        # 1. Check size-1 cores in ascending order.
        for i in range(M):
            if req_is_install[i]:
                if req_pkg[i] == -1 or not is_sat(1 << i):
                    return [i]

        active_reqs = [i for i in range(M) if req_pkg[i] >= 0]
        all_mask = 0
        install_mask = 0
        comp_masks = {}
        for i in active_reqs:
            bit = 1 << i
            all_mask |= bit
            if req_is_install[i]:
                install_mask |= bit
            cid = self.static_comp[req_pkg[i]]
            comp_masks[cid] = comp_masks.get(cid, 0) | bit

        hitting = [install_mask]

        def add_hitting(h):
            if h == 0:
                return
            for idx, old in enumerate(hitting):
                if (old & h) == old:
                    return
                if (old & h) == h:
                    hitting[idx] = h
                    return
            hitting.append(h)

        def grow_mss(seed_mask, universe_mask):
            mss = seed_mask
            rem = universe_mask & ~mss
            for r in iter_bits(rem):
                cand = mss | (1 << r)
                if is_sat(cand):
                    mss = cand
            return mss

        # Check single-deletion subsets to identify mandatory requests and an initial MUS.
        mandatory_mask = 0
        for i in active_reqs:
            without_i = all_mask ^ (1 << i)
            if is_sat(without_i):
                mandatory_mask |= 1 << i
                add_hitting(1 << i)

        # Restrict to one unsatisfiable static component if possible, or shrink globally.
        curr = all_mask
        for i in reversed(active_reqs):
            bit = 1 << i
            if mandatory_mask & bit:
                continue
            cand = curr ^ bit
            if not is_sat(cand):
                curr = cand
            else:
                mss = grow_mss(cand, all_mask)
                add_hitting(all_mask & ~mss)

        best_core = bits_to_list(curr)
        if curr == mandatory_mask:
            return best_core

        # Determine which static components could possibly hold a core of size <= len(best_core).
        # Any minimal core lies inside a single static component!
        valid_cids = []
        for cid, cmask in sorted(comp_masks.items()):
            if (mandatory_mask & ~cmask) != 0:
                continue
            if (cmask & install_mask) == 0:
                continue
            if not is_sat(cmask):
                valid_cids.append(cid)
            else:
                add_hitting(all_mask & ~cmask)

        min_k = max(2, mandatory_mask.bit_count())
        max_k = len(best_core)

        # Search cardinality k = min_k .. max_k in exact lexicographical ascending order.
        n_act = len(active_reqs)
        suffix_masks = [0] * (n_act + 1)
        for idx in range(n_act - 1, -1, -1):
            suffix_masks[idx] = suffix_masks[idx + 1] | (1 << active_reqs[idx])

        for k in range(min_k, max_k + 1):
            found = None

            def search(pos, chosen_mask, chosen_count, comp_cid):
                nonlocal found
                if found is not None:
                    return True
                rem_needed = k - chosen_count
                avail = suffix_masks[pos]
                if comp_cid is not None:
                    avail &= comp_masks[comp_cid]

                # Must include all remaining mandatory bits.
                rem_mand = mandatory_mask & ~chosen_mask
                if (rem_mand & ~avail) != 0:
                    return False
                if rem_mand.bit_count() > rem_needed:
                    return False

                if rem_needed == 0:
                    for h in hitting:
                        if (chosen_mask & h) == 0:
                            return False
                    cand_list = bits_to_list(chosen_mask)
                    if k == max_k and cand_list >= best_core:
                        found = best_core
                        return True
                    if not is_sat(chosen_mask):
                        found = cand_list
                        return True
                    mss = grow_mss(chosen_mask, all_mask)
                    add_hitting(all_mask & ~mss)
                    return False

                # Check hitting constraints against (chosen_mask | avail).
                if rem_needed == 1:
                    common = avail
                    if rem_mand:
                        common &= rem_mand
                    for h in hitting:
                        if (chosen_mask & h) == 0:
                            common &= h
                            if common == 0:
                                return False
                    for r in iter_bits(common):
                        rcid = self.static_comp[req_pkg[r]]
                        if comp_cid is None and rcid not in valid_cids:
                            continue
                        # Early lex stop when k == max_k
                        cand_mask = chosen_mask | (1 << r)
                        cand_list = bits_to_list(cand_mask)
                        if k == max_k and cand_list >= best_core:
                            found = best_core
                            return True
                        if not is_sat(cand_mask):
                            found = cand_list
                            return True
                        mss = grow_mss(cand_mask, all_mask)
                        add_hitting(all_mask & ~mss)
                    return found is not None

                for h in hitting:
                    if (chosen_mask & h) == 0 and (avail & h) == 0:
                        return False

                limit = n_act - rem_needed + 1
                for nxt in range(pos, limit):
                    r = active_reqs[nxt]
                    bit = 1 << r
                    if not (avail & bit):
                        continue
                    rcid = self.static_comp[req_pkg[r]]
                    if comp_cid is None:
                        if rcid not in valid_cids:
                            continue
                        next_cid = rcid
                    else:
                        next_cid = comp_cid

                    # If k == max_k, prune immediately once prefix exceeds best_core!
                    if k == max_k:
                        prefix = bits_to_list(chosen_mask | bit)
                        if prefix > best_core[: len(prefix)]:
                            found = best_core
                            return True

                    if search(nxt + 1, chosen_mask | bit, chosen_count + 1, next_cid):
                        return True

                    # If r was mandatory, no later branch skipping r can contain mandatory_mask!
                    if mandatory_mask & bit:
                        break
                return found is not None

            search(0, 0, 0, None)
            if found is not None:
                return found

        return best_core


def main():
    jobs = json.load(sys.stdin)
    results = []
    for job in jobs:
        solver = JobSolver(job["index"])
        results.append([solver.solve_query(q) for q in job["queries"]])
    json.dump(results, sys.stdout)


if __name__ == "__main__":
    main()
