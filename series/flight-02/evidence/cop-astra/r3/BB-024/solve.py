"""Exact crew routing with a separate pass for the peak-duty constraint."""
import json
import sys


def routes_for(crew, jobs, travel):
    base = crew['base']
    start, end = crew['shift']
    skills = set(crew['skills'])
    eligible = [(1 << i, j, sorted(j['windows'])) for i, j in enumerate(jobs)
                if skills.issuperset(j['skills'])]
    routes = {}

    def visit(mask, site, now, changes, distance, visits):
        back = travel[site][base]
        if now + back <= end:
            duty = now + back - start
            routes.setdefault(mask, []).append((changes, duty, distance + back, visits))
        # Direct legs need not satisfy the triangle inequality. A later stop
        # can make the return feasible even when the current one is not.
        if len(visits) == 5:
            return
        for bit, job, windows in eligible:
            if mask & bit:
                continue
            leg = travel[site][job['site']]
            arrival = now + leg
            for opening, closing in windows:
                service = max(arrival, opening)
                finish = service + job['duration']
                if finish > end:
                    break
                if finish <= closing:
                    changed = job['preferred'] not in (None, crew['id'])
                    visit(mask | bit, job['site'], finish, changes + changed,
                          distance + leg, visits + ((job['id'], service),))
                    break

    visit(0, base, start, 0, 0, ())
    return routes


def combine(options, full, peak_limit=None):
    states = {0: (0, 0, ())}
    for routes in options:
        best = {}
        for mask, choices in routes.items():
            if peak_limit is None:
                best[mask] = (choices[0][0], min(r[1] for r in choices), ())
            else:
                # Equal ID prefixes imply equal service times for this crew.
                best_route = min(((c, d, (v,)) for c, duty, d, v in choices
                                  if duty <= peak_limit), default=None)
                if best_route is not None:
                    best[mask] = best_route
        merged = {}
        for used, (changes, cost, path) in states.items():
            available = full ^ used
            subset = available
            while True:
                if subset in best:
                    c, t, route = best[subset]
                    total = max(cost, t) if peak_limit is None else cost + t
                    candidate = (changes + c, total, path + route)
                    union = used | subset
                    if union not in merged or candidate < merged[union]:
                        merged[union] = candidate
                if not subset:
                    break
                subset = (subset - 1) & available
        states = merged
    return states


def dispatch(req):
    crews = sorted(req['crews'], key=lambda c: c['id'])
    jobs = sorted(req['jobs'], key=lambda j: j['id'])
    full = (1 << len(jobs)) - 1
    options = [routes_for(c, jobs, req['travel']) for c in crews]
    states = combine(options, full)
    ranks = {mask: (-sum(j['value'] for i, j in enumerate(jobs) if mask & (1 << i)),
                    -mask.bit_count(), changes)
             for mask, (changes, _, _) in states.items()}
    rank = min(ranks.values())
    tied = [mask for mask in ranks if ranks[mask] == rank]
    essential = full
    for mask in tied:
        essential &= mask
    peak = min(states[mask][1] for mask in tied)

    # A crew may take longer to save travel if another crew sets the peak.
    final = combine(options, full, peak)
    (_, distance, path), served = min((final[m], m) for m in tied
                                     if m in final and final[m][0] == rank[2])
    routes = []
    for crew, choices, visits in zip(crews, options, path):
        mask = sum(1 << i for i, job in enumerate(jobs)
                   if any(name == job['id'] for name, _ in visits))
        duty = next(d for _, d, _, v in choices[mask] if v == visits)
        routes.append([crew['id'], visits, crew['shift'][0] + duty])

    def names(mask):
        return [j['id'] for i, j in enumerate(jobs) if mask & (1 << i)]

    return dict(score=[-rank[0], -rank[1], rank[2], peak, distance], routes=routes,
                unserved=names(full ^ served), essential=names(essential))


json.dump([dispatch(r) for r in json.load(sys.stdin)], sys.stdout)
