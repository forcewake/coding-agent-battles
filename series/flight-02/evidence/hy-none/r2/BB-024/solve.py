"""Exact field-team dispatcher."""
import json
import sys


def dispatch(req):
    travel = req['travel']
    crews = sorted(req['crews'], key=lambda c: c['id'])
    jobs = sorted(req['jobs'], key=lambda j: j['id'])
    m = len(jobs)
    full_mask = (1 << m) - 1

    # For each crew, generate all feasible schedules (up to 5 jobs).
    crew_schedules = []
    for crew in crews:
        start, end = crew['shift']
        base = crew['base']
        skills = set(crew['skills'])
        allowed = [i for i, j in enumerate(jobs) if set(j['skills']) <= skills]
        windows = [sorted(j['windows']) for j in jobs]

        def earliest(i, arrival):
            dur = jobs[i]['duration']
            best = None
            for lo, hi in windows[i]:
                t = arrival if arrival > lo else lo
                if t + dur <= hi:
                    if best is None or t < best:
                        best = t
            return best

        sched_by_mask = {}

        def dfs(mask, last_site, now, dist, seq, starts, ret, names):
            if mask:
                duty = ret - start
                back = travel[last_site][base]
                changes = sum(jobs[i]['preferred'] not in (None, crew['id'])
                              for i in seq)
                value = sum(jobs[i]['value'] for i in seq)
                entry = (duty, dist + back, names, tuple(seq), tuple(starts), ret,
                         value, len(seq), changes)
                sched_by_mask.setdefault(mask, []).append(entry)
            if len(seq) == 5:
                return
            for i in allowed:
                bit = 1 << i
                if mask & bit:
                    continue
                j = jobs[i]
                leg = travel[last_site][j['site']]
                arrival = now + leg
                t = earliest(i, arrival)
                if t is None:
                    continue
                finish = t + j['duration']
                if finish + travel[j['site']][base] > end:
                    continue
                dfs(mask | bit, j['site'], finish, dist + leg,
                    seq + (i,), starts + (t,), finish + travel[j['site']][base],
                    names + (j['id'],))

        dfs(0, base, start, 0, (), (), start, ())
        # Pareto-prune per mask on (duty, dist, job-id sequence)
        pruned = {}
        for mask, lst in sched_by_mask.items():
            lst.sort(key=lambda e: (e[0], e[1], e[2]))
            keep = []
            for e in lst:
                if not any(k[0] <= e[0] and k[1] <= e[1] and k[2] <= e[2]
                           for k in keep):
                    keep.append(e)
            pruned[mask] = keep
        crew_schedules.append(pruned)

    # DP over used-job masks, stepping through crews in ascending ID order.
    # State: (cmp_key, routes), cmp_key = (-value,-count,changes,peak,dist,seqs)
    states = {0: ((0, 0, 0, 0, 0, ()), [])}
    for ci, crew in enumerate(crews):
        choices = crew_schedules[ci]
        new_states = {}
        for mask, (ckey, routes) in states.items():
            avail = full_mask ^ mask
            sub = avail
            while True:
                if sub in choices:
                    for entry in choices[sub]:
                        duty, dist, names, seq, starts, ret, value, count, changes = entry
                        nmask = mask | sub
                        key = (ckey[0] - value, ckey[1] - count,
                               ckey[2] + changes,
                               duty if duty > ckey[3] else ckey[3],
                               ckey[4] + dist, ckey[5] + (names,))
                        cur = new_states.get(nmask)
                        if cur is None or key < cur[0]:
                            route = [crew['id'],
                                     [[jobs[i]['id'], starts[k]] for k, i in enumerate(seq)],
                                     ret]
                            new_states[nmask] = (key, routes + [route])
                if sub == 0:
                    break
                sub = (sub - 1) & avail
        states = new_states

    best_mask, (best_key, best_routes) = min(
        states.items(), key=lambda item: (item[1][0], item[0])
    )
    neg_value, neg_count, changes, peak, dist, _ = best_key
    score = [-neg_value, -neg_count, changes, peak, dist]

    # Essential: jobs served in every plan tied on criteria 1-3.
    target3 = (neg_value, neg_count, changes)
    missable = 0
    for mask, (ckey, _) in states.items():
        if (ckey[0], ckey[1], ckey[2]) == target3:
            missable |= full_mask ^ mask
    essential = sorted(jobs[i]['id'] for i in range(m) if not (missable >> i & 1))
    unserved = sorted(jobs[i]['id'] for i in range(m) if not (best_mask >> i & 1))

    return dict(score=score, routes=best_routes, unserved=unserved,
                essential=essential)


json.dump([dispatch(r) for r in json.load(sys.stdin)], sys.stdout)
