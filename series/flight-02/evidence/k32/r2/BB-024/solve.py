"""Optimal field-team dispatcher via Pareto DP over served-job subsets."""
import json
import sys


def dominates(a, b):
    return (a[0] <= b[0] and a[1] <= b[1] and a[2] <= b[2]
            and a[3] <= b[3] and a[4] <= b[4] and a[5] <= b[5])


def pareto_filter(items):
    # items: list of (key6, payload); component-wise dominance, lex-sort puts dominators first
    items.sort(key=lambda x: x[0])
    kept = []
    for cand in items:
        ck = cand[0]
        dominated = False
        for k in kept:
            if dominates(k[0], ck):
                dominated = True
                break
        if not dominated:
            kept.append(cand)
    return kept


def dispatch(req):
    travel = req['travel']
    jobs = req['jobs']
    n = len(jobs)
    crews = sorted(req['crews'], key=lambda c: c['id'])
    m = len(crews)

    job_sites = [j['site'] for j in jobs]
    job_durs = [j['duration'] for j in jobs]
    job_wins = [j['windows'] for j in jobs]
    job_ids = [j['id'] for j in jobs]

    neg_val = [0] * (1 << n)
    cnt_mask = [0] * (1 << n)
    for mask in range(1, 1 << n):
        lb = mask & -mask
        j = lb.bit_length() - 1
        prev = mask ^ lb
        neg_val[mask] = neg_val[prev] - jobs[j]['value']
        cnt_mask[mask] = cnt_mask[prev] + 1

    # Per crew: candidates per mask (non-dominated on duty, travel, seq_ids)
    crew_lists = []
    for c in crews:
        base = c['base']
        s_start, s_end = c['shift']
        cskills = set(c['skills'])
        can_do = [cskills >= set(j['skills']) for j in jobs]
        groups = {}

        def dfs(mask, cur_site, now, trav, seq_ids, visits_t):
            back = travel[cur_site][base]
            ret = now + back
            if ret <= s_end:
                duty = ret - s_start
                k = (duty, trav + back, seq_ids)
                groups.setdefault(mask, []).append((k, visits_t, ret))
            if len(seq_ids) >= 5:
                return
            for j in range(n):
                bit = 1 << j
                if (mask & bit) or not can_do[j]:
                    continue
                site = job_sites[j]
                leg = travel[cur_site][site]
                arrival = now + leg
                dur = job_durs[j]
                best_t = None
                for lo, hi in job_wins[j]:
                    t0 = arrival if arrival > lo else lo
                    if t0 + dur <= hi and (best_t is None or t0 < best_t):
                        best_t = t0
                if best_t is None:
                    continue
                finish = best_t + dur
                if finish > s_end:
                    continue
                dfs(mask | bit, site, finish, trav + leg,
                    seq_ids + (job_ids[j],), visits_t + ((job_ids[j], best_t),))

        dfs(0, base, s_start, 0, (), ())

        cand_entries = []
        for mask, items in groups.items():
            # Filter on 3-dim key (duty, travel, seq_ids) padded to 6 for dominates
            pitems = [((k[0], k[1], k[2], 0, 0, ()), (k, vt, ret)) for k, vt, ret in items]
            kept = pareto_filter(pitems)
            nv = neg_val[mask]
            nc = -cnt_mask[mask]
            # reassignments for this crew
            reas = 0
            mm = mask
            while mm:
                lb = mm & -mm
                j = lb.bit_length() - 1
                pref = jobs[j]['preferred']
                if pref is not None and pref != c['id']:
                    reas += 1
                mm ^= lb
            for _, (k, vt, ret) in kept:
                # entry: (cmask, nv, nc, reas, duty, travel, seq_ids, visits_t, ret)
                cand_entries.append((mask, nv, nc, reas, k[0], k[1], k[2], vt, ret))
        crew_lists.append(cand_entries)

    # DP over crews in ascending crew ID order
    dp = {0: [((0, 0, 0, 0, 0, ()), ())]}
    for c_idx in range(m):
        new_raw = {}
        cands = crew_lists[c_idx]
        for used_mask, states in dp.items():
            for st_key, st_routes in states:
                v0, n0, r0, p0, t0, s0 = st_key
                for (cm, nv, nc, reas, duty, trv, sids, vt, ret) in cands:
                    if cm & used_mask:
                        continue
                    nk = (v0 + nv, n0 + nc, r0 + reas,
                          p0 if p0 >= duty else duty, t0 + trv, s0 + (sids,))
                    nr = st_routes + ((vt, ret),)
                    nm = used_mask | cm
                    lst = new_raw.get(nm)
                    if lst is None:
                        new_raw[nm] = [(nk, nr)]
                    else:
                        lst.append((nk, nr))
        dp = {nm: pareto_filter(lst) for nm, lst in new_raw.items()}

    best_key = None
    best_routes = None
    best_mask = 0
    inter_mask = (1 << n) - 1
    target123 = None

    for used_mask, states in dp.items():
        for k, rts in states:
            if best_key is None or k < best_key:
                best_key = k
                best_routes = rts
                best_mask = used_mask

    target123 = (best_key[0], best_key[1], best_key[2])
    first = True
    for used_mask, states in dp.items():
        for k, rts in states:
            if (k[0], k[1], k[2]) == target123:
                if first:
                    inter_mask = used_mask
                    first = False
                else:
                    inter_mask &= used_mask

    routes_out = []
    for i, c in enumerate(crews):
        vt, ret = best_routes[i]
        routes_out.append([c['id'], [[jid, t] for jid, t in vt], ret])

    score = [-best_key[0], -best_key[1], best_key[2], best_key[3], best_key[4]]
    unserved = sorted(job_ids[j] for j in range(n) if not (best_mask & (1 << j)))
    essential = sorted(job_ids[j] for j in range(n) if inter_mask & (1 << j))
    return dict(score=score, routes=routes_out, unserved=unserved, essential=essential)


json.dump([dispatch(r) for r in json.load(sys.stdin)], sys.stdout)
