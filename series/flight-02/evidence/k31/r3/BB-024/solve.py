"""Find globally optimal, feasible field-team routes."""

import json
import sys


def crew_options(crew, jobs, travel):
    """Return nondominated route options, grouped by their served-job mask."""
    start, end = crew["shift"]
    base = crew["base"]
    skills = set(crew["skills"])
    cid = crew["id"]
    grouped = {}

    def save(mask, changes, returned, distance, sequences, visits):
        option = (changes, returned - start, distance, sequences,
                  [cid, visits, returned])
        grouped.setdefault(mask, []).append(option)

    def visit(mask, now, site, distance, changes, sequences, visits):
        back = travel[site][base]
        returned = now + back
        if returned > end:
            return
        save(mask, changes, returned, distance + back, sequences, visits)
        if len(visits) == 5:
            return

        for index, job in enumerate(jobs):
            bit = 1 << index
            if mask & bit or not set(job["skills"]) <= skills:
                continue
            leg = travel[site][job["site"]]
            arrival = now + leg
            duration = job["duration"]
            service_start = None
            for opening, closing in job["windows"]:
                candidate = max(arrival, opening)
                if candidate + duration <= closing and (
                        service_start is None or candidate < service_start):
                    service_start = candidate
            if service_start is None:
                continue
            finish = service_start + duration
            if finish + travel[job["site"]][base] > end:
                continue
            mismatch = job["preferred"] not in (None, cid)
            visit(mask | bit, finish, job["site"], distance + leg,
                  changes + mismatch, sequences + (job["id"],),
                  visits + [[job["id"], service_start]])

    visit(0, start, base, 0, 0, (), [])
    result = []
    for mask, options in grouped.items():
        least_changes = min(option[0] for option in options)
        options = sorted((option for option in options
                          if option[0] == least_changes),
                         key=lambda option: (option[1], option[2], option[3]))
        frontier = []
        best_distance = None
        for option in options:
            if best_distance is not None and option[2] >= best_distance:
                continue
            frontier.append(option)
            best_distance = option[2]
        result.append((mask, frontier))
    return result


def prune_frontier(options):
    """Keep only minimum-change, nondominated duty/travel plans for one mask."""
    least_changes = min(option[0] for option in options)
    options = sorted((option for option in options if option[0] == least_changes),
                     key=lambda option: (option[1], option[2], option[3]))
    frontier = []
    best_distance = None
    for option in options:
        if best_distance is not None and option[2] >= best_distance:
            continue
        frontier.append(option)
        best_distance = option[2]
    return frontier


def dispatch(request):
    jobs = request["jobs"]
    travel = request["travel"]
    crews = sorted(request["crews"], key=lambda crew: crew["id"])
    count = len(jobs)
    size = 1 << count
    values = [0] * size
    counts = [0] * size
    for mask in range(1, size):
        bit = mask & -mask
        index = bit.bit_length() - 1
        values[mask] = values[mask ^ bit] + jobs[index]["value"]
        counts[mask] = counts[mask ^ bit] + 1

    # Plans are (changes, peak duty, total travel, sequences, routes). For a
    # fixed mask, retain the duty/travel Pareto frontier: a later crew's peak
    # can make a previously higher-duty, shorter-travel plan preferable.
    plans = {0: [(0, 0, 0, (), ())]}
    for crew in crews:
        options = crew_options(crew, jobs, travel)
        grouped = {}
        for old_mask, old_frontier in plans.items():
            for mask, frontier in options:
                if old_mask & mask:
                    continue
                new_mask = old_mask | mask
                candidates = grouped.setdefault(new_mask, [])
                for old_plan in old_frontier:
                    old_changes, old_peak, old_distance, old_sequences, old_routes = old_plan
                    for changes, duty, distance, sequences, route in frontier:
                        candidates.append((
                            old_changes + changes,
                            max(old_peak, duty),
                            old_distance + distance,
                            old_sequences + (sequences,),
                            old_routes + (route,),
                        ))
        plans = {mask: prune_frontier(options)
                 for mask, options in grouped.items()}

    best_primary = min((-values[mask], -counts[mask], frontier[0][0])
                       for mask, frontier in plans.items())
    tied = [mask for mask, frontier in plans.items()
            if (-values[mask], -counts[mask], frontier[0][0]) == best_primary]
    best_mask, best = min(
        ((mask, plan) for mask in tied for plan in plans[mask]),
        key=lambda item: item[1][1:4],
    )

    essential_mask = size - 1
    for mask in tied:
        essential_mask &= mask

    unserved = sorted(job["id"] for index, job in enumerate(jobs)
                      if not best_mask & (1 << index))
    essential = sorted(job["id"] for index, job in enumerate(jobs)
                       if essential_mask & (1 << index))
    return {
        "score": [values[best_mask], counts[best_mask], best[0], best[1], best[2]],
        "routes": [list(route) for route in best[4]],
        "unserved": unserved,
        "essential": essential,
    }


if __name__ == "__main__":
    json.dump([dispatch(request) for request in json.load(sys.stdin)], sys.stdout)
