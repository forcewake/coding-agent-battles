"""Combine feasible single-crew routes by their served job sets."""
import json
import sys
from collections import defaultdict


def earliest(job, arrival):
    for opening, closing in job['windows']:
        start = max(arrival, opening)
        if start + job['duration'] <= closing:
            return start
    return None


def enumerate_routes(crew, jobs, travel):
    base = crew['base']
    start, end = crew['shift']
    skills = set(crew['skills'])
    eligible = [i for i, job in enumerate(jobs) if skills.issuperset(job['skills'])]
    routes = defaultdict(list)

    def visit(mask, site, now, distance, sequence):
        back = travel[site][base]
        if now + back <= end:
            routes[mask].append((now + back - start, distance + back, sequence))
        # A direct return can be slower than returning via another serviced job.
        if len(sequence) == 5:
            return
        for i in eligible:
            if mask & (1 << i):
                continue
            job = jobs[i]
            leg = travel[site][job['site']]
            when = earliest(job, now + leg)
            if when is None or when + job['duration'] > end:
                continue
            visit(mask | (1 << i), job['site'], when + job['duration'],
                  distance + leg, sequence + (i,))

    visit(0, base, start, 0, ())
    return routes


def combine(states, options, full, extend):
    result = {}
    for used, prefix in states.items():
        available = full ^ used
        mask = available
        while True:
            if mask in options:
                score = extend(prefix, options[mask])
                target = used | mask
                if target not in result or score < result[target]:
                    result[target] = score
            if not mask:
                break
            mask = (mask - 1) & available
    return result


def dispatch(req):
    jobs = sorted(req['jobs'], key=lambda j: j['id'])
    for job in jobs:
        job['windows'].sort()
    crews = sorted(req['crews'], key=lambda c: c['id'])
    travel = req['travel']
    full = (1 << len(jobs)) - 1
    choices = []
    states = {0: (0, 0)}
    for crew in crews:
        routes = enumerate_routes(crew, jobs, travel)
        mismatch = sum(1 << i for i, job in enumerate(jobs)
                       if job['preferred'] not in (None, crew['id']))
        options = {mask: ((mask & mismatch).bit_count(), min(paths)[0])
                   for mask, paths in routes.items()}
        choices.append((routes, mismatch))
        states = combine(states, options, full,
                         lambda a, b: (a[0] + b[0], max(a[1], b[1])))

    def primary(mask):
        value = sum(j['value'] for i, j in enumerate(jobs) if mask & (1 << i))
        return -value, -mask.bit_count(), states[mask][0]

    best = min(map(primary, states))
    tied = [mask for mask in states if primary(mask) == best]
    essential = full
    for mask in tied:
        essential &= mask
    peak = min(states[mask][1] for mask in tied)

    # Once peak duty is fixed, a slower route within that bound may save travel.
    plans = {0: (0, 0, ())}
    for routes, mismatch in choices:
        options = {}
        for mask, paths in routes.items():
            path = min(((dist, seq) for duty, dist, seq in paths if duty <= peak), default=None)
            if path is not None:
                options[mask] = ((mask & mismatch).bit_count(), path[0], (path[1],))
        plans = combine(plans, options, full,
                        lambda a, b: (a[0] + b[0], a[1] + b[1], a[2] + b[2]))

    served = min((m for m in tied if states[m][1] == peak), key=plans.get)
    changes, distance, sequences = plans[served]
    output = []
    for crew, sequence in zip(crews, sequences):
        site, now = crew['base'], crew['shift'][0]
        visits = []
        for i in sequence:
            job = jobs[i]
            when = earliest(job, now + travel[site][job['site']])
            visits.append([job['id'], when])
            site, now = job['site'], when + job['duration']
        output.append([crew['id'], visits, now + travel[site][crew['base']]])

    def names(mask):
        return [j['id'] for i, j in enumerate(jobs) if mask & (1 << i)]

    return dict(score=[-best[0], -best[1], changes, peak, distance], routes=output,
                unserved=names(full ^ served), essential=names(essential))


json.dump([dispatch(r) for r in json.load(sys.stdin)], sys.stdout)
