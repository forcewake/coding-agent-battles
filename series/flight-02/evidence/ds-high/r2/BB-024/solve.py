"""Exact field-team scheduler with global objective and essential jobs."""
import bisect
import json
import sys


def solve_request(req):
    travel = req["travel"]
    crews = sorted(req["crews"], key=lambda c: c["id"])
    jobs = req["jobs"]
    J = len(jobs)
    N = 1 << J
    ALL = N - 1

    job_ids = [j["id"] for j in jobs]
    job_values = [j["value"] for j in jobs]
    job_sites = [j["site"] for j in jobs]
    job_durs = [j["duration"] for j in jobs]
    job_prefs = [j.get("preferred") for j in jobs]
    job_skills = [set(j["skills"]) for j in jobs]
    job_windows = [sorted(j["windows"], key=lambda w: (w[0], w[1])) for j in jobs]

    popcount = [0] * N
    value_sum = [0] * N
    for mask in range(1, N):
        low = mask & -mask
        idx = low.bit_length() - 1
        prev = mask ^ low
        popcount[mask] = popcount[prev] + 1
        value_sum[mask] = value_sum[prev] + job_values[idx]

    crew_datas = []  # (bad_mask, [(subset_mask, min_duty, duties, prefix_best)])
    for crew in crews:
        base = crew["base"]
        start, end = crew["shift"]
        crew_skills = set(crew["skills"])
        allowed = [i for i in range(J) if job_skills[i] <= crew_skills]

        bad_mask = 0
        for i in range(J):
            pref = job_prefs[i]
            if pref is not None and pref != crew["id"]:
                bad_mask |= 1 << i

        # Empty route is always available.
        candidates = {0: [(0, 0, (), (), start)]}
        seq_ids = []
        starts = []

        def dfs(used, depth, site, current_time, travel_so_far):
            if depth > 0:
                back = travel[site][base]
                return_time = current_time + back
                if return_time <= end:
                    option = (
                        return_time - start,
                        travel_so_far + back,
                        tuple(seq_ids),
                        tuple(starts),
                        return_time,
                    )
                    candidates.setdefault(used, []).append(option)
            if depth == 5 or current_time > end:
                return
            for j in allowed:
                bit = 1 << j
                if used & bit:
                    continue
                leg = travel[site][job_sites[j]]
                arrival = current_time + leg
                dur = job_durs[j]
                service = None
                for lo, hi in job_windows[j]:
                    t = arrival if arrival > lo else lo
                    if t + dur <= hi:
                        service = t
                        break
                if service is None:
                    continue
                finish = service + dur
                if finish > end:
                    continue
                seq_ids.append(job_ids[j])
                starts.append((job_ids[j], service))
                dfs(used | bit, depth + 1, job_sites[j], finish,
                    travel_so_far + leg)
                starts.pop()
                seq_ids.pop()

        dfs(0, 0, base, start, 0)

        feasible = []
        for mask, options in candidates.items():
            options.sort(key=lambda o: (o[0], o[1], o[2]))
            kept = []
            min_travel = None
            min_seq = None
            for opt in options:
                t = opt[1]
                s = opt[2]
                keep = False
                if min_travel is None or t < min_travel:
                    keep = True
                elif t == min_travel and s < min_seq:
                    keep = True
                if keep:
                    kept.append(opt)
                    if min_travel is None or t < min_travel:
                        min_travel = t
                        min_seq = s
                    else:
                        min_seq = s
            duties = [o[0] for o in kept]
            prefix = []
            best = None
            for opt in kept:
                if best is None or (opt[1], opt[2]) < (best[1], best[2]):
                    best = opt
                prefix.append(best)
            feasible.append((mask, duties[0], duties, prefix))
        crew_datas.append((bad_mask, feasible))

    # DP for (minimum reassignments, minimum bottleneck duty) per served mask.
    dp = [None] * N
    dp[0] = (0, 0)
    for bad_mask, feasible in crew_datas:
        ndp = [None] * N
        for subset_mask, min_duty, _duties, _prefix in feasible:
            cost = popcount[subset_mask & bad_mask]
            comp = ALL ^ subset_mask
            sub = comp
            while True:
                state = dp[sub]
                if state is not None:
                    cand = (state[0] + cost,
                            state[1] if state[1] >= min_duty else min_duty)
                    new_mask = sub | subset_mask
                    cur = ndp[new_mask]
                    if cur is None or cand < cur:
                        ndp[new_mask] = cand
                if sub == 0:
                    break
                sub = (sub - 1) & comp
        dp = ndp

    best_value = -1
    best_count = -1
    opt_reassign = 10 ** 9
    for mask, state in enumerate(dp):
        if state is None:
            continue
        v = value_sum[mask]
        c = popcount[mask]
        r = state[0]
        if (v > best_value or
                (v == best_value and c > best_count) or
                (v == best_value and c == best_count and r < opt_reassign)):
            best_value = v
            best_count = c
            opt_reassign = r

    optimal_masks = []
    for mask, state in enumerate(dp):
        if (state is not None and value_sum[mask] == best_value
                and popcount[mask] == best_count
                and state[0] == opt_reassign):
            optimal_masks.append(mask)

    min_max_duty = min(dp[m][1] for m in optimal_masks)

    essential_mask = ALL
    for mask in optimal_masks:
        essential_mask &= mask
    essential = sorted(job_ids[i] for i in range(J)
                       if (essential_mask >> i) & 1)

    # With the bottleneck fixed, each crew/subset can use its best (travel, seq)
    # route that stays within that bottleneck.
    dp2 = [None] * N
    dp2[0] = (0, 0, (), ())
    for bad_mask, feasible in crew_datas:
        choices = []
        for subset_mask, _min_duty, duties, prefix in feasible:
            pos = bisect.bisect_right(duties, min_max_duty) - 1
            if pos >= 0:
                choices.append((subset_mask, popcount[subset_mask & bad_mask],
                                prefix[pos]))
        ndp = [None] * N
        for subset_mask, cost, opt in choices:
            opt_travel = opt[1]
            opt_seq = opt[2]
            comp = ALL ^ subset_mask
            sub = comp
            while True:
                state = dp2[sub]
                if state is not None:
                    new_mask = sub | subset_mask
                    nr = state[0] + cost
                    nt = state[1] + opt_travel
                    ns = state[2] + (opt_seq,)
                    cur = ndp[new_mask]
                    if cur is None or (nr, nt, ns) < (cur[0], cur[1], cur[2]):
                        ndp[new_mask] = (nr, nt, ns, state[3] + (opt,))
                if sub == 0:
                    break
                sub = (sub - 1) & comp
        dp2 = ndp

    best_state = None
    best_mask = None
    for mask in optimal_masks:
        state = dp2[mask]
        if state is None or state[0] != opt_reassign:
            continue
        if best_state is None or (state[1], state[2]) < (best_state[1], best_state[2]):
            best_state = state
            best_mask = mask

    routes_tuple = best_state[3]
    max_duty = max(opt[0] for opt in routes_tuple)
    total_travel = best_state[1]

    routes_out = []
    for idx, crew in enumerate(crews):
        opt = routes_tuple[idx]
        visits = [[job_id, t] for job_id, t in opt[3]]
        routes_out.append([crew["id"], visits, opt[4]])

    unserved = sorted(job_ids[i] for i in range(J)
                      if not ((best_mask >> i) & 1))

    return {
        "score": [best_value, best_count, opt_reassign, max_duty, total_travel],
        "routes": routes_out,
        "unserved": unserved,
        "essential": essential,
    }


def main():
    requests = json.load(sys.stdin)
    json.dump([solve_request(req) for req in requests], sys.stdout)


if __name__ == "__main__":
    main()
