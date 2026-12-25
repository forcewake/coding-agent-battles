import json, sys

def solve(req):
    jobs = sorted(req['jobs'], key=lambda x: x['id'])
    crews = sorted(req['crews'], key=lambda x: x['id'])
    n = len(jobs); full = (1 << n) - 1; travel = req['travel']
    values = [0] * (1 << n); counts = [0] * (1 << n)
    for mask in range(1, 1 << n):
        bit = mask & -mask; i = bit.bit_length() - 1
        values[mask] = values[mask ^ bit] + jobs[i]['value']; counts[mask] = counts[mask ^ bit] + 1
    options = []
    for c in crews:
        start, end = c['shift']; base = c['base']; skills = set(c['skills'])
        eligible = [i for i, j in enumerate(jobs) if set(j['skills']) <= skills]
        routes = {0: [(0, 0, (), (), start)]}
        def visit(mask, site, now, distance, seq, visits):
            if mask:
                back = travel[site][base]; ret = now + back
                if ret <= end:
                    routes.setdefault(mask, []).append((ret - start, distance + back, seq, visits, ret))
            if len(seq) == 5: return
            for i in eligible:
                if mask >> i & 1: continue
                j = jobs[i]; arrival = now + travel[site][j['site']]
                starts = [max(arrival, lo) for lo, hi in j['windows'] if max(arrival, lo) + j['duration'] <= hi]
                if not starts: continue
                t = min(starts); finish = t + j['duration']
                if finish > end: continue
                visit(mask | (1 << i), j['site'], finish, distance + travel[site][j['site']], seq + (j['id'],), visits + ((j['id'], t),))
        visit(0, base, start, 0, (), ())
        changes = [0] * (1 << n)
        for mask in range(1, 1 << n):
            bit = mask & -mask; i = bit.bit_length() - 1
            changes[mask] = changes[mask ^ bit] + (jobs[i]['preferred'] is not None and jobs[i]['preferred'] != c['id'])
        options.append((routes, changes))
    def dp(limit, detailed=False):
        states = {0: (0, 0, (), ())}
        for routes, changes in options:
            available = {}
            for mask, rs in routes.items():
                good = [r for r in rs if r[0] <= limit]
                if good: available[mask] = min(good, key=lambda r: (r[1], r[2]))
            nxt = {}
            for used, state in states.items():
                remaining = full ^ used; sub = remaining
                while True:
                    if sub in available:
                        r = available[sub]; nm = used | sub
                        candidate = (state[0] + changes[sub], state[1] + r[1], state[2] + (r[2],), state[3] + (r,))
                        if nm not in nxt or candidate[:3] < nxt[nm][:3]: nxt[nm] = candidate
                    if not sub: break
                    sub = (sub - 1) & remaining
            states = nxt
        return states
    allstates = dp(10**9)
    best = max((values[m], counts[m], -s[0]) for m, s in allstates.items())
    tied = [m for m, s in allstates.items() if (values[m], counts[m], -s[0]) == best]
    essential = full
    for m in tied: essential &= m
    peaks = sorted({r[0] for routes, _ in options for rs in routes.values() for r in rs})
    lo, hi = 0, len(peaks) - 1
    while lo < hi:
        mid = (lo + hi) // 2
        states = dp(peaks[mid])
        if any((values[m], counts[m], -s[0]) == best for m, s in states.items()): hi = mid
        else: lo = mid + 1
    peak = peaks[lo]; states = dp(peak)
    mask, state = min(((m, s) for m, s in states.items() if (values[m], counts[m], -s[0]) == best), key=lambda x: (x[1][1], x[1][2]))
    return {'score': [best[0], best[1], -best[2], peak, state[1]],
            'routes': [[c['id'], [list(v) for v in r[3]], r[4]] for c, r in zip(crews, state[3])],
            'unserved': [j['id'] for i, j in enumerate(jobs) if not (mask >> i & 1)],
            'essential': [j['id'] for i, j in enumerate(jobs) if essential >> i & 1]}

json.dump([solve(r) for r in json.load(sys.stdin)], sys.stdout)
