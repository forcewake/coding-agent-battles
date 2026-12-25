"""Dependency resolver behind the package manager's install command."""

import json
import operator
import sys
from collections import deque
from functools import lru_cache
from itertools import combinations

OPS = {
    "=": operator.eq, "!=": operator.ne, "<": operator.lt,
    "<=": operator.le, ">": operator.gt, ">=": operator.ge,
}
NO_REQ = object()


@lru_cache(maxsize=None)
def parse(version):
    return tuple(int(part) for part in version.split("."))


@lru_cache(maxsize=None)
def parse_range(spec):
    if spec == "*":
        return None
    result = []
    for option in spec.split(" || "):
        comps = []
        for comparator in option.split():
            text = comparator.lstrip("<>=!^*")
            comps.append((comparator[:-len(text)], parse(text)))
        result.append(tuple(comps))
    return tuple(result)


def matches_parsed(version, pr):
    if pr is None:
        return True
    for option in pr:
        ok = True
        for op, bound in option:
            if op == "^":
                if not (bound <= version < (bound[0] + 1, 0, 0)):
                    ok = False
                    break
            elif not OPS[op](version, bound):
                ok = False
                break
        if ok:
            return True
    return False


class Component:
    def __init__(self, index, names, requests, overrides, locked, req_indices):
        self.names = sorted(names)
        self.n = len(self.names)
        self.pos = {name: i for i, name in enumerate(self.names)}
        self.dead = False

        install_specs = {}
        forbid_specs = []
        for pos, r in enumerate(requests):
            if pos not in req_indices:
                continue
            name = r["name"]
            if r["op"] == "install":
                install_specs[name] = parse_range(overrides.get(name, r["range"]))
            else:
                forbid_specs.append(parse_range(r["range"]))

        self.values = []
        all_ranks = []
        for name in self.names:
            releases = sorted(index[name], key=lambda rel: parse(rel["version"]), reverse=True)
            lock_v = locked.get(name)
            vals, ranks = [], []
            for rank, rel in enumerate(releases, 1):
                vt = parse(rel["version"])
                if rel.get("yanked") and rel["version"] != lock_v:
                    continue
                if name in install_specs and not matches_parsed(vt, install_specs[name]):
                    continue
                if any(matches_parsed(vt, fs) for fs in forbid_specs):
                    continue
                vals.append(rel)
                ranks.append(rank)
            if name not in install_specs:
                vals.append(None)
                ranks.append(0)
            if not vals:
                self.dead = True
            self.values.append(vals)
            all_ranks.append(ranks)
        self.ranks = all_ranks

        self.reqs = []
        self.confs = []
        for i, name in enumerate(self.names):
            vr, cr = [], []
            for rel in self.values[i]:
                if rel is None:
                    vr.append({})
                    cr.append({})
                    continue
                req = {}
                bad = False
                for q, spec in rel.get("requires", {}).items():
                    if q not in self.pos:
                        bad = True
                        break
                    req[self.pos[q]] = parse_range(overrides.get(q, spec))
                if bad:
                    vr.append(None)
                    cr.append(None)
                    continue
                conf = {}
                for q, spec in rel.get("conflicts", {}).items():
                    if q in self.pos and q != name:
                        conf[self.pos[q]] = parse_range(spec)
                vr.append(req)
                cr.append(conf)
            keep = [j for j, r in enumerate(vr) if r is not None]
            if len(keep) != len(self.values[i]):
                self.values[i] = [self.values[i][j] for j in keep]
                self.ranks[i] = [self.ranks[i][j] for j in keep]
                vr = [vr[j] for j in keep]
                cr = [cr[j] for j in keep]
            if not self.values[i]:
                self.dead = True
            self.reqs.append(vr)
            self.confs.append(cr)

        if self.dead:
            self.compat = {}
            self.neighbors = [[] for _ in range(self.n)]
            self.costs = []
            return

        max_rank = max(len(v) for v in self.values)
        R = max_rank + 1
        w_rank = [R ** (self.n - 1 - i) for i in range(self.n)]
        W_size = R ** self.n
        W_lag = (self.n * 8 + 1) * W_size
        W_changed = (self.n + 1) * W_lag

        self.costs = []
        for i, name in enumerate(self.names):
            releases = sorted(index[name], key=lambda rel: parse(rel["version"]), reverse=True)
            newer_non_yanked = [parse(rel["version"]) for rel in releases if not rel.get("yanked")]
            lock_v = locked.get(name)
            row = []
            for rel, rank in zip(self.values[i], self.ranks[i]):
                if rel is None:
                    row.append(0)
                    continue
                v = parse(rel["version"])
                changed = int(lock_v is not None and lock_v != rel["version"])
                lag = sum(1 for nv in newer_non_yanked if nv > v)
                row.append(changed * W_changed + lag * W_lag + W_size + rank * w_rank[i])
            self.costs.append(row)

        domsize = [len(v) for v in self.values]
        vparsed = [[None if rel is None else parse(rel["version"]) for rel in vs]
                   for vs in self.values]
        self.compat = {}
        self.neighbors = [[] for _ in range(self.n)]
        for a in range(self.n):
            for b in range(a + 1, self.n):
                req_ab = [self.reqs[a][x].get(b, NO_REQ) for x in range(domsize[a])]
                req_ba = [self.reqs[b][y].get(a, NO_REQ) for y in range(domsize[b])]
                conf_ab = [self.confs[a][x].get(b, NO_REQ) for x in range(domsize[a])]
                conf_ba = [self.confs[b][y].get(a, NO_REQ) for y in range(domsize[b])]
                if (all(x is NO_REQ for x in req_ab) and all(x is NO_REQ for x in req_ba)
                        and all(x is NO_REQ for x in conf_ab) and all(x is NO_REQ for x in conf_ba)):
                    continue
                ab = []
                ba = [0] * domsize[b]
                for x in range(domsize[a]):
                    mask = 0
                    vx = vparsed[a][x]
                    for y in range(domsize[b]):
                        vy = vparsed[b][y]
                        ok = True
                        if req_ab[x] is not NO_REQ and (vy is None or not matches_parsed(vy, req_ab[x])):
                            ok = False
                        if ok and req_ba[y] is not NO_REQ and (vx is None or not matches_parsed(vx, req_ba[y])):
                            ok = False
                        if ok and conf_ab[x] is not NO_REQ and vy is not None and matches_parsed(vy, conf_ab[x]):
                            ok = False
                        if ok and conf_ba[y] is not NO_REQ and vx is not None and matches_parsed(vx, conf_ba[y]):
                            ok = False
                        if ok:
                            mask |= 1 << y
                            ba[y] |= 1 << x
                    ab.append(mask)
                self.compat[(a, b)] = ab
                self.compat[(b, a)] = ba
                self.neighbors[a].append(b)
                self.neighbors[b].append(a)

    def full_mask(self):
        return [(1 << len(v)) - 1 for v in self.values]

    def ac3(self, domains):
        queue = deque((a, b) for a, b in self.compat)
        compat = self.compat
        neighbors = self.neighbors
        while queue:
            a, b = queue.popleft()
            da, db = domains[a], domains[b]
            if not da or not db:
                return False
            allowed = compat[(a, b)]
            mask = 0
            x = da
            while x:
                bit = x & -x
                mask |= allowed[bit.bit_length() - 1]
                x ^= bit
            new = db & mask
            if new != db:
                if not new:
                    return False
                domains[b] = new
                for c in neighbors[b]:
                    if c != a:
                        queue.append((b, c))
        return True

    def solve(self, optimize=True):
        """Return (cost, chosen releases) or None if infeasible."""
        if self.dead:
            return None
        domains = self.full_mask()
        if not self.ac3(domains):
            return None
        n = self.n
        costs = self.costs
        compat = self.compat
        neighbors = self.neighbors
        assignment = [-1] * n
        limit = [None]
        result = [None]

        def rec(remaining, local_cost):
            if limit[0] is not None and local_cost >= limit[0]:
                return
            if remaining == 0:
                limit[0] = local_cost
                result[0] = [self.values[i][assignment[i]] for i in range(n)]
                return
            var = -1
            best_size = 100
            for i in range(n):
                if assignment[i] >= 0:
                    continue
                size = domains[i].bit_count()
                if size < best_size:
                    best_size = size
                    var = i
                    if size == 1:
                        break
            if var < 0:
                return
            if optimize and limit[0] is not None:
                lb = local_cost
                for i in range(n):
                    if assignment[i] >= 0:
                        continue
                    d, row = domains[i], costs[i]
                    m = None
                    x = d
                    while x:
                        bit = x & -x
                        c = row[bit.bit_length() - 1]
                        if m is None or c < m:
                            m = c
                        x ^= bit
                    lb += m
                if lb >= limit[0]:
                    return
            vals = sorted(
                (costs[var][j] if optimize else 0, j) for j in range(len(self.values[var]))
                if domains[var] >> j & 1
            )
            for cval, j in vals:
                if optimize and limit[0] is not None and local_cost + cval >= limit[0]:
                    break
                saved = domains[:]
                domains[var] = 1 << j
                assignment[var] = j
                ok = True
                for nb in neighbors[var]:
                    if assignment[nb] >= 0:
                        continue
                    new = domains[nb] & compat[(var, nb)][j]
                    if not new:
                        ok = False
                        break
                    domains[nb] = new
                if ok and self.ac3(domains):
                    rec(remaining - 1, local_cost + cval)
                domains[:] = saved
                assignment[var] = -1
                if not optimize and result[0] is not None:
                    return

        rec(n, 0)
        if result[0] is None:
            return None
        return (limit[0], result[0])

    def feasible(self):
        return self.solve(optimize=False) is not None


