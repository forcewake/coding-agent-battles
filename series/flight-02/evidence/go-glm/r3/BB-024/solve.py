"""Globally optimal dispatcher for the field teams."""
import json
import sys
from bisect import bisect_right


def enumerate_crew_routes(crew, jobs, travel, n):
    base = crew['base']
    start, end = crew['shift']
    skills = set(crew['skills'])
    eligible = [i for i in range(n) if set(jobs[i]['skills']) <= skills]
    results = {}

    def record(S, d, t, seq_ids, entries, ret):
        cur = results.setdefault(S, {})
        key = (d, t)
        prev = cur.get(key)
        if prev is None or seq_ids < prev[0]:
            cur[key] = (seq_ids, entries, ret)

    def dfs(site, now, S, seq_ids, entries, tsofar, depth):
        back = travel[site][base]
        if now + back <= end:
            record(S, now + back - start, tsofar + back, seq_ids, entries, now + back)
        if depth >= 5:
            return
        for i in eligible:
            if S >> i & 1:
                continue
            j = jobs[i]
            leg = travel[site][j['site']]
            arrive = now + leg
            best = None
            for lo, hi in j['windows']:
                s = arrive if arrive > lo else lo
                if s + j['duration'] <= hi and (best is None or s < best):
                    best = s
            if best is None:
                continue
            dfs(j['site'], best + j['duration'], S | (1 << i),
                seq_ids + (j['id'],), entries + ((j['id'], best),),
                tsofar + leg, depth + 1)

    dfs(base, start, 0, (), (), 0, 0)
    return results


def solve(req):
    travel = req['travel']
    jobs = req['jobs']
    crews = sorted(req['crews'], key=lambda c: c['id'])
    n = len(jobs)
    K = len(crews)
    FULL = (1 << n) - 1
    pop = [bin(i).count('1') for i in range(1 << n)]
    job_value = [j['value'] for j in jobs]
    job_pref = [j['preferred'] for j in jobs]

    prep = []
    all_duties = {0}
    for crew in crews:
        results = enumerate_crew_routes(crew, jobs, travel, n)
        cprep = {}
        cid = crew['id']
        for S, dmap in results.items():
            vS = 0
            chS = 0
            for i in range(n):
                if S >> i & 1:
                    vS += job_value[i]
                    p = job_pref[i]
                    if p is not None and p != cid:
                        chS += 1
            items = sorted(dmap)
            dlist = [d for (d, t) in items]
            pmin = []
            bt = None
            for (d, t) in items:
                if bt is None or t < bt:
                    bt = t
                pmin.append(bt)
            cprep[S] = (vS, chS, dlist, pmin, dmap)
            for (d, t) in items:
                all_duties.add(d)
        prep.append(cprep)

    def tmin_of(entry, D):
        dlist, pmin = entry[2], entry[3]
        if D is None:
            return pmin[-1]
        idx = bisect_right(dlist, D)
        return pmin[idx - 1] if idx > 0 else None

    def run_dp(D, ban=None):
        # G[k][mask]: best (neg value, neg count, changes, travel) using crews
        # k.. with jobs in mask already taken; crew duty <= D (None = no cap).
        G = [None] * (K + 1)
        G[K] = [(0, 0, 0, 0)] * (1 << n)
        for k in range(K - 1, -1, -1):
            nxt = G[k + 1]
            cur = list(nxt)  # idle option (S = 0)
            for S, entry in prep[k].items():
                if S == 0 or (ban is not None and S & ban):
                    continue
                tm = tmin_of(entry, D)
                if tm is None:
                    continue
                a0, a1, a2, a3 = -entry[0], -pop[S], entry[1], tm
                comp = FULL & ~S
                m = comp
                while True:
                    sub = nxt[m | S]
                    cand = (a0 + sub[0], a1 + sub[1], a2 + sub[2], a3 + sub[3])
                    if cand < cur[m]:
                        cur[m] = cand
                    if m == 0:
                        break
                    m = (m - 1) & comp
            G[k] = cur
        return G

    t3 = run_dp(None)[0][0][:3]

    duties = sorted(all_duties)
    lo, hi = 0, len(duties) - 1
    while lo < hi:
        mid = (lo + hi) // 2
        if run_dp(duties[mid])[0][0][:3] == t3:
            hi = mid
        else:
            lo = mid + 1
    Dstar = duties[lo]
    Gstar = run_dp(Dstar)
    target = Gstar[0][0]

    essential_idx = []
    for j in range(n):
        if run_dp(None, 1 << j)[0][0][:3] != t3:
            essential_idx.append(j)

    m = 0
    remaining = target
    routes_out = []
    for k in range(K):
        best = None
        for S, entry in prep[k].items():
            if S & m:
                continue
            tm = tmin_of(entry, Dstar)
            if tm is None:
                continue
            sub = Gstar[k + 1][m | S]
            if (-entry[0] + sub[0], -pop[S] + sub[1],
                    entry[1] + sub[2], tm + sub[3]) != remaining:
                continue
            for (d, t), route in entry[4].items():
                if d <= Dstar and t == tm and (best is None or route[0] < best[0]):
                    best = (route[0], route[1], route[2], S, sub)
        seq_ids, entries, ret, S, sub = best
        m |= S
        remaining = sub
        routes_out.append([crews[k]['id'], [[jid, st] for jid, st in entries], ret])

    unserved = sorted(jobs[i]['id'] for i in range(n) if not m >> i & 1)
    essential = sorted(jobs[i]['id'] for i in essential_idx)
    return {
        'score': [-target[0], -target[1], target[2], Dstar, target[3]],
        'routes': routes_out,
        'unserved': unserved,
        'essential': essential,
    }


json.dump([solve(r) for r in json.load(sys.stdin)], sys.stdout)
