"""Exact multi-crew dispatcher."""

import json
import sys


def crew_routes(crew, jobs, travel):
    start, end = crew["shift"]
    base = crew["base"]
    skills = set(crew["skills"])
    routes = []

    def record(visits, mask, site, now, distance, reassigned):
        back = travel[site][base]
        returned = now + back
        if returned > end:
            return
        routes.append({
            "mask": mask,
            "reassign": reassigned,
            "peak": returned - start,
            "travel": distance + back,
            "key": (tuple(job["id"] for job, _ in visits),),
            "route": [crew["id"], [[job["id"], at] for job, at in visits], returned],
        })

    record([], 0, base, start, 0, 0)

    def extend(visits, mask, site, now, distance, reassigned):
        if len(visits) == 5:
            return
        for i, job in enumerate(jobs):
            bit = 1 << i
            if mask & bit or not set(job["skills"]) <= skills:
                continue
            leg = travel[site][job["site"]]
            arrival = now + leg
            starts = []
            for lo, hi in job["windows"]:
                service = max(arrival, lo)
                if service + job["duration"] <= hi:
                    starts.append(service)
            if not starts:
                continue
            service = min(starts)
            finish = service + job["duration"]
            if finish > end:
                continue
            next_visits = visits + [(job, service)]
            next_mask = mask | bit
            next_distance = distance + leg
            next_reassigned = reassigned + int(
                job["preferred"] is not None and job["preferred"] != crew["id"]
            )
            record(next_visits, next_mask, job["site"], finish,
                   next_distance, next_reassigned)
            extend(next_visits, next_mask, job["site"], finish,
                   next_distance, next_reassigned)

    extend([], 0, base, start, 0, 0)
    return routes


def route_key(plan):
    return plan["key"]


def dominates(a, b):
    """Dominance that remains safe when later crews raise the peak duty."""
    if a["peak"] > b["peak"]:
        return False
    if a["travel"] < b["travel"]:
        return True
    return a["travel"] == b["travel"] and route_key(a) <= route_key(b)


def add_pareto(plans, candidate):
    for old in plans:
        if dominates(old, candidate):
            return
    plans[:] = [old for old in plans if not dominates(candidate, old)]
    plans.append(candidate)


def combine(first, second):
    return {
        "mask": first["mask"] | second["mask"],
        "reassign": first["reassign"] + second["reassign"],
        "peak": max(first["peak"], second["peak"]),
        "travel": first["travel"] + second["travel"],
        "key": first["key"] + second["key"],
        "routes": first["routes"] + second["routes"],
    }


def as_plan(route):
    return {
        "mask": route["mask"], "reassign": route["reassign"],
        "peak": route["peak"], "travel": route["travel"], "key": route["key"],
        "routes": (route["route"],),
    }


def dispatch(req):
    jobs = sorted(req["jobs"], key=lambda job: job["id"])
    crews = sorted(req["crews"], key=lambda crew: crew["id"])
    travel = req["travel"]
    count = len(jobs)
    values = [0] * (1 << count)
    for mask in range(1, 1 << count):
        bit = mask & -mask
        values[mask] = values[mask ^ bit] + jobs[bit.bit_length() - 1]["value"]

    # Each mask retains its cheapest reassignment count and all duty/travel
    # variants that can still matter after later crews are added.
    dp = {0: [{
        "mask": 0, "reassign": 0, "peak": 0, "travel": 0,
        "key": (), "routes": (),
    }]}
    for crew in crews:
        options = crew_routes(crew, jobs, travel)
        next_dp = {}
        for left_mask, left_plans in dp.items():
            for option in options:
                if left_mask & option["mask"]:
                    continue
                right = as_plan(option)
                mask = left_mask | option["mask"]
                for left in left_plans:
                    candidate = combine(left, right)
                    bucket = next_dp.get(mask)
                    if bucket is None:
                        next_dp[mask] = [candidate]
                    elif candidate["reassign"] < bucket[0]["reassign"]:
                        next_dp[mask] = [candidate]
                    elif candidate["reassign"] == bucket[0]["reassign"]:
                        add_pareto(bucket, candidate)
        dp = next_dp

    def objective(mask, plan):
        return (-values[mask], -mask.bit_count(), plan["reassign"],
                plan["peak"], plan["travel"], plan["key"])

    best_mask = 0
    best_plan = dp[0][0]
    best_objective = objective(0, best_plan)
    for mask, plans in dp.items():
        for plan in plans:
            candidate = objective(mask, plan)
            if candidate < best_objective:
                best_mask, best_plan, best_objective = mask, plan, candidate

    essential_mask = (1 << count) - 1
    first_three = best_objective[:3]
    for mask, plans in dp.items():
        if (-values[mask], -mask.bit_count(), plans[0]["reassign"]) == first_three:
            essential_mask &= mask

    return {
        "score": [values[best_mask], best_mask.bit_count(), best_plan["reassign"],
                  best_plan["peak"], best_plan["travel"]],
        "routes": [list(route) for route in best_plan["routes"]],
        "unserved": [job["id"] for i, job in enumerate(jobs)
                     if not best_mask & (1 << i)],
        "essential": [job["id"] for i, job in enumerate(jobs)
                      if essential_mask & (1 << i)],
    }


json.dump([dispatch(request) for request in json.load(sys.stdin)], sys.stdout)
