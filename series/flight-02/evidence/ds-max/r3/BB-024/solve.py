"""Exact dispatch solver for field teams."""
import json
import sys


def earliest_start(job, arrival):
    dur = job["duration"]
    best = None
    for lo, hi in job["windows"]:
        t = arrival if arrival > lo else lo
        if t + dur <= hi and (best is None or t < best):
            best = t
    return best


def pareto_front(options):
    """Keep options not dominated on (first, second, tuple tie-break)."""
    best = {}
    for a, b, c in options:
        key = (a, b)
        prev = best.get(key)
        if prev is None or c < prev:
            best[key] = c

    groups = {}
    for (a, b), c in best.items():
        groups.setdefault(b, []).append((a, c))

    result = []
    min_a = None
    for b in sorted(groups):
        items = sorted(groups[b])
        min_c = None
        kept = []
        for a, c in items:
            if min_c is not None and c >= min_c:
                continue
            if min_a is not None and a >= min_a:
                continue
            kept.append((a, b, c))
            if min_c is None or c < min_c:
                min_c = c
        if kept:
            first_a = kept[0][0]
            if min_a is None or first_a < min_a:
                min_a = first_a
            result.extend(kept)
    return result


def build_crew_options(crew, jobs, travel):
    start, end = crew["shift"]
    base = crew["base"]
    skills = set(crew["skills"])
    eligible = [i for i, job in enumerate(jobs) if set(job["skills"]) <= skills]

    raw = {}

    def record(mask, duty, dist, seq):
        raw.setdefault(mask, []).append((duty, dist, seq))

    record(0, 0, 0, ())

    def dfs(seq, mask, now, site, dist):
        back = travel[site][base]
        ret = now + back
        if ret <= end:
            record(mask, ret - start, dist + back, seq)
        if len(seq) >= 5:
            return
        for idx in eligible:
            bit = 1 << idx
            if mask & bit:
                continue
            job = jobs[idx]
            leg = travel[site][job["site"]]
            st = earliest_start(job, now + leg)
            if st is None:
                continue
            finish = st + job["duration"]
            if finish > end:
                continue
            dfs(seq + (idx,), mask | bit, finish, job["site"], dist + leg)

    for idx in eligible:
        job = jobs[idx]
        leg = travel[base][job["site"]]
        st = earliest_start(job, start + leg)
        if st is None:
            continue
        finish = st + job["duration"]
        if finish > end:
            continue
        dfs((idx,), 1 << idx, finish, job["site"], leg)

    return {mask: pareto_front(lst) for mask, lst in raw.items()}


