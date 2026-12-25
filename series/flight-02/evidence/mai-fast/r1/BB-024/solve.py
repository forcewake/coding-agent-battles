"""Globally optimal field-team dispatch with exact route tie-breaking."""

import json
import sys


def dispatch(request):
    travel = request["travel"]
    crews = sorted(request["crews"], key=lambda crew: crew["id"])
    jobs = request["jobs"]
    job_count = len(jobs)

    job_by_id = {job["id"]: job for job in jobs}
    job_ids = [job["id"] for job in jobs]
    job_index = {job_id: i for i, job_id in enumerate(job_ids)}

    value = [job["value"] for job in jobs]
    preferred = [job["preferred"] for job in jobs]

    def skills_ok(crew, job):
        crew_skills = set(crew["skills"])
        return set(job["skills"]).issubset(crew_skills)

    def earliest_service(arrival, job, shift_end, return_site):
        best = None
        for lo, hi in job["windows"]:
            start = max(arrival, lo)
            finish = start + job["duration"]
            if finish <= hi:
                if finish + travel[job["site"]][return_site] <= shift_end:
                    if best is None or start < best:
                        best = start
        return best

    def route_options(crew):
        start, end = crew["shift"]
        base = crew["base"]
        options = {0: []}

        def consider(mask, visits, now, site, leg_distance):
            return_leg = travel[site][base]
            if now == start and not visits:
                return_time = start
                duty = 0
            else:
                return_time = now + return_leg
                duty = return_time - start
            distance = leg_distance + return_leg
            sequence = tuple(job_by_id[job_id]["id"] for job_id in ())
            sequence = tuple(visit[0] for visit in visits)
            candidate = (duty, distance, sequence, visits, return_time)

            old = options.get(mask)
            if old is None:
                options[mask] = [candidate]
            else:
                old.append(candidate)

        def dfs(mask, visits, now, site, leg_distance):
            consider(mask, visits, now, site, leg_distance)
            if len(visits) >= 5:
                return

            for i, job in enumerate(jobs):
                bit = 1 << i
                if mask & bit:
                    continue
                if not skills_ok(crew, job):
                    continue

                leg = travel[site][job["site"]]
                arrival = now + leg
                service_start = earliest_service(
                    arrival, job, end, base
                )
                if service_start is None:
                    continue

                finish = service_start + job["duration"]
                new_visits = visits + [(job["id"], service_start)]
                dfs(mask | bit, new_visits, finish, job["site"],
                    leg_distance + leg)

        dfs(0, [], start, base, 0)

        best_by_mask = {}
        for mask, candidates in options.items():
            reassignment = sum(
                1
                for i, job in enumerate(jobs)
                if mask & (1 << i)
                and job["preferred"] is not None
                and job["preferred"] != crew["id"]
            )
            candidates.sort(key=lambda candidate: (
                candidate[0], candidate[1], candidate[2]
            ))
            duty, distance, sequence, visits, return_time = candidates[0]
            best_by_mask[mask] = {
                "mask": mask,
                "reassignment": reassignment,
                "duty": duty,
                "distance": distance,
                "sequence": sequence,
                "visits": tuple(visits),
                "return": return_time,
            }

        return best_by_mask

    crew_options = [route_options(crew) for crew in crews]

    # Reassignment-only DP for the objective 1-3 tie set.
    top_dp = {0: 0}
    for crew, options in zip(crews, crew_options):
        next_dp = {}
        for assigned_mask, reassignment in top_dp.items():
            for route_mask, route in options.items():
                if assigned_mask & route_mask:
                    continue
                new_mask = assigned_mask | route_mask
                new_reassignment = reassignment + route["reassignment"]
                if new_mask not in next_dp or new_reassignment < next_dp[new_mask]:
                    next_dp[new_mask] = new_reassignment
        top_dp = next_dp

    best_value = -1
    best_count = -1
    best_reassignment = None
    eligible_masks = []

    for mask, reassignment in top_dp.items():
        mask_value = sum(value[i] for i in range(job_count) if mask & (1 << i))
        mask_count = mask.bit_count()
        key = (mask_value, mask_count, -reassignment)
        if (key[0] > best_value or
            (key[0] == best_value and key[1] > best_count) or
            (key[0] == best_value and key[1] == best_count and
             (best_reassignment is None or reassignment < best_reassignment))):
            best_value = mask_value
            best_count = mask_count
            best_reassignment = reassignment

    for mask, reassignment in top_dp.items():
        mask_value = sum(value[i] for i in range(job_count) if mask & (1 << i))
        if (mask_value == best_value and
            mask.bit_count() == best_count and
            reassignment == best_reassignment):
            eligible_masks.append(mask)

    essential_mask = (1 << job_count) - 1
    for mask in eligible_masks:
        essential_mask &= mask

    essential = sorted(
        jobs[i]["id"]
        for i in range(job_count)
        if essential_mask & (1 << i)
    )

    # Full DP: reassignments, peak duty, travel distance, route-sequence lexicography.
    dp = {0: (0, 0, 0, ())}
    route_outputs = {0: ()}

    for crew, options in zip(crews, crew_options):
        next_dp = {}
        next_route_outputs = {}
        for assigned_mask, partial in dp.items():
            reassignment, peak, distance, sequences = partial
            for route_mask, route in options.items():
                if assigned_mask & route_mask:
                    continue
                new_mask = assigned_mask | route_mask
                new_reassignment = reassignment + route["reassignment"]
                new_peak = max(peak, route["duty"])
                new_distance = distance + route["distance"]
                new_sequences = sequences + (route["sequence"],)

                candidate = (new_reassignment, new_peak,
                             new_distance, new_sequences)
                old = next_dp.get(new_mask)
                if old is None or candidate < old:
                    next_dp[new_mask] = candidate
                    route_outputs_key = route_outputs[assigned_mask]
                    next_route_outputs[new_mask] = route_outputs_key + (
                        (crew["id"], route["visits"], route["return"]),
                    )

        dp = next_dp
        route_outputs = next_route_outputs

    best_plan = None

    for mask, partial in dp.items():
        mask_value = sum(value[i] for i in range(job_count)
                         if mask & (1 << i))
        mask_count = mask.bit_count()
        reassignment, peak, distance, sequences = partial

        if (mask_value != best_value or
            mask_count != best_count or
            reassignment != best_reassignment):
            continue

        candidate_objective = (peak, distance, sequences)
        if best_plan is None:
            best_plan = (candidate_objective, mask, partial)
        else:
            if candidate_objective < best_plan[0]:
                best_plan = (candidate_objective, mask, partial)

    _, best_mask, best_partial = best_plan

    final_reassignment = best_partial[0]
    final_peak = best_partial[1]
    final_distance = best_partial[2]

    routes = []
    for crew_id, visits, return_time in route_outputs[best_mask]:
        route_visits = [[job_id, service_start]
                        for job_id, service_start in visits]
        routes.append([crew_id, route_visits, return_time])

    routes.sort(key=lambda route: route[0])

    unserved = sorted(
        jobs[i]["id"]
        for i in range(job_count)
        if not (best_mask & (1 << i))
    )

    return {
        "score": [
            best_value,
            best_count,
            final_reassignment,
            final_peak,
            final_distance,
        ],
        "routes": routes,
        "unserved": unserved,
        "essential": essential,
    }


requests = json.load(sys.stdin)
json.dump([dispatch(request) for request in requests], sys.stdout)
