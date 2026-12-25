"""Exact dispatcher: enumerate each crew's routes, then combine disjoint job sets."""
import json
import sys


def crew_routes(travel, crew, jobs):
    """Map job bitmask -> [(duty, travel, sequence, starts, return)] for one crew."""
    start, end = crew['shift']
    base, skills = crew['base'], set(crew['skills'])
    able = [(1 << i, i, job['site'], job['duration'], job['windows'])
            for i, job in enumerate(jobs) if set(job['skills']) <= skills]
    routes = {0: [(0, 0, (), (), start)]}

    def extend(mask, now, site, distance, order, starts):
        row = travel[site]
        for bit, i, target, duration, windows in able:
            if mask & bit:
                continue
            leg = row[target]
            arrival = now + leg
            begin = None
            for low, high in windows:
                t = arrival if arrival > low else low
                if t + duration <= high and (begin is None or t < begin):
                    begin = t
            if begin is None or begin + duration > end:
                continue
            finish = begin + duration
            used = mask | bit
            sequence, times = order + (i,), starts + (begin,)
            home = travel[target][base]
            if finish + home <= end:
                routes.setdefault(used, []).append(
                    (finish + home - start, distance + leg + home, sequence, times, finish + home))
            if len(sequence) < 5:
                extend(used, finish, target, distance + leg, sequence, times)

    extend(0, start, base, 0, (), ())
    return routes


def combine(table, options, merge):
    """Best key for every union of a previous job set and a disjoint new one."""
    result = {}
    for used, key in table.items():
        for mask, extra in options.items():
            if used & mask:
                continue
            union = used | mask
            candidate = merge(key, extra)
            current = result.get(union)
            if current is None or candidate < current:
                result[union] = candidate
    return result


def dispatch(req):
    travel = req['travel']
    crews = sorted(req['crews'], key=lambda c: c['id'])
    # Sorted ids make index order equal to ASCII order of the ids.
    jobs = sorted(req['jobs'], key=lambda j: j['id'])
    every = [crew_routes(travel, crew, jobs) for crew in crews]
    changes = []
    for crew in crews:
        changes.append(sum(1 << i for i, job in enumerate(jobs)
                           if job['preferred'] not in (None, crew['id'])))

    table = {0: (0, 0)}
    for routes, other in zip(every, changes):
        options = {mask: (bin(mask & other).count('1'), min(r[0] for r in found))
                   for mask, found in routes.items()}
        table = combine(table, options,
                        lambda key, extra: (key[0] + extra[0], max(key[1], extra[1])))

    def rank(mask):
        value = sum(job['value'] for i, job in enumerate(jobs) if mask >> i & 1)
        return -value, -bin(mask).count('1'), table[mask][0]

    ranks = {mask: rank(mask) for mask in table}
    best = min(ranks.values())
    tied = [mask for mask, found in ranks.items() if found == best]
    common = (1 << len(jobs)) - 1
    for mask in tied:
        common &= mask
    peak = min(table[mask][1] for mask in tied)

    plans = {0: (0, 0, ())}
    for routes, other in zip(every, changes):
        options = {}
        for mask, found in routes.items():
            within = [(r[1], r[2], r[3], r[4]) for r in found if r[0] <= peak]
            if within:
                distance, sequence, starts, back = min(within)
                options[mask] = (bin(mask & other).count('1'), distance,
                                 ((sequence, starts, back),))
        plans = combine(plans, options,
                        lambda key, extra: (key[0] + extra[0], key[1] + extra[1], key[2] + extra[2]))

    chosen, plan = min(((mask, plans[mask]) for mask in tied
                        if mask in plans and plans[mask][0] == best[2]),
                       key=lambda item: (item[1][1], item[1][2]))
    routes = [[crew['id'], [[jobs[i]['id'], t] for i, t in zip(sequence, starts)], back]
              for crew, (sequence, starts, back) in zip(crews, plan[2])]
    return dict(
        score=[-best[0], -best[1], best[2], peak, plan[1]],
        routes=routes,
        unserved=[job['id'] for i, job in enumerate(jobs) if not chosen >> i & 1],
        essential=[job['id'] for i, job in enumerate(jobs) if common >> i & 1],
    )


json.dump([dispatch(r) for r in json.load(sys.stdin)], sys.stdout)
