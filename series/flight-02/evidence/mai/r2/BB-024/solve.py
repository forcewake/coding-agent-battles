"""Exact one-day field-team dispatcher."""

import json
import sys
from collections import defaultdict


BITS = tuple(1 << i for i in range(11))


def route_dominates(a, b):
    a_duty, a_distance, a_seq = a[0], a[1], a[2]
    b_duty, b_distance, b_seq = b[0], b[1], b[2]
    if a_duty > b_duty or a_distance > b_distance:
        return False
    if a_distance < b_distance:
        return True
    return a_seq <= b_seq


def prune_routes(routes):
    kept = []
    for route in sorted(routes, key=lambda r: (r[0], r[1], r[2])):
        if any(route_dominates(other, route) for other in kept):
            continue
        kept = [other for other in kept if not route_dominates(route, other)]
        kept.append(route)
    return kept


def enumerate_routes(crew, jobs, travel):
    start, end = crew["shift"]
    base = crew["base"]
    skills = set(crew["skills"])
    eligible = [set(job["skills"]) <= skills for job in jobs]
    found = defaultdict(list)

    def add_route(mask, route_ids, visits, finish, site, distance):
        duty = finish + travel[site][base] - start
        if finish + travel[site][base] <= end:
            found[mask].append((
                duty,
                distance + travel[site][base],
                tuple(route_ids),
                tuple(tuple(item) for item in visits),
                finish + travel[site][base],
            ))
        if len(visits) == 5:
            return
        arrival_base = finish
        for i, job in enumerate(jobs):
            bit = BITS[i]
            if mask & bit or not eligible[i]:
                continue
            arrival = arrival_base + travel[site][job["site"]]
            service = None
            for lo, hi in sorted(job["windows"]):
                candidate = max(arrival, lo)
                if candidate + job["duration"] <= hi:
                    if service is None or candidate < service:
                        service = candidate
            if service is None:
                continue
            new_finish = service + job["duration"]
            add_route(
                mask | bit,
                route_ids + [job["id"]],
                visits + [[job["id"], service]],
                new_finish,
                job["site"],
                distance + travel[site][job["site"]],
            )

    add_route(0, [], [], start, base, 0)
    return {mask: prune_routes(routes) for mask, routes in found.items()}


def state_dominates(a, b):
    # a and b have identical served mask and reassignment count.
    if a[0] > b[0] or a[1] > b[1]:
        return False
    if a[1] < b[1]:
        return True
    return a[2] <= b[2]


def prune_states(states):
    grouped = defaultdict(list)
    for (mask, changes, peak), value in states.items():
        grouped[(mask, changes)].append((peak, value[0], value[1], value[2]))

    result = {}
    for (mask, changes), candidates in grouped.items():
        kept = []
        for candidate in sorted(candidates, key=lambda x: (x[0], x[1], x[2])):
            if any(state_dominates(other, candidate) for other in kept):
                continue
            kept = [other for other in kept if not state_dominates(candidate, other)]
            kept.append(candidate)
        for peak, distance, seqs, routes in kept:
            result[(mask, changes, peak)] = (distance, seqs, routes)
    return result


def solve(req):
    jobs = req["jobs"]
    crews = sorted(req["crews"], key=lambda crew: crew["id"])
    travel = req["travel"]
    job_by_bit = {BITS[i]: job for i, job in enumerate(jobs)}
    all_masks = [0]
    for i in range(1, 1 << len(jobs)):
        all_masks.append(i)
    value_of = {}
    count_of = {}
    for mask in all_masks:
        value_of[mask] = sum(job["value"] for bit, job in job_by_bit.items() if mask & bit)
        count_of[mask] = mask.bit_count()

    states = {(0, 0, 0): (0, (), ())}
    for crew in crews:
        crew_routes = enumerate_routes(crew, jobs, travel)
        next_states = {}
        for (served, changes, peak), (distance, seqs, chosen) in states.items():
            remaining = ((1 << len(jobs)) - 1) ^ served
            subset = remaining
            while True:
                routes = crew_routes.get(subset)
                if routes:
                    additions = sum(
                        job["preferred"] is not None and job["preferred"] != crew["id"]
                        for bit, job in job_by_bit.items() if subset & bit
                    )
                    for duty, leg_distance, route_ids, visits, returned in routes:
                        key = (served | subset, changes + additions, max(peak, duty))
                        value = (
                            distance + leg_distance,
                            seqs + (route_ids,),
                            chosen + ((crew["id"], visits, returned),),
                        )
                        old = next_states.get(key)
                        if old is None or value[:2] < old[:2]:
                            next_states[key] = value
                if subset == 0:
                    break
                subset = (subset - 1) & remaining
        states = prune_states(next_states)

    best_first = max(
        (value_of[mask], count_of[mask], -changes)
        for mask, changes, _ in states
    )
    tied_masks = {
        mask for mask, changes, _ in states
        if (value_of[mask], count_of[mask], -changes) == best_first
    }
    essential_mask = (1 << len(jobs)) - 1
    for mask in tied_masks:
        essential_mask &= mask

    finalists = []
    for (mask, changes, peak), (distance, seqs, routes) in states.items():
        if (value_of[mask], count_of[mask], -changes) != best_first:
            continue
        finalists.append((peak, distance, seqs, mask, changes, routes))
    peak, distance, seqs, mask, changes, routes = min(finalists)

    return {
        "score": [value_of[mask], count_of[mask], changes, peak, distance],
        "routes": [
            [crew_id, [list(visit) for visit in visits], returned]
            for crew_id, visits, returned in routes
        ],
        "unserved": sorted(
            job["id"] for i, job in enumerate(jobs) if not mask & BITS[i]
        ),
        "essential": sorted(
            job["id"] for i, job in enumerate(jobs) if essential_mask & BITS[i]
        ),
    }


json.dump([solve(request) for request in json.load(sys.stdin)], sys.stdout)
