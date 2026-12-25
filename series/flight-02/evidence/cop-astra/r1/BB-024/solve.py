"""Optimize daily field routes over disjoint subsets of jobs."""

import json
import sys
from collections import defaultdict


def routes_for(crew, jobs, travel):
    start, end = crew['shift']
    base = crew['base']
    skills = set(crew['skills'])
    eligible = []
    for i, job in enumerate(jobs):
        if not skills.issuperset(job['skills']):
            continue
        duration = job['duration']
        windows = sorted((lo, hi - duration) for lo, hi in job['windows'] if lo + duration <= hi)
        eligible.append((1 << i, job['id'], job['site'], duration, windows))

    routes = defaultdict(list)

    def visit(mask, site, now, distance, sequence, times):
        back = travel[site][base]
        if now + back <= end:
            routes[mask].append((now + back - start, distance + back, sequence, times))
        # A direct return can be slower than going on to another job.
        if len(sequence) == 5 or now >= end:
            return
        for bit, name, dest, duration, windows in eligible:
            if mask & bit:
                continue
            leg = travel[site][dest]
            arrival = now + leg
            for lo, latest in windows:
                if arrival <= latest:
                    service = max(arrival, lo)
                    if service + duration <= end:
                        visit(mask | bit, dest, service + duration, distance + leg,
                              sequence + (name,), times + (service,))
                    break

    visit(0, base, start, 0, (), ())
    return routes


def combine(options, full, initial, extend):
    states = {0: initial}
    for choices in options:
        next_states = {}
        for used, prefix in states.items():
            available = full ^ used
            subset = available
            while True:
                if subset in choices:
                    union = used | subset
                    candidate = extend(prefix, choices[subset])
                    if union not in next_states or candidate < next_states[union]:
                        next_states[union] = candidate
                if not subset:
                    break
                subset = (subset - 1) & available
        states = next_states
    return states


def dispatch(req):
    crews = sorted(req['crews'], key=lambda c: c['id'])
    jobs = sorted(req['jobs'], key=lambda j: j['id'])
    full = (1 << len(jobs)) - 1
    routes = [routes_for(crew, jobs, req['travel']) for crew in crews]
    changes = [sum(1 << i for i, job in enumerate(jobs)
                   if job['preferred'] not in (None, crew['id'])) for crew in crews]
    duties = [{mask: ((mask & changed).bit_count(), min(options)[0])
               for mask, options in table.items()} for changed, table in zip(changes, routes)]
    states = combine(duties, full, (0, 0), lambda a, b: (a[0] + b[0], max(a[1], b[1])))

    def primary(mask):
        value = sum(job['value'] for i, job in enumerate(jobs) if mask & (1 << i))
        return -value, -mask.bit_count(), states[mask][0]

    scores = {mask: primary(mask) for mask in states}
    best = min(scores.values())
    tied = [mask for mask, score in scores.items() if score == best]
    essential = full
    for mask in tied:
        essential &= mask
    peak = min(states[mask][1] for mask in tied)

    # With the optimal peak fixed, a slower route beneath that ceiling can
    # save travel. Re-optimize using additive costs and sequence order.
    choices = []
    for changed, table in zip(changes, routes):
        best_routes = {}
        for mask, options in table.items():
            route = min((r for r in options if r[0] <= peak), default=None,
                        key=lambda r: (r[1], r[2]))
            if route is not None:
                best_routes[mask] = ((mask & changed).bit_count(), route)
        choices.append(best_routes)

    def extend(prefix, choice):
        changes, distance, sequences, schedule = prefix
        extra, (duty, travel, sequence, times) = choice
        return (changes + extra, distance + travel, sequences + (sequence,),
                schedule + ((times, duty),))

    finals = combine(choices, full, (0, 0, (), ()), extend)
    served = min((mask for mask in tied if mask in finals), key=finals.get)
    reassignments, distance, sequences, schedule = finals[served]
    result = []
    for crew, sequence, (times, duty) in zip(crews, sequences, schedule):
        result.append([crew['id'], list(zip(sequence, times)), crew['shift'][0] + duty])
    return {
        'score': [-best[0], -best[1], reassignments, peak, distance],
        'routes': result,
        'unserved': [j['id'] for i, j in enumerate(jobs) if not served & (1 << i)],
        'essential': [j['id'] for i, j in enumerate(jobs) if essential & (1 << i)],
    }


json.dump([dispatch(r) for r in json.load(sys.stdin)], sys.stdout)
