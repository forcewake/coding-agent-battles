"""Exact dispatcher: enumerate per-crew routes, then DP over job subsets."""
import json
import sys


def earliest_start(arrival, duration, windows):
    best = None
    for lo, hi in windows:
        t = arrival if arrival > lo else lo
        if t + duration <= hi and (best is None or t < best):
            best = t
    return best


def crew_routes(crew, jobs, travel):
    """Best route per job-bitmask for one crew: (duty, distance, seq, visits, return)."""
    start, end = crew['shift']
    base = crew['base']
    skills = set(crew['skills'])
    eligible = [i for i, j in enumerate(jobs)
                if set(j['skills']) <= skills and j['windows']]
    best = {0: (0, 0, (), (), start)}

    def consider(mask, duty, distance, seq, visits, ret):
        cand = (duty, distance, seq, visits, ret)
        cur = best.get(mask)
        if cur is None or cand[:3] < cur[:3]:
            best[mask] = cand

    def dfs(mask, now, site, distance, visits):
        if mask:
            leg = travel[site][base]
            ret = now + leg
            if ret <= end:
                consider(mask, ret - start, distance + leg,
                         tuple(v[0] for v in visits), visits, ret)
        if mask.bit_count() >= 5:
            return
        for i in eligible:
            if mask & (1 << i):
                continue
            job = jobs[i]
            leg = travel[site][job['site']]
            t = earliest_start(now + leg, job['duration'], job['windows'])
            if t is None:
                continue
            dfs(mask | (1 << i), t + job['duration'], job['site'],
                distance + leg, visits + ((job['id'], t),))

    dfs(0, start, base, 0, ())
    return best


def dispatch(req):
    jobs = req['jobs']
    travel = req['travel']
    crews = sorted(req['crews'], key=lambda c: c['id'])
    n = len(jobs)
    full = (1 << n) - 1
    values = [j['value'] for j in jobs]
    preferred = [j['preferred'] for j in jobs]
    jid = [j['id'] for j in jobs]

    mask_value = [0] * (1 << n)
    mask_count = [0] * (1 << n)
    for mask in range(1, 1 << n):
        low = mask & -mask
        i = low.bit_length() - 1
        prev = mask ^ low
        mask_value[mask] = mask_value[prev] + values[i]
        mask_count[mask] = mask_count[prev] + 1

    # DP state: mask -> (reassign, max_duty, distance, seqs, chosen_masks)
    dp = {0: (0, 0, 0, (), ())}
    route_tables = []
    for crew in crews:
        routes = crew_routes(crew, jobs, travel)
        route_tables.append(routes)
        penalty = {}
        for mask in routes:
            p = 0
            m = mask
            while m:
                low = m & -m
                i = low.bit_length() - 1
                m ^= low
                if preferred[i] is not None and preferred[i] != crew['id']:
                    p += 1
            penalty[mask] = p
        ndp = {}
        for mask, (ra, duty, dist, seqs, chosen) in dp.items():
            avail = full ^ mask
            for smask, (sduty, sdist, sseq, _visits, _ret) in routes.items():
                if smask & ~avail:
                    continue
                nm = mask | smask
                cand = (ra + penalty[smask],
                        duty if duty > sduty else sduty,
                        dist + sdist,
                        seqs + (sseq,),
                        chosen + (smask,))
                cur = ndp.get(nm)
                if cur is None or cand[:4] < cur[:4]:
                    ndp[nm] = cand
        dp = ndp

    best_key = None
    best_mask = None
    for mask, (ra, duty, dist, seqs, _chosen) in dp.items():
        key = (-mask_value[mask], -mask_count[mask], ra, duty, dist, seqs)
        if best_key is None or key < best_key:
            best_key = key
            best_mask = mask
    opt_value = -best_key[0]
    opt_count = -best_key[1]
    opt_reassign = best_key[2]

    # Essential: jobs served in every plan tied on criteria 1-3.
    essential_mask = full
    for mask, (ra, _duty, _dist, _seqs, _chosen) in dp.items():
        if mask_value[mask] == opt_value and mask_count[mask] == opt_count and ra == opt_reassign:
            essential_mask &= mask

    chosen = dp[best_mask][4]
    routes_out = []
    for crew, smask, table in zip(crews, chosen, route_tables):
        _duty, _dist, _seq, visits, ret = table[smask]
        routes_out.append([crew['id'], [[v[0], v[1]] for v in visits], ret])

    unserved = sorted(jid[i] for i in range(n) if not (best_mask & (1 << i)))
    essential = sorted(jid[i] for i in range(n) if essential_mask & (1 << i))
    score = [opt_value, opt_count, opt_reassign, best_key[3], best_key[4]]
    return dict(score=score, routes=routes_out, unserved=unserved, essential=essential)


json.dump([dispatch(r) for r in json.load(sys.stdin)], sys.stdout)
