import json
import sys

INF = 10 ** 18


def dispatch(req):
    travel = req['travel']
    jobs = sorted(req.get('jobs', []), key=lambda j: j['id'])
    crews = sorted(req.get('crews', []), key=lambda c: c['id'])
    J = len(jobs)
    C = len(crews)
    M = 1 << J
    full = M - 1

    jids = [j['id'] for j in jobs]
    sites = [j['site'] for j in jobs]
    durs = [j['duration'] for j in jobs]
    windows = [j['windows'] for j in jobs]
    values = [j['value'] for j in jobs]
    prefs = [j.get('preferred') for j in jobs]
    req_skills = [set(j.get('skills', [])) for j in jobs]

    value_mask = [0] * M
    count_mask = [0] * M
    for m in range(1, M):
        lsb = m & -m
        j = lsb.bit_length() - 1
        prev = m ^ lsb
        value_mask[m] = value_mask[prev] + values[j]
        count_mask[m] = count_mask[prev] + 1

    compat = []
    reassign_costs = []
    for crew in crews:
        skills = set(crew.get('skills', []))
        ok_list = [j for j in range(J) if req_skills[j] <= skills]
        compat.append(ok_list)
        jcost = [0 if (prefs[j] is None or prefs[j] == crew['id']) else 1
                 for j in range(J)]
        rc = [0] * M
        for m in range(1, M):
            lsb = m & -m
            j = lsb.bit_length() - 1
            rc[m] = rc[m ^ lsb] + jcost[j]
        reassign_costs.append(rc)

    # First pass: minimum possible duty for every feasible subset of jobs.
    min_duties = []
    for ci, crew in enumerate(crews):
        base = crew['base']
        start, end = crew['shift']
        ok = compat[ci]
        md = [INF] * M
        md[0] = 0

        def rec1(time, cur_site, mask, depth):
            if depth >= 5:
                return
            for j in ok:
                bit = 1 << j
                if mask & bit:
                    continue
                arrival = time + travel[cur_site][sites[j]]
                best_t = None
                dur = durs[j]
                for lo, hi in windows[j]:
                    t = arrival if arrival >= lo else lo
                    if t + dur <= hi and (best_t is None or t < best_t):
                        best_t = t
                if best_t is None:
                    continue
                fin = best_t + dur
                if fin > end:
                    continue
                nm = mask | bit
                rt = fin + travel[sites[j]][base]
                if rt <= end:
                    duty = rt - start
                    if duty < md[nm]:
                        md[nm] = duty
                if depth + 1 < 5:
                    rec1(fin, sites[j], nm, depth + 1)

        rec1(start, base, 0, 0)
        min_duties.append(md)

    # DP over crews: for each exact set of served jobs minimize
    # (reassignments, maximum minimal duty).
    dp = [None] * M
    dp[0] = (0, 0)
    for ci in range(C):
        md = min_duties[ci]
        rc = reassign_costs[ci]
        ndp = [None] * M
        for mask in range(M):
            state = dp[mask]
            if state is None:
                continue
            r, mduty = state
            rem = full ^ mask
            s = rem
            while True:
                d = md[s]
                if d < INF:
                    nm = mask | s
                    nr = r + rc[s]
                    nmd = mduty if mduty >= d else d
                    prev = ndp[nm]
                    if prev is None or nr < prev[0] or (nr == prev[0] and nmd < prev[1]):
                        ndp[nm] = (nr, nmd)
                if s == 0:
                    break
                s = (s - 1) & rem
        dp = ndp

    best_key = None
    for m in range(M):
        st = dp[m]
        if st is None:
            continue
        key = (-value_mask[m], -count_mask[m], st[0])
        if best_key is None or key < best_key:
            best_key = key
    best_val = -best_key[0]
    best_cnt = -best_key[1]
    best_reassign = best_key[2]

    opt_masks = []
    Dstar = INF
    essential_mask = full
    for m in range(M):
        st = dp[m]
        if st is None:
            continue
        if (-value_mask[m], -count_mask[m], st[0]) != best_key:
            continue
        opt_masks.append(m)
        if st[1] < Dstar:
            Dstar = st[1]
        essential_mask &= m

    # Second pass: under the optimal max-duty bound, for each crew/subset
    # find the route minimizing (travel, job-ID sequence).
    routes_by_crew = []
    for ci, crew in enumerate(crews):
        base = crew['base']
        start, end = crew['shift']
        ok = compat[ci]
        best = [None] * M
        best[0] = {
            'travel': 0, 'seq': (), 'order': (), 'starts': (),
            'return': start, 'duty': 0,
        }
        order_buf = []
        starts_buf = []

        def rec2(time, cur_site, mask, depth, travelled):
            if depth >= 5 or time - start >= Dstar:
                return
            for j in ok:
                bit = 1 << j
                if mask & bit:
                    continue
                arrival = time + travel[cur_site][sites[j]]
                best_t = None
                dur = durs[j]
                for lo, hi in windows[j]:
                    t = arrival if arrival >= lo else lo
                    if t + dur <= hi and (best_t is None or t < best_t):
                        best_t = t
                if best_t is None:
                    continue
                fin = best_t + dur
                if fin > end or fin - start > Dstar:
                    continue
                nm = mask | bit
                new_travelled = travelled + travel[cur_site][sites[j]]
                rt = fin + travel[sites[j]][base]
                order_buf.append(j)
                starts_buf.append(best_t)
                if rt <= end and rt - start <= Dstar:
                    total_travel = new_travelled + travel[sites[j]][base]
                    seq = tuple(jids[x] for x in order_buf)
                    prev = best[nm]
                    if prev is None or (total_travel, seq) < (prev['travel'], prev['seq']):
                        best[nm] = {
                            'travel': total_travel,
                            'seq': seq,
                            'order': tuple(order_buf),
                            'starts': tuple(starts_buf),
                            'return': rt,
                            'duty': rt - start,
                        }
                if depth + 1 < 5 and fin - start < Dstar:
                    rec2(fin, sites[j], nm, depth + 1, new_travelled)
                order_buf.pop()
                starts_buf.pop()

        rec2(start, base, 0, 0, 0)
        routes_by_crew.append(best)

    # DP over crews: among plans within the optimal max duty and optimal
    # first three criteria, minimize total travel then the sequence list.
    dp2 = [None] * M
    dp2[0] = (0, 0, (), [])
    for ci in range(C):
        br = routes_by_crew[ci]
        rc = reassign_costs[ci]
        ndp2 = [None] * M
        for mask in range(M):
            state = dp2[mask]
            if state is None:
                continue
            r, trav, seqs, chosen_routes = state
            rem = full ^ mask
            s = rem
            while True:
                route = br[s]
                if route is not None:
                    nm = mask | s
                    nr = r + rc[s]
                    nt = trav + route['travel']
                    nseq = seqs + (route['seq'],)
                    prev = ndp2[nm]
                    if (prev is None or nr < prev[0]
                            or (nr == prev[0] and
                                (nt < prev[1] or
                                 (nt == prev[1] and nseq < prev[2])))):
                        ndp2[nm] = (nr, nt, nseq, chosen_routes + [route])
                if s == 0:
                    break
                s = (s - 1) & rem
        dp2 = ndp2

    best_final_key = None
    best_final_state = None
    best_final_mask = None
    for m in range(M):
        st = dp2[m]
        if st is None:
            continue
        if value_mask[m] != best_val or count_mask[m] != best_cnt:
            continue
        if st[0] != best_reassign:
            continue
        key = (st[1], st[2])
        if best_final_key is None or key < best_final_key:
            best_final_key = key
            best_final_state = st
            best_final_mask = m

    chosen_routes = best_final_state[3]
    routes_out = []
    max_duty = 0
    total_travel = 0
    for ci, crew in enumerate(crews):
        route = chosen_routes[ci]
        visits = []
        for pos, j in enumerate(route['order']):
            visits.append([jids[j], route['starts'][pos]])
        routes_out.append([crew['id'], visits, route['return']])
        if route['duty'] > max_duty:
            max_duty = route['duty']
        total_travel += route['travel']

    unserved = sorted(jids[j] for j in range(J) if not ((best_final_mask >> j) & 1))
    essential = sorted(jids[j] for j in range(J) if (essential_mask >> j) & 1)

    return {
        'score': [best_val, best_cnt, best_reassign, max_duty, total_travel],
        'routes': routes_out,
        'unserved': unserved,
        'essential': essential,
    }


def main():
    requests = json.load(sys.stdin)
    json.dump([dispatch(r) for r in requests], sys.stdout)


if __name__ == '__main__':
    main()
