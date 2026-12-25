"""Exact dispatcher: enumerate every feasible route per crew, then combine
crews with a dynamic programme over sets of served jobs."""
import json
import sys


def crew_routes(crew, jobs, travel):
    """Map job mask -> list of (duty, travel, job-id sequence) for one crew."""
    base = crew['base']
    start, end = crew['shift']
    skills = set(crew['skills'])
    usable = []
    for i, job in enumerate(jobs):
        if not set(job['skills']) <= skills:
            continue
        duration = job['duration']
        windows = [(lo, hi) for lo, hi in job['windows'] if hi - lo >= duration]
        if windows:
            usable.append((1 << i, job['site'], duration, windows, job['id']))
    routes = {0: [(0, 0, ())]}

    def extend(site, now, mask, dist, seq):
        row = travel[site]
        for bit, there, duration, windows, name in usable:
            if mask & bit:
                continue
            leg = row[there]
            arrive = now + leg
            begin = None
            for lo, hi in windows:
                t = arrive if arrive > lo else lo
                if t + duration <= hi and (begin is None or t < begin):
                    begin = t
            if begin is None:
                continue
            finish = begin + duration
            if finish > end:
                continue
            visited = mask | bit
            order = seq + (name,)
            home = travel[there][base]
            if finish + home <= end:
                found = (finish + home - start, dist + leg + home, order)
                if visited in routes:
                    routes[visited].append(found)
                else:
                    routes[visited] = [found]
            if len(order) < 5:
                extend(there, finish, visited, dist + leg, order)

    extend(base, start, 0, 0, ())
    return routes


def dispatch(req):
    travel = req['travel']
    jobs = req['jobs']
    crews = sorted(req['crews'], key=lambda c: c['id'])
    count = len(jobs)
    full = (1 << count) - 1
    index = {job['id']: i for i, job in enumerate(jobs)}

    # Crews that share a base, a shift and the jobs they are able to do have
    # the same routes; only the reassignment count differs between them.
    shared = {}
    per_crew = []
    for crew in crews:
        able = tuple(i for i, job in enumerate(jobs) if set(job['skills']) <= set(crew['skills']))
        key = (crew['base'], crew['shift'][0], crew['shift'][1], able)
        if key not in shared:
            shared[key] = crew_routes(crew, jobs, travel)
        routes = shared[key]
        moved = [job['preferred'] is not None and job['preferred'] != crew['id'] for job in jobs]
        heads = {}
        for mask in routes:
            value = served = changes = 0
            for i in range(count):
                if mask >> i & 1:
                    value += jobs[i]['value']
                    served += 1
                    changes += moved[i]
            heads[mask] = (-value, -served, changes)
        per_crew.append((routes, heads))

    # Pass 1: value, count, reassignments, then the smallest achievable peak.
    # table maps the set of served jobs to the best key for the crews so far.
    table = {0: (0, 0, 0, 0)}
    for routes, heads in per_crew:
        merged = {}
        for mask, options in routes.items():
            a0, a1, a2 = heads[mask]
            duty = min(option[0] for option in options)
            rest = full ^ mask
            sub = rest
            while True:
                prior = table.get(sub)
                if prior is not None:
                    cand = (a0 + prior[0], a1 + prior[1], a2 + prior[2],
                            duty if duty > prior[3] else prior[3])
                    union = sub | mask
                    cur = merged.get(union)
                    if cur is None or cand < cur:
                        merged[union] = cand
                if not sub:
                    break
                sub = (sub - 1) & rest
        table = merged
    best = min(table.values())
    top, peak = best[:3], best[3]
    common = full
    for mask, entry in table.items():
        if entry[:3] == top:
            common &= mask

    # Pass 2: within that peak, least travel and then the smallest sequences.
    table = {0: ((0, 0, 0, 0), ())}
    for routes, heads in per_crew:
        merged = {}
        for mask, options in routes.items():
            pick = None
            for duty, dist, seq in options:
                if duty <= peak and (pick is None or (dist, seq) < pick):
                    pick = (dist, seq)
            if pick is None:
                continue
            a0, a1, a2 = heads[mask]
            dist, seq = pick
            rest = full ^ mask
            sub = rest
            while True:
                prior = table.get(sub)
                if prior is not None:
                    head = prior[0]
                    cand = (a0 + head[0], a1 + head[1], a2 + head[2], dist + head[3])
                    union = sub | mask
                    cur = merged.get(union)
                    if cur is None or cand < cur[0]:
                        merged[union] = (cand, prior[1] + (seq,))
                    elif cand == cur[0]:
                        seqs = prior[1] + (seq,)
                        if seqs < cur[1]:
                            merged[union] = (cand, seqs)
                if not sub:
                    break
                sub = (sub - 1) & rest
        table = merged
    head, seqs = min(table.values())

    routes_out = []
    served = set()
    longest = 0
    for crew, seq in zip(crews, seqs):
        start = crew['shift'][0]
        now, site = start, crew['base']
        visits = []
        for name in seq:
            job = jobs[index[name]]
            arrive = now + travel[site][job['site']]
            begin = min(max(arrive, lo) for lo, hi in job['windows']
                        if max(arrive, lo) + job['duration'] <= hi)
            visits.append([name, begin])
            served.add(name)
            now, site = begin + job['duration'], job['site']
        back = now + travel[site][crew['base']] if seq else start
        longest = max(longest, back - start)
        routes_out.append([crew['id'], visits, back])
    return {
        'score': [-head[0], -head[1], head[2], longest, head[3]],
        'routes': routes_out,
        'unserved': sorted(job['id'] for job in jobs if job['id'] not in served),
        'essential': sorted(job['id'] for i, job in enumerate(jobs) if common >> i & 1),
    }


if __name__ == '__main__':
    sys.setrecursionlimit(10000)
    json.dump([dispatch(r) for r in json.load(sys.stdin)], sys.stdout)
