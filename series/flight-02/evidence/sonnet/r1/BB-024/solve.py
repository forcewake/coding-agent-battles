"""Exact dispatcher: enumerate each crew's routes, then combine them by job mask."""
import json
import sys


def routes_of(crew, jobs, travel):
    """Every feasible route: (job mask, duty, travel, job ids, visits, return)."""
    start, end = crew['shift']
    base = crew['base']
    skills = set(crew['skills'])
    able = [(1 << i, j) for i, j in enumerate(jobs) if set(j['skills']) <= skills]
    found = [(0, 0, 0, (), (), start)]

    def extend(mask, now, site, distance, ids, visits):
        for bit, job in able:
            if mask & bit:
                continue
            leg = travel[site][job['site']]
            arrival = now + leg
            begin = None
            for lo, hi in job['windows']:
                t = max(arrival, lo)
                if t + job['duration'] <= hi and (begin is None or t < begin):
                    begin = t
            if begin is None:
                continue
            finish = begin + job['duration']
            if finish > end:
                continue
            next_ids = ids + (job['id'],)
            next_visits = visits + ((job['id'], begin),)
            home = travel[job['site']][base]
            back = finish + home
            # A route that cannot get home may still do so after another visit.
            if back <= end:
                found.append((mask | bit, back - start, distance + leg + home,
                              next_ids, next_visits, back))
            if len(next_ids) < 5:
                extend(mask | bit, finish, job['site'], distance + leg, next_ids, next_visits)

    extend(0, start, base, 0, (), ())
    return found


def dispatch(req):
    travel, jobs = req['travel'], req['jobs']
    crews = sorted(req['crews'], key=lambda c: c['id'])
    size = 1 << len(jobs)
    full = size - 1
    options = [routes_of(crew, jobs, travel) for crew in crews]

    def moved(crew, mask):
        return sum(1 for i, job in enumerate(jobs)
                   if mask >> i & 1 and job['preferred'] not in (None, crew['id']))

    # Shortest duty of each crew for each job set.
    shortest = []
    for found in options:
        best = {}
        for route in found:
            mask, duty = route[0], route[1]
            if mask not in best or duty < best[mask]:
                best[mask] = duty
        shortest.append(best)

    def combine(tables, empty, join):
        """Best key for each served set, crews added from last to first."""
        total = {0: empty}
        for table in reversed(tables):
            merged = {}
            for mask, item in table.items():
                free = full ^ mask
                rest = free
                while True:
                    tail = total.get(rest)
                    if tail is not None:
                        key = join(item, tail)
                        union = mask | rest
                        if union not in merged or key < merged[union]:
                            merged[union] = key
                    if not rest:
                        break
                    rest = (rest - 1) & free
            total = merged
        return total

    # Pass 1: fewest reassignments, then shortest longest duty, per served set.
    first = combine(
        [{mask: (moved(crew, mask), duty) for mask, duty in best.items()}
         for crew, best in zip(crews, shortest)],
        (0, 0),
        lambda a, b: (a[0] + b[0], max(a[1], b[1])))

    worth = {mask: (sum(j['value'] for i, j in enumerate(jobs) if mask >> i & 1),
                    bin(mask).count('1'))
             for mask in first}
    value, count = max(worth.values())
    reassigned = min(first[m][0] for m in first if worth[m] == (value, count))
    tied = [m for m in first if worth[m] == (value, count) and first[m][0] == reassigned]
    essential = full
    for mask in tied:
        essential &= mask
    limit = min(first[m][1] for m in tied)

    # Pass 2: within that duty limit, least travel, then smallest sequences.
    tables = []
    for crew, found in zip(crews, options):
        best = {}
        for mask, duty, distance, ids, visits, back in found:
            if duty > limit:
                continue
            item = (moved(crew, mask), distance, (ids,), ((visits, back),))
            if mask not in best or item[:3] < best[mask][:3]:
                best[mask] = item
        tables.append(best)
    second = combine(
        tables, (0, 0, (), ()),
        lambda a, b: (a[0] + b[0], a[1] + b[1], a[2] + b[2], a[3] + b[3]))

    chosen = min((m for m in tied if m in second and second[m][0] == reassigned),
                 key=lambda m: second[m][:3])
    _, distance, _, plan = second[chosen]
    return dict(
        score=[value, count, reassigned, limit, distance],
        routes=[[crew['id'], [list(v) for v in visits], back]
                for crew, (visits, back) in zip(crews, plan)],
        unserved=sorted(j['id'] for i, j in enumerate(jobs) if not chosen >> i & 1),
        essential=sorted(j['id'] for i, j in enumerate(jobs) if essential >> i & 1))


json.dump([dispatch(r) for r in json.load(sys.stdin)], sys.stdout)
