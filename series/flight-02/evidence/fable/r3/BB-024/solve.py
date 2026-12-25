"""Exact dispatcher: enumerate every feasible crew route, then combine crews by subset DP."""
import json
import sys


def simulate(crew, seq, jobs_by_id, travel):
    """Replay a route; return (visits, return_time, travel_total)."""
    start = crew['shift'][0]
    base = crew['base']
    now, site, dist = start, base, 0
    visits = []
    for jid in seq:
        job = jobs_by_id[jid]
        leg = travel[site][job['site']]
        arrive = now + leg
        dur = job['duration']
        best = None
        for lo, hi in job['windows']:
            s = arrive if arrive > lo else lo
            if s + dur <= hi and (best is None or s < best):
                best = s
        visits.append([jid, best])
        now, site = best + dur, job['site']
        dist += leg
    if seq:
        back = travel[site][base]
        now += back
        dist += back
    return visits, now, dist


def crew_routes(crew, jobs, travel, size):
    """All feasible routes of one crew: mask -> [(duty, travel, sequence)]."""
    cid = crew['id']
    base = crew['base']
    start, end = crew['shift']
    skills = set(crew['skills'])
    n = len(jobs)
    info = [(1 << j, jobs[j]['site'], jobs[j]['duration'], jobs[j]['windows'], jobs[j]['id'])
            for j in range(n) if set(jobs[j]['skills']) <= skills]
    flag = [1 if (job['preferred'] is not None and job['preferred'] != cid) else 0 for job in jobs]
    reass = [0] * size
    for m in range(1, size):
        low = m & -m
        reass[m] = reass[m ^ low] + flag[low.bit_length() - 1]
    routes = {0: [(0, 0, ())]}

    def dfs(site, time, mask, seq, trav):
        row = travel[site]
        deeper = len(seq) < 4
        for bit, jsite, dur, wins, jid in info:
            if mask & bit:
                continue
            leg = row[jsite]
            arrive = time + leg
            best = None
            for lo, hi in wins:
                s = arrive if arrive > lo else lo
                if s + dur <= hi and (best is None or s < best):
                    best = s
            if best is None:
                continue
            fin = best + dur
            if fin > end:
                continue
            nmask = mask | bit
            nseq = seq + (jid,)
            ntrav = trav + leg
            back = travel[jsite][base]
            if fin + back <= end:
                item = (fin + back - start, ntrav + back, nseq)
                lst = routes.get(nmask)
                if lst is None:
                    routes[nmask] = [item]
                else:
                    lst.append(item)
            if deeper:
                dfs(jsite, fin, nmask, nseq, ntrav)

    dfs(base, start, 0, (), 0)
    mind = {m: min(r[0] for r in lst) for m, lst in routes.items()}
    return reass, routes, mind


def dispatch(req):
    travel = req['travel']
    crews = sorted(req['crews'], key=lambda c: c['id'])
    jobs = req['jobs']
    n = len(jobs)
    size = 1 << n
    val = [0] * size
    cnt = [0] * size
    for m in range(1, size):
        low = m & -m
        rest = m ^ low
        val[m] = val[rest] + jobs[low.bit_length() - 1]['value']
        cnt[m] = cnt[rest] + 1

    per = [crew_routes(crew, jobs, travel, size) for crew in crews]

    # Pass 1: per served set, the lexicographic minimum of (reassignments, max duty).
    cur = [None] * size
    cur[0] = (0, 0)
    for reass, _routes, mind in per:
        new = [None] * size
        for u in range(size):
            best = None
            m = u
            while True:
                d = mind.get(m)
                if d is not None:
                    p = cur[u ^ m]
                    if p is not None:
                        cand = (p[0] + reass[m], p[1] if p[1] > d else d)
                        if best is None or cand < best:
                            best = cand
                if m == 0:
                    break
                m = (m - 1) & u
            new[u] = best
        cur = new

    bestkey = None
    for u in range(size):
        p = cur[u]
        if p is not None:
            key = (-val[u], -cnt[u], p[0], p[1])
            if bestkey is None or key < bestkey:
                bestkey = key
    top = bestkey[:3]
    cap = bestkey[3]
    ess = size - 1
    for u in range(size):
        p = cur[u]
        if p is not None and (-val[u], -cnt[u], p[0]) == top:
            ess &= u

    # Pass 2: with the duty cap fixed, minimise (reassignments, travel, sequences).
    cur = [None] * size
    cur[0] = (0, 0, ())
    for reass, routes, _mind in per:
        bt = {}
        for m, lst in routes.items():
            b = None
            for d, t, s in lst:
                if d <= cap:
                    c = (t, s)
                    if b is None or c < b:
                        b = c
            if b is not None:
                bt[m] = b
        new = [None] * size
        for u in range(size):
            best = None
            m = u
            while True:
                b = bt.get(m)
                if b is not None:
                    p = cur[u ^ m]
                    if p is not None:
                        cand = (p[0] + reass[m], p[1] + b[0], p[2] + (b[1],))
                        if best is None or cand < best:
                            best = cand
                if m == 0:
                    break
                m = (m - 1) & u
            new[u] = best
        cur = new

    choice = None
    for u in range(size):
        p = cur[u]
        if p is not None and (-val[u], -cnt[u], p[0]) == top:
            c = (p[1], p[2])
            if choice is None or c < choice:
                choice = c
    seqs = choice[1]

    jobs_by_id = {job['id']: job for job in jobs}
    out_routes = []
    served = set()
    peak = dist = 0
    for crew, seq in zip(crews, seqs):
        visits, back, d = simulate(crew, seq, jobs_by_id, travel)
        out_routes.append([crew['id'], visits, back])
        served.update(seq)
        peak = max(peak, back - crew['shift'][0])
        dist += d
    return dict(
        score=[-top[0], -top[1], top[2], peak, dist],
        routes=out_routes,
        unserved=sorted(job['id'] for job in jobs if job['id'] not in served),
        essential=sorted(jobs[j]['id'] for j in range(n) if ess >> j & 1),
    )


json.dump([dispatch(r) for r in json.load(sys.stdin)], sys.stdout)
