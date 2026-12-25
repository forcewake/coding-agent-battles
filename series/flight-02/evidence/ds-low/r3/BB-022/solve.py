"""Exact dependency resolver with minimum unsat request cores."""
import itertools
import json
import sys

INF = 10 ** 200
_spec_cache = {}


def parse_version(text):
    a, b, c = text.split(".")
    return (int(a), int(b), int(c))


def parse_spec(spec):
    if spec == "*":
        return "*"
    alternatives = []
    for alternative in spec.split(" || "):
        comparators = []
        for token in alternative.split():
            if token.startswith(">="):
                comparators.append((">=", parse_version(token[2:])))
            elif token.startswith("<="):
                comparators.append(("<=", parse_version(token[2:])))
            elif token.startswith("!="):
                comparators.append(("!=", parse_version(token[2:])))
            elif token.startswith("="):
                comparators.append(("=", parse_version(token[1:])))
            elif token.startswith(">"):
                comparators.append((">", parse_version(token[1:])))
            elif token.startswith("<"):
                comparators.append(("<", parse_version(token[1:])))
            elif token.startswith("^"):
                comparators.append(("^", parse_version(token[1:])))
        alternatives.append(comparators)
    return alternatives


def version_matches(version, spec):
    parsed = _spec_cache.get(spec)
    if parsed is None:
        parsed = parse_spec(spec)
        _spec_cache[spec] = parsed
    if parsed == "*":
        return True
    for comparators in parsed:
        ok = True
        for op, bound in comparators:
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
            elif op == "^":
                ok = bound <= version < (bound[0] + 1, 0, 0)
            if not ok:
                break
        if ok:
            return True
    return False


class JobModel:
    def __init__(self, index):
        self.names = sorted(index.keys())
        self.n = len(self.names)
        self.idmap = {name: i for i, name in enumerate(self.names)}
        self.rels = []
        self.vers = []
        self.m = []
        self.yanked = []
        self.lag = []
        self.conf = []
        self.req_raw = []
        for name in self.names:
            releases = sorted(
                index[name],
                key=lambda release: parse_version(release["version"]),
                reverse=True,
            )
            self.rels.append(releases)
            versions = [parse_version(r["version"]) for r in releases]
            self.vers.append(versions)
            self.m.append(len(releases))
            yanked = [bool(r.get("yanked")) for r in releases]
            self.yanked.append(yanked)
            lag = []
            for a in range(len(releases)):
                lag.append(sum(1 for s in range(a) if not yanked[s]))
            self.lag.append(lag)
        self.mask_cache = {}
        for p in range(self.n):
            conf_list = []
            req_list = []
            for release in self.rels[p]:
                d = {}
                for cname, bad in release.get("conflicts", {}).items():
                    if cname == self.names[p]:
                        continue
                    q = self.idmap.get(cname)
                    if q is None:
                        continue
                    mask = self.range_mask(q, bad)
                    if mask:
                        d[q] = d.get(q, 0) | mask
                conf_list.append(d)
                req_list.append(list(release.get("requires", {}).items()))
            self.conf.append(conf_list)
            self.req_raw.append(req_list)

        self.tie_base = 10 ** self.n
        self.w_size = self.tie_base
        self.w_lag = (self.n + 1) * self.w_size
        max_lag = sum(self.m)
        self.w_changed = (max_lag + 1) * self.w_lag
        self.weights = [10 ** (self.n - 1 - i) for i in range(self.n)]

    def range_mask(self, q, spec):
        key = (q, spec)
        mask = self.mask_cache.get(key)
        if mask is not None:
            return mask
        mask = 0
        for a, version in enumerate(self.vers[q]):
            if version_matches(version, spec):
                mask |= 1 << a
        self.mask_cache[key] = mask
        return mask


