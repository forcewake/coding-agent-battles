"""Dependency resolver behind the package manager's install command."""
import json
import sys
from itertools import combinations

_SPEC_CACHE = {}


def pv(s):
    x, y, z = s.split(".")
    return (int(x), int(y), int(z))


def parse_spec(spec):
    if spec == "*":
        return None
    alts = _SPEC_CACHE.get(spec)
    if alts is None:
        alts = []
        for opt in spec.split(" || "):
            comps = []
            for tok in opt.split(" "):
                head = tok[:2]
                if head in ("<=", ">=", "!="):
                    comps.append((head, pv(tok[2:])))
                else:
                    comps.append((tok[0], pv(tok[1:])))
            alts.append(comps)
        _SPEC_CACHE[spec] = alts
    return alts


def matches(vt, alts):
    if alts is None:
        return True
    for comps in alts:
        for op, b in comps:
            if op == "=":
                if vt != b:
                    break
            elif op == "!=":
                if vt == b:
                    break
            elif op == "<":
                if not vt < b:
                    break
            elif op == "<=":
                if not vt <= b:
                    break
            elif op == ">":
                if not vt > b:
                    break
            elif op == ">=":
                if not vt >= b:
                    break
            else:
                if not b <= vt < (b[0] + 1, 0, 0):
                    break
        else:
            return True
    return False


