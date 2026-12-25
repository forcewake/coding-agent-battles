"""Optimize feasible crew routes and combine disjoint assignments by subset."""
import json
import sys


def feasible(crew, jobs, travel):
    base = crew["base"]
    start, end = crew["shift"]
    skills = set(crew["skills"])
    eligible = [(i, j, sorted(j["windows"])) for i, j in enumerate(jobs)
                if skills.issuperset(j["skills"])]
    routes = {}

    def visit(site, now, mask, changes, distance, stops):
        back = travel[site][base]
        if now + back <= end:
            duty = now + back - start
            routes.setdefault(mask, []).append((changes, duty, distance + back, stops))
        # A later site may have a shorter direct return leg.
        if len(stops) == 5:
            return
        for i, job, windows in eligible:
            if mask & (1 << i):
                continue
            leg = travel[site][job["site"]]
            arrival = now + leg
            for opening, close in windows:
                service = max(arrival, opening)
                finish = service + job["duration"]
                if finish > end:
                    break
                if finish <= close:
                    visit(job["site"], finish, mask | (1 << i),
                          changes + (job["preferred"] not in (None, crew["id"])),
                          distance + leg, stops + ((i, service),))
                    break

    visit(base, start, 0, 0, 0, ())
    return routes


def combine(options, all_jobs, initial, extend):
    states = {0: initial}
    for crew in options:
        following = {}
        for used, old in states.items():
            free = all_jobs ^ used
            subset = free
            while True:
                if subset in crew:
                    value = extend(old, crew[subset])
                    union = used | subset
                    if union not in following or value < following[union]:
                        following[union] = value
                if not subset:
                    break
                subset = (subset - 1) & free
        states = following
    return states


def dispatch(request):
    crews = sorted(request["crews"], key=lambda c: c["id"])
    jobs = sorted(request["jobs"], key=lambda j: j["id"])
    routes = [feasible(c, jobs, request["travel"]) for c in crews]
    full = (1 << len(jobs)) - 1
    fastest = [{mask: min((ch, duty) for ch, duty, _, _ in choices)
                for mask, choices in entries.items()} for entries in routes]
    times = combine(fastest, full, (0, 0),
                    lambda old, new: (old[0] + new[0], max(old[1], new[1])))
    def priority(mask):
        return (-sum(j["value"] for i, j in enumerate(jobs) if mask & (1 << i)),
                -mask.bit_count(), times[mask][0])

    scores = {mask: priority(mask) for mask in times}
    best = min(scores.values())
    tied = [mask for mask, score in scores.items() if score == best]
    essential = full
    for mask in tied:
        essential &= mask
    peak = min(times[mask][1] for mask in tied)

    # With the optimal peak known, a slower route can win on travel or IDs.
    cheapest = []
    for entries in routes:
        options = {}
        for mask, choices in entries.items():
            for changes, duty, distance, stops in choices:
                if duty > peak:
                    continue
                route = (changes, distance, tuple(i for i, _ in stops))
                if mask not in options or route < options[mask]:
                    options[mask] = route
        cheapest.append(options)
    plans = combine(cheapest, full, (0, 0, ()),
                    lambda old, new: (old[0] + new[0], old[1] + new[1], old[2] + (new[2],)))
    plan, served = min((plans[m], m) for m in tied if times[m][1] == peak)
    result = []
    for crew, entries, sequence in zip(crews, routes, plan[2]):
        mask = sum(1 << i for i in sequence)
        _, duty, _, stops = next(row for row in entries[mask]
                                 if tuple(i for i, _ in row[3]) == sequence)
        result.append([crew["id"], [[jobs[i]["id"], t] for i, t in stops], crew["shift"][0] + duty])
    return {"score": [-best[0], -best[1], best[2], peak, plan[1]], "routes": result,
            "unserved": [j["id"] for i, j in enumerate(jobs) if not served & (1 << i)],
            "essential": [j["id"] for i, j in enumerate(jobs) if essential & (1 << i)]}


json.dump([dispatch(req) for req in json.load(sys.stdin)], sys.stdout)
