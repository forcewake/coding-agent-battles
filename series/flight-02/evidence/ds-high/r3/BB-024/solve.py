"""Exact dispatcher: globally optimal routes under the six ordered criteria."""
import json
import sys


def earliest_start(arrival, job):
    dur = job["duration"]
    best = None
    for lo, hi in job["windows"]:
        t = arrival if arrival >= lo else lo
        if t + dur <= hi:
            if best is None or t < best:
                best = t
    return best


def enumerate_routes(crew, jobs, travel, n, allowed_jobs):
    start, end = crew["shift"]
    base = crew["base"]
    by_mask = {}
    path_idx = []
    path_starts = []

    job_sites = [j["site"] for j in jobs]
    durations = [j["duration"] for j in jobs]
    windows = [j["windows"] for j in jobs]

    def dfs(site, time, travel_so_far, mask, depth):
        ret_leg = travel[site][base]
        rt = time + ret_leg
        if rt <= end:
            by_mask.setdefault(mask, []).append(
                (rt - start, travel_so_far + ret_leg, rt,
                 tuple(path_idx), tuple(path_starts))
            )
        if depth == 5:
            return
        for j in allowed_jobs:
            bit = 1 << j
            if mask & bit:
                continue
            leg = travel[site][job_sites[j]]
            arrival = time + leg
            dur = durations[j]
            es = None
            for lo, hi in windows[j]:
                t = arrival if arrival >= lo else lo
                if t + dur <= hi:
                    if es is None or t < es:
                        es = t
            if es is None:
                continue
            finish = es + dur
            if finish > end:
                continue
            path_idx.append(j)
            path_starts.append(es)
            dfs(job_sites[j], finish, travel_so_far + leg, mask | bit, depth + 1)
            path_idx.pop()
            path_starts.pop()

    dfs(base, start, 0, 0, 0)
    return by_mask


