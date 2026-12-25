"""Dependency resolver behind the package manager's install command."""

import json
import sys
from itertools import combinations


def parse_version(text):
    return tuple(int(part) for part in text.split("."))


def parse_spec(text):
    if text == "*":
        return None
    options = []
    for alt in text.split(" || "):
        comps = []
        for item in alt.split():
            bound = item.lstrip("<>=!^")
            op = item[: len(item) - len(bound)]
            comps.append((op, parse_version(bound)))
        options.append(comps)
    return options


def match(ver, spec):
    if spec is None:
        return True
    for comps in spec:
        good = True
        for op, b in comps:
            if op == "=":
                if not ver == b:
                    good = False
            elif op == "!=":
                if not ver != b:
                    good = False
            elif op == "<":
                if not ver < b:
                    good = False
            elif op == "<=":
                if not ver <= b:
                    good = False
            elif op == ">":
                if not ver > b:
                    good = False
            elif op == ">=":
                if not ver >= b:
                    good = False
            elif op == "^":
                if not (b <= ver < (b[0] + 1, 0, 0)):
                    good = False
            if not good:
                break
        if good:
            return True
    return False


class Job:
    def __init__(self, index):
        self.names = sorted(index)
        self.in_index = set(self.names)
        maxcomp = 0
        for name in self.names:
            for rel in index[name]:
                for part in parse_version(rel["version"]):
                    if part > maxcomp:
                        maxcomp = part
        self.S = maxcomp + 2
        self.MAXVER = (self.S - 1) * (self.S * self.S + self.S + 1)
        self.B = self.MAXVER + 1
        self.rank = {n: i for i, n in enumerate(self.names)}
        self.n_names = len(self.names)
        self.weights = {n: self.B ** (self.n_names - 1 - self.rank[n])
                        for n in self.names}
        self.raw = {}
        self.lag = {}
        for name in self.names:
            parsed = []
            for rel in index[name]:
                ver = parse_version(rel["version"])
                parsed.append({
                    "vstr": rel["version"],
                    "ver": ver,
                    "enc": ver[0] * self.S * self.S + ver[1] * self.S + ver[2],
                    "req": [(dep, parse_spec(spec))
                            for dep, spec in rel.get("requires", {}).items()],
                    "con": [(dep, parse_spec(spec))
                            for dep, spec in rel.get("conflicts", {}).items()],
                    "yank": bool(rel.get("yanked")),
                })
            self.raw[name] = parsed
            lagrow = []
            for rel in parsed:
                lagrow.append(sum(1 for other in parsed
                                  if not other["yank"] and other["ver"] > rel["ver"]))
            self.lag[name] = lagrow


def tree_dp(job, cand, comp, roots, cost_of):
    """Solve a rooted tree/chain component exactly. Returns 'BAIL', None or (key, plan)."""
    roots = set(roots)
    region = set(roots)
    stack = list(roots)
    while stack:
        n = stack.pop()
        for rel in cand[n]:
            for dep, _ in rel["req"]:
                if dep in job.in_index and dep not in region:
                    region.add(dep)
                    stack.append(dep)
    for n in region:
        for rel in cand[n]:
            if rel["con"]:
                return "BAIL"
    children = {n: [] for n in region}
    indeg = {n: 0 for n in region}
    for n in region:
        s = set()
        for rel in cand[n]:
            for dep, _ in rel["req"]:
                if dep != n:
                    s.add(dep)
        children[n] = sorted(s)
        for c in s:
            indeg[c] += 1
    if any(indeg[n] > 1 for n in region):
        return "BAIL"
    q = sorted(n for n in region if indeg[n] == 0)
    order = []
    while q:
        n = q.pop()
        order.append(n)
        for c in children[n]:
            indeg[c] -= 1
            if indeg[c] == 0:
                q.append(c)
    if len(order) != len(region):
        return "BAIL"
    rootset = set(roots)
    clos_cache = {}

    def clos(n):
        if n in clos_cache:
            return clos_cache[n]
        s = set()
        for c in children[n]:
            s |= clos(c)
            if c in rootset:
                s.add(c)
        clos_cache[n] = s
        return s

    for n in region:
        clos(n)
    dp = {}
    pick = {}
    for n in reversed(order):
        drow = []
        prow = []
        for j, rel in enumerate(cand[n]):
            ok = True
            k = cost_of(n, j, rel)
            subs = {}
            needed = set(clos_cache[n])
            for dep, spec in rel["req"]:
                if dep == n:
                    if not match(rel["ver"], spec):
                        ok = False
                        break
                    continue
                best = None
                bestj = None
                for j2, rel2 in enumerate(cand[dep]):
                    if match(rel2["ver"], spec):
                        k2 = dp[dep][j2]
                        if k2 is not None and (best is None or k2 < best):
                            best = k2
                            bestj = j2
                if best is None:
                    ok = False
                    break
                k = (k[0] + best[0], k[1] + best[1],
                     k[2] + best[2], k[3] + best[3])
                subs[dep] = bestj
                for rr in clos_cache[dep]:
                    needed.discard(rr)
                if dep in rootset:
                    needed.discard(dep)
            if ok and needed:
                ok = False
            drow.append(k if ok else None)
            prow.append(subs if ok else None)
        dp[n] = drow
        pick[n] = prow
    cfull = {r: set(clos_cache[r]) | {r} for r in rootset}
    entries = sorted(r for r in rootset
                     if not any(r in cfull[r2] for r2 in rootset if r2 != r))
    total = (0, 0, 0, 0)
    plan = {}
    for r in entries:
        best = None
        bestj = None
        for j, k in enumerate(dp[r]):
            if k is not None and (best is None or k < best):
                best = k
                bestj = j
        if best is None:
            return None
        total = (total[0] + best[0], total[1] + best[1],
                 total[2] + best[2], total[3] + best[3])
        stack = [(r, bestj)]
        while stack:
            n, j = stack.pop()
            if n in plan:
                continue
            plan[n] = cand[n][j]["vstr"]
            for dep, j2 in pick[n][j].items():
                stack.append((dep, j2))
    return total, plan


