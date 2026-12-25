"""Optimal multi-crew dispatcher under lexicographic criteria 1-6."""
import json
import sys


def dispatch(req):
    travel = req['travel']
    crews = sorted(req['crews'], key=lambda c: c['id'])
    jobs = sorted(req['jobs'], key=lambda j: j['id'])
    num_crews = len(crews)
    num_jobs = len(jobs)

    j_id = [j['id'] for j in jobs]
    j_site = [j['site'] for j in jobs]
    j_dur = [j['duration'] for j in jobs]
    j_val = [j['value'] for j in jobs]
    j_pref = [j['preferred'] for j in jobs]
    j_skills = [set(j['skills']) for j in jobs]
    j_windows = []
    for i, j in enumerate(jobs):
        dur = j_dur[i]
        wins = sorted((lo, hi) for lo, hi in j['windows'] if lo + dur <= hi)
        j_windows.append(wins)

    num_masks = 1 << num_jobs
    mask_val = [0] * num_masks
    mask_cnt = [0] * num_masks
    for i in range(num_jobs):
        bit = 1 << i
        val = j_val[i]
        for m in range(bit):
            nm = m | bit
            mask_val[nm] = mask_val[m] + val
            mask_cnt[nm] = mask_cnt[m] + 1

    pareto = []
    reassign = []

    for c_idx, crew in enumerate(crews):
        c_id = crew['id']
        base = crew['base']
        start, end = crew['shift']
        c_skills = set(crew['skills'])

        eligible = [i for i in range(num_jobs) if j_skills[i] <= c_skills and j_windows[i]]

        raw_by_mask = {0: [(0, 0, (), (), start)]}

        def dfs(depth, now, site, dist, mask, seq, starts):
            row = travel[site]
            for i in eligible:
                bit = 1 << i
                if mask & bit:
                    continue
                nsite = j_site[i]
                leg = row[nsite]
                arr = now + leg
                dur = j_dur[i]
                t = -1
                for lo, hi in j_windows[i]:
                    cand = arr if arr > lo else lo
                    if cand + dur <= hi:
                        t = cand
                        break
                if t < 0:
                    continue
                fin = t + dur
                if fin > end:
                    continue
                ndist = dist + leg
                nmask = mask | bit
                nseq = seq + (j_id[i],)
                nstarts = starts + (t,)
                back = travel[nsite][base]
                ret = fin + back
                if ret <= end:
                    lst = raw_by_mask.get(nmask)
                    entry = (ret - start, ndist + back, nseq, nstarts, ret)
                    if lst is None:
                        raw_by_mask[nmask] = [entry]
                    else:
                        lst.append(entry)
                if depth + 1 < 5:
                    dfs(depth + 1, fin, nsite, ndist, nmask, nseq, nstarts)

        if eligible:
            dfs(0, start, base, 0, 0, (), ())

        c_pareto = {}
        c_reassign = {}
        for m, routes_m in raw_by_mask.items():
            if len(routes_m) > 1:
                routes_m.sort(key=lambda r: (r[0], r[1], r[2]))
                kept = []
                min_tr = 10**18
                min_tr_seq = None
                for r in routes_m:
                    tr = r[1]
                    if tr < min_tr:
                        kept.append(r)
                        min_tr = tr
                        min_tr_seq = r[2]
                    elif tr == min_tr and r[2] < min_tr_seq:
                        kept.append(r)
                        min_tr_seq = r[2]
                c_pareto[m] = kept
            else:
                c_pareto[m] = routes_m

            chg = 0
            for i in range(num_jobs):
                if (m >> i) & 1:
                    pref = j_pref[i]
                    if pref is not None and pref != c_id:
                        chg += 1
            c_reassign[m] = chg

        pareto.append(c_pareto)
        reassign.append(c_reassign)

    # Phase 1: DP over crews for Criteria 1-3 and essential jobs
    dp = {0: (0, [()])}
    for c_idx in range(num_crews):
        next_dp = {}
        c_reassign = reassign[c_idx]
        c_masks = list(pareto[c_idx].keys())
        for u, (r_so_far, tuples_so_far) in dp.items():
            for m in c_masks:
                if u & m:
                    continue
                nu = u | m
                nr = r_so_far + c_reassign[m]
                existing = next_dp.get(nu)
                if existing is None or nr < existing[0]:
                    next_dp[nu] = (nr, [t + (m,) for t in tuples_so_far])
                elif nr == existing[0]:
                    existing[1].extend(t + (m,) for t in tuples_so_far)
        dp = next_dp

    best_123 = None
    for total_m, (min_r, _) in dp.items():
        cand = (mask_val[total_m], mask_cnt[total_m], -min_r)
        if best_123 is None or cand > best_123:
            best_123 = cand

    best_val, best_cnt, neg_best_r = best_123
    best_r = -neg_best_r

    essential_mask = (1 << num_jobs) - 1
    tied_masks = []
    for total_m, (min_r, _) in dp.items():
        if (mask_val[total_m], mask_cnt[total_m], -min_r) == best_123:
            essential_mask &= total_m
            tied_masks.append(total_m)

    essential = [j_id[i] for i in range(num_jobs) if (essential_mask >> i) & 1]

    # Phase 2: Find globally best plan on Criteria 4-6 among plans achieving best_123
    best_456 = None
    best_routes = None
    best_total_mask = 0

    if num_crews == 1:
        p0 = pareto[0]
        for total_m in tied_masks:
            for (m0,) in dp[total_m][1]:
                for r0 in p0[m0]:
                    if best_456 is not None and r0[0] > best_456[0]:
                        break
                    cand = (r0[0], r0[1], (r0[2],))
                    if best_456 is None or cand < best_456:
                        best_456 = cand
                        best_routes = (r0,)
                        best_total_mask = total_m
    elif num_crews == 2:
        p0, p1 = pareto[0], pareto[1]
        for total_m in tied_masks:
            for m0, m1 in dp[total_m][1]:
                list0 = p0[m0]
                list1 = p1[m1]
                if best_456 is not None:
                    bp, bd, _ = best_456
                    lb_p = list0[0][0] if list0[0][0] >= list1[0][0] else list1[0][0]
                    if lb_p > bp:
                        continue
                    if lb_p == bp and list0[-1][1] + list1[-1][1] > bd:
                        continue
                for r0 in list0:
                    if best_456 is not None and r0[0] > best_456[0]:
                        break
                    for r1 in list1:
                        if best_456 is not None and r1[0] > best_456[0]:
                            break
                        pk = r0[0] if r0[0] >= r1[0] else r1[0]
                        tr = r0[1] + r1[1]
                        cand = (pk, tr, (r0[2], r1[2]))
                        if best_456 is None or cand < best_456:
                            best_456 = cand
                            best_routes = (r0, r1)
                            best_total_mask = total_m
    else:
        p0, p1, p2 = pareto[0], pareto[1], pareto[2]
        for total_m in tied_masks:
            for m0, m1, m2 in dp[total_m][1]:
                list0 = p0[m0]
                list1 = p1[m1]
                list2 = p2[m2]
                if best_456 is not None:
                    bp, bd, _ = best_456
                    lb_p = list0[0][0]
                    if list1[0][0] > lb_p:
                        lb_p = list1[0][0]
                    if list2[0][0] > lb_p:
                        lb_p = list2[0][0]
                    if lb_p > bp:
                        continue
                    if lb_p == bp and list0[-1][1] + list1[-1][1] + list2[-1][1] > bd:
                        continue
                for r0 in list0:
                    if best_456 is not None and r0[0] > best_456[0]:
                        break
                    for r1 in list1:
                        if best_456 is not None and r1[0] > best_456[0]:
                            break
                        pk01 = r0[0] if r0[0] >= r1[0] else r1[0]
                        tr01 = r0[1] + r1[1]
                        for r2 in list2:
                            if best_456 is not None and r2[0] > best_456[0]:
                                break
                            pk = pk01 if pk01 >= r2[0] else r2[0]
                            tr = tr01 + r2[1]
                            cand = (pk, tr, (r0[2], r1[2], r2[2]))
                            if best_456 is None or cand < best_456:
                                best_456 = cand
                                best_routes = (r0, r1, r2)
                                best_total_mask = total_m

    best_peak, best_dist, _ = best_456
    out_routes = []
    for c_idx, crew in enumerate(crews):
        r = best_routes[c_idx]
        visits = [[jid, st] for jid, st in zip(r[2], r[3])]
        out_routes.append([crew['id'], visits, r[4]])

    unserved = [j_id[i] for i in range(num_jobs) if not ((best_total_mask >> i) & 1)]

    return {
        'score': [best_val, best_cnt, best_r, best_peak, best_dist],
        'routes': out_routes,
        'unserved': unserved,
        'essential': essential,
    }


json.dump([dispatch(r) for r in json.load(sys.stdin)], sys.stdout)
