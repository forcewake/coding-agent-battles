import json
import sys
from collections import defaultdict


def routes_for(crew, jobs, travel):
    start, end = crew['shift']
    base = crew['base']
    skills = set(crew['skills'])
    eligible = 0
    changes = 0
    for i, job in enumerate(jobs):
        if skills.issuperset(job['skills']):
            eligible |= 1 << i
        if job['preferred'] not in (None, crew['id']):
            changes |= 1 << i

    routes = defaultdict(list)

    def visit(mask, site, now, distance, order, times):
        back = travel[site][base]
        if now + back <= end:
            routes[mask].append((now + back - start, distance + back, order, times))
        # Direct travel is not necessarily metric. Even if the return leg
        # misses the shift, a longer route via another job may still work.
        if len(order) == 5:
            return
        remaining = eligible & ~mask
        while remaining:
            bit = remaining & -remaining
            remaining ^= bit
            i = bit.bit_length() - 1
            job = jobs[i]
            dest = job['site']
            leg = travel[site][dest]
            arrival = now + leg
            for lo, hi in job['windows']:
                t = max(arrival, lo)
                finish = t + job['duration']
                if finish > end:
                    break
                if finish <= hi:
                    visit(mask | bit, dest, finish, distance + leg,
                          order + (i,), times + (t,))
                    break

    visit(0, base, start, 0, (), ())
    return changes, routes


def combine(states, choices, full, extend):
    result = {}
    for used, state in states.items():
        subset = full ^ used
        while True:
            if subset in choices:
                mask = used | subset
                candidate = extend(state, choices[subset])
                if mask not in result or candidate < result[mask]:
                    result[mask] = candidate
            if not subset:
                break
            subset = (subset - 1) & (full ^ used)
    return result


def dispatch(req):
    crews = sorted(req['crews'], key=lambda crew: crew['id'])
    jobs = sorted(req['jobs'], key=lambda job: job['id'])
    for job in jobs:
        job['windows'].sort()
    full = (1 << len(jobs)) - 1
    options = [routes_for(crew, jobs, req['travel']) for crew in crews]

    # At a fixed served mask value and count are fixed. Lower peak is
    # sufficient here, since adding crews can only raise the maximum.
    states = {0: (0, 0)}
    for changes, routes in options:
        choices = {mask: ((mask & changes).bit_count(), min(paths)[0])
                   for mask, paths in routes.items()}
        states = combine(states, choices, full,
                         lambda a, b: (a[0] + b[0], max(a[1], b[1])))

    def primary(mask):
        value = sum(job['value'] for i, job in enumerate(jobs) if mask & (1 << i))
        return -value, -mask.bit_count(), states[mask][0]

    best = min(map(primary, states))
    tied = [mask for mask in states if primary(mask) == best]
    essential = full
    for mask in tied:
        essential &= mask
    peak = min(states[mask][1] for mask in tied)

    # Reconsider every route under the global peak. A slower route can
    # now win on travel or on the tuple of sorted job indices.
    plans = {0: (0, 0, ())}
    selected = []
    for changes, routes in options:
        choices = {}
        lookup = {}
        for mask, paths in routes.items():
            path = min((p for p in paths if p[0] <= peak),
                       key=lambda p: (p[1], p[2]), default=None)
            if path is not None:
                duty, distance, order, times = path
                choices[mask] = ((mask & changes).bit_count(), distance, (order,))
                lookup[order] = (duty, times)
        selected.append(lookup)
        plans = combine(plans, choices, full,
                        lambda a, b: (a[0] + b[0], a[1] + b[1], a[2] + b[2]))

    served = min((mask for mask in tied if states[mask][1] == peak), key=plans.get)
    changes, distance, orders = plans[served]
    result = []
    for crew, order, lookup in zip(crews, orders, selected):
        duty, times = lookup[order]
        visits = [[jobs[i]['id'], t] for i, t in zip(order, times)]
        result.append([crew['id'], visits, crew['shift'][0] + duty])

    def ids(mask):
        return [job['id'] for i, job in enumerate(jobs) if mask & (1 << i)]

    return dict(score=[-best[0], -best[1], changes, peak, distance],
                routes=result, unserved=ids(full ^ served), essential=ids(essential))


json.dump([dispatch(req) for req in json.load(sys.stdin)], sys.stdout)
