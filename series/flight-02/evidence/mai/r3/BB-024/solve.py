"""Exact dispatcher for the field-team routing problem."""
import bisect
import json
import sys


def _ascii_key(seq):
    return tuple(seq)


def _best_routes(crew, jobs, travel):
    """Return the feasible route frontier for every served-job mask."""
    shift_start, shift_end = crew["shift"]
    skills = set(crew["skills"])
    eligible = [i for i, job in enumerate(jobs) if set(job["skills"]) <= skills]
    best_by_mask = {}

    def record(mask, site, finish, distance, sequence, visits):
        back = travel[site][crew["base"]]
        returned = finish + back
        if returned > shift_end:
            return
        choice = (returned - shift_start, distance + back, tuple(sequence), tuple(visits), returned)
        by_duty = best_by_mask.setdefault(mask, {})
        old = by_duty.get(choice[0])
        if old is None or (choice[1], choice[2]) < (old[1], old[2]):
            by_duty[choice[0]] = choice

    def visit(mask, site, finish, distance, sequence, visits):
        record(mask, site, finish, distance, sequence, visits)
        if len(sequence) == 5:
            return
        for i in eligible:
            bit = 1 << i
            if mask & bit:
                continue
            job = jobs[i]
            arrival = finish + travel[site][job["site"]]
            starts = [max(arrival, lo) for lo, hi in job["windows"]
                      if max(arrival, lo) + job["duration"] <= hi]
            if not starts:
                continue
            start = min(starts)
            done = start + job["duration"]
            if done > shift_end:
                continue
            visit(mask | bit, job["site"], done,
                  distance + travel[site][job["site"]],
                  sequence + [job["id"]], visits + [(job["id"], start)])

    visit(0, crew["base"], shift_start, 0, [], [])

    frontiers = {}
    for mask, by_duty in best_by_mask.items():
        duties = sorted(by_duty)
        running = None
        choices = []
        for duty in duties:
            candidate = by_duty[duty]
            if running is None or (candidate[1], candidate[2]) < (running[1], running[2]):
                running = candidate
            choices.append(running)
        frontiers[mask] = (duties, choices, duties[0])
    return frontiers


def _choose(frontier, peak):
    duties, choices, _ = frontier
    pos = bisect.bisect_right(duties, peak) - 1
    return choices[pos]


def dispatch(req):
    crews = sorted(req["crews"], key=lambda c: c["id"])
    jobs = req["jobs"]
    count = len(jobs)
    full = (1 << count) - 1
    travel = req["travel"]

    frontiers = [_best_routes(crew, jobs, travel) for crew in crews]
    change_cost = []
    for crew in crews:
        costs = [0] * (full + 1)
        for mask in range(1, full + 1):
            bit = mask & -mask
            i = bit.bit_length() - 1
            pref = jobs[i]["preferred"]
            costs[mask] = costs[mask ^ bit] + int(pref is not None and pref != crew["id"])
        change_cost.append(costs)

    layers = [{0: 0}]
    for crew_index in range(len(crews)):
        current = {}
        feasible = frontiers[crew_index]
        for used, prior_cost in layers[-1].items():
            available = full ^ used
            subset = available
            while True:
                if subset in feasible:
                    combined = used | subset
                    candidate = prior_cost + change_cost[crew_index][subset]
                    if combined not in current or candidate < current[combined]:
                        current[combined] = candidate
                if subset == 0:
                    break
                subset = (subset - 1) & available
        layers.append(current)

    values = [0] * (full + 1)
    for mask in range(1, full + 1):
        bit = mask & -mask
        i = bit.bit_length() - 1
        values[mask] = values[mask ^ bit] + jobs[i]["value"]

    primary = None
    optimal_masks = []
    for mask, changes in layers[-1].items():
        objective = (values[mask], mask.bit_count(), -changes)
        if primary is None or objective > primary:
            primary = objective
            optimal_masks = [mask]
        elif objective == primary:
            optimal_masks.append(mask)

    essential_mask = optimal_masks[0]
    for mask in optimal_masks[1:]:
        essential_mask &= mask

    best_key = None
    best_plan = None

    def consider(k, used, assignments):
        nonlocal best_key, best_plan
        if k == 0:
            route_choices = []
            peak = 0
            for crew_index, subset in enumerate(assignments):
                minimum = frontiers[crew_index][subset][2]
                if minimum > peak:
                    peak = minimum
            for crew_index, subset in enumerate(assignments):
                route_choices.append(_choose(frontiers[crew_index][subset], peak))
            distance = sum(route[1] for route in route_choices)
            sequences = tuple(route[2] for route in route_choices)
            key = (peak, distance, sequences)
            if best_key is None or key < best_key:
                best_key = key
                best_plan = (tuple(assignments), route_choices, peak, distance)
            return

        crew_index = k - 1
        subset = used
        previous = layers[k - 1]
        feasible = frontiers[crew_index]
        costs = change_cost[crew_index]
        while True:
            rest = used ^ subset
            if (subset in feasible and rest in previous and
                    previous[rest] + costs[subset] == layers[k][used]):
                consider(k - 1, rest, [subset] + assignments)
            if subset == 0:
                break
            subset = (subset - 1) & used

    for mask in optimal_masks:
        consider(len(crews), mask, [])

    assignments, route_choices, peak, distance = best_plan
    routes = []
    for crew, choice in zip(crews, route_choices):
        routes.append([crew["id"], [[job_id, start] for job_id, start in choice[3]], choice[4]])

    served = sum(assignments)  # The masks are disjoint, so their sum is their union.
    return {
        "score": [primary[0], primary[1], -primary[2], peak, distance],
        "routes": routes,
        "unserved": sorted(jobs[i]["id"] for i in range(count) if not (served & (1 << i))),
        "essential": sorted(jobs[i]["id"] for i in range(count) if essential_mask & (1 << i)),
    }


json.dump([dispatch(request) for request in json.load(sys.stdin)], sys.stdout)
