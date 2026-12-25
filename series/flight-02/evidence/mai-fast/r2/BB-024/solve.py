"""Globally optimal field-team dispatcher."""

import json
import sys


def dispatch(req):
    travel = req["travel"]
    jobs = sorted(req["jobs"], key=lambda job: job["id"])
    crews = sorted(req["crews"], key=lambda crew: crew["id"])
    job_count = len(jobs)

    values = [job["value"] for job in jobs]

    def mask_value(mask):
        total = 0
        for i, value in enumerate(values):
            if mask & (1 << i):
                total += value
        return total

    def route_options(crew):
        base = crew["base"]
        shift_start, shift_end = crew["shift"]
        crew_skills = set(crew["skills"])
        idle_sequence = ()

        options = {}

        def keep(mask, changes, duty, distance, sequence, starts, return_time):
            candidate = (duty, distance, sequence, starts, return_time, changes)
            old = options.get(mask)
            if old is None:
                options[mask] = candidate
            else:
                old_key = (old[0], old[1], old[2])
                candidate_key = (candidate[0], candidate[1], candidate[2])
                if candidate_key < old_key:
                    options[mask] = candidate

        keep(0, 0, 0, 0, idle_sequence, (), shift_start)

        def visit(mask, current_site, now, distance_used, sequence, starts):
            if len(sequence) >= 5:
                return_time = now + travel[current_site][base]
                if return_time <= shift_end:
                    duty = return_time - shift_start
                    keep(mask, sum(
                        1 for i in range(job_count)
                        if mask & (1 << i)
                        and jobs[i]["preferred"] is not None
                        and jobs[i]["preferred"] != crew["id"]
                    ), duty,
                         distance_used + travel[current_site][base],
                         tuple(sequence), tuple(starts), return_time)
                return

            if mask:
                return_time = now + travel[current_site][base]
                if return_time <= shift_end:
                    duty = return_time - shift_start
                    keep(mask, sum(
                        1 for i in range(job_count)
                        if mask & (1 << i)
                        and jobs[i]["preferred"] is not None
                        and jobs[i]["preferred"] != crew["id"]
                    ), duty,
                         distance_used + travel[current_site][base],
                         tuple(sequence), tuple(starts), return_time)

            for i, job in enumerate(jobs):
                bit = 1 << i
                if mask & bit:
                    continue
                if not set(job["skills"]).issubset(crew_skills):
                    continue

                leg = travel[current_site][job["site"]]
                arrival = now + leg
                earliest = None
                for window_open, window_close in job["windows"]:
                    service_start = max(arrival, window_open)
                    finish = service_start + job["duration"]
                    if finish <= window_close:
                        if finish + travel[job["site"]][base] <= shift_end:
                            if earliest is None or service_start < earliest:
                                earliest = service_start

                if earliest is None:
                    continue

                finish = earliest + job["duration"]
                visit(
                    mask | bit,
                    job["site"],
                    finish,
                    distance_used + leg,
                    sequence + [job["id"]],
                    starts + [(job["id"], earliest)],
                )

        visit(0, base, shift_start, 0, [], [])

        routes = []
        for mask, route in options.items():
            duty, distance, sequence, starts, return_time, changes = route
            routes.append({
                "mask": mask,
                "changes": changes,
                "duty": duty,
                "distance": distance,
                "sequence": sequence,
                "starts": starts,
                "return_time": return_time,
            })
        return routes

    all_options = [route_options(crew) for crew in crews]

    # key: (served mask, reassignment count, peak duty, distance)
    # value: (route lexicographic tuple, route detail tuple)
    states = {(0, 0, 0, 0): ((), ())}

    for crew_index, crew in enumerate(crews):
        next_states = {}
        for (mask, changes, peak, distance), (lex_routes, details) in states.items():
            for route in all_options[crew_index]:
                route_mask = route["mask"]
                if mask & route_mask:
                    continue

                new_mask = mask | route_mask
                new_changes = changes + route["changes"]
                new_peak = max(peak, route["duty"])
                new_distance = distance + route["distance"]
                key = (new_mask, new_changes, new_peak, new_distance)

                new_lex_routes = lex_routes + (route["sequence"],)
                detail = (
                    crew["id"],
                    route["starts"],
                    route["return_time"],
                )
                new_details = details + (detail,)

                old = next_states.get(key)
                if old is None or new_lex_routes < old[0]:
                    next_states[key] = (new_lex_routes, new_details)
        states = next_states

    best_mask = None
    best_changes = None
    best_peak = None
    best_distance = None
    best_lex_routes = None
    best_details = None
    best_value = None
    best_count = None

    final_masks = []

    for (mask, changes, peak, distance), (lex_routes, details) in states.items():
        value = mask_value(mask)
        count = mask.bit_count()
        candidate_mask = mask

        better = False
        if best_value is None:
            better = True
        elif value != best_value:
            better = value > best_value
        elif count != best_count:
            better = count > best_count
        elif changes != best_changes:
            better = changes < best_changes
        elif peak != best_peak:
            better = peak < best_peak
        elif distance != best_distance:
            better = distance < best_distance
        elif lex_routes != best_lex_routes:
            better = lex_routes < best_lex_routes

        if better:
            best_mask = candidate_mask
            best_changes = changes
            best_peak = peak
            best_distance = distance
            best_lex_routes = lex_routes
            best_details = details
            best_value = value
            best_count = count

    # Determine every mask tied on value, count, and reassignment.
    best_triple = (best_value, best_count, best_changes)
    tied_masks = set()
    for (mask, changes, peak, distance), (lex_routes, details) in states.items():
        triple = (mask_value(mask), mask.bit_count(), changes)
        if triple == best_triple:
            tied_masks.add(mask)

    essential_indices = set()
    if tied_masks:
        first_mask = next(iter(tied_masks))
        essential_indices = set(i for i in range(job_count)
                                if all(mask & (1 << i) for mask in tied_masks))

    routes_output = []
    for crew, detail in zip(crews, best_details):
        _, starts, return_time = detail
        visits = [[job_id, service_start] for job_id, service_start in starts]
        routes_output.append([crew["id"], visits, return_time])

    unserved = [job["id"] for i, job in enumerate(jobs)
                if not (best_mask & (1 << i))]
    essential = [job["id"] for i, job in enumerate(jobs)
                 if i in essential_indices]

    return {
        "score": [best_value, best_count, best_changes,
                  best_peak, best_distance],
        "routes": routes_output,
        "unserved": unserved,
        "essential": essential,
    }


json.dump([dispatch(req) for req in json.load(sys.stdin)], sys.stdout)
