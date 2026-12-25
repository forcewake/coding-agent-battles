"""Dispatcher: find the globally best assignment of visits to crews."""
import json
import sys

HORIZON = 1440
MAX_VISITS = 5


def finish_times(job):
    """Finish time of the job for every arrival minute, None if too late."""
    duration = job['duration']
    delta = [0] * (HORIZON + 2)
    for lo, hi in job['windows']:
        if lo <= hi - duration:
            delta[lo] += 1
            delta[hi - duration + 1] -= 1
    startable, running = [], 0
    for minute in range(HORIZON + 1):
        running += delta[minute]
        startable.append(running > 0)
    finish, following = [None] * (HORIZON + 1), None
    for minute in range(HORIZON, -1, -1):
        if startable[minute]:
            following = minute + duration
        finish[minute] = following
    return finish


def frontier(options):
    """Keep options that no option with an earlier or equal time matches or
    beats on (travel, sequence). The result has rising times and improving
    (travel, sequence)."""
    if len(options) == 1:
        return options
    options.sort()
    kept, best = [], None
    for option in options:
        if best is None or option[1:] < best:
            kept.append(option)
            best = option[1:]
    return kept


def crew_routes(crew, jobs, finishes, travel):
    """Map each servable job set to its frontier of (duty, travel, sequence)."""
    base = crew['base']
    start, end = crew['shift']
    skills = set(crew['skills'])
    usable = [(1 << i, i, j['site'], j['id'], finishes[i])
              for i, j in enumerate(jobs) if set(j['skills']) <= skills]
    routes = {0: [(0, 0, ())]}
    level = {(0, base): [(start, 0, ())]}
    for _ in range(MAX_VISITS):
        following = {}
        for (mask, site), states in level.items():
            row = travel[site]
            for bit, i, target, name, finish in usable:
                if mask & bit:
                    continue
                leg = row[target]
                for now, distance, sequence in states:
                    arrival = now + leg
                    if arrival > HORIZON:
                        break
                    done = finish[arrival]
                    if done is None or done > end:
                        break
                    following.setdefault((mask | bit, i), []).append(
                        (done, distance + leg, sequence + (name,)))
        level, closed = {}, {}
        for (mask, i), states in following.items():
            site = jobs[i]['site']
            back = travel[site][base]
            states = frontier(states)
            # States are per last job. Jobs may share a site, which is harmless.
            level.setdefault((mask, site), []).extend(states)
            for now, distance, sequence in states:
                if now + back <= end:
                    closed.setdefault(mask, []).append(
                        (now + back - start, distance + back, sequence))
        for key, states in level.items():
            level[key] = frontier(states)
        for mask, options in closed.items():
            routes[mask] = frontier(options)
    return routes


def combine(plans, crew, full, merge):
    """Best merged entry for every union of disjoint job sets."""
    if len(plans) == 1 and 0 in plans:
        return {mask: merge(plans[0], entry) for mask, entry in crew.items()}
    result = {}
    for union in range(full + 1):
        best = None
        part = union
        while True:
            entry = crew.get(part)
            if entry is not None:
                plan = plans.get(union ^ part)
                if plan is not None:
                    merged = merge(plan, entry)
                    if best is None or merged < best:
                        best = merged
            if not part:
                break
            part = (part - 1) & union
        if best is not None:
            result[union] = best
    return result


def dispatch(req):
    travel = req['travel']
    crews = sorted(req['crews'], key=lambda c: c['id'])
    jobs = sorted(req['jobs'], key=lambda j: j['id'])
    finishes = [finish_times(j) for j in jobs]
    full = (1 << len(jobs)) - 1
    everyone = range(len(jobs))

    routes, changes = [], []
    for crew in crews:
        found = crew_routes(crew, jobs, finishes, travel)
        away = sum(1 << i for i in everyone if jobs[i]['preferred'] not in (None, crew['id']))
        routes.append(found)
        changes.append({mask: (mask & away).bit_count() for mask in found})

    # Fewest reassignments, then the smallest peak duty, for each served set.
    plans = {0: (0, 0)}
    for found, moved in zip(routes, changes):
        entries = {mask: (moved[mask], options[0][0]) for mask, options in found.items()}
        plans = combine(plans, entries, full,
                        lambda a, b: (a[0] + b[0], a[1] if a[1] > b[1] else b[1]))

    def rank(mask):
        value = sum(jobs[i]['value'] for i in everyone if mask >> i & 1)
        return -value, -mask.bit_count(), plans[mask][0]

    ranks = {mask: rank(mask) for mask in plans}
    top = min(ranks.values())
    tied = [mask for mask in plans if ranks[mask] == top]
    essential = full
    for mask in tied:
        essential &= mask
    peak = min(plans[mask][1] for mask in tied)

    # With the peak fixed, each crew has one best route per job set.
    plans = {0: (0, 0, ())}
    for found, moved in zip(routes, changes):
        entries = {}
        for mask, options in found.items():
            chosen = None
            for option in options:
                if option[0] > peak:
                    break
                chosen = option
            if chosen:
                entries[mask] = moved[mask], chosen[1], (chosen[2],)
        plans = combine(plans, entries, full,
                        lambda a, b: (a[0] + b[0], a[1] + b[1], a[2] + b[2]))
    _, distance, sequences, served = min(
        (*plans[mask], mask) for mask in tied if mask in plans and plans[mask][0] == top[2])

    index = {j['id']: i for i, j in enumerate(jobs)}
    schedule = []
    for crew, sequence in zip(crews, sequences):
        now, site = crew['shift'][0], crew['base']
        visits = []
        for name in sequence:
            job = jobs[index[name]]
            now = finishes[index[name]][now + travel[site][job['site']]]
            site = job['site']
            visits.append([name, now - job['duration']])
        schedule.append([crew['id'], visits, now + travel[site][crew['base']]])

    return {
        'score': [-top[0], -top[1], top[2], peak, distance],
        'routes': schedule,
        'unserved': [jobs[i]['id'] for i in everyone if not served >> i & 1],
        'essential': [jobs[i]['id'] for i in everyone if essential >> i & 1],
    }


if __name__ == '__main__':
    json.dump([dispatch(r) for r in json.load(sys.stdin)], sys.stdout)
