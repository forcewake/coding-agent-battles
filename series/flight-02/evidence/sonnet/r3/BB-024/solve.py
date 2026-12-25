"""Exact dispatcher: enumerate each crew's routes, then combine them over job subsets."""
import json
import sys

LIMIT = 1440


def start_table(job):
    """table[t] is the earliest legal service start at or after t, or None."""
    reach = [-1] * (LIMIT + 1)
    for lo, hi in job['windows']:
        last = hi - job['duration']
        if last >= lo:
            reach[lo] = max(reach[lo], last)
    allowed, cur = [], -1
    for t in range(LIMIT + 1):
        cur = max(cur, reach[t])
        allowed.append(cur >= t)
    table, nxt = [None] * (LIMIT + 1), None
    for t in range(LIMIT, -1, -1):
        if allowed[t]:
            nxt = t
        table[t] = nxt
    return table


def crew_routes(crew, jobs, tables, travel):
    """mask -> list of (duty, distance, ids, visits, return_time)."""
    begin, end = crew['shift']
    base = crew['base']
    skills = set(crew['skills'])
    able = [i for i, j in enumerate(jobs) if set(j['skills']) <= skills]
    routes = {0: [(0, 0, (), (), begin)]}

    def extend(mask, now, site, distance, ids, visits):
        for i in able:
            if mask >> i & 1:
                continue
            job = jobs[i]
            leg = travel[site][job['site']]
            arrive = now + leg
            if arrive > end or arrive > LIMIT:
                continue
            start = tables[i][arrive]
            if start is None:
                continue
            finish = start + job['duration']
            if finish > end:
                continue
            new_mask = mask | 1 << i
            new_ids = ids + (job['id'],)
            new_visits = visits + ((job['id'], start),)
            home = travel[job['site']][base]
            if finish + home <= end:
                routes.setdefault(new_mask, []).append(
                    (finish + home - begin, distance + leg + home, new_ids, new_visits, finish + home))
            if len(new_ids) < 5:
                extend(new_mask, finish, job['site'], distance + leg, new_ids, new_visits)

    extend(0, begin, base, 0, (), ())
    return routes


def combine(dp, options, full, join):
    """Add one crew: every disjoint pair of (used jobs, this crew's jobs)."""
    out = {}
    for used, state in dp.items():
        free = full ^ used
        sub = free
        while True:
            option = options.get(sub)
            if option is not None:
                candidate = join(state, option)
                key = used | sub
                if key not in out or candidate < out[key]:
                    out[key] = candidate
            if not sub:
                break
            sub = (sub - 1) & free
    return out


def dispatch(req):
    jobs, travel = req['jobs'], req['travel']
    crews = sorted(req['crews'], key=lambda c: c['id'])
    n = len(jobs)
    full = (1 << n) - 1
    tables = [start_table(j) for j in jobs]
    routes = [crew_routes(c, jobs, tables, travel) for c in crews]
    changes = [
        {mask: sum(1 for i in range(n)
                   if mask >> i & 1 and jobs[i]['preferred'] not in (None, crew['id']))
         for mask in found}
        for crew, found in zip(crews, routes)
    ]

    # Pass 1: fewest reassignments, then smallest peak duty, for every served set.
    dp = {0: (0, 0)}
    for found, change in zip(routes, changes):
        options = {m: (change[m], min(r[0] for r in rs)) for m, rs in found.items()}
        dp = combine(dp, options, full, lambda s, o: (s[0] + o[0], max(s[1], o[1])))

    def primary(mask):
        picked = [jobs[i] for i in range(n) if mask >> i & 1]
        return (-sum(j['value'] for j in picked), -len(picked), dp[mask][0])

    ranks = {mask: primary(mask) for mask in dp}
    best = min(ranks.values())
    optimal = [mask for mask, rank in ranks.items() if rank == best]
    essential = full
    for mask in optimal:
        essential &= mask
    peak = min(dp[mask][1] for mask in optimal)

    # Pass 2: under that peak, fewest reassignments, then travel, then job sequences.
    plans = {0: (0, 0, (), ())}
    for found, change in zip(routes, changes):
        options = {}
        for mask, rs in found.items():
            fitting = [r for r in rs if r[0] <= peak]
            if fitting:
                chosen = min(fitting, key=lambda r: (r[1], r[2]))
                options[mask] = (change[mask], chosen[1], chosen[2], chosen)
        plans = combine(plans, options, full,
                        lambda s, o: (s[0] + o[0], s[1] + o[1], s[2] + (o[2],), s[3] + (o[3],)))

    mask = min((m for m in optimal if m in plans and plans[m][0] == best[2]),
               key=lambda m: plans[m][1:3])
    reassigned, distance, _, chosen = plans[mask]
    return dict(
        score=[-best[0], -best[1], reassigned, peak, distance],
        routes=[[crew['id'], [list(v) for v in route[3]], route[4]]
                for crew, route in zip(crews, chosen)],
        unserved=sorted(j['id'] for i, j in enumerate(jobs) if not mask >> i & 1),
        essential=sorted(j['id'] for i, j in enumerate(jobs) if essential >> i & 1),
    )


json.dump([dispatch(r) for r in json.load(sys.stdin)], sys.stdout)
