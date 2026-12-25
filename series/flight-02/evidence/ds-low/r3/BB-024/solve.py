"""Exact dispatcher for one-day multi-crew field service routing."""
import json
import sys

INF = 10 ** 18


def dispatch(req):
    travel = req["travel"]
    jobs = req["jobs"]
    crews = sorted(req["crews"], key=lambda c: c["id"])
    n = len(jobs)
    size = 1 << n
    full = size - 1

    value_sum = [0] * size
    bit_count = [0] * size
    for mask in range(1, size):
        lsb = mask & -mask
        i = lsb.bit_length() - 1
        prev = mask ^ lsb
        value_sum[mask] = value_sum[prev] + jobs[i]["value"]
        bit_count[mask] = bit_count[prev] + 1

    crew_count = len(crews)
    all_routes = []
    feasible = []
    feasible_bool = []
    min_duty = []
    reassign_cost = []
    crew_ids = [c["id"] for c in crews]

    for cidx, crew in enumerate(crews):
        base = crew["base"]
        shift_start, shift_end = crew["shift"]
        skills = set(crew["skills"])
        cid = crew["id"]

        # Reassignment cost for every job subset assigned to this crew.
        rc = [0] * size
        for mask in range(1, size):
            lsb = mask & -mask
            i = lsb.bit_length() - 1
            pref = jobs[i]["preferred"]
            cost = 1 if (pref is not None and pref != cid) else 0
            rc[mask] = rc[mask ^ lsb] + cost
        reassign_cost.append(rc)

        eligible = []
        for i, job in enumerate(jobs):
            if all(s in skills for s in job["skills"]):
                eligible.append(i)

        routes_by_mask = {0: [(0, 0, (), (), shift_start)]}

        def dfs(mask, now, site, travel_sum, seq, starts):
            if len(seq) >= 5:
                return
            for i in eligible:
                bit = 1 << i
                if mask & bit:
                    continue
                job = jobs[i]
                leg = travel[site][job["site"]]
                arrival = now + leg
                duration = job["duration"]
                best_start = -1
                for lo, hi in job["windows"]:
                    t = arrival if arrival >= lo else lo
                    if t + duration <= hi and (best_start < 0 or t < best_start):
                        best_start = t
                if best_start < 0:
                    continue
                finish = best_start + duration
                if finish > shift_end:
                    continue
                ns = job["site"]
                nm = mask | bit
                nseq = seq + (job["id"],)
                nstarts = starts + (best_start,)
                ntravel = travel_sum + leg
                ret = finish + travel[ns][base]
                if ret <= shift_end:
                    routes_by_mask.setdefault(nm, []).append(
                        (ret - shift_start, ntravel + travel[ns][base], nseq, nstarts, ret)
                    )
                dfs(nm, finish, ns, ntravel, nseq, nstarts)

        dfs(0, shift_start, base, 0, (), ())

        md = [INF] * size
        fb = [False] * size
        for mask, routes in routes_by_mask.items():
            fb[mask] = True
            best = INF
            for r in routes:
                if r[0] < best:
                    best = r[0]
            md[mask] = best

        all_routes.append(routes_by_mask)
        feasible.append(list(routes_by_mask.keys()))
        feasible_bool.append(fb)
        min_duty.append(md)

    # Stage 1: for each served set, find minimum reassignments and, among

    # plans achieving that minimum, the minimum possible maximum duty.
    dp_rc = [INF] * size
    dp_duty = [INF] * size
    dp_rc[0] = 0
    dp_duty[0] = 0

    for c in range(crew_count):
        next_rc = [INF] * size
        next_duty = [INF] * size
        fb = feasible_bool[c]
        md = min_duty[c]
        rc = reassign_cost[c]
        for used in range(size):
            base_rc = dp_rc[used]
            if base_rc >= INF:
                continue
            base_duty = dp_duty[used]
            rem = full ^ used
            sub = rem
            while True:
                if fb[sub]:
                    union = used | sub
                    cand_rc = base_rc + rc[sub]
                    cand_duty = base_duty if base_duty >= md[sub] else md[sub]
                    if (cand_rc < next_rc[union] or
                            (cand_rc == next_rc[union] and cand_duty < next_duty[union])):
                        next_rc[union] = cand_rc
                        next_duty[union] = cand_duty
                if sub == 0:
                    break
                sub = (sub - 1) & rem
        dp_rc, dp_duty = next_rc, next_duty

    best_value = -1
    best_count = -1
    best_reassign = INF
    for mask in range(size):
        if dp_rc[mask] >= INF:
            continue
        v = value_sum[mask]
        cnt = bit_count[mask]
        r = dp_rc[mask]
        if (v > best_value or
                (v == best_value and
                 (cnt > best_count or (cnt == best_count and r < best_reassign)))):
            best_value = v
            best_count = cnt
            best_reassign = r

    essential_mask = full
    first = True
    best_duty = INF
    for mask in range(size):
        if (dp_rc[mask] < INF and value_sum[mask] == best_value and
                bit_count[mask] == best_count and dp_rc[mask] == best_reassign):
            if first:
                essential_mask = mask
                first = False
            else:
                essential_mask &= mask
            if dp_duty[mask] < best_duty:
                best_duty = dp_duty[mask]

    # Stage 2: restrict each crew/subset to its best route within the optimal duty cap.
    best_route = []
    for c in range(crew_count):
        br = [None] * size
        for mask, routes in all_routes[c].items():
            chosen = None
            chosen_key = None
            for route in routes:
                if route[0] <= best_duty:
                    key = (route[1], route[2])
                    if chosen_key is None or key < chosen_key:
                        chosen_key = key
                        chosen = route
            if chosen is not None:
                br[mask] = chosen
        best_route.append(br)

    # DP over crews in ascending ID order, minimizing reassignments, then
    # total travel, then lexicographic tuple of crew job sequences.
    state_rc = [INF] * size
    state_travel = [INF] * size
    state_seq = [None] * size
    state_routes = [None] * size
    state_rc[0] = 0
    state_travel[0] = 0
    state_seq[0] = ()
    state_routes[0] = ()

    for c in range(crew_count):
        next_rc = [INF] * size
        next_travel = [INF] * size
        next_seq = [None] * size
        next_routes = [None] * size
        br = best_route[c]
        rc = reassign_cost[c]
        for used in range(size):
            if state_rc[used] >= INF:
                continue
            rem = full ^ used
            sub = rem
            while True:
                route = br[sub]
                if route is not None:
                    union = used | sub
                    cand_rc = state_rc[used] + rc[sub]
                    cand_travel = state_travel[used] + route[1]
                    cand_seq = state_seq[used] + (route[2],)
                    if (cand_rc < next_rc[union] or
                            (cand_rc == next_rc[union] and
                             (cand_travel < next_travel[union] or
                              (cand_travel == next_travel[union] and
                               (next_seq[union] is None or cand_seq < next_seq[union]))))):
                        next_rc[union] = cand_rc
                        next_travel[union] = cand_travel
                        next_seq[union] = cand_seq
                        next_routes[union] = state_routes[used] + (route,)
                if sub == 0:
                    break
                sub = (sub - 1) & rem
        state_rc, state_travel, state_seq, state_routes = (
            next_rc, next_travel, next_seq, next_routes
        )

    final_mask = None
    final_key = None
    for mask in range(size):
        if (state_rc[mask] == best_reassign and value_sum[mask] == best_value
                and bit_count[mask] == best_count):
            key = (state_travel[mask], state_seq[mask])
            if final_key is None or key < final_key:
                final_key = key
                final_mask = mask

    chosen_routes = state_routes[final_mask]
    max_duty = 0
    total_travel = 0
    out_routes = []
    for c, crew in enumerate(crews):
        route = chosen_routes[c]
        duty, travel_sum, seq, starts, ret = route
        if duty > max_duty:
            max_duty = duty
        total_travel += travel_sum
        visits = [[seq[i], starts[i]] for i in range(len(seq))]
        out_routes.append([crew["id"], visits, ret])

    unserved = sorted(jobs[i]["id"] for i in range(n) if not (final_mask & (1 << i)))
    essential = sorted(jobs[i]["id"] for i in range(n) if essential_mask & (1 << i))

    return {
        "score": [best_value, best_count, best_reassign, max_duty, total_travel],
        "routes": out_routes,
        "unserved": unserved,
        "essential": essential,
    }


def main():
    requests = json.load(sys.stdin)
    json.dump([dispatch(req) for req in requests], sys.stdout)


if __name__ == "__main__":
    main()
