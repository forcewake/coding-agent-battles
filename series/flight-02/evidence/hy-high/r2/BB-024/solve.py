"""Exact dispatcher for one-day field teams."""
import bisect
import json
import sys


def crew_routes(crew, jobs, travel):
    """Return Pareto-best routes per served-job mask for one crew."""
    cs = set(crew['skills'])
    shift_start, shift_end = crew['shift']
    base = crew['base']
    n = len(jobs)
    best = {}

    def visit(mask, seq, visits, now, site, travel_sum):
        return_time = now + travel[site][base]
        if return_time > shift_end:
            return
        duty = return_time - shift_start
        total_travel = travel_sum + travel[site][base]
        cand = (duty, total_travel, seq, tuple(visits), return_time)
        by_duty = best.get(mask)
        if by_duty is None:
            best[mask] = {duty: cand}
        else:
            old = by_duty.get(duty)
            if old is None or (total_travel, seq) < (old[1], old[2]):
                by_duty[duty] = cand

    def dfs(mask, seq, visits, now, site, travel_sum):
        visit(mask, seq, visits, now, site, travel_sum)
        if len(seq) == 5:
            return
        for j in range(n):
            bit = 1 << j
            if mask & bit:
                continue
            job = jobs[j]
            if not set(job['skills']) <= cs:
                continue
            leg = travel[site][job['site']]
            arrival = now + leg
            best_start = None
            for lo, hi in job['windows']:
                t = arrival if arrival > lo else lo
                if t + job['duration'] <= hi:
                    if best_start is None or t < best_start:
                        best_start = t
            if best_start is None:
                continue
            dfs(mask | bit, seq + (job['id'],),
                visits + ((job['id'], best_start),),
                best_start + job['duration'], job['site'], travel_sum + leg)

    dfs(0, (), (), shift_start, base, 0)

    pareto = {}
    for mask, by_duty in best.items():
        duties = []
        entries = []
        cur_key = None
        for duty in sorted(by_duty):
            cand = by_duty[duty]
            key = (cand[1], cand[2])
            if cur_key is None or key < cur_key:
                cur_key = key
                duties.append(duty)
                entries.append(cand)
        pareto[mask] = (duties, entries)
    return pareto


def dispatch(req):
    crews = sorted(req['crews'], key=lambda c: c['id'])
    jobs = sorted(req['jobs'], key=lambda j: j['id'])
    travel = req['travel']
    C = len(crews)
    n = len(jobs)
    crew_ids = [c['id'] for c in crews]
    job_ids = [j['id'] for j in jobs]
    job_values = [j['value'] for j in jobs]
    prefs = [j['preferred'] for j in jobs]

    data = [crew_routes(c, jobs, travel) for c in crews]
    feasible = [set(d.keys()) for d in data]
    min_duty = [{m: d[m][1][0][0] for m in d} for d in data]

    def pick(c, mask, cap):
        duties, entries = data[c][mask]
        idx = bisect.bisect_right(duties, cap) - 1
        return entries[idx]

    def assignments():
        masks = [0] * C
        counts = [0] * C
        reassigns = [0] * C

        def rec(j, val, cnt):
            if j == n:
                for c in range(C):
                    if masks[c] not in feasible[c]:
                        return
                yield tuple(masks), val, cnt, sum(reassigns)
                return
            yield from rec(j + 1, val, cnt)
            bit = 1 << j
            for c in range(C):
                if counts[c] >= 5:
                    continue
                add = 1 if (prefs[j] is not None and prefs[j] != crew_ids[c]) else 0
                masks[c] |= bit
                counts[c] += 1
                reassigns[c] += add
                yield from rec(j + 1, val + job_values[j], cnt + 1)
                reassigns[c] -= add
                counts[c] -= 1
                masks[c] ^= bit

        yield from rec(0, 0, 0)

    best_triple = None
    for masks, val, cnt, reass in assignments():
        key = (-val, -cnt, reass)
        if best_triple is None or key < best_triple:
            best_triple = key

    best_full = None
    best_masks = None
    best_picks = None
    can_omit = 0
    all_jobs = (1 << n) - 1

    for masks, val, cnt, reass in assignments():
        if (-val, -cnt, reass) != best_triple:
            continue
        served = 0
        for m in masks:
            served |= m
        can_omit |= all_jobs ^ served
        cap = max(min_duty[c][masks[c]] for c in range(C))
        picks = [pick(c, masks[c], cap) for c in range(C)]
        total_travel = sum(p[1] for p in picks)
        seq_list = tuple(p[2] for p in picks)
        key = (best_triple[0], best_triple[1], best_triple[2],
               cap, total_travel, seq_list)
        if best_full is None or key < best_full:
            best_full = key
            best_masks = masks
            best_picks = picks

    neg_val, neg_cnt, reass, cap, total_travel, _ = best_full
    routes = []
    for c in range(C):
        duty, travel_time, seq, visits, return_time = best_picks[c]
        routes.append([crew_ids[c], [[jid, st] for jid, st in visits], return_time])

    served = 0
    for m in best_masks:
        served |= m
    unserved = sorted(job_ids[j] for j in range(n) if not (served & (1 << j)))
    essential = sorted(job_ids[j] for j in range(n) if not (can_omit & (1 << j)))
    return {
        'score': [-neg_val, -neg_cnt, reass, cap, total_travel],
        'routes': routes,
        'unserved': unserved,
        'essential': essential,
    }


json.dump([dispatch(r) for r in json.load(sys.stdin)], sys.stdout)
