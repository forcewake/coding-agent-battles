"""Exact dependency resolver and smallest-unsat-core explainer."""

import itertools
import json
import operator
import sys
from collections import deque

OPS = {
    '=': operator.eq, '!=': operator.ne, '<': operator.lt,
    '<=': operator.le, '>': operator.gt, '>=': operator.ge,
}


def parse(version):
    return tuple(int(part) for part in version.split('.'))


def parse_comparator(text):
    i = 0
    while i < len(text) and text[i] in '<>=!^':
        i += 1
    return text[:i], parse(text[i:])


def compile_spec(spec):
    if spec == '*':
        return None
    return [tuple(parse_comparator(c) for c in option.split())
            for option in spec.split(' || ')]


def holds(version, comp):
    op, bound = comp
    if op == '^':
        return bound <= version < (bound[0] + 1, 0, 0)
    return OPS[op](version, bound)


def bits(mask):
    while mask:
        low = mask & -mask
        yield low.bit_length() - 1
        mask ^= low


class Job:
    def __init__(self, index):
        self.names = sorted(index)
        self.idx = {name: i for i, name in enumerate(self.names)}
        self.count = len(self.names)
        self.versions = []
        self.strings = []
        self.yanked = []
        self.all_mask = []
        self.lag = []
        self.releases = []
        self.range_cache = {}
        for i, name in enumerate(self.names):
            by_ver = {r['version']: r for r in index[name]}
            ordered = sorted(by_ver, key=parse, reverse=True)
            self.strings.append(ordered)
            self.versions.append([parse(v) for v in ordered])
            self.releases.append([by_ver[v] for v in ordered])
            self.yanked.append([bool(by_ver[v].get('yanked')) for v in ordered])
            self.all_mask.append((1 << len(ordered)) - 1)
            self.lag.append([sum(1 for j in range(k) if not self.yanked[i][j])
                             for k in range(len(ordered))])
        self.adj = [set() for _ in range(self.count)]
        self.bad = [[{} for _ in range(len(self.versions[i]))] for i in range(self.count)]
        for i in range(self.count):
            for k, rel in enumerate(self.releases[i]):
                for target in list(rel['requires']) + list(rel['conflicts']):
                    j = self.idx.get(target)
                    if j is None or j == i:
                        continue
                    self.adj[i].add(j)
                    self.adj[j].add(i)
        for i in range(self.count):
            for k, rel in enumerate(self.releases[i]):
                for target, spec in rel['conflicts'].items():
                    j = self.idx.get(target)
                    if j is None or j == i:
                        continue
                    cmask = self.range_mask(j, spec)
                    self.bad[i][k][j] = self.bad[i][k].get(j, 0) | cmask
                    for s in bits(cmask):
                        self.bad[j][s][i] = self.bad[j][s].get(i, 0) | (1 << k)
        seen = [False] * self.count
        self.components = []
        self.comp_of = [0] * self.count
        for start in range(self.count):
            if seen[start]:
                continue
            ci = len(self.components)
            seen[start] = True
            comp = []
            queue = deque([start])
            while queue:
                u = queue.popleft()
                comp.append(u)
                self.comp_of[u] = ci
                for v in sorted(self.adj[u]):
                    if not seen[v]:
                        seen[v] = True
                        queue.append(v)
            self.components.append(sorted(comp))

    def range_mask(self, i, spec):
        key = (i, spec)
        cached = self.range_cache.get(key)
        if cached is not None:
            return cached
        parsed = compile_spec(spec)
        mask = 0
        for k, version in enumerate(self.versions[i]):
            if parsed is None or any(all(holds(version, c) for c in option)
                                     for option in parsed):
                mask |= 1 << k
        self.range_cache[key] = mask
        return mask

    def compile(self, query):
        overrides = query['overrides']
        locked = query['locked']
        base_rel = []
        req_valid = []
        req_masks = []
        for i, name in enumerate(self.names):
            lv = locked.get(name)
            mask = 0
            for k, vstr in enumerate(self.strings[i]):
                if not self.yanked[i][k] or (lv is not None and vstr == lv):
                    mask |= 1 << k
            base_rel.append(mask)
            req_valid.append(self.all_mask[i])
            req_masks.append([{} for _ in range(len(self.versions[i]))])
        for i in range(self.count):
            for k, rel in enumerate(self.releases[i]):
                for target, spec in rel['requires'].items():
                    effective = overrides.get(target, spec)
                    j = self.idx.get(target)
                    if j is None:
                        req_valid[i] &= ~(1 << k)
                        break
                    rmask = self.range_mask(j, effective)
                    if j == i and not (rmask >> k & 1):
                        req_valid[i] &= ~(1 << k)
                        break
                    req_masks[i][k][j] = rmask
        unary = []
        for req in query['requests']:
            i = self.idx.get(req['name'])
            if i is None:
                unary.append((None, req['op'], 0))
            elif req['op'] == 'install':
                unary.append((i, 'install',
                              self.range_mask(i, overrides.get(req['name'], req['range']))))
            else:
                unary.append((i, 'forbid',
                              self.all_mask[i] & ~self.range_mask(i, req['range'])))
        return base_rel, req_valid, req_masks, unary

    def component_data(self, comp, req_masks, locked):
        m = len(comp)
        local = {gi: a for a, gi in enumerate(comp)}
        nrel = [len(self.versions[gi]) for gi in comp]
        all_m = [self.all_mask[gi] for gi in comp]
        cost = [[None] * nrel[a] for a in range(m)]
        rank = [[None] * nrel[a] for a in range(m)]
        for a, gi in enumerate(comp):
            name = self.names[gi]
            lv = locked.get(name)
            for k in range(nrel[a]):
                cost[a][k] = (1 if lv is not None and self.strings[gi][k] != lv else 0,
                              self.lag[gi][k], 1)
                rank[a][k] = k + 1
        req_l = [[{} for _ in range(nrel[a])] for a in range(m)]
        has_req = [[set() for _ in range(nrel[a])] for a in range(m)]
        compat = [[{} for _ in range(nrel[a])] for a in range(m)]
        no_req_bits = [[0] * m for _ in range(m)]
        neighbors = [set() for _ in range(m)]
        arcs = []
        for a, gi in enumerate(comp):
            for k in range(nrel[a]):
                for gj, gmask in req_masks[gi][k].items():
                    b = local.get(gj)
                    if b is not None:
                        req_l[a][k][b] = gmask
                        has_req[a][k].add(b)
                for gj, gmask in self.bad[gi][k].items():
                    b = local.get(gj)
                    if b is not None:
                        req_l[a][k][b] = req_l[a][k].get(b, all_m[b]) & ~gmask
        for a in range(m):
            for b in range(m):
                if a == b:
                    continue
                connected = False
                for k in range(nrel[a]):
                    required = b in has_req[a][k]
                    rm = req_l[a][k].get(b, all_m[b])
                    bm = self.bad[comp[a]][k].get(comp[b], 0)
                    compat[a][k][b] = rm & ~bm
                    if required:
                        connected = True
                    else:
                        no_req_bits[a][b] |= 1 << k
                    if bm:
                        connected = True
                if connected:
                    neighbors[a].add(b)
                    neighbors[b].add(a)
                    arcs.append((a, b))
                    arcs.append((b, a))
        name_order = sorted(range(m), key=lambda a: self.names[comp[a]])
        return {
            'm': m, 'comp': comp, 'nrel': nrel, 'all_m': all_m,
            'cost': cost, 'rank': rank, 'compat': compat,
            'has_req': has_req, 'no_req_bits': no_req_bits,
            'neighbors': neighbors, 'arcs': arcs, 'name_order': name_order,
        }

    def solve_component(self, cd, dom_rel, dom_abs, optimize, best):
        m = cd['m']
        compat = cd['compat']
        has_req = cd['has_req']
        no_req_bits = cd['no_req_bits']
        neighbors = cd['neighbors']
        arcs = cd['arcs']
        cost = cd['cost']
        rank = cd['rank']
        name_order = cd['name_order']

        def propagate(dr, da):
            queue = deque(arcs)
            inq = set(arcs)
            while queue:
                a, b = queue.popleft()
                inq.discard((a, b))
                rel_a = dr[a]
                new_rel = 0
                for k in bits(rel_a):
                    if (compat[a][k][b] & dr[b]) or (b not in has_req[a][k] and da[b]):
                        new_rel |= 1 << k
                changed = False
                if new_rel != rel_a:
                    dr[a] = new_rel
                    changed = True
                if da[a] and not (da[b] or (dr[b] & no_req_bits[b][a])):
                    da[a] = False
                    changed = True
                if dr[a] == 0 and not da[a]:
                    return False
                if changed:
                    for c in neighbors[a]:
                        if (c, a) not in inq:
                            queue.append((c, a))
                            inq.add((c, a))
            return True

        def search(dr, da):
            if not propagate(dr, da):
                return False
            lb = [0, 0, 0]
            forced = [None] * m
            branch = -1
            branch_opts = None
            min_len = 99
            for a in range(m):
                opts = []
                if da[a]:
                    opts.append(((0, 0, 0), 0, None))
                for k in bits(dr[a]):
                    opts.append((cost[a][k], rank[a][k], k))
                if not opts:
                    return False
                if len(opts) == 1:
                    forced[a] = opts[0][2]
                    c = opts[0][0]
                    lb[0] += c[0]; lb[1] += c[1]; lb[2] += c[2]
                else:
                    mc = min(o[0] for o in opts)
                    lb[0] += mc[0]; lb[1] += mc[1]; lb[2] += mc[2]
                    if len(opts) < min_len:
                        min_len = len(opts)
                        branch = a
                        branch_opts = opts
            if branch == -1:
                if not optimize:
                    return True
                key = (tuple(lb), tuple(rank[a][forced[a]] if forced[a] is not None else 0
                                       for a in name_order))
                if best[0] is None or key < best[0][0]:
                    best[0] = (key, forced[:])
                return False
            if optimize and best[0] is not None and tuple(lb) > best[0][0][0]:
                return False
            branch_opts.sort(key=lambda o: (o[0], o[1]))
            for _c, _r, val in branch_opts:
                ndr = dr[:]
                nda = da[:]
                if val is None:
                    ndr[branch] = 0
                    nda[branch] = True
                else:
                    ndr[branch] = 1 << val
                    nda[branch] = False
                if search(ndr, nda) and not optimize:
                    return True
            return False

        return search(dom_rel[:], dom_abs[:])

    def query_answer(self, query):
        base_rel, req_valid, req_masks, unary = self.compile(query)
        locked = query['locked']
        comp_data = [self.component_data(comp, req_masks, locked)
                     for comp in self.components]
        start_rel = [base_rel[i] & req_valid[i] for i in range(self.count)]

        def comp_domains(ci, positions):
            comp = self.components[ci]
            dr = [start_rel[gi] for gi in comp]
            da = [True] * len(comp)
            local = {gi: a for a, gi in enumerate(comp)}
            for pos in positions:
                i, op, mask = unary[pos]
                if i is None:
                    if op == 'install':
                        return None
                    continue
                a = local.get(i)
                if a is None:
                    continue
                dr[a] &= mask
                if op == 'install':
                    da[a] = False
            for a in range(len(comp)):
                if dr[a] == 0 and not da[a]:
                    return None
            return dr, da

        def comp_plan(ci, positions):
            doms = comp_domains(ci, positions)
            if doms is None:
                return None
            cd = comp_data[ci]
            best = [None]
            self.solve_component(cd, doms[0], doms[1], True, best)
            if best[0] is None:
                return None
            chosen = best[0][1]
            comp = cd['comp']
            return {self.names[gi]: self.strings[gi][chosen[a]]
                    for a, gi in enumerate(comp) if chosen[a] is not None}

        def comp_sat(ci, positions):
            doms = comp_domains(ci, positions)
            if doms is None:
                return False
            return self.solve_component(comp_data[ci], doms[0], doms[1], False, [None])

        full = tuple(range(len(unary)))
        plan = {}
        for ci in range(len(self.components)):
            part = comp_plan(ci, full)
            if part is None:
                plan = None
                break
            plan.update(part)

        if plan is not None:
            changed = sum(1 for name, version in plan.items()
                          if name in locked and locked[name] != version)
            lag = sum(self.lag[self.idx[name]][self.strings[self.idx[name]].index(version)]
                      for name, version in plan.items())
            return {'plan': plan, 'score': [changed, lag, len(plan)]}

        best_core = None

        def offer(core):
            nonlocal best_core
            key = (len(core), tuple(core))
            if best_core is None or key < (len(best_core), tuple(best_core)):
                best_core = list(core)

        for pos, (i, op, _mask) in enumerate(unary):
            if i is None and op == 'install':
                offer((pos,))

        for ci in range(len(self.components)):
            positions = [pos for pos, (i, _op, _mask) in enumerate(unary)
                         if i is not None and self.comp_of[i] == ci]
            cache = {}

            def sat(sub):
                if sub not in cache:
                    cache[sub] = comp_sat(ci, sub)
                return cache[sub]

            if not sat(()):
                offer(())
                continue
            found = False
            for k in range(1, len(positions) + 1):
                for comb in itertools.combinations(positions, k):
                    if not sat(comb):
                        offer(comb)
                        found = True
                        break
                if found:
                    break

        return {'core': best_core if best_core is not None else list(full)}


def main():
    jobs = json.load(sys.stdin)
    out = []
    for job in jobs:
        solver = Job(job['index'])
        out.append([solver.query_answer(q) for q in job['queries']])
    json.dump(out, sys.stdout)


if __name__ == '__main__':
    main()
