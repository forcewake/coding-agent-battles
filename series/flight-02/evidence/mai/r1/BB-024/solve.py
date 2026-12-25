"""Exact one-day dispatcher for independent field crews."""

import json
import sys
from collections import defaultdict


def earliest_start(job, arrival):
    starts = []
    for opening, closing in job["windows"]:
        start = max(arrival, opening)
        if start + job["duration"] <= closing:
            starts.append(start)
    return min(starts) if starts else None


def pareto_routes(routes):
    result = {}
    for mask, alternatives in routes.items():
        ordered = sorted(alternatives,
                         key=lambda route: (route["duty"], route["travel"],
                                            route["sequence"]))
        kept = []
        best_travel = None
        for route in ordered:
            if best_travel is None or route["travel"] < best_travel:
                kept.append(route)
                best_travel = route["travel"]
        result[mask] = kept
    return result


def routes_for(crew, jobs, travel):
    shift_start, shift_end = crew["shift"]
    crew_skills = set(crew["skills"])
    eligible = [index for index, job in enumerate(jobs)
                if set(job["skills"]) <= crew_skills]
    routes = defaultdict(list)
    routes[0].append({
        "mask": 0,
        "changes": 0,
        "duty": 0,
        "travel": 0,
        "sequence": (),
        "visits": (),
        "return": shift_start,
    })

    def visit(mask, site, ready, used_travel, visits):
        for index in eligible:
            bit = 1 << index
            if mask & bit or len(visits) == 5:
                continue
            job = jobs[index]
            leg = travel[site][job["site"]]
            service = earliest_start(job, ready + leg)
            if service is None:
                continue
            finish = service + job["duration"]
            if finish > shift_end:
                continue
            new_mask = mask | bit
            next_travel = used_travel + leg
            next_visits = visits + ((job["id"], service),)
            back = travel[job["site"]][crew["base"]]
            if finish + back <= shift_end:
                routes[new_mask].append({
                    "mask": new_mask,
                    "changes": sum(
                        1 for item, selected in enumerate(jobs)
                        if new_mask & (1 << item)
                        and selected["preferred"] is not None
                        and selected["preferred"] != crew["id"]),
                    "duty": finish + back - shift_start,
                    "travel": next_travel + back,
                    "sequence": tuple(item[0] for item in next_visits),
                    "visits": next_visits,
                    "return": finish + back,
                })
            visit(new_mask, job["site"], finish, next_travel, next_visits)

    visit(0, crew["base"], shift_start, 0, ())
    return pareto_routes(routes)


def add_frontier(frontier, candidate):
    mask = candidate["mask"]
    bucket = frontier.get(mask)
    if bucket is None:
        frontier[mask] = [candidate]
        return
    if candidate["changes"] < bucket[0]["changes"]:
        frontier[mask] = [candidate]
        return
    if candidate["changes"] > bucket[0]["changes"]:
        return

    for existing in bucket:
        if existing["peak"] <= candidate["peak"] and \
                existing["travel"] <= candidate["travel"]:
            if (existing["peak"], existing["travel"]) < \
                    (candidate["peak"], candidate["travel"]) or \
                    existing["sequences"] <= candidate["sequences"]:
                return
    bucket[:] = [existing for existing in bucket
                 if not (candidate["peak"] <= existing["peak"] and
                         candidate["travel"] <= existing["travel"] and
                         ((candidate["peak"], candidate["travel"]) <
                          (existing["peak"], existing["travel"]) or
                          candidate["sequences"] <= existing["sequences"]))]
    bucket.append(candidate)


def dispatch(request):
    crews = sorted(request["crews"], key=lambda crew: crew["id"])
    jobs = sorted(request["jobs"], key=lambda job: job["id"])
    travel = request["travel"]
    crew_routes = [routes_for(crew, jobs, travel) for crew in crews]

    frontier = {
        0: [{
            "mask": 0,
            "changes": 0,
            "peak": 0,
            "travel": 0,
            "sequences": (),
            "choices": (),
        }]
    }
    for options in crew_routes:
        next_frontier = {}
        for states in frontier.values():
            for state in states:
                for route_mask, alternatives in options.items():
                    if state["mask"] & route_mask:
                        continue
                    for route in alternatives:
                        add_frontier(next_frontier, {
                            "mask": state["mask"] | route_mask,
                            "changes": state["changes"] + route["changes"],
                            "peak": max(state["peak"], route["duty"]),
                            "travel": state["travel"] + route["travel"],
                            "sequences": state["sequences"] + (route["sequence"],),
                            "choices": state["choices"] + (route,),
                        })
        frontier = next_frontier

    by_mask = []
    values = [job["value"] for job in jobs]
    for mask, states in frontier.items():
        total_value = sum(values[index] for index in range(len(jobs))
                         if mask & (1 << index))
        first_three = (total_value, mask.bit_count(), -states[0]["changes"])
        by_mask.append((first_three, mask, states))

    best_three = max(item[0] for item in by_mask)
    tied_masks = [(mask, states) for first, mask, states in by_mask
                  if first == best_three]
    essential_mask = (1 << len(jobs)) - 1
    for mask, _ in tied_masks:
        essential_mask &= mask

    winner = min(
        (state for _, states in tied_masks for state in states),
        key=lambda state: (state["peak"], state["travel"], state["sequences"]),
    )
    routes = []
    for crew, choice in zip(crews, winner["choices"]):
        routes.append([
            crew["id"],
            [[job_id, service] for job_id, service in choice["visits"]],
            choice["return"],
        ])

    return {
        "score": [
            best_three[0],
            best_three[1],
            -best_three[2],
            winner["peak"],
            winner["travel"],
        ],
        "routes": routes,
        "unserved": [job["id"] for index, job in enumerate(jobs)
                     if not winner["mask"] & (1 << index)],
        "essential": [job["id"] for index, job in enumerate(jobs)
                      if essential_mask & (1 << index)],
    }


json.dump([dispatch(request) for request in json.load(sys.stdin)], sys.stdout)
