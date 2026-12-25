"""Exact multi-crew field routing optimizer."""

import json
import sys

INF = 10**15


def earliest_start(arrival, duration, windows):
    best_t = INF
    for lo, hi in windows:
        t = arrival if arrival >= lo else lo
        if t + duration <= hi and t < best_t:
            best_t = t
    return best_t if best_t < INF else None


def build_crew_routes(crew, jobs, travel):
    N = len(jobs)
    base = crew["base"]
    shift_start, shift_end = crew["shift"]
    crew_skills = set(crew["skills"])
    crew_id = crew["id"]

    can_do = [set(j["skills"]).issubset(crew_skills) for j in jobs]
    job_sites = [j["site"] for j in jobs]
    job_durs = [j["duration"] for j in jobs]
    job_wins = [j["windows"] for j in jobs]
    reass_job = [
        1 if (j["preferred"] is not None and j["preferred"] != crew_id) else 0
        for j in jobs
    ]

    raw_by_mask = {0: [(0, 0, (), (), shift_start)]}

    def dfs(site, now, dist_so_far, mask, seq, visits, depth):
        if depth == 5:
            return
        row_travel = travel[site]
        for j in range(N):
            bit = 1 << j
            if (mask & bit) or not can_do[j]:
                continue
            jsite = job_sites[j]
            leg = row_travel[jsite]
            t = earliest_start(now + leg, job_durs[j], job_wins[j])
            if t is None:
                continue
            finish = t + job_durs[j]
            back_leg = travel[jsite][base]
            ret_time = finish + back_leg
            if ret_time > shift_end:
                continue

            nmask = mask | bit
            nseq = seq + (j,)
            nvisits = visits + ((j, t),)
            ndist = dist_so_far + leg
            tot_travel = ndist + back_leg
            duty = ret_time - shift_start

            lst = raw_by_mask.get(nmask)
            if lst is None:
                raw_by_mask[nmask] = [(duty, tot_travel, nseq, nvisits, ret_time)]
            else:
                lst.append((duty, tot_travel, nseq, nvisits, ret_time))

            dfs(jsite, finish, ndist, nmask, nseq, nvisits, depth + 1)

    dfs(base, shift_start, 0, 0, (), (), 0)

    pareto_by_mask = {}
    reass_by_mask = {}
    min_duty = {}
    min_travel = {}

    for mask, cands in raw_by_mask.items():
        if len(cands) > 1:
            cands.sort(key=lambda x: (x[0], x[1], x[2]))
            kept = []
            min_tr = INF
            best_seq_at_min_tr = None
            for item in cands:
                tr = item[1]
                sq = item[2]
                if tr < min_tr:
                    kept.append(item)
                    min_tr = tr
                    best_seq_at_min_tr = sq
                elif tr == min_tr and sq < best_seq_at_min_tr:
                    kept.append(item)
                    best_seq_at_min_tr = sq
            pareto_by_mask[mask] = kept
        else:
            pareto_by_mask[mask] = cands

        kept_list = pareto_by_mask[mask]
        min_duty[mask] = kept_list[0][0]
        min_travel[mask] = min(x[1] for x in kept_list)

        r = 0
        m = mask
        while m:
            lsb = m & -m
            j = lsb.bit_length() - 1
            r += reass_job[j]
            m ^= lsb
        reass_by_mask[mask] = r

    feas_masks = sorted(pareto_by_mask.keys())
    return feas_masks, pareto_by_mask, reass_by_mask, min_duty, min_travel


def dummy_crew_data():
    pareto = {0: [(0, 0, (), (), 0)]}
    return [0], pareto, {0: 0}, {0: 0}, {0: 0}