def backtrack(job, cand, comp, roots, cost_of):
    """General exact solver with MRV ordering and forward checking."""
    required = set(roots)
    chosen = {}
    cons = {}
    pend = {}
    best = [None, None]

    def domain(n):
        out = []
        for j, rel in enumerate(cand[n]):
            ok = True
            for s in cons.get(n, ()):
                if not match(rel["ver"], s):
                    ok = False
                    break
            if not ok:
                continue
            for s in pend.get(n, ()):
                if match(rel["ver"], s):
                    ok = False
                    break
            if not ok:
                continue
            for dep, spec in rel["req"]:
                if dep == n:
                    if not match(rel["ver"], spec):
                        ok = False
                        break
                elif dep in chosen:
                    if not match(cand[dep][chosen[dep]]["ver"], spec):
                        ok = False
                        break
            if not ok:
                continue
            for other, spec in rel["con"]:
                if other == n or other not in job.in_index:
                    continue
                if other in chosen and match(cand[other][chosen[other]]["ver"], spec):
                    ok = False
                    break
            if ok:
                out.append(j)
        return out

    def rec(partial):
        und = [n for n in required if n not in chosen]
        if not und:
            if best[0] is None or partial < best[0]:
                best[0] = partial
                best[1] = dict(chosen)
            return
        und.sort(key=lambda n: (len(domain(n)), n))
        n = und[0]
        for j in domain(n):
            rel = cand[n][j]
            chosen[n] = j
            added_req = []
            for dep, spec in rel["req"]:
                if dep == n or dep in chosen:
                    continue
                was = dep in required
                required.add(dep)
                cons.setdefault(dep, []).append(spec)
                added_req.append((dep, was))
            added_pend = []
            for other, spec in rel["con"]:
                if other == n or other not in job.in_index:
                    continue
                if other in chosen:
                    continue
                pend.setdefault(other, []).append(spec)
                added_pend.append(other)
            fail = False
            for dep, was in added_req:
                if not domain(dep):
                    fail = True
                    break
            if not fail:
                for d2 in required:
                    if d2 not in chosen and not domain(d2):
                        fail = True
                        break
            if not fail:
                cost = cost_of(n, j, rel)
                k2 = (partial[0] + cost[0], partial[1] + cost[1],
                      partial[2] + cost[2], partial[3] + cost[3])
                b = best[0]
                if b is None or k2[:3] < b[:3] or (k2[:3] == b[:3] and k2[3] < b[3]):
                    rec(k2)
            del chosen[n]
            for dep, was in added_req:
                cons[dep].pop()
                if not was:
                    required.discard(dep)
            for other in added_pend:
                pend[other].pop()

    rec((0, 0, 0, 0))
    if best[0] is None:
        return None
    plan = {n: cand[n][j]["vstr"] for n, j in best[1].items()}
    return best[0], plan


def solve_comp(job, cand, comp, roots, cost_of):
    res = tree_dp(job, cand, comp, roots, cost_of)
    if res != "BAIL":
        return res
    return backtrack(job, cand, comp, roots, cost_of)


