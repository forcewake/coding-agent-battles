"""Exact field-team dispatcher."""

import json
import sys


def solve_request(req):
    travel = req["travel"]
    crews = sorted(req["crews"], key=lambda c: c["id"])
    jobs = req["jobs"]
    job_count = len(jobs)

    value_by_mask = [0] * (1 << job_count)
    for mask in range(1, 1 << job_count):
        lsb = mask & -mask
        idx = lsb.bit_length() - 1
        value_by_mask[mask] = value_by_mask[mask ^ lsb] + jobs[idx]["value"]
    count_by_mask = [m.bit_count() for m in range(1 << job_count)]
    full_jobs_mask = (1 << job_count) - 1

    crew_data = []

    for crew in crews:
        crew_id = crew["id"]
        base = crew["base"]
        shift_start, shift_end = crew["shift"]
        crew_skills = set(crew["skills"])
        eligible = [
            idx for idx, job in enumerate(jobs)
            if all(skill in crew_skills for skill in job["skills"])
        ]

        routes_by_mask = {0: [(0, 0, (), (), (), shift_start)]}

        def add_route(mask, duty, total_travel, seq_ids, seq_idx, starts, return_time):
            routes_by_mask.setdefault(mask, []).append(
                (duty, total_travel, seq_ids, seq_idx, starts, return_time)
            )

        def dfs(seq_idx, starts, seq_ids, mask, site, time, travel_sum):
            if len(seq_idx) >= 5:
                return
            for jidx in eligible:
                bit = 1 << jidx
                if mask & bit:
                    continue
                job = jobs[jidx]
                leg = travel[site][job["site"]]
                arrival = time + leg
                duration = job["duration"]
                best_start = None
                for lo, hi in job["windows"]:
                    cand = arrival if arrival > lo else lo
                    if cand + duration <= hi:
                        if best_start is None or cand < best_start:
                            best_start = cand
                if best_start is None:
                    continue
                finish = best_start + duration
                if finish > shift_end:
                    continue
                new_seq = seq_idx + (jidx,)
                new_starts = starts + (best_start,)
                new_ids = seq_ids + (job["id"],)
                new_mask = mask | bit
                back = travel[job["site"]][base]
                return_time = finish + back
                if return_time <= shift_end:
                    total_travel = travel_sum + leg + back
                    duty = return_time - shift_start
                    add_route(new_mask, duty, total_travel, new_ids, new_seq,
                              new_starts, return_time)
                dfs(new_seq, new_starts, new_ids, new_mask, job["site"],
                    finish, travel_sum + leg)

        dfs((), (), (), 0, base, shift_start, 0)

        # Keep only useful (duty, travel, sequence) breakpoints per mask.
        crew_masks = {}
        for mask, route_list in routes_by_mask.items():
            route_list.sort(key=lambda r: (r[0], r[1], r[2]))
            kept = []
            best_travel = None
            best_seq = None
            for route in route_list:
                travel_value = route[1]
                seq = route[2]
                if (best_travel is None or travel_value < best_travel or
                        (travel_value == best_travel and seq < best_seq)):
                    best_travel = travel_value
                    best_seq = seq
                    kept.append(route)
            reassign = 0
            bits = mask
            while bits:
                lsb = bits & -bits
                bits -= lsb
                jidx = lsb.bit_length() - 1
                preferred = jobs[jidx]["preferred"]
                if preferred is not None and preferred != crew_id:
                    reassign += 1
            crew_masks[mask] = {
                "reassign": reassign,
                "min_duty": kept[0][0],
                "routes": kept,
            }
        crew_data.append(crew_masks)

    # Phase A/B: lexicographic (reassign, max duty) for every union mask.
    states = {0: (0, 0)}
    for crew_masks in crew_data:
        new_states = {}
        for used, (old_reassign, old_duty) in states.items():
            remaining = full_jobs_mask ^ used
            sub = remaining
            while True:
                entry = crew_masks.get(sub)
                if entry is not None:
                    new_mask = used | sub
                    new_reassign = old_reassign + entry["reassign"]
                    crew_duty = entry["min_duty"]
                    new_duty = old_duty if old_duty >= crew_duty else crew_duty
                    old = new_states.get(new_mask)
                    if (old is None or new_reassign < old[0] or
                            (new_reassign == old[0] and new_duty < old[1])):
                        new_states[new_mask] = (new_reassign, new_duty)
                if sub == 0:
                    break
                sub = (sub - 1) & remaining
        states = new_states

    best_value = max(value_by_mask[m] for m in states)
    candidates_value = [m for m in states if value_by_mask[m] == best_value]
    best_count = max(count_by_mask[m] for m in candidates_value)
    candidates_count = [m for m in candidates_value if count_by_mask[m] == best_count]
    best_reassign = min(states[m][0] for m in candidates_count)
    candidates_reassign = [m for m in candidates_count if states[m][0] == best_reassign]
    best_peak = min(states[m][1] for m in candidates_reassign)

    common = full_jobs_mask
    for m in candidates_reassign:
        common &= m
    essential = sorted(jobs[i]["id"] for i in range(job_count) if common & (1 << i))

    # Phase C: under duty threshold best_peak, minimize reassign, travel, sequences.
    crew_c_data = []
    for crew_masks in crew_data:
        c_map = {}
        for mask, entry in crew_masks.items():
            best_route = None
            for route in entry["routes"]:
                if route[0] > best_peak:
                    continue
                if best_route is None:
                    best_route = route
                else:
                    key = (route[1], route[2])
                    old_key = (best_route[1], best_route[2])
                    if key < old_key:
                        best_route = route
            if best_route is not None:
                c_map[mask] = (entry["reassign"], best_route[1], best_route[2], best_route)
        crew_c_data.append(c_map)

    states_c = {0: (0, 0, (), ())}  # reassign, travel, seq_tuple, routes_tuple
    for c_map in crew_c_data:
        new_states = {}
        for used, state in states_c.items():
            old_reassign, old_travel, old_seq, old_routes = state
            remaining = full_jobs_mask ^ used
            sub = remaining
            while True:
                entry = c_map.get(sub)
                if entry is not None:
                    r_reassign, r_travel, r_seq, r_route = entry
                    new_mask = used | sub
                    new_reassign = old_reassign + r_reassign
                    new_travel = old_travel + r_travel
                    new_seq = old_seq + (r_seq,)
                    old = new_states.get(new_mask)
                    if (old is None or
                            (new_reassign, new_travel, new_seq) < (old[0], old[1], old[2])):
                        new_states[new_mask] = (
                            new_reassign, new_travel, new_seq, old_routes + (r_route,)
                        )
                if sub == 0:
                    break
                sub = (sub - 1) & remaining
        states_c = new_states

    qualifying = [
        m for m, state in states_c.items()
        if value_by_mask[m] == best_value and count_by_mask[m] == best_count
        and state[0] == best_reassign
    ]
    best_final_mask = None
    best_final_state = None
    best_key = None
    for m in qualifying:
        state = states_c[m]
        key = (state[1], state[2])
        if best_key is None or key < best_key:
            best_key = key
            best_final_mask = m
            best_final_state = state
    chosen_routes = best_final_state[3]
    peak = max((route[0] for route in chosen_routes), default=0)
    total_travel = sum(route[1] for route in chosen_routes)

    output_routes = []
    for i, route in enumerate(chosen_routes):
        duty, route_travel, seq_ids, seq_idx, starts, return_time = route
        visits = [[jobs[jidx]["id"], starts[k]] for k, jidx in enumerate(seq_idx)]
        output_routes.append([crews[i]["id"], visits, return_time])

    unserved = sorted(
        jobs[i]["id"] for i in range(job_count)
        if not (best_final_mask & (1 << i))
    )
    return {
        "score": [best_value, best_count, best_reassign, peak, total_travel],
        "routes": output_routes,
        "unserved": unserved,
        "essential": essential,
    }


def main():
    requests = json.load(sys.stdin)
    json.dump([solve_request(req) for req in requests], sys.stdout)


if __name__ == "__main__":
    main()
