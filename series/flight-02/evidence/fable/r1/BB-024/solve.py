"""Exact dispatcher: enumerate every feasible route, then pick the best plan."""
import json
import sys

MAX_VISITS = 5


def crew_routes(crew, jobs, travel):
    """Map job mask -> {(duty, travel): (ids, starts, return)} for one crew.

    For each (duty, travel) pair only the smallest ID sequence is kept.
    """
    base = crew['base']
    start, end = crew['shift']
    skills = set(crew['skills'])
    elig = [i for i, job in enumerate(jobs) if set(job['skills']) <= skills]
    sites = [job['site'] for job in jobs]
    durs = [job['duration'] for job in jobs]
    wins = [[(w[0], w[1]) for w in job['windows']] for job in jobs]
    ids = [job['id'] for job in jobs]
    table = {0: {(0, 0): ((), (), start)}}

    def dfs(site, now, mask, trav, seq, starts, depth):
        row = travel[site]
        for i in elig:
            bit = 1 << i
            if mask & bit:
                continue
            s = sites[i]
            leg = row[s]
            arrive = now + leg
            dur = durs[i]
            begin = -1
            for lo, hi in wins[i]:
                t = arrive if arrive > lo else lo
                if t + dur <= hi and (begin < 0 or t < begin):
                    begin = t
            if begin < 0:
                continue
            finish = begin + dur
            if finish > end:
                continue
            nmask = mask | bit
            nseq = seq + (ids[i],)
            nstarts = starts + (begin,)
            ntrav = trav + leg
            back = travel[s][base]
            ret = finish + back
            if ret <= end:
                found = table.get(nmask)
                if found is None:
                    found = table[nmask] = {}
                key = (ret - start, ntrav + back)
                old = found.get(key)
                if old is None or nseq < old[0]:
                    found[key] = (nseq, nstarts, ret)
            if depth + 1 < MAX_VISITS:
                dfs(s, finish, nmask, ntrav, nseq, nstarts, depth + 1)

    dfs(base, start, 0, 0, (), (), 0)
    return table


def make_dp(local, m, use_max):
    """Best (key, x) over disjoint subsets for crews k.. within a job mask.

    Keys add up and are maximised first.  The second component is maximised
    next and combines by minimum (use_max) or by sum.
    """
    memo = [dict() for _ in range(m)]

    def best(k, mask):
        if k == m:
            return (0, 0)
        cache = memo[k]
        hit = cache.get(mask)
        if hit is not None:
            return hit
        loc = local[k]
        if len(loc) <= (1 << bin(mask).count('1')):
            cands = [s for s in loc if not s & ~mask]
        else:
            cands = []
            sub = mask
            while True:
                if sub in loc:
                    cands.append(sub)
                if not sub:
                    break
                sub = (sub - 1) & mask
        bk = -1
        bx = 0
        for s in cands:
            k0, x0 = loc[s]
            k1, x1 = best(k + 1, mask ^ s)
            kk = k0 + k1
            if kk < bk:
                continue
            if use_max:
                xx = x0 if x0 < x1 else x1
            else:
                xx = x0 + x1
            if kk > bk or xx > bx:
                bk = kk
                bx = xx
        hit = cache[mask] = (bk, bx)
        return hit

    return best


def dispatch(req):
    travel = req['travel']
    crews = sorted(req['crews'], key=lambda c: c['id'])
    jobs = req['jobs']
    n = len(jobs)
    m = len(crews)
    full = (1 << n) - 1

    tables = [crew_routes(crew, jobs, travel) for crew in crews]

    # Criteria 1-3 as one additive key: value, then count, then few reassignments.
    keys = []
    for crew, table in zip(crews, tables):
        cid = crew['id']
        per_job = []
        for job in jobs:
            moved = job['preferred'] is not None and job['preferred'] != cid
            per_job.append(job['value'] * 256 + 16 - (1 if moved else 0))
        crew_keys = {}
        for mask in table:
            total = 0
            i = 0
            x = mask
            while x:
                if x & 1:
                    total += per_job[i]
                x >>= 1
                i += 1
            crew_keys[mask] = total
        keys.append(crew_keys)

    # Pass A: best key, then the smallest achievable maximum duty.
    local_a = []
    for table, crew_keys in zip(tables, keys):
        local_a.append({mask: (crew_keys[mask], -min(d for d, _ in opts))
                        for mask, opts in table.items()})
    best_a = make_dp(local_a, m, True)
    top_key, neg_duty = best_a(0, full)
    peak = -neg_duty

    # A job is essential when leaving it out lowers the best key.
    essential = sorted(jobs[i]['id'] for i in range(n)
                       if best_a(0, full ^ (1 << i))[0] < top_key)

    # Pass B: best key, then least total travel, with every duty within the peak.
    local_b = []
    for table, crew_keys in zip(tables, keys):
        loc = {}
        for mask, opts in table.items():
            least = None
            for d, t in opts:
                if d <= peak and (least is None or t < least):
                    least = t
            if least is not None:
                loc[mask] = (crew_keys[mask], -least)
        local_b.append(loc)
    best_b = make_dp(local_b, m, False)
    key_left, neg_travel = best_b(0, full)
    travel_left = -neg_travel

    # Criterion 6: fix the smallest sequence crew by crew in ID order.
    routes = []
    mask = full
    served = 0
    value = count = changes = duty_max = distance = 0
    for k in range(m):
        crew = crews[k]
        choice = None
        for s, (k0, _) in local_b[k].items():
            if s & ~mask:
                continue
            k1, x1 = best_b(k + 1, mask ^ s)
            if k0 + k1 != key_left:
                continue
            need = travel_left + x1
            for (d, t), (seq, starts, ret) in tables[k][s].items():
                if d <= peak and t == need and (choice is None or seq < choice[0]):
                    choice = (seq, starts, ret, s, t, d, k0)
        seq, starts, ret, s, t, d, k0 = choice
        mask ^= s
        served |= s
        key_left -= k0
        travel_left -= t
        distance += t
        if d > duty_max:
            duty_max = d
        routes.append([crew['id'], [[job_id, begin] for job_id, begin in zip(seq, starts)], ret])
        for i in range(n):
            if (s >> i) & 1:
                job = jobs[i]
                value += job['value']
                count += 1
                if job['preferred'] is not None and job['preferred'] != crew['id']:
                    changes += 1

    unserved = sorted(jobs[i]['id'] for i in range(n) if not (served >> i) & 1)
    return dict(score=[value, count, changes, duty_max, distance], routes=routes,
                unserved=unserved, essential=essential)


json.dump([dispatch(r) for r in json.load(sys.stdin)], sys.stdout)
