import json
import sys


def dispatch(req):
    jobs = req['jobs']
    crews = sorted(req['crews'], key=lambda c: c['id'])
    travel = req['travel']
    n = len(jobs)
    routes = []
    for crew in crews:
        start, end = crew['shift']
        skills = set(crew['skills'])
        available = [i for i, j in enumerate(jobs) if set(j['skills']) <= skills]
        bymask = {}
        def visit(mask, site, now, distance, changes, sequence, visits):
            back = travel[site][crew['base']]
            ret = now + back
            if ret <= end:
                duty = ret - start
                route = (duty, distance + back, tuple(sequence), tuple(visits), ret, changes)
                bymask.setdefault(mask, []).append(route)
            if len(sequence) == 5: return
            for i in available:
                if mask >> i & 1: continue
                j = jobs[i]
                arrival = now + travel[site][j['site']]
                candidates = [max(arrival, lo) for lo, hi in j['windows'] if max(arrival, lo) + j['duration'] <= hi]
                if not candidates: continue
                t = min(candidates)
                finish = t + j['duration']
                if finish > end: continue
                visit(mask | (1 << i), j['site'], finish, distance + travel[site][j['site']],
                      changes + int(j['preferred'] is not None and j['preferred'] != crew['id']),
                      sequence + [j['id']], visits + [(j['id'], t)])
        visit(0, crew['base'], start, 0, 0, [], [])
        for mask, rs in bymask.items():
            rs.sort(key=lambda r: (r[0], r[1], r[2]))
            keep = []
            for r in rs:
                if any(x[0] <= r[0] and (x[1] < r[1] or (x[1] == r[1] and x[2] <= r[2])) for x in keep): continue
                keep.append(r)
            bymask[mask] = keep
        routes.append(bymask)
    # State: mask -> (minimum changes, nondominated peak/travel/sequence plans).
    states = {0: (0, [(0, 0, (), ())])}
    for bymask in routes:
        nextstates = {}
        for used, (changes, plans) in states.items():
            for mask, options in bymask.items():
                if used & mask: continue
                newmask = used | mask
                for r in options:
                    nc = changes + r[5]
                    old = nextstates.get(newmask)
                    if old is None or nc < old[0]:
                        old = (nc, []); nextstates[newmask] = old
                    if nc != old[0]: continue
                    arr = old[1]
                    for peak, dist, seqs, chosen in plans:
                        candidate = (max(peak, r[0]), dist+r[1], seqs+(r[2],), chosen+(r,))
                        if any(x[0] <= candidate[0] and (x[1] < candidate[1] or (x[1] == candidate[1] and x[2] <= candidate[2])) for x in arr): continue
                        arr[:] = [x for x in arr if not (candidate[0] <= x[0] and (candidate[1] < x[1] or (candidate[1] == x[1] and candidate[2] <= x[2])))]
                        arr.append(candidate)
        states = nextstates
    bestprimary = None
    essential = (1 << n) - 1
    best = None
    values = [j['value'] for j in jobs]
    for mask, (changes, plans) in states.items():
        value = sum(values[i] for i in range(n) if mask >> i & 1)
        primary = (-value, -mask.bit_count(), changes)
        if bestprimary is None or primary < bestprimary:
            bestprimary, essential, best = primary, mask, None
        elif primary == bestprimary:
            essential &= mask
        else: continue
        for peak, distance, seqs, chosen in plans:
            key = (peak, distance, seqs)
            if best is None or key < best[0]: best = (key, mask, chosen)
    key, mask, chosen = best
    result_routes = [[crew['id'], [list(v) for v in r[3]], r[4]] for crew, r in zip(crews, chosen)]
    return {'score': [-bestprimary[0], -bestprimary[1], bestprimary[2], key[0], key[1]],
            'routes': result_routes,
            'unserved': sorted(j['id'] for i, j in enumerate(jobs) if not mask >> i & 1),
            'essential': sorted(j['id'] for i, j in enumerate(jobs) if essential >> i & 1)}


json.dump([dispatch(r) for r in json.load(sys.stdin)], sys.stdout)