def dispatch(req):
    travel = req["travel"]
    crews = sorted(req["crews"], key=lambda c: c["id"])
    jobs = sorted(req["jobs"], key=lambda j: j["id"])
    C = len(crews)
    N = len(jobs)
    job_ids = [j["id"] for j in jobs]
    job_vals = [j["value"] for j in jobs]

    num_masks = 1 << N
    mask_val = [0] * num_masks
    mask_cnt = [0] * num_masks
    for m in range(1, num_masks):
        lsb = m & -m
        j = lsb.bit_length() - 1
        prev = m ^ lsb
        mask_val[m] = mask_val[prev] + job_vals[j]
        mask_cnt[m] = mask_cnt[prev] + 1

    crew_data = [build_crew_routes(c, jobs, travel) for c in crews]
    while len(crew_data) < 3:
        crew_data.append(dummy_crew_data())

    f0, p0, r0, md0, mt0 = crew_data[0]
    f1, p1, r1, md1, mt1 = crew_data[1]
    f2, p2, r2, md2, mt2 = crew_data[2]

    # Pass 1: Combine crew 0 and crew 1 into dp01[u01] = min(reass0 + reass1).
    dp01 = [INF] * num_masks
    for m0 in f0:
        rm0 = r0[m0]
        for m1 in f1:
            if m0 & m1:
                continue
            u01 = m0 | m1
            tot_r = rm0 + r1[m1]
            if tot_r < dp01[u01]:
                dp01[u01] = tot_r

    valid_u01 = [u for u in range(num_masks) if dp01[u] < INF]

    # Find optimal (value, count, -reassignments) across all 3 crews.
    best_123 = (-1, -1, -INF)
    for u01 in valid_u01:
        r01 = dp01[u01]
        for m2 in f2:
            if u01 & m2:
                continue
            u = u01 | m2
            key = (mask_val[u], mask_cnt[u], -(r01 + r2[m2]))
            if key > best_123:
                best_123 = key

    best_val, best_cnt, neg_best_reass = best_123
    best_reass = -neg_best_reass

    # Compute essential jobs mask and collect valid m2 per u01 for optimal Criteria 1-3.
    essential_mask = num_masks - 1
    good_m2_by_u01 = {}
    for u01 in valid_u01:
        r01 = dp01[u01]
        for m2 in f2:
            if u01 & m2:
                continue
            u = u01 | m2
            if (
                mask_val[u] == best_val
                and mask_cnt[u] == best_cnt
                and r01 + r2[m2] == best_reass
            ):
                essential_mask &= u
                lst = good_m2_by_u01.get(u01)
                if lst is None:
                    good_m2_by_u01[u01] = [m2]
                else:
                    lst.append(m2)

    # Pass 2: Evaluate Criteria 4-6 among plans tied on Criteria 1-3.
    best_peak = INF
    best_travel = INF
    best_seqs = None
    best_plan = None

    for m0 in f0:
        rm0 = r0[m0]
        d0_min = md0[m0]
        t0_min = mt0[m0]
        for m1 in f1:
            if m0 & m1:
                continue
            u01 = m0 | m1
            m2_list = good_m2_by_u01.get(u01)
            if m2_list is None:
                continue
            if rm0 + r1[m1] != dp01[u01]:
                continue

            d01_min = d0_min if d0_min >= md1[m1] else md1[m1]
            t01_min = t0_min + mt1[m1]
            cands0 = p0[m0]
            cands1 = p1[m1]

            for m2 in m2_list:
                lb_peak = d01_min if d01_min >= md2[m2] else md2[m2]
                if lb_peak > best_peak:
                    continue
                lb_tr = t01_min + mt2[m2]
                if lb_peak == best_peak and lb_tr > best_travel:
                    continue

                cands2 = p2[m2]
                for d0, tr0, sq0, vis0, ret0 in cands0:
                    if d0 > best_peak:
                        break
                    for d1, tr1, sq1, vis1, ret1 in cands1:
                        if d1 > best_peak:
                            break
                        d01 = d0 if d0 >= d1 else d1
                        tr01 = tr0 + tr1
                        if d01 == best_peak and tr01 + mt2[m2] > best_travel:
                            continue
                        for d2, tr2, sq2, vis2, ret2 in cands2:
                            if d2 > best_peak:
                                break
                            pk = d01 if d01 >= d2 else d2
                            tr = tr01 + tr2
                            if pk < best_peak:
                                best_peak = pk
                                best_travel = tr
                                best_seqs = (sq0, sq1, sq2)
                                best_plan = (
                                    (vis0, ret0),
                                    (vis1, ret1),
                                    (vis2, ret2),
                                    m0 | m1 | m2,
                                )
                            elif pk == best_peak:
                                if tr < best_travel:
                                    best_travel = tr
                                    best_seqs = (sq0, sq1, sq2)
                                    best_plan = (
                                        (vis0, ret0),
                                        (vis1, ret1),
                                        (vis2, ret2),
                                        m0 | m1 | m2,
                                    )
                                elif tr == best_travel:
                                    sqs = (sq0, sq1, sq2)
                                    if sqs < best_seqs:
                                        best_seqs = sqs
                                        best_plan = (
                                            (vis0, ret0),
                                            (vis1, ret1),
                                            (vis2, ret2),
                                            m0 | m1 | m2,
                                        )

    served_mask = best_plan[3]
    routes = []
    for c_idx in range(C):
        vis_tuple, ret_time = best_plan[c_idx]
        formatted_visits = [[job_ids[j], t] for j, t in vis_tuple]
        routes.append([crews[c_idx]["id"], formatted_visits, ret_time])

    unserved = [job_ids[j] for j in range(N) if not ((served_mask >> j) & 1)]
    essential = [job_ids[j] for j in range(N) if (essential_mask >> j) & 1]

    return {
        "score": [best_val, best_cnt, best_reass, best_peak, best_travel],
        "routes": routes,
        "unserved": unserved,
        "essential": essential,
    }


def main():
    reqs = json.load(sys.stdin)
    json.dump([dispatch(r) for r in reqs], sys.stdout)


if __name__ == "__main__":
    main()
