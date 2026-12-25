"""Exact dependency resolver with minimum unsatisfiable core extraction."""

import json
import sys
from collections import deque
from itertools import combinations


def parse(version):
    return tuple(int(part) for part in version.split('.'))


def compile_range(spec):
    if spec == '*':
        return None
    alts = []
    for alt in spec.split(' || '):
        items = []
        for comp in alt.split():
            if comp.startswith('!='):
                op, vs = '!=', comp[2:]
            elif comp.startswith('<='):
                op, vs = '<=', comp[2:]
            elif comp.startswith('>='):
                op, vs = '>=', comp[2:]
            elif comp.startswith('^'):
                op, vs = '^', comp[1:]
            else:
                op, vs = comp[0], comp[1:]
            items.append((op, parse(vs)))
        alts.append(items)
    return alts


def version_holds(v, alts):
    if alts is None:
        return True
    for alt in alts:
        ok = True
        for op, b in alt:
            if op == '=':
                if v != b:
                    ok = False
                    break
            elif op == '!=':
                if v == b:
                    ok = False
                    break
            elif op == '<':
                if not v < b:
                    ok = False
                    break
            elif op == '<=':
                if not v <= b:
                    ok = False
                    break
            elif op == '>':
                if not v > b:
                    ok = False
                    break
            elif op == '>=':
                if not v >= b:
                    ok = False
                    break
            else:
                if not (b <= v < (b[0] + 1, 0, 0)):
                    ok = False
                    break
        if ok:
            return True
    return False


class IndexData:
    def __init__(self, index):
        self.index = index
        self.range_cache = {}
        self.mask_cache = {}

        self.pkg_set = set(name for name, rels in index.items() if rels)
        self.pkgs = sorted(self.pkg_set)
        self.K = {}
        self.ver_tuples = {}
        self.ver_strs = {}
        self.non_yanked = {}
        self.lag = {}
        self.lag_of_ver = {}
        self.ver_bit_of = {}
        self.reqs = {}
        self.confs = {}
        self.impossible_req_mask = {}

        for name in self.pkgs:
            rels = sorted(index[name], key=lambda r: parse(r['version']), reverse=True)
            K = len(rels)
            self.K[name] = K
            vt = [parse(r['version']) for r in rels]
            vs = [r['version'] for r in rels]
            self.ver_tuples[name] = vt
            self.ver_strs[name] = vs
            ny = 0
            for i, r in enumerate(rels):
                if not r.get('yanked'):
                    ny |= (1 << i)
            self.non_yanked[name] = ny
            lag = []
            for i in range(K):
                cnt = 0
                vi = vt[i]
                for j in range(K):
                    if vt[j] > vi and not rels[j].get('yanked'):
                        cnt += 1
                lag.append(cnt)
            self.lag[name] = lag
            self.lag_of_ver[name] = {vs[i]: lag[i] for i in range(K)}
            self.ver_bit_of[name] = {vs[i]: (1 << i) for i in range(K)}
            reqs = [r.get('requires') or {} for r in rels]
            confs = [r.get('conflicts') or {} for r in rels]
            self.reqs[name] = reqs
            self.confs[name] = confs
            imp = 0
            for i in range(K):
                for dep in reqs[i]:
                    if dep not in self.pkg_set:
                        imp |= (1 << i)
                        break
            self.impossible_req_mask[name] = imp

        inter_pairs = set()
        for name in self.pkgs:
            dep_keys = set()
            for req in self.reqs[name]:
                dep_keys.update(req.keys())
            for conf in self.confs[name]:
                dep_keys.update(conf.keys())
            for q in dep_keys:
                if q != name and q in self.pkg_set:
                    pair = (name, q) if name < q else (q, name)
                    inter_pairs.add(pair)

        self.cm_pairs = {}
        for p, q in sorted(inter_pairs):
            Kp, Kq = self.K[p], self.K[q]
            cm_p = [0] * Kp
            confs_p = self.confs[p]
            for i in range(Kp):
                spec = confs_p[i].get(q)
                if spec is not None:
                    cm_p[i] |= self.match_mask(q, spec)
            confs_q = self.confs[q]
            for j in range(Kq):
                spec2 = confs_q[j].get(p)
                if spec2 is not None:
                    pm = self.match_mask(p, spec2)
                    m = pm
                    while m:
                        bit = m & -m
                        i = bit.bit_length() - 1
                        cm_p[i] |= (1 << j)
                        m ^= bit
            self.cm_pairs[(p, q)] = cm_p

        parent = {p: p for p in self.pkgs}

        def find(x):
            while parent[x] != x:
                parent[x] = parent[parent[x]]
                x = parent[x]
            return x

        def union(a, b):
            ra, rb = find(a), find(b)
            if ra != rb:
                parent[rb] = ra

        for p, q in inter_pairs:
            union(p, q)

        groups = {}
        for p in self.pkgs:
            groups.setdefault(find(p), []).append(p)
        self.comp_pkgs = []
        self.name_to_comp = {}
        for names in groups.values():
            names.sort()
            cid = len(self.comp_pkgs)
            self.comp_pkgs.append(names)
            for name in names:
                self.name_to_comp[name] = cid
        self.comp_pairs = []
        self.comp_local = []
        inter_list = sorted(inter_pairs)
        for names in self.comp_pkgs:
            lidx = {name: i for i, name in enumerate(names)}
            self.comp_local.append(lidx)
            first = names[0]
            last = names[-1]
            pairs = []
            for (p, q) in inter_list:
                if p in lidx:
                    pairs.append((lidx[p], lidx[q]))
            pairs.sort()
            self.comp_pairs.append(pairs)

    def get_alts(self, spec):
        alts = self.range_cache.get(spec, False)
        if alts is False:
            alts = compile_range(spec)
            self.range_cache[spec] = alts
        return alts

    def match_mask(self, pkg, spec):
        key = (pkg, spec)
        m = self.mask_cache.get(key)
        if m is not None:
            return m
        alts = self.get_alts(spec)
        m = 0
        for i, vt in enumerate(self.ver_tuples[pkg]):
            if version_holds(vt, alts):
                m |= (1 << i)
        self.mask_cache[key] = m
        return m