def solve(names, rels, rvt, yank, query, mask_cache):
    P = len(names)
    pid = {n: i for i, n in enumerate(names)}
    overrides = query["overrides"]
    locked = query["locked"]

    def mask_of(p, spec):
        key = (p, spec)
        m = mask_cache.get(key)
        if m is None:
            alts = parse_spec(spec)
            if alts is None:
                m = (1 << len(rels[p])) - 1
            else:
                m = 0
                for i in range(len(rels[p])):
                    if matches(rvt[p][i], alts):
                        m |= 1 << i
            mask_cache[key] = m
        return m

    full = [(1 << len(rels[p])) - 1 for p in range(P)]
    base = [0] * P
    changed_r = [()] * P
    lag_r = [()] * P
    reqs_rel = [()] * P
    xcl_rel = [()] * P
    order = [()] * P
    minc = [0] * P
    minl = [0] * P

    for p in range(P):
        k = len(rels[p])
        nm = names[p]
        lk = nm in locked
        lvt = pv(locked[nm]) if lk else None
        ch = []
        lg = []
        ahead = 0
        for i in range(k):
            ch.append(1 if (lk and rvt[p][i] != lvt) else 0)
            lg.append(ahead)
            if not yank[p][i]:
                ahead += 1
        reqs = []
        xcls = []
        for i in range(k):
            r = rels[p][i]
            rl = []
            usable = True
            for qn, spec in r["requires"].items():
                q = pid.get(qn)
                if q is None:
                    usable = False
                    break
                rl.append((q, mask_of(q, overrides.get(qn, spec))))
            if not usable:
                reqs.append(None)
                xcls.append(None)
                continue
            xl = []
            for qn, spec in r["conflicts"].items():
                q = pid.get(qn)
                if q is None or q == p:
                    continue
                xl.append((q, mask_of(q, spec)))
            reqs.append(rl)
            xcls.append(xl)
            if not yank[p][i] or (lk and rvt[p][i] == lvt):
                base[p] |= 1 << i
        changed_r[p] = ch
        lag_r[p] = lg
        reqs_rel[p] = reqs
        xcl_rel[p] = xcls
        order[p] = sorted(range(k), key=lambda i: (ch[i], lg[i]))
        bs = [i for i in range(k) if (base[p] >> i) & 1]
        minc[p] = min((ch[i] for i in bs), default=0)
        minl[p] = min((lg[i] for i in bs), default=0)

    parent = list(range(P))

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for p in range(P):
        for i in range(len(rels[p])):
            if not (base[p] >> i) & 1:
                continue
            for q, _m in reqs_rel[p][i]:
                if q != p:
                    a, b = find(p), find(q)
                    if a != b:
                        parent[a] = b
            for q, _m in xcl_rel[p][i]:
                a, b = find(p), find(q)
                if a != b:
                    parent[a] = b

    unknown = []
    comp_reqs = {}
    for pos, req in enumerate(query["requests"]):
        nm = req["name"]
        p = pid.get(nm)
        if req["op"] == "install":
            if p is None:
                unknown.append([pos])
                continue
            comp_reqs.setdefault(find(p), []).append(
                (pos, 1, p, mask_of(p, overrides.get(nm, req["range"]))))
        else:
            if p is None:
                continue
            comp_reqs.setdefault(find(p), []).append(
                (pos, 0, p, mask_of(p, req["range"])))

    comp_pkgs = {root: [p for p in range(P) if find(p) == root]
                 for root in comp_reqs}

    def plan_better(a, b):
        for nm in sorted(set(a) | set(b)):
            if nm not in a:
                return True
            if nm not in b:
                return False
            if a[nm] != b[nm]:
                return pv(a[nm]) > pv(b[nm])
        return False

    def comp_search(pkgs, rq, first_only):
        fb = {}
        cmi = {}
        for _pos, kind, p, m in rq:
            if kind:
                cmi[p] = cmi.get(p, full[p]) & m
            else:
                fb[p] = fb.get(p, 0) | m
        forced0 = list(dict.fromkeys(p for _pos, kind, p, _m in rq if kind))
        cand0 = {p: base[p] & ~fb.get(p, 0) for p in pkgs}
        best = [None]

        def dfs(assign, cmask, xmask, forced, frontier, ch, lg, sz):
            while frontier:
                p = frontier.pop()
                m = cand0[p] & cmask.get(p, full[p]) & ~xmask.get(p, 0)
                a = assign.get(p, -1)
                if a >= 0:
                    if not (m >> a) & 1:
                        return False
                elif p in forced and m == 0:
                    return False
            if not first_only and best[0] is not None:
                b = best[0]
                lbc = ch
                lbl = lg
                lbs = sz
                for q in pkgs:
                    if q in forced and q not in assign:
                        lbc += minc[q]
                        lbl += minl[q]
                        lbs += 1
                if (lbc, lbl, lbs) > (b[0], b[1], b[2]):
                    return False
            target = -1
            for q in pkgs:
                if q in forced and q not in assign:
                    target = q
                    break
            if target < 0:
                plan = {names[q]: rels[q][a]["version"]
                        for q, a in assign.items()}
                if first_only:
                    best[0] = (ch, lg, sz, plan)
                    return True
                b = best[0]
                cur = (ch, lg, sz)
                if (b is None or cur < (b[0], b[1], b[2])
                        or (cur == (b[0], b[1], b[2])
                            and plan_better(plan, b[3]))):
                    best[0] = (ch, lg, sz, plan)
                return False
            cand = (cand0[target] & cmask.get(target, full[target])
                    & ~xmask.get(target, 0))
            for r in order[target]:
                if not (cand >> r) & 1:
                    continue
                rl = reqs_rel[target][r]
                ok = True
                for q, m in rl:
                    if q == target and not (m >> r) & 1:
                        ok = False
                        break
                if not ok:
                    continue
                xl = xcl_rel[target][r]
                nassign = dict(assign)
                nassign[target] = r
                ncm = dict(cmask)
                nxm = dict(xmask)
                nforced = set(forced)
                nfr = []
                for q, m in rl:
                    if q == target:
                        continue
                    ncm[q] = ncm.get(q, full[q]) & m
                    nforced.add(q)
                    nfr.append(q)
                for q, m in xl:
                    if q == target:
                        continue
                    nxm[q] = nxm.get(q, 0) | m
                    nfr.append(q)
                if dfs(nassign, ncm, nxm, nforced, nfr,
                       ch + changed_r[target][r], lg + lag_r[target][r],
                       sz + 1):
                    return True
            return False

        dfs({}, {p: cmi[p] for p in cmi}, {}, set(forced0),
            list(forced0), 0, 0, 0)
        return best[0]

    def comp_core(pkgs, rq):
        n = len(rq)
        for k in range(1, n + 1):
            for comb in combinations(range(n), k):
                if not any(rq[i][1] for i in comb):
                    continue
                sub = [rq[i] for i in comb]
                if comp_search(pkgs, sub, True) is None:
                    return [rq[i][0] for i in comb]
        return None

    unsat = []
    sat = []
    for root, rq in comp_reqs.items():
        if not any(kind for _pos, kind, _p, _m in rq):
            continue
        pkgs = comp_pkgs[root]
        if comp_search(pkgs, rq, True) is None:
            unsat.append((pkgs, rq))
        else:
            sat.append((pkgs, rq))

    if not unsat and not unknown:
        plan = {}
        tc = tl = ts = 0
        for pkgs, rq in sat:
            c, l, s, pl = comp_search(pkgs, rq, False)
            plan.update(pl)
            tc += c
            tl += l
            ts += s
        return {"plan": plan, "score": [tc, tl, ts]}

    cand = [list(x) for x in unknown]
    for pkgs, rq in unsat:
        cand.append(comp_core(pkgs, rq))
    return {"core": min(cand, key=lambda x: (len(x), x))}


def main():
    jobs = json.load(sys.stdin)
    out = []
    for job in jobs:
        index = job["index"]
        names = sorted(index)
        rels = []
        rvt = []
        yank = []
        for n in names:
            rs = sorted(index[n], key=lambda r: pv(r["version"]), reverse=True)
            rels.append(rs)
            rvt.append([pv(r["version"]) for r in rs])
            yank.append([bool(r.get("yanked")) for r in rs])
        cache = {}
        out.append([solve(names, rels, rvt, yank, q, cache)
                    for q in job["queries"]])
    json.dump(out, sys.stdout)


if __name__ == "__main__":
    main()
