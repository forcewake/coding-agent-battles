"""Exact routing by bounded route enumeration and subset combination."""
import json
import sys
from bisect import bisect_left
from collections import defaultdict


def service_windows(job):
    # Keep only non-contained intervals of feasible service start times.
    opens, latest = [], []
    for lo, hi in sorted(job["windows"]):
        last = hi - job["duration"]
        if lo <= last and (not latest or last > latest[-1]):
            opens.append(lo)
            latest.append(last)
    return opens, latest


def enumerate_routes(crew, jobs, windows, travel):
    start, end = crew["shift"]
    base = crew["base"]
    skills = set(crew["skills"])
    eligible = 0
    changes = 0
    for i, job in enumerate(jobs):
        if skills.issuperset(job["skills"]):
            eligible |= 1 << i
        if job["preferred"] not in (None, crew["id"]):
            changes |= 1 << i
    routes = defaultdict(list)

    def visit(mask, site, time, distance, path):
        back = travel[site][base]
        if time + back <= end:
            routes[mask].append((time + back - start, distance + back, path))
        # Direct travel need not satisfy the triangle inequality. Another
        # service can enable a timely return even when this prefix cannot.
        if len(path) == 5:
            return
        todo = eligible & ~mask
        while todo:
            bit = todo & -todo
            todo ^= bit
            i = bit.bit_length() - 1
            job = jobs[i]
            target = job["site"]
            leg = travel[site][target]
            arrival = time + leg
            opens, latest = windows[i]
            k = bisect_left(latest, arrival)
            if k == len(latest):
                continue
            finish = max(arrival, opens[k]) + job["duration"]
            if finish <= end:
                visit(mask | bit, target, finish, distance + leg, path + (i,))

    visit(0, base, start, 0, ())
    return changes, routes


def combine(tables, all_jobs, limit=None):
    # First minimize reassignments and peak duty for each served set.
    # With the winning peak fixed, minimize reassignments, distance and
    # paths again, allowing slower routes that save travel within the limit.
    states = {0: (0, 0) if limit is None else (0, 0, ())}
    for changes, routes in tables:
        options = {}
        for mask, variants in routes.items():
            penalty = (changes & mask).bit_count()
            if limit is None:
                options[mask] = (penalty, min(r[0] for r in variants))
            else:
                best = min(((dist, path) for duty, dist, path in variants
                            if duty <= limit), default=None)
                if best is not None:
                    options[mask] = (penalty, *best)
        result = {}
        for used, old in states.items():
            free = all_jobs ^ used
            mask = free
            while True:
                choice = options.get(mask)
                if choice is not None:
                    assigned = used | mask
                    penalty = old[0] + choice[0]
                    if limit is None:
                        candidate = (penalty, max(old[1], choice[1]))
                    else:
                        candidate = (penalty, old[1] + choice[1], old[2] + (choice[2],))
                    if assigned not in result or candidate < result[assigned]:
                        result[assigned] = candidate
                if not mask:
                    break
                mask = (mask - 1) & free
        states = result
    return states


def dispatch(req):
    travel = req["travel"]
    crews = sorted(req["crews"], key=lambda c: c["id"])
    jobs = sorted(req["jobs"], key=lambda j: j["id"])
    windows = [service_windows(j) for j in jobs]
    tables = [enumerate_routes(c, jobs, windows, travel) for c in crews]
    all_jobs = (1 << len(jobs)) - 1
    first = combine(tables, all_jobs)

    def ids(mask):
        return [j["id"] for i, j in enumerate(jobs) if mask & (1 << i)]

    def priority(mask):
        value = sum(j["value"] for i, j in enumerate(jobs) if mask & (1 << i))
        return -value, -mask.bit_count(), first[mask][0]

    priorities = {mask: priority(mask) for mask in first}
    top = min(priorities.values())
    tied = [mask for mask in first if priorities[mask] == top]
    essential = all_jobs
    for mask in tied:
        essential &= mask
    peak = min(first[mask][1] for mask in tied)
    final = combine(tables, all_jobs, peak)
    served = min((m for m in tied if first[m][1] == peak), key=final.get)
    changes, distance, paths = final[served]

    routes = []
    for crew, path in zip(crews, paths):
        site = crew["base"]
        now = crew["shift"][0]
        visits = []
        for i in path:
            job = jobs[i]
            arrival = now + travel[site][job["site"]]
            opens, latest = windows[i]
            begin = max(arrival, opens[bisect_left(latest, arrival)])
            visits.append([job["id"], begin])
            site = job["site"]
            now = begin + job["duration"]
        routes.append([crew["id"], visits, now + travel[site][crew["base"]]])
    return {"score": [-top[0], -top[1], changes, peak, distance],
            "routes": routes, "unserved": ids(all_jobs ^ served),
            "essential": ids(essential)}


if __name__ == "__main__":
    json.dump([dispatch(r) for r in json.load(sys.stdin)], sys.stdout)
