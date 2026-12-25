"""Exact global field-team dispatcher."""
import json
import sys


def dominates(a, b):
    return a[0] <= b[0] and a[1] <= b[1] and (a[1] < b[1] or a[2] <= b[2])


def add_cand(lst, x):
    for a in lst:
        if dominates(a, x):
            return
    lst[:] = [b for b in lst if not dominates(x, b)]
    lst.append(x)


def dispatch(req):
    travel = req['travel']
    jobs = req['jobs']
    n = len(jobs)
    crews = sorted(req['crews'], key=lambda c: c['id'])
    k = len(crews)

    job_ids = [j['id'] for j in jobs]
    job_sites = [j['site'] for j in jobs]
    job_vals = [j['value'] for j in jobs]
    job_durs = [j['duration'] for j in jobs]
    job_wins = [[(w[0], w[1]) for w in j['windows']] for j in jobs]
    job_skills = [set(j['skills']) for j in jobs]
    job_pref = [j['preferred'] for j in jobs]

    size = 1 << n
    mask_cnt = [0] * size
    mask_val = [0] * size
    for m in range(1, size):
        low = m & -m
        j = low.bit_length() - 1
        prev = m ^ low
        mask_cnt[m] = mask_cnt[prev] + 1
        mask_val[m] = mask_val[prev] + job_vals[j]

    masks_le5 = [m for m in range(size) if mask_cnt[m] <= 5]

    crew_opts = []
    for crew in crews:
        cid = crew['id']
        cbase = crew['base']
        cstart, cend = crew['shift']
        cskills = set(crew['skills'])
        can_do = [job_skills[j] <= cskills for j in range(n)]

        r_reassign = [0] * size
        for m in masks_le5:
            if m:
                low = m & -m
                j = low.bit_length() - 1
                prev = m ^ low
                r_reassign[m] = r_reassign[prev] + (1 if (job_pref[j] is not None and job_pref[j] != cid) else 0)

        raw = {}

        def dfs(mask, site, now, dist, seq, visits):
            for j in range(n):
                bit = 1 << j
                if mask & bit or not can_do[j]:
                    continue
                leg = travel[site][job_sites[j]]
                arr = now + leg
                dur = job_durs[j]
                best_t = None
                for lo, hi in job_wins[j]:
                    t = arr if arr > lo else lo
                    if t + dur <= hi and (best_t is None or t < best_t):
                        best_t = t
                if best_t is None:
                    continue
                finish = best_t + dur
                j_site = job_sites[j]
                new_mask = mask | bit
                new_dist = dist + leg
                ret_leg = travel[j_site][cbase]
                ret = finish + ret_leg
                new_seq = seq + (job_ids[j],)
                new_visits = visits + [[job_ids[j], best_t]]
                if ret <= cend:
                    raw.setdefault(new_mask, []).append(
                        (ret - cstart, new_dist + ret_leg, new_seq, new_visits, ret)
                    )
                if mask_cnt[new_mask] < 5:
                    dfs(new_mask, j_site, finish, new_dist, new_seq, new_visits)

        dfs(0, cbase, cstart, 0, (), [])

        opts_for_crew = [(0, 0, [(0, 0, (), [], cstart)])]
        for m in masks_le5:
            if m == 0:
                continue
            rlist = raw.get(m)
            if not rlist:
                continue
            rlist.sort(key=lambda x: (x[0], x[1], x[2]))
            antichain = []
            for cand in rlist:
                add_cand(antichain, cand)
            if antichain:
                opts_for_crew.append((m, r_reassign[m], antichain))
        crew_opts.append(opts_for_crew)

    dp = {(0, 0): [(0, 0, (), ())]}
    for i in range(k):
        next_dp = {}
        opts = crew_opts[i]
        for (pmask, pr), states in dp.items():
            for m, r_add, cand_list in opts:
                if pmask & m:
                    continue
                key = (pmask | m, pr + r_add)
                bucket = next_dp.get(key)
                if bucket is None:
                    bucket = []
                    next_dp[key] = bucket
                for st in states:
                    m0, t0, s0, d0 = st
                    for cand in cand_list:
                        duty, tr, seq_t, visits, ret_t = cand
                        new_st = (
                            m0 if m0 >= duty else duty,
                            t0 + tr,
                            s0 + (seq_t,),
                            d0 + ((visits, ret_t),),
                        )
                        add_cand(bucket, new_st)
        dp = next_dp

    best123 = None
    and_masks = size - 1
    for (smask, r), cands in dp.items():
        if not cands:
            continue
        k123 = (-mask_val[smask], -mask_cnt[smask], r)
        if best123 is None or k123 < best123:
            best123 = k123
            and_masks = smask
        elif k123 == best123:
            and_masks &= smask

    best_key = None
    best_state = None
    best_smask = 0
    best_r = 0
    for (smask, r), cands in dp.items():
        k123 = (-mask_val[smask], -mask_cnt[smask], r)
        if k123 != best123:
            continue
        for st in cands:
            full_key = (k123[0], k123[1], k123[2], st[0], st[1], st[2])
            if best_key is None or full_key < best_key:
                best_key = full_key
                best_state = st
                best_smask = smask
                best_r = r

    max_duty, total_travel, _seqs, details = best_state
    routes = []
    for i, crew in enumerate(crews):
        visits, ret_t = details[i]
        routes.append([crew['id'], visits, ret_t])

    unserved = sorted(job_ids[j] for j in range(n) if not (best_smask & (1 << j)))
    essential = sorted(job_ids[j] for j in range(n) if and_masks & (1 << j))

    return {
        'score': [mask_val[best_smask], mask_cnt[best_smask], best_r, max_duty, total_travel],
        'routes': routes,
        'unserved': unserved,
        'essential': essential,
    }


json.dump([dispatch(r) for r in json.load(sys.stdin)], sys.stdout)