def dispatch(req):
    travel = req["travel"]
    crews = sorted(req["crews"], key=lambda crew: crew["id"])
    jobs = sorted(req["jobs"], key=lambda job: job["id"])
    n = len(jobs)
    m = len(crews)
    size = 1 << n
    full_mask = size - 1

    values = [0] * size
    counts = [0] * size
    for mask in range(1, size):
        lsb = mask & -mask
        idx = lsb.bit_length() - 1
        prev = mask ^ lsb
        values[mask] = values[prev] + jobs[idx]["value"]
        counts[mask] = counts[prev] + 1

    costs = []
    for crew in crews:
        bit_cost = [
            1 if job["preferred"] is not None and job["preferred"] != crew["id"] else 0
            for job in jobs
        ]
        arr = [0] * size
        for mask in range(1, size):
            lsb = mask & -mask
            idx = lsb.bit_length() - 1
            arr[mask] = arr[mask ^ lsb] + bit_cost[idx]
        costs.append(arr)

    crew_opts = [build_crew_options(crew, jobs, travel) for crew in crews]
    min_duty = []
    for opts in crew_opts:
        min_duty.append({mask: min(opt[0] for opt in lst) for mask, lst in opts.items()})

    # First pass: primary criteria and minimal possible peak duty among them.
    stages_r = [{0: 0}]
    stages_p = [{0: 0}]
    dp_r = {0: 0}
    dp_p = {0: 0}
    for c in range(m):
        md_map = min_duty[c]
        cost_c = costs[c]
        nxt = {}
        for mask, r in dp_r.items():
            p = dp_p[mask]
            comp = full_mask ^ mask
            sub = comp
            while True:
                md = md_map.get(sub)
                if md is not None:
                    nm = mask | sub
                    rr = r + cost_c[sub]
                    pp = p if p >= md else md
                    old = nxt.get(nm)
                    if old is None or rr < old[0] or (rr == old[0] and pp < old[1]):
                        nxt[nm] = (rr, pp)
                if sub == 0:
                    break
                sub = (sub - 1) & comp
        dp_r = {nm: val[0] for nm, val in nxt.items()}
        dp_p = {nm: val[1] for nm, val in nxt.items()}
        stages_r.append(dp_r)
        stages_p.append(dp_p)

    reachable = list(dp_r.keys())
    best_value = max(values[mask] for mask in reachable)
    by_value = [mask for mask in reachable if values[mask] == best_value]
    best_count = max(counts[mask] for mask in by_value)
    by_vc = [mask for mask in by_value if counts[mask] == best_count]
    best_reassign = min(dp_r[mask] for mask in by_vc)
    optimal_masks = [mask for mask in by_vc if dp_r[mask] == best_reassign]
    best_peak = min(dp_p[mask] for mask in optimal_masks)

    essential_mask = optimal_masks[0]
    for mask in optimal_masks[1:]:
        essential_mask &= mask

    # Second pass: under the optimal peak bound, minimise travel, then lex routes.
    best_under = []
    for c in range(m):
        d = {}
        for s, lst in crew_opts[c].items():
            cand = None
            for duty, dist, seq in lst:
                if duty <= best_peak:
                    key = (dist, seq)
                    if cand is None or key < cand:
                        cand = key
            if cand is not None:
                d[s] = cand
        best_under.append(d)

    cur = {0: (0, ())}
    for c in range(m):
        nxt = {}
        r_stage = stages_r[c]
        r_next = stages_r[c + 1]
        cost_c = costs[c]
        opt_map = best_under[c]
        for mask, (trav, seqs) in cur.items():
            r = r_stage[mask]
            comp = full_mask ^ mask
            sub = comp
            while True:
                opt = opt_map.get(sub)
                if opt is not None:
                    nm = mask | sub
                    rr = r + cost_c[sub]
                    if rr == r_next.get(nm):
                        dist, seq = opt
                        nt = trav + dist
                        ns = seqs + (seq,)
                        old = nxt.get(nm)
                        if old is None or nt < old[0] or (nt == old[0] and ns < old[1]):
                            nxt[nm] = (nt, ns)
                if sub == 0:
                    break
                sub = (sub - 1) & comp
        cur = nxt

    chosen_mask = None
    chosen_seqs = None
    chosen_key = None
    for mask in optimal_masks:
        state = cur.get(mask)
        if state is None:
            continue
        key = state
        if chosen_key is None or key < chosen_key:
            chosen_key = key
            chosen_mask = mask
            chosen_seqs = state[1]

    routes = []
    peak_actual = 0
    travel_actual = 0
    for c, crew in enumerate(crews):
        start, end = crew["shift"]
        base = crew["base"]
        seq = chosen_seqs[c]
        now = start
        site = base
        visits = []
        dist = 0
        for idx in seq:
            job = jobs[idx]
            leg = travel[site][job["site"]]
            st = earliest_start(job, now + leg)
            visits.append([job["id"], st])
            now = st + job["duration"]
            site = job["site"]
            dist += leg
        ret = now + travel[site][base]
        dist += travel[site][base]
        duty = ret - start
        if duty > peak_actual:
            peak_actual = duty
        travel_actual += dist
        routes.append([crew["id"], visits, ret])

    unserved = [jobs[i]["id"] for i in range(n) if not ((chosen_mask >> i) & 1)]
    essential = [jobs[i]["id"] for i in range(n) if (essential_mask >> i) & 1]

    return {
        "score": [best_value, best_count, best_reassign, peak_actual, travel_actual],
        "routes": routes,
        "unserved": unserved,
        "essential": essential,
    }


def main():
    requests = json.load(sys.stdin)
    json.dump([dispatch(req) for req in requests], sys.stdout)


if __name__ == "__main__":
    main()
