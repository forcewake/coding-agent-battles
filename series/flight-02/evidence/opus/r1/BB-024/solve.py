"""Exact dispatcher: best plan over all job subsets, crews and visit orders."""
import json
import sys

MAX_VISITS = 5


def service_start(job, arrival):
    """Earliest feasible start at or after arrival, or None."""
    starts = [max(arrival, lo) for lo, hi in job['windows']
              if max(arrival, lo) + job['duration'] <= hi]
    return min(starts, default=None)


def crew_routes(crew, jobs, travel):
    """Map each servable job set to its useful (duty, travel, order) routes.

    Jobs are indexed in ascending ID order, so orders compare like ID lists.
    Of two partial routes over the same set and last job, one that finishes no
    later with a smaller (travel, order) wins under any later duty limit.
    """
    base = crew['base']
    start, end = crew['shift']
    skills = set(crew['skills'])
    usable = [j for j, job in enumerate(jobs) if set(job['skills']) <= skills]
    routes = {0: [(0, 0, ())]}
    partial = {0: {None: [(start, 0, ())]}}
    for size in range(MAX_VISITS + 1):
        following = {}
        for mask, by_last in partial.items():
            for last, labels in by_last.items():
                labels.sort()
                front, best = [], None
                for label in labels:
                    if best is None or label[1:] < best:
                        best = label[1:]
                        front.append(label)
                here = travel[base if last is None else jobs[last]['site']]
                if last is not None:
                    back = here[base]
                    for now, distance, order in front:
                        if now + back <= end:
                            routes.setdefault(mask, []).append(
                                (now + back - start, distance + back, order))
                if size == MAX_VISITS:
                    continue
                for j in usable:
                    if mask >> j & 1:
                        continue
                    job = jobs[j]
                    leg = here[job['site']]
                    target = None
                    for now, distance, order in front:
                        begin = service_start(job, now + leg)
                        if begin is None or begin + job['duration'] > end:
                            break  # later labels only arrive later
                        if target is None:
                            target = following.setdefault(mask | 1 << j, {}).setdefault(j, [])
                        target.append((begin + job['duration'], distance + leg, order + (j,)))
        partial = following
    return routes


def combine(tables, merge, first, targets=None):
    """Best merged label per served set, assigning disjoint sets crew by crew."""
    best = {0: first}
    for position, table in enumerate(tables):
        wanted = targets if position == len(tables) - 1 else None
        merged = {}
        for done, label in best.items():
            for mask, extra in table.items():
                if done & mask:
                    continue
                union = done | mask
                if wanted is not None and union not in wanted:
                    continue
                candidate = merge(label, extra)
                old = merged.get(union)
                if old is None or candidate < old:
                    merged[union] = candidate
        best = merged
    return best


def dispatch(req):
    travel = req['travel']
    jobs = sorted(req['jobs'], key=lambda j: j['id'])
    crews = sorted(req['crews'], key=lambda c: c['id'])
    members = [[j for j in range(len(jobs)) if mask >> j & 1] for mask in range(1 << len(jobs))]
    options, moves = [], []
    for crew in crews:
        routes = crew_routes(crew, jobs, travel)
        options.append(routes)
        moves.append({mask: sum(jobs[j]['preferred'] not in (None, crew['id'])
                                for j in members[mask]) for mask in routes})

    # Criteria 1-4: value and count depend only on the served set.
    quick = [{mask: (moved[mask], min(route[0] for route in routes[mask])) for mask in routes}
             for routes, moved in zip(options, moves)]
    reach = combine(quick, lambda a, b: (a[0] + b[0], max(a[1], b[1])), (0, 0))

    def rank(served):
        return (-sum(jobs[j]['value'] for j in members[served]),
                -len(members[served]), reach[served][0])

    ranks = {served: rank(served) for served in reach}
    top = min(ranks.values())
    tied = {served for served, value in ranks.items() if value == top}
    essential = (1 << len(jobs)) - 1
    for served in tied:
        essential &= served
    peak = min(reach[served][1] for served in tied)

    # Criteria 5-6 among routes that respect the best peak duty.
    final = []
    for routes, moved in zip(options, moves):
        table = {}
        for mask, found in routes.items():
            fits = [route[1:] for route in found if route[0] <= peak]
            if fits:
                distance, order = min(fits)
                table[mask] = moved[mask], distance, order
        final.append(table)
    plans = combine(final, lambda a, b: (a[0] + b[0], a[1] + b[1], a[2] + (b[2],)),
                    (0, 0, ()), tied)
    served, (changes, distance, orders) = min(
        ((mask, plan) for mask, plan in plans.items() if plan[0] == top[2]),
        key=lambda item: item[1])

    report = []
    for crew, order in zip(crews, orders):
        now, site, visits = crew['shift'][0], crew['base'], []
        for j in order:
            job = jobs[j]
            begin = service_start(job, now + travel[site][job['site']])
            visits.append([job['id'], begin])
            now, site = begin + job['duration'], job['site']
        report.append([crew['id'], visits, now + travel[site][crew['base']]])
    return {
        'score': [-top[0], -top[1], changes, peak, distance],
        'routes': report,
        'unserved': [job['id'] for j, job in enumerate(jobs) if not served >> j & 1],
        'essential': [job['id'] for j, job in enumerate(jobs) if essential >> j & 1],
    }


if __name__ == '__main__':
    json.dump([dispatch(r) for r in json.load(sys.stdin)], sys.stdout)