class QueryModel:
    def __init__(self, job, query):
        self.job = job
        names = job.names
        n = job.n
        idmap = job.idmap
        self.n = n
        self.m = job.m
        self.sn = [m + 1 for m in job.m]
        self.absent_bit = [1 << job.m[i] for i in range(n)]
        self.all_mask = [(1 << (job.m[i] + 1)) - 1 for i in range(n)]
        self.base_domain = [0] * n
        self.req_masks = [[{} for _ in range(job.m[p])] for p in range(n)]
        overrides = query.get("overrides", {})
        locked = query.get("locked", {})
        self.locked = locked

        for p in range(n):
            name = names[p]
            base = 1 << job.m[p]
            for a in range(job.m[p]):
                if job.yanked[p][a]:
                    if not (name in locked and locked[name] == job.rels[p][a]["version"]):
                        continue
                valid = True
                for dep_name, raw_range in job.req_raw[p][a]:
                    eff = overrides.get(dep_name, raw_range)
                    if dep_name == name:
                        if not version_matches(job.vers[p][a], eff):
                            valid = False
                            break
                    else:
                        q = idmap.get(dep_name)
                        if q is None:
                            valid = False
                            break
                        mask = job.range_mask(q, eff)
                        if mask == 0:
                            valid = False
                            break
                        self.req_masks[p][a][q] = mask
                if valid:
                    base |= 1 << a
            self.base_domain[p] = base

        requests = query.get("requests", [])
        self.request_count = len(requests)
        req_items = []
        for req in requests:
            op = req["op"]
            name = req["name"]
            p = idmap.get(name)
            if op == "install":
                spec = overrides.get(name, req["range"])
                if p is None:
                    req_items.append(("install", -1, 0))
                else:
                    req_items.append(("install", p, job.range_mask(p, spec)))
            else:
                if p is None:
                    req_items.append(("forbid", -1, 0))
                else:
                    req_items.append(("forbid", p, job.range_mask(p, req["range"])))
        self.req_items = req_items

        self.full_domain = self.base_domain.copy()
        self.full_impossible = False
        for op, p, mask in req_items:
            if op == "install":
                if p < 0:
                    self.full_impossible = True
                else:
                    self.full_domain[p] &= mask
                    if self.full_domain[p] == 0:
                        self.full_impossible = True
            else:
                if p >= 0:
                    self.full_domain[p] &= ~mask
                    if self.full_domain[p] == 0:
                        self.full_impossible = True

        self.sup = [dict() for _ in range(n)]
        self.adj = [[] for _ in range(n)]
        pairs = set()
        for p in range(n):
            valid_bits = self.base_domain[p] & ((1 << job.m[p]) - 1)
            x = valid_bits
            while x:
                bit = x & -x
                a = bit.bit_length() - 1
                x ^= bit
                for q in self.req_masks[p][a]:
                    if q != p:
                        pairs.add((p, q) if p < q else (q, p))
                for q in job.conf[p][a]:
                    if q != p:
                        pairs.add((p, q) if p < q else (q, p))

        for p, q in sorted(pairs):
            mp = job.m[p]
            mq = job.m[q]
            all_p = self.all_mask[p]
            all_q = self.all_mask[q]
            allowed_q = [all_q] * (mp + 1)
            for a in range(mp):
                mask = all_q
                req = self.req_masks[p][a].get(q)
                if req is not None:
                    mask &= req
                conf = job.conf[p][a].get(q)
                if conf:
                    mask &= ~conf
                allowed_q[a] = mask
            for b in range(mq):
                allowed_p = all_p
                req = self.req_masks[q][b].get(p)
                if req is not None:
                    allowed_p &= req
                conf = job.conf[q][b].get(p)
                if conf:
                    allowed_p &= ~conf
                if allowed_p != all_p:
                    missing = all_p & ~allowed_p
                    bbit = 1 << b
                    while missing:
                        bit = missing & -missing
                        a = bit.bit_length() - 1
                        allowed_q[a] &= ~bbit
                        missing ^= bit
            if all(mask == all_q for mask in allowed_q):
                continue
            allowed_p = [0] * (mq + 1)
            for a, mask_q in enumerate(allowed_q):
                x = mask_q
                abit = 1 << a
                while x:
                    bit = x & -x
                    b = bit.bit_length() - 1
                    allowed_p[b] |= abit
                    x ^= bit
            self.sup[p][q] = allowed_q
            self.sup[q][p] = allowed_p
            self.adj[p].append(q)
            self.adj[q].append(p)

        # Static connected components of the binary constraint graph.
        seen = [False] * n
        components = []
        for start in range(n):
            if seen[start]:
                continue
            stack = [start]
            seen[start] = True
            comp = []
            while stack:
                v = stack.pop()
                comp.append(v)
                for nb in self.adj[v]:
                    if not seen[nb]:
                        seen[nb] = True
                        stack.append(nb)
            components.append(comp)
        self.components = components
        self.full_impossible = self.full_impossible or any(d == 0 for d in self.full_domain)

    def propagate(self, dom, queue):
        sup = self.sup
        adj = self.adj
        stack = list(queue)
        while stack:
            i, j = stack.pop()
            di = dom[i]
            dj = dom[j]
            if di == 0 or dj == 0:
                return False
            masks = sup[i][j]
            nd = di
            x = di
            while x:
                bit = x & -x
                idx = bit.bit_length() - 1
                if not (masks[idx] & dj):
                    nd ^= bit
                x ^= bit
            if nd != di:
                if nd == 0:
                    return False
                dom[i] = nd
                for k in adj[i]:
                    if k != j:
                        stack.append((k, i))
        return True

    def propagate_initial(self, dom, comp):
        stack = []
        for i in comp:
            if dom[i] == 0:
                return False
            for j in self.adj[i]:
                stack.append((i, j))
        return self.propagate(dom, stack)

    def components_of_unresolved(self, dom, vars_list):
        unresolved = [i for i in vars_list if dom[i] & (dom[i] - 1)]
        if not unresolved:
            return [], unresolved
        unres_set = set(unresolved)
        visited = set()
        comps = []
        adj = self.adj
        for start in unresolved:
            if start in visited:
                continue
            stack = [start]
            visited.add(start)
            comp = []
            while stack:
                v = stack.pop()
                comp.append(v)
                for nb in adj[v]:
                    if nb in unres_set and nb not in visited:
                        visited.add(nb)
                        stack.append(nb)
            comps.append(comp)
        return comps, unresolved

    def sat_component(self, dom, comp):
        if not self.propagate_initial(dom, comp):
            return False
        adj = self.adj
        m = self.m
        sat_order = [[m[i]] + list(range(m[i])) for i in range(self.n)]

        def dfs(doms, vars_list):
            comps, unresolved = self.components_of_unresolved(doms, vars_list)
            if not unresolved:
                return True
            if len(comps) > 1 or len(comps[0]) != len(vars_list):
                for c in comps:
                    if not dfs(doms, c):
                        return False
                return True
            best = unresolved[0]
            best_size = doms[best].bit_count()
            best_deg = len(adj[best])
            for i in unresolved[1:]:
                sz = doms[i].bit_count()
                if sz < best_size or (sz == best_size and len(adj[i]) > best_deg):
                    best = i
                    best_size = sz
                    best_deg = len(adj[i])
            d = doms[best]
            for s in sat_order[best]:
                bit = 1 << s
                if not (d & bit):
                    continue
                dom2 = doms.copy()
                dom2[best] = bit
                queue = [(nb, best) for nb in adj[best]]
                if self.propagate(dom2, queue) and dfs(dom2, vars_list):
                    return True
            return False

        return dfs(dom, comp)

    def solve_opt(self):
        if self.full_impossible:
            self._sat_cache = { (1 << self.request_count) - 1: False }
            return None
        job = self.job
        n = self.n
        m = self.m
        locked = self.locked
        state_cost = []
        state_order = []
        min_cost = []
        for p in range(n):
            costs = [0] * (m[p] + 1)
            name = job.names[p]
            for a in range(m[p]):
                version = job.rels[p][a]["version"]
                changed = 1 if (name in locked and locked[name] != version) else 0
                lag = job.lag[p][a]
                tie_rank = a + 1
                costs[a] = (changed * job.w_changed + lag * job.w_lag +
                            job.w_size + tie_rank * job.weights[p])
            costs[m[p]] = 0
            state_cost.append(costs)
            order = sorted(range(m[p] + 1), key=lambda s, c=costs: c[s])
            state_order.append(order)
            size = 1 << (m[p] + 1)
            mc = [INF] * size
            for mask in range(1, size):
                bit = mask & -mask
                idx = bit.bit_length() - 1
                prev = mask ^ bit
                val = costs[idx]
                prev_val = mc[prev]
                mc[mask] = val if val < prev_val else prev_val
            min_cost.append(mc)

        sup = self.sup
        adj = self.adj
        propagate = self.propagate

        def opt_search(dom, vars_list, bound):
            fixed_cost = 0
            fixed_assign = []
            unresolved = []
            for i in vars_list:
                di = dom[i]
                if di == 0:
                    return None
                if di & (di - 1):
                    unresolved.append(i)
                else:
                    si = di.bit_length() - 1
                    fixed_cost += state_cost[i][si]
                    fixed_assign.append((i, si))
            if fixed_cost >= bound:
                return None
            if not unresolved:
                return (fixed_cost, fixed_assign)
            lb = fixed_cost
            for i in unresolved:
                lb += min_cost[i][dom[i]]
            if lb >= bound:
                return None
            comps, _ = self.components_of_unresolved(dom, unresolved)
            if len(comps) > 1 or len(comps[0]) != len(vars_list):
                total = fixed_cost
                assigns = list(fixed_assign)
                for c in comps:
                    avail = bound - total
                    if avail <= 0:
                        return None
                    res = opt_search(dom, c, avail)
                    if res is None:
                        return None
                    cost, assign = res
                    total += cost
                    assigns.extend(assign)
                return (total, assigns)
            best_var = unresolved[0]
            best_size = dom[best_var].bit_count()
            best_deg = len(adj[best_var])
            for i in unresolved[1:]:
                sz = dom[i].bit_count()
                if sz < best_size or (sz == best_size and len(adj[i]) > best_deg):
                    best_var = i
                    best_size = sz
                    best_deg = len(adj[i])
            best_cost = bound
            best_assign = None
            dvar = dom[best_var]
            for s in state_order[best_var]:
                bit = 1 << s
                if not (dvar & bit):
                    continue
                dom2 = dom.copy()
                dom2[best_var] = bit
                queue = [(nb, best_var) for nb in adj[best_var]]
                if not propagate(dom2, queue):
                    continue
                res = opt_search(dom2, vars_list, best_cost)
                if res is not None:
                    cost, assign = res
                    if cost < best_cost:
                        best_cost = cost
                        best_assign = assign
                        if best_cost == lb:
                            break
            if best_assign is None:
                return None
            return (best_cost, best_assign)

        dom = self.full_domain.copy()
        all_assign = []
        for comp in self.components:
            if not self.propagate_initial(dom, comp):
                self._sat_cache = { (1 << self.request_count) - 1: False }
                return None
            res = opt_search(dom, comp, INF)
            if res is None:
                self._sat_cache = { (1 << self.request_count) - 1: False }
                return None
            _, assign = res
            all_assign.extend(assign)
        assign_map = {i: s for i, s in all_assign}
        selected = {i: s for i, s in assign_map.items() if s < m[i]}
        roots = []
        requests = getattr(self, "original_requests", None)
        # roots come from install requests; stored via req_items is enough with names
        for op, p, _ in self.req_items:
            if op == "install" and p >= 0:
                roots.append(p)
        reachable = set(roots)
        stack = list(roots)
        while stack:
            p = stack.pop()
            s = assign_map.get(p)
            if s is None or s >= m[p]:
                continue
            for dep_name in job.rels[p][s].get("requires", {}):
                q = job.idmap.get(dep_name)
                if q is not None and q in selected and q not in reachable:
                    reachable.add(q)
                    stack.append(q)
        selected = {i: s for i, s in selected.items() if i in reachable}
        plan = {}
        changed = 0
        lag = 0
        for i in sorted(selected):
            s = selected[i]
            name = job.names[i]
            version = job.rels[i][s]["version"]
            plan[name] = version
            if name in locked and locked[name] != version:
                changed += 1
            lag += job.lag[i][s]
        return {"plan": plan, "score": [changed, lag, len(plan)]}

    def is_sat_mask(self, mask):
        cache = getattr(self, "_sat_cache", None)
        if cache is None:
            cache = {}
            self._sat_cache = cache
        if mask in cache:
            return cache[mask]
        job = self.job
        dom = self.base_domain.copy()
        x = mask
        ok = True
        while x:
            bit = x & -x
            idx = bit.bit_length() - 1
            x ^= bit
            op, p, rmask = self.req_items[idx]
            if op == "install":
                if p < 0:
                    ok = False
                    break
                dom[p] &= rmask
                if dom[p] == 0:
                    ok = False
                    break
            else:
                if p >= 0:
                    dom[p] &= ~rmask
                    if dom[p] == 0:
                        ok = False
                        break
        if ok:
            for comp in self.components:
                required = False
                for i in comp:
                    if not (dom[i] & self.absent_bit[i]):
                        required = True
                        break
                if required:
                    if not self.sat_component(dom, comp):
                        ok = False
                        break
        cache[mask] = ok
        return ok

    def find_core(self):
        r = self.request_count
        full = (1 << r) - 1
        core_mask = full
        for i in range(r):
            trial = core_mask & ~(1 << i)
            if not self.is_sat_mask(trial):
                core_mask = trial
        upper = core_mask.bit_count()
        for k in range(1, upper + 1):
            for combo in itertools.combinations(range(r), k):
                mask = 0
                for idx in combo:
                    mask |= 1 << idx
                if not self.is_sat_mask(mask):
                    return list(combo)
        return list(range(r))


def answer_query(job, query):
    model = QueryModel(job, query)
    result = model.solve_opt()
    if result is not None:
        return result
    return {"core": model.find_core()}


def main():
    data = json.load(sys.stdin)
    output = []
    job_cache = {}
    for item in data:
        # Jobs are independent; each has its own index object.
        index = item["index"]
        key = id(index)
        job = JobModel(index)
        output.append([answer_query(job, query) for query in item["queries"]])
    json.dump(output, sys.stdout)


if __name__ == "__main__":
    main()
