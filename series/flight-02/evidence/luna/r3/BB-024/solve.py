import json
import sys


def dispatch(req):
    jobs = req['jobs']
    crews = sorted(req['crews'], key=lambda c: c['id'])
    travel = req['travel']
    n = len(jobs)
    all_mask = (1 << n) - 1
    job_index = {j['id']: i for i, j in enumerate(jobs)}
    values = [j['value'] for j in jobs]

    def route_options(crew):
        start, end = crew['shift']
        skills = set(crew['skills'])
        feasible = [i for i, j in enumerate(jobs) if set(j['skills']) <= skills]
        # For a fixed served subset, retain the duty/travel Pareto frontier.
        by_mask = {}

        def add(mask, duty, distance, seq, visits, returned):
            bucket = by_mask.setdefault(mask, [])
            for old in bucket:
                if old[0] <= duty and old[1] <= distance:
                    if old[0] != duty or old[1] != distance or old[2] <= seq:
                        return
            bucket[:] = [old for old in bucket if not (duty <= old[0] and distance <= old[1])]
            bucket.append((duty, distance, seq, visits, returned))

        def walk(mask, now, site, distance, seq, visits):
            back = travel[site][crew['base']]
            returned = now + back
            if returned <= end:
                add(mask, returned - start, distance + back, seq, visits, returned)
            if len(seq) == 5:
                return
            for i in feasible:
                bit = 1 << i
                if mask & bit:
                    continue
                job = jobs[i]
                arrival = now + travel[site][job['site']]
                service = None
                for lo, hi in job['windows']:
                    candidate = max(arrival, lo)
                    if candidate + job['duration'] <= hi and candidate + job['duration'] + travel[job['site']][crew['base']] <= end:
                        service = candidate if service is None else min(service, candidate)
                if service is None:
                    continue
                finish = service + job['duration']
                leg = travel[site][job['site']]
                walk(mask | bit, finish, job['site'], distance + leg,
                     seq + (job['id'],), visits + ((job['id'], service),))

        walk(0, start, crew['base'], 0, (), ())
        return [(mask, d, dist, seq, visits, ret) for mask, bucket in by_mask.items()
                for d, dist, seq, visits, ret in bucket]

    options = [route_options(c) for c in crews]
    # DP entries: (served mask, reassignments) -> Pareto (peak, distance, sequences, routes).
    states = {(0, 0): [(0, 0, (), ())]}
    for ci, crew in enumerate(crews):
        next_states = {}
        pref = {j['id']: j['preferred'] for j in jobs}
        for (used, changes), candidates in states.items():
            for mask, duty, dist, seq, visits, returned in options[ci]:
                if used & mask:
                    continue
                new_changes = changes + sum(1 for jid in seq if pref[jid] is not None and pref[jid] != crew['id'])
                key = (used | mask, new_changes)
                bucket = next_states.setdefault(key, [])
                route = (crew['id'], visits, returned)
                new_seq = tuple(x[2] for x in candidates[:1]) # overwritten per candidate below
                for peak, total_dist, seqs, routes in candidates:
                    item = (max(peak, duty), total_dist + dist, seqs + (seq,), routes + (route,))
                    dominated = False
                    for old in bucket:
                        if old[0] <= item[0] and old[1] <= item[1]:
                            if old[0] != item[0] or old[1] != item[1] or old[2] <= item[2]:
                                dominated = True
                                break
                    if dominated:
                        continue
                    bucket[:] = [old for old in bucket if not (item[0] <= old[0] and item[1] <= old[1])]
                    bucket.append(item)
        states = next_states

    best_value = max(sum(values[i] for i in range(n) if mask >> i & 1)
                     for mask, changes in states)
    best_count = max(mask.bit_count() for mask, changes in states
                     if sum(values[i] for i in range(n) if mask >> i & 1) == best_value)
    primary = [(mask, changes, candidates)
               for (mask, changes), candidates in states.items()
               if mask.bit_count() == best_count and
               sum(values[i] for i in range(n) if mask >> i & 1) == best_value]
    best_changes = min(changes for mask, changes, candidates in primary)
    primary = [(mask, candidates) for mask, changes, candidates in primary if changes == best_changes]
    essential_mask = all_mask
    for mask, candidates in primary:
        essential_mask &= mask

    best = None
    for mask, candidates in primary:
        for peak, distance, seqs, routes in candidates:
            key = (peak, distance, seqs)
            if best is None or key < best[0]:
                best = (key, mask, routes)
    _, served, routes = best
    unserved = sorted(jobs[i]['id'] for i in range(n) if not (served >> i & 1))
    essential = sorted(jobs[i]['id'] for i in range(n) if essential_mask >> i & 1)
    return {'score': [best_value, best_count, best_changes, best[0][0], best[0][1]],
            'routes': [[cid, [[jid, t] for jid, t in visits], ret] for cid, visits, ret in routes],
            'unserved': unserved, 'essential': essential}


json.dump([dispatch(r) for r in json.load(sys.stdin)], sys.stdout)
