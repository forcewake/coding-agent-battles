"""Exact per-crew routes followed by two disjoint-subset optimizations."""
import json
import sys


def dispatch(req):
    travel = req["travel"]
    crews = sorted(req["crews"], key=lambda c: c["id"])
    jobs = sorted(req["jobs"], key=lambda j: j["id"])
    sites = [j["site"] for j in jobs]
    durations = [j["duration"] for j in jobs]
    windows = [sorted(j["windows"]) for j in jobs]
    full = (1 << len(jobs)) - 1

    def service(i, arrival):
        for lo, hi in windows[i]:
            start = max(arrival, lo)
            if start + durations[i] <= hi:
                return start
        return None

    def enumerate_routes(crew):
        base = crew["base"]
        start, end = crew["shift"]
        skills = set(crew["skills"])
        eligible = sum(1 << i for i, j in enumerate(jobs) if skills.issuperset(j["skills"]))
        mismatch = sum(1 << i for i, j in enumerate(jobs)
                       if j["preferred"] not in (None, crew["id"]))
        routes = {}

        def visit(mask, site, now, distance, path):
            back = travel[site][base]
            duty = now + back - start
            if now + back <= end:
                options = routes.setdefault(mask, {})
                choice = (distance + back, path)
                if duty not in options or choice < options[duty]:
                    options[duty] = choice
            # A later stop can shorten the return on a nonmetric matrix.
            if len(path) == 5:
                return
            remaining = eligible & ~mask
            while remaining:
                bit = remaining & -remaining
                remaining ^= bit
                i = bit.bit_length() - 1
                leg = travel[site][sites[i]]
                t = service(i, now + leg)
                if t is not None and t + durations[i] <= end:
                    visit(mask | bit, sites[i], t + durations[i], distance + leg, path + (i,))

        visit(0, base, start, 0, ())
        return {mask: ((mask & mismatch).bit_count(), options)
                for mask, options in routes.items()}

    tables = [enumerate_routes(c) for c in crews]

    def disjoint(used, choices):
        free = full ^ used
        sub = free
        while True:
            if sub in choices:
                yield used | sub, choices[sub]
            if not sub:
                break
            sub = (sub - 1) & free

    # For a fixed served set, fewer changes dominates, then lower peak.
    states = {0: (0, 0)}
    for table in tables:
        choices = {mask: (changes, min(opts)) for mask, (changes, opts) in table.items()}
        updated = {}
        for used, (changes, peak) in states.items():
            for mask, (extra, duty) in disjoint(used, choices):
                candidate = (changes + extra, max(peak, duty))
                if mask not in updated or candidate < updated[mask]:
                    updated[mask] = candidate
        states = updated

    def primary(mask):
        value = sum(j["value"] for i, j in enumerate(jobs) if mask & (1 << i))
        return -value, -mask.bit_count(), states[mask][0]

    scores = {mask: primary(mask) for mask in states}
    best = min(scores.values())
    tied = [mask for mask in states if scores[mask] == best]
    essential = full
    for mask in tied:
        essential &= mask
    peak = min(states[mask][1] for mask in tied)

    # A crew can use spare time under the global peak to reduce travel.
    # Reoptimize all routes under that bound, including the ASCII tie break.
    plans = {0: (0, 0, ())}
    for table in tables:
        choices = {}
        for mask, (changes, opts) in table.items():
            route = min((pair for duty, pair in opts.items() if duty <= peak), default=None)
            if route is not None:
                choices[mask] = (changes, *route)
        updated = {}
        for used, (changes, distance, paths) in plans.items():
            for mask, (extra, cost, path) in disjoint(used, choices):
                candidate = (changes + extra, distance + cost, paths + (path,))
                if mask not in updated or candidate < updated[mask]:
                    updated[mask] = candidate
        plans = updated
    (changes, distance, paths), served = min((plans[m], m) for m in tied if m in plans)

    routes = []
    for crew, path in zip(crews, paths):
        now, site = crew["shift"][0], crew["base"]
        visits = []
        for i in path:
            t = service(i, now + travel[site][sites[i]])
            visits.append([jobs[i]["id"], t])
            now, site = t + durations[i], sites[i]
        routes.append([crew["id"], visits, now + travel[site][crew["base"]]])

    def names(mask):
        return [j["id"] for i, j in enumerate(jobs) if mask & (1 << i)]

    return dict(score=[-best[0], -best[1], changes, peak, distance], routes=routes,
                unserved=names(full ^ served), essential=names(essential))


json.dump([dispatch(r) for r in json.load(sys.stdin)], sys.stdout)