def solve_query(idata, query):
    requests = query['requests']
    overrides = query['overrides']
    locked = query['locked']
    n_req = len(requests)

    req_cid = []
    bad_install = []
    for r in requests:
        name = r['name']
        req_cid.append(idata.name_to_comp.get(name, -1))
        bad_install.append(r['op'] == 'install' and name not in idata.pkg_set)

    static_cache = {}
    sat_cache = {}

    def get_static(cid):
        st = static_cache.get(cid)
        if st is not None:
            return st
        names = idata.comp_pkgs[cid]
        n = len(names)
        lidx = idata.comp_local[cid]
        Ks = []
        abs_bits = []
        all_rels = []
        base_rel = []
        ch_arr = []
        lag_arr = []
        tb_val = []
        val_key = []
        req_tmasks = []

        for u, pname in enumerate(names):
            K = idata.K[pname]
            Ks.append(K)
            ab = 1 << K
            allr = ab - 1
            abs_bits.append(ab)
            all_rels.append(allr)

            lbit = idata.ver_bit_of[pname].get(locked.get(pname), 0)
            rel = (idata.non_yanked[pname] | lbit) & ~idata.impossible_req_mask[pname]
            self_ok = allr
            reqs_p = idata.reqs[pname]
            for i in range(K):
                req = reqs_p[i]
                if pname in req:
                    eff = overrides.get(pname, req[pname])
                    if not (idata.match_mask(pname, eff) & (1 << i)):
                        self_ok &= ~(1 << i)
            base_rel.append(rel & self_ok & allr)

            lval = locked.get(pname)
            ch_u = []
            lag_u = []
            tb_u = []
            key_u = []
            for a in range(K):
                c = 1 if (pname in locked and idata.ver_strs[pname][a] != lval) else 0
                lg = idata.lag[pname][a]
                ch_u.append(c)
                lag_u.append(lg)
                tb_u.append(a + 1)
                key_u.append((c, lg, 1, a))
            ch_u.append(0)
            lag_u.append(0)
            tb_u.append(0)
            key_u.append((0, 0, 0, K))
            ch_arr.append(ch_u)
            lag_arr.append(lag_u)
            tb_val.append(tb_u)
            val_key.append(key_u)

            rt_u = []
            for i in range(K):
                tmask = 0
                for dep in reqs_p[i]:
                    v = lidx.get(dep)
                    if v is not None:
                        tmask |= (1 << v)
                rt_u.append(tmask)
            req_tmasks.append(rt_u)

        out_arcs = [[] for _ in range(n)]
        for u, v in idata.comp_pairs[cid]:
            pname, qname = names[u], names[v]
            kp, kq = Ks[u], Ks[v]
            abs_q = abs_bits[v]
            all_q_vals = all_rels[v] | abs_q
            cm_p = idata.cm_pairs[(pname, qname)]
            rows_p = [0] * (kp + 1)
            rows_p[kp] = all_q_vals
            reqs_p = idata.reqs[pname]
            for a in range(kp):
                req = reqs_p[a]
                cm = cm_p[a]
                if qname in req:
                    eff = overrides.get(qname, req[qname])
                    req_m = idata.match_mask(qname, eff)
                    rows_p[a] = req_m & ~cm
                else:
                    rows_p[a] = all_q_vals & ~cm
            cols_q = [0] * (kq + 1)
            for a in range(kp + 1):
                m = rows_p[a]
                bit_a = 1 << a
                while m:
                    bit = m & -m
                    b = bit.bit_length() - 1
                    cols_q[b] |= bit_a
                    m ^= bit
            out_arcs[u].append((v, rows_p))
            out_arcs[v].append((u, cols_q))

        st = {
            'n': n,
            'names': names,
            'lidx': lidx,
            'K': Ks,
            'abs_bit': abs_bits,
            'all_rel': all_rels,
            'base_rel': base_rel,
            'ch_arr': ch_arr,
            'lag_arr': lag_arr,
            'tb_val': tb_val,
            'val_key': val_key,
            'lb_cache': [{} for _ in range(n)],
            'req_t': req_tmasks,
            'out_arcs': out_arcs,
            'order_cache': [{} for _ in range(n)],
            'all_mask': (1 << n) - 1,
        }
        static_cache[cid] = st
        return st

    def propagate(doms, st, root_mask, init_q):
        n = st['n']
        out_arcs = st['out_arcs']
        q = deque(init_q) if init_q is not None else deque(range(n))
        inq = [False] * n
        for x in q:
            inq[x] = True
        abs_bits = st['abs_bit']
        rel_masks = st['all_rel']
        req_t = st['req_t']
        all_mask = st['all_mask']

        while True:
            while q:
                x = q.popleft()
                inq[x] = False
                dx = doms[x]
                if not dx:
                    return False
                for y, T in out_arcs[x]:
                    ok = 0
                    m = dx
                    while m:
                        bit = m & -m
                        ok |= T[bit.bit_length() - 1]
                        m ^= bit
                    dy = doms[y] & ok
                    if dy != doms[y]:
                        if not dy:
                            return False
                        doms[y] = dy
                        if not inq[y]:
                            inq[y] = True
                            q.append(y)
            U = root_mask & all_mask
            frontier = U
            while frontier:
                nxt = 0
                m = frontier
                while m:
                    bit = m & -m
                    u = bit.bit_length() - 1
                    dm = doms[u] & rel_masks[u]
                    rm = 0
                    while dm:
                        rb = dm & -dm
                        rm |= req_t[u][rb.bit_length() - 1]
                        dm ^= rb
                    nxt |= rm
                    m ^= bit
                frontier = nxt & ~U & all_mask
                U |= frontier

            unreach = all_mask ^ U
            changed = False
            m = unreach
            while m:
                bit = m & -m
                u = bit.bit_length() - 1
                nd = doms[u] & abs_bits[u]
                if nd != doms[u]:
                    if not nd:
                        return False
                    doms[u] = nd
                    if not inq[u]:
                        inq[u] = True
                        q.append(u)
                    changed = True
                m ^= bit
            if not changed:
                return True

    def initial_doms(st, req_tuple):
        n = st['n']
        lidx = st['lidx']
        forbid_m = [0] * n
        inst_m = list(st['all_rel'])
        has_inst = [False] * n
        root_mask = 0
        for ri in req_tuple:
            r = requests[ri]
            name = r['name']
            u = lidx[name]
            if r['op'] == 'install':
                has_inst[u] = True
                spec = overrides.get(name, r['range'])
                inst_m[u] &= idata.match_mask(name, spec)
            else:
                forbid_m[u] |= idata.match_mask(name, r['range'])
        doms = [0] * n
        abs_bits = st['abs_bit']
        for u in range(n):
            rel = st['base_rel'][u] & ~forbid_m[u]
            if has_inst[u]:
                rel &= inst_m[u]
                if not rel:
                    return None
                doms[u] = rel
                root_mask |= (1 << u)
            else:
                doms[u] = rel | abs_bits[u]
        return doms, root_mask

    def get_order(st, u, d):
        oc = st['order_cache'][u]
        res = oc.get(d)
        if res is None:
            vk = st['val_key'][u]
            bits = []
            m = d
            while m:
                bit = m & -m
                bits.append(bit)
                m ^= bit
            bits.sort(key=lambda b: vk[b.bit_length() - 1])
            res = tuple(bits)
            oc[d] = res
        return res

    def comp_best(cid, req_tuple):
        st = get_static(cid)
        init = initial_doms(st, req_tuple)
        if init is None:
            return None
        doms, root_mask = init
        if not propagate(doms, st, root_mask, None):
            return None

        n = st['n']
        abs_bits = st['abs_bit']
        ch_arr = st['ch_arr']
        lag_arr = st['lag_arr']
        tb_val = st['tb_val']
        lb_caches = st['lb_cache']
        out_deg = [len(a) for a in st['out_arcs']]
        is_root = [False] * n
        rm = root_mask
        while rm:
            bit = rm & -rm
            is_root[bit.bit_length() - 1] = True
            rm ^= bit

        best_full = [None]
        best_sc3 = [None]
        best_assign = [None]
        seen = set()

        def search(d):
            if best_full[0] is not None:
                mc = ml = ms = 0
                for u in range(n):
                    du = d[u]
                    lc = lb_caches[u]
                    ent = lc.get(du)
                    if ent is None:
                        ch_u = ch_arr[u]
                        lg_u = lag_arr[u]
                        ab = abs_bits[u]
                        emc = eml = ems = None
                        mm = du
                        while mm:
                            bit = mm & -mm
                            a = bit.bit_length() - 1
                            c1 = ch_u[a]
                            l1 = lg_u[a]
                            s1 = 0 if bit == ab else 1
                            if emc is None:
                                emc, eml, ems = c1, l1, s1
                            else:
                                if c1 < emc:
                                    emc = c1
                                if l1 < eml:
                                    eml = l1
                                if s1 < ems:
                                    ems = s1
                            mm ^= bit
                        ent = (emc, eml, ems)
                        lc[du] = ent
                    mc += ent[0]
                    ml += ent[1]
                    ms += ent[2]
                if (mc, ml, ms) > best_sc3[0]:
                    return

            u_pick = -1
            best_k = None
            for u in range(n):
                bc = d[u].bit_count()
                if bc > 1:
                    k = (0 if is_root[u] else 1, bc, -out_deg[u], u)
                    if best_k is None or k < best_k:
                        best_k = k
                        u_pick = u

            if u_pick == -1:
                ch = lg = sz = 0
                tb = [0] * n
                for u in range(n):
                    du = d[u]
                    a = du.bit_length() - 1
                    ch += ch_arr[u][a]
                    lg += lag_arr[u][a]
                    if du != abs_bits[u]:
                        sz += 1
                    tb[u] = tb_val[u][a]
                full = (ch, lg, sz, tuple(tb))
                if best_full[0] is None or full < best_full[0]:
                    best_full[0] = full
                    best_sc3[0] = (ch, lg, sz)
                    best_assign[0] = list(d)
                return

            key = tuple(d)
            if key in seen:
                return
            seen.add(key)

            for bit in get_order(st, u_pick, d[u_pick]):
                nd = list(d)
                nd[u_pick] = bit
                if propagate(nd, st, root_mask, (u_pick,)):
                    search(nd)

        search(doms)
        assign = best_assign[0]
        if assign is None:
            return None
        plan = {}
        names = st['names']
        for u, pname in enumerate(names):
            du = assign[u]
            if du != abs_bits[u]:
                a = du.bit_length() - 1
                plan[pname] = idata.ver_strs[pname][a]
        return plan

    def comp_sat(cid, req_tuple):
        st = get_static(cid)
        init = initial_doms(st, req_tuple)
        if init is None:
            return False
        doms, root_mask = init
        if not propagate(doms, st, root_mask, None):
            return False
        n = st['n']
        is_root = [False] * n
        rm = root_mask
        while rm:
            bit = rm & -rm
            is_root[bit.bit_length() - 1] = True
            rm ^= bit
        out_deg = [len(a) for a in st['out_arcs']]
        failed = set()

        def search_sat(d):
            u_pick = -1
            best_k = None
            for u in range(n):
                bc = d[u].bit_count()
                if bc > 1:
                    k = (0 if is_root[u] else 1, bc, -out_deg[u], u)
                    if best_k is None or k < best_k:
                        best_k = k
                        u_pick = u
            if u_pick == -1:
                return True
            key = tuple(d)
            if key in failed:
                return False
            for bit in get_order(st, u_pick, d[u_pick]):
                nd = list(d)
                nd[u_pick] = bit
                if propagate(nd, st, root_mask, (u_pick,)) and search_sat(nd):
                    return True
            failed.add(key)
            return False

        return search_sat(doms)

    full_groups = {}
    full_bad = False
    for idx in range(n_req):
        if bad_install[idx]:
            full_bad = True
        cid = req_cid[idx]
        if cid >= 0:
            full_groups.setdefault(cid, []).append(idx)

    full_plan = None
    if not full_bad:
        combined = {}
        ok = True
        for cid in sorted(full_groups):
            plan = comp_best(cid, tuple(full_groups[cid]))
            if plan is None:
                ok = False
                break
            combined.update(plan)
        if ok:
            full_plan = combined

    if full_plan is not None:
        changed = sum(1 for name, v in full_plan.items() if name in locked and locked[name] != v)
        lag = sum(idata.lag_of_ver[name][v] for name, v in full_plan.items())
        return {"plan": full_plan, "score": [changed, lag, len(full_plan)]}

    def subset_unsat(comb):
        groups = {}
        for idx in comb:
            if bad_install[idx]:
                return True
            cid = req_cid[idx]
            if cid >= 0:
                groups.setdefault(cid, []).append(idx)
        for cid, lst in groups.items():
            key = (cid, tuple(lst))
            res = sat_cache.get(key)
            if res is None:
                res = comp_sat(cid, key[1])
                sat_cache[key] = res
            if not res:
                return True
        return False

    for k in range(1, n_req + 1):
        for comb in combinations(range(n_req), k):
            if subset_unsat(comb):
                return {"core": list(comb)}
    return {"core": list(range(n_req))}


def main():
    jobs = json.load(sys.stdin)
    out = []
    for job in jobs:
        idata = IndexData(job["index"])
        out.append([solve_query(idata, q) for q in job["queries"]])
    json.dump(out, sys.stdout)


if __name__ == "__main__":
    main()