def run_query(job, query):
    requests = query["requests"]
    overrides = query["overrides"]
    locked = query["locked"]
    ov = {name: parse_spec(spec) for name, spec in overrides.items()}
    reqs = []
    for r in requests:
        if r["op"] == "install":
            spec = overrides.get(r["name"], r["range"])
            reqs.append(("I", r["name"], parse_spec(spec)))
        else:
            reqs.append(("F", r["name"], parse_spec(r["range"])))
    qrels = {}
    for name in job.names:
        row = []
        for rel in job.raw[name]:
            row.append({
                "vstr": rel["vstr"],
                "ver": rel["ver"],
                "enc": rel["enc"],
                "req": [(dep, ov.get(dep, spec)) for dep, spec in rel["req"]],
                "con": rel["con"],
                "yank": rel["yank"],
            })
        qrels[name] = row
    n_reqs = len(reqs)
    rel_fmask = {name: [0] * len(row) for name, row in qrels.items()}
    rel_imask = {name: [0] * len(row) for name, row in qrels.items()}
    inst_by_name = {}
    for i, (op, name, spec) in enumerate(reqs):
        bit = 1 << i
        if name not in qrels:
            continue
        for j, rel in enumerate(qrels[name]):
            if match(rel["ver"], spec):
                if op == "F":
                    rel_fmask[name][j] |= bit
                else:
                    rel_imask[name][j] |= bit
                    inst_by_name[name] = inst_by_name.get(name, 0) | bit

    def cost_of(name, j, rel):
        c = 1 if name in locked and locked[name] != rel["vstr"] else 0
        t = (job.MAXVER - rel["enc"]) * job.weights[name]
        return (c, job.lag[name][j], 1, t)

    def solve(mask):
        cand = {}
        for name in job.names:
            ii = mask & inst_by_name.get(name, 0)
            lst = []
            for j, rel in enumerate(qrels[name]):
                if rel["yank"] and locked.get(name) != rel["vstr"]:
                    continue
                if rel_fmask[name][j] & mask:
                    continue
                if ii and (rel_imask[name][j] & ii) != ii:
                    continue
                lst.append(rel)
            cand[name] = lst
        roots = []
        for i, (op, name, spec) in enumerate(reqs):
            if mask >> i & 1 and op == "I" and name not in roots:
                roots.append(name)
        for r in roots:
            if r not in job.in_index or not cand[r]:
                return False, None, None
        changed = True
        while changed:
            changed = False
            for name in job.names:
                new = []
                for rel in cand[name]:
                    ok = True
                    for dep, spec in rel["req"]:
                        if dep == name:
                            if not match(rel["ver"], spec):
                                ok = False
                                break
                            continue
                        if dep not in job.in_index:
                            ok = False
                            break
                        hit = False
                        for rel2 in cand[dep]:
                            if match(rel2["ver"], spec):
                                hit = True
                                break
                        if not hit:
                            ok = False
                            break
                    if ok:
                        new.append(rel)
                    else:
                        changed = True
                cand[name] = new
        for r in roots:
            if not cand[r]:
                return False, None, None
        adj = {n: set() for n in job.names}
        for name in job.names:
            for rel in cand[name]:
                for dep, _ in rel["req"]:
                    if dep in job.in_index and dep != name:
                        adj[name].add(dep)
                        adj[dep].add(name)
                for dep, _ in rel["con"]:
                    if dep in job.in_index and dep != name:
                        adj[name].add(dep)
                        adj[dep].add(name)
        total = (0, 0, 0, 0)
        plan = {}
        visited = set()
        for start in job.names:
            if start in visited:
                continue
            comp = set()
            stack = [start]
            while stack:
                n = stack.pop()
                if n in comp:
                    continue
                comp.add(n)
                for m in adj[n]:
                    if m not in comp:
                        stack.append(m)
            visited |= comp
            comp_roots = [r for r in roots if r in comp]
            if not comp_roots:
                continue
            res = solve_comp(job, cand, comp, set(comp_roots), cost_of)
            if res is None:
                return False, None, None
            key, pplan = res
            total = (total[0] + key[0], total[1] + key[1],
                     total[2] + key[2], total[3] + key[3])
            plan.update(pplan)
        return True, plan, [total[0], total[1], total[2]]

    ok, plan, score = solve((1 << n_reqs) - 1)
    if ok:
        return {"plan": plan, "score": score}
    cur = (1 << n_reqs) - 1
    changed = True
    while changed:
        changed = False
        for i in range(n_reqs):
            if cur >> i & 1:
                m = cur & ~(1 << i)
                okm, _, _ = solve(m)
                if not okm:
                    cur = m
                    changed = True
    upper = bin(cur).count("1")
    for k in range(1, upper + 1):
        for comb in combinations(range(n_reqs), k):
            m = 0
            for i in comb:
                m |= 1 << i
            okm, _, _ = solve(m)
            if not okm:
                return {"core": list(comb)}
    return {"core": list(range(n_reqs))}


def main():
    jobs = json.load(sys.stdin)
    out = []
    for job in jobs:
        j = Job(job["index"])
        out.append([run_query(j, query) for query in job["queries"]])
    json.dump(out, sys.stdout)


if __name__ == "__main__":
    main()