def build_components(index, requests):
    names = set(index)
    adj = {name: set() for name in names}
    for name, rels in index.items():
        for rel in rels:
            for q in rel.get("requires", {}):
                if q in names and q != name:
                    adj[name].add(q)
                    adj[q].add(name)
            for q in rel.get("conflicts", {}):
                if q in names and q != name:
                    adj[name].add(q)
                    adj[q].add(name)
    seen = set()
    groups = []
    for name in sorted(names):
        if name in seen:
            continue
        stack = [name]
        comp_names = set()
        seen.add(name)
        while stack:
            cur = stack.pop()
            comp_names.add(cur)
            for nb in adj[cur]:
                if nb not in seen:
                    seen.add(nb)
                    stack.append(nb)
        relevant = frozenset(i for i, r in enumerate(requests) if r["name"] in comp_names)
        groups.append((comp_names, relevant))
    return groups


def answer(index, query, groups):
    requests, overrides, locked = query["requests"], query["overrides"], query["locked"]
    missing = [i for i, r in enumerate(requests)
               if r["op"] == "install" and r["name"] not in index]
    if missing:
        return {"core": [min(missing)]}
    total_cost = 0
    plan = {}
    for comp_names, relevant in groups:
        comp = Component(index, comp_names, requests, overrides, locked, relevant)
        solved = comp.solve(optimize=True)
        if solved is None:
            rel = sorted(relevant)
            memo = {}
            for k in range(1, len(rel) + 1):
                found = None
                for comb in combinations(rel, k):
                    key = frozenset(comb)
                    if key not in memo:
                        c = Component(index, comp_names, requests, overrides, locked, key)
                        memo[key] = c.feasible()
                    if not memo[key]:
                        found = list(comb)
                        break
                if found is not None:
                    return {"core": found}
            return {"core": []}
        cost, chosen = solved
        total_cost += cost
        for name, rel in zip(comp.names, chosen):
            if rel is not None:
                plan[name] = rel["version"]
    changed = sum(locked.get(name, version) != version for name, version in plan.items())
    lag = sum(parse(rel["version"]) > parse(version)
              for name, version in plan.items() for rel in index[name])
    return {"plan": plan, "score": [changed, lag, len(plan)]}


def main():
    jobs = json.load(sys.stdin)
    out = []
    for job in jobs:
        index = job["index"]
        out.append([answer(index, query, build_components(index, query["requests"]))
                    for query in job["queries"]])
    json.dump(out, sys.stdout)


if __name__ == "__main__":
    main()