def solve(req):
    travel = req["travel"]
    jobs = req["jobs"]
    crews = sorted(req["crews"], key=lambda c: c["id"])
    n = len(jobs)
    m = len(crews)
    size = 1 << n
    job_ids = [j["id"] for j in jobs]
    INF = 10 ** 9

    val = [0] * size
    cnt = [0] * size
    for mask in range(1, size):
        low = mask & -mask
        j = low.bit_length() - 1
        prev = mask ^ low
        val[mask] = val[prev] + jobs[j]["value"]
        cnt[mask] = cnt[prev] + 1

    route_maps = []
    for crew in crews:
        skill = set(crew["skills"])
        allowed = [
            j for j in range(n)
            if all(s in skill for s in jobs[j]["skills"])
        ]
        route_maps.append(enumerate_routes(crew, jobs, travel, n, allowed))

    rcost = []
    for crew in crews:
        cid = crew["id"]
        bitcost = [0] * n
        for j in range(n):
            pref = jobs[j]["preferred"]
            if pref is not None and pref != cid:
                bitcost[j] = 1
        arr = [0] * size
        for mask in range(1, size):
            low = mask & -mask
            j = low.bit_length() - 1
            arr[mask] = arr[mask ^ low] + bitcost[j]
        rcost.append(arr)

    feasible_masks = [list(rm.keys()) for rm in route_maps]

    # Criteria 1-3: reachable served masks and minimum reassignments.
    dp = [INF] * size
    dp[0] = 0
    for c in range(m):
        masks_c = feasible_masks[c]
        rc = rcost[c]
        ndp = [INF] * size
        for used in range(size):
            base_cost = dp[used]
            if base_cost == INF:
                continue
            for mk in masks_c:
                if used & mk:
                    continue
                nu = used | mk
                nv = base_cost + rc[mk]
                if nv < ndp[nu]:
                    ndp[nu] = nv
        dp = ndp

    reachable = [mk for mk in range(size) if dp[mk] < INF]
    bestV = max(val[mk] for mk in reachable)
    bestC = max(cnt[mk] for mk in reachable if val[mk] == bestV)
    bestR = min(dp[mk] for mk in reachable
                if val[mk] == bestV and cnt[mk] == bestC)
    optimal_masks = [
        mk for mk in reachable
        if val[mk] == bestV and cnt[mk] == bestC and dp[mk] == bestR
    ]

    essential_mask = optimal_masks[0]
    for mk in optimal_masks[1:]:
        essential_mask &= mk
    essential = sorted(job_ids[j] for j in range(n) if (essential_mask >> j) & 1)

    min_duty = []
    for rm in route_maps:
        arr = [INF] * size
        for mk, routes in rm.items():
            md = INF
            for route in routes:
                if route[0] < md:
                    md = route[0]
            arr[mk] = md
        min_duty.append(arr)

    # Criterion 4: minimum possible maximum duty while keeping criteria 1-3.
    W = bestR + 1
    dp_m = {0: 0}
    for c in range(m):
        rc = rcost[c]
        mdarr = min_duty[c]
        opts = [(mk, rc[mk], mdarr[mk]) for mk in feasible_masks[c]]
        nd = {}
        for code, curmd in dp_m.items():
            used = code // W
            r = code - used * W
            for mk, rcm, mdm in opts:
                if used & mk:
                    continue
                r2 = r + rcm
                if r2 > bestR:
                    continue
                md2 = curmd if curmd >= mdm else mdm
                code2 = (used | mk) * W + r2
                prev = nd.get(code2)
                if prev is None or md2 < prev:
                    nd[code2] = md2
        dp_m = nd

    Mstar = INF
    for mk in optimal_masks:
        v = dp_m.get(mk * W + bestR)
        if v is not None and v < Mstar:
            Mstar = v

    # Per-mask minimum travel among routes with duty <= Mstar.
    min_trav = []
    for c in range(m):
        arr = [INF] * size
        for mk, routes in route_maps[c].items():
            best = INF
            for route in routes:
                if route[0] <= Mstar and route[1] < best:
                    best = route[1]
            arr[mk] = best
        min_trav.append(arr)

    # Criterion 5: minimum total travel under duty <= Mstar.
    dp_t = {0: 0}
    for c in range(m):
        rc = rcost[c]
        mt = min_trav[c]
        opts = [
            (mk, rc[mk], mt[mk])
            for mk in feasible_masks[c] if mt[mk] < INF
        ]
        nd = {}
        for code, curt in dp_t.items():
            used = code // W
            r = code - used * W
            for mk, rcm, tm in opts:
                if used & mk:
                    continue
                r2 = r + rcm
                if r2 > bestR:
                    continue
                t2 = curt + tm
                code2 = (used | mk) * W + r2
                prev = nd.get(code2)
                if prev is None or t2 < prev:
                    nd[code2] = t2
        dp_t = nd

    Tstar = INF
    for mk in optimal_masks:
        v = dp_t.get(mk * W + bestR)
        if v is not None and v < Tstar:
            Tstar = v

    # Best (lexicographically smallest) route per (crew, mask) under Mstar/T.
    options_all = []
    for c in range(m):
        opts = []
        rc = rcost[c]
        mt = min_trav[c]
        for mk, routes in route_maps[c].items():
            best_t = mt[mk]
            if best_t >= INF:
                continue
            best_route = None
            best_seq = None
            for route in routes:
                duty, trav, rt, seq_idx, starts = route
                if duty <= Mstar and trav == best_t:
                    seq_ids = tuple(job_ids[idx] for idx in seq_idx)
                    if best_seq is None or seq_ids < best_seq:
                        best_seq = seq_ids
                        best_route = route
            if best_route is not None:
                opts.append((best_seq, mk, rc[mk], best_t, best_route))
        opts.sort(key=lambda o: o[0])
        options_all.append(opts)

    # Suffix achievable combinations for greedy lexicographic minimization.
    suffix_sets = [None] * (m + 1)
    suffix_sets[m] = {(0, 0, 0)}
    for k in range(m - 1, 0, -1):
        nxt = suffix_sets[k + 1]
        cur = set()
        for opt in options_all[k]:
            msk, rck, tv = opt[1], opt[2], opt[3]
            for (u, r, t) in nxt:
                if msk & u:
                    continue
                rr = r + rck
                if rr > bestR:
                    continue
                tt = t + tv
                if tt > Tstar:
                    continue
                cur.add((msk | u, rr, tt))
        suffix_sets[k] = cur

    suffix_groups = [None] * (m + 1)
    for k in range(1, m + 1):
        g = {}
        for (u, r, t) in suffix_sets[k]:
            key = (r, t)
            s = g.get(key)
            if s is None:
                g[key] = {u}
            else:
                s.add(u)
        suffix_groups[k] = g

    # Criterion 6: greedy lexicographically smallest sequence list with feasible suffix.
    used_pre = 0
    r_pre = 0
    t_pre = 0
    chosen = []
    for i in range(m):
        g = suffix_groups[i + 1]
        chosen_opt = None
        for opt in options_all[i]:
            seq_ids, mk, rcm, tv, route = opt
            if used_pre & mk:
                continue
            r2 = r_pre + rcm
            if r2 > bestR:
                continue
            t2 = t_pre + tv
            if t2 > Tstar:
                continue
            need_r = bestR - r2
            need_t = Tstar - t2
            cand = g.get((need_r, need_t))
            if cand:
                u2 = used_pre | mk
                ok = False
                for uS in cand:
                    if uS & u2:
                        continue
                    u = u2 | uS
                    if val[u] == bestV and cnt[u] == bestC:
                        ok = True
                        break
                if ok:
                    chosen_opt = opt
                    used_pre = u2
                    r_pre = r2
                    t_pre = t2
                    chosen.append(route)
                    break
        if chosen_opt is None:
            raise RuntimeError("no optimal route found")

    routes_out = []
    for i in range(m):
        crew = crews[i]
        duty, trav, rt, seq_idx, starts = chosen[i]
        visits = [[job_ids[idx], st] for idx, st in zip(seq_idx, starts)]
        routes_out.append([crew["id"], visits, rt])

    unserved = sorted(
        job_ids[j] for j in range(n) if not ((used_pre >> j) & 1)
    )

    return {
        "score": [bestV, bestC, bestR, Mstar, Tstar],
        "routes": routes_out,
        "unserved": unserved,
        "essential": essential,
    }


def main():
    data = json.load(sys.stdin)
    json.dump([solve(r) for r in data], sys.stdout)


if __name__ == "__main__":
    main()
