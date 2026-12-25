"""Exact dispatch planner: search crew routes under lexicographic objectives."""

import json
import sys


def crew_options(crew, jobs, travel):
    """All feasible ordered visits for one crew, keyed by job mask.

    Values are (duty, travel, visits, returnTime), Pareto-pruned on (duty, travel).
    """
    base = crew['base']
    start, end = crew['shift']
    cskills = set(crew['skills'])
    feasible = []
    for i, job in enumerate(jobs):
        if set(job['skills']) <= cskills:
            feasible.append((i, 1 << i, job['site'], job['duration'],
                             job['windows'], job['id']))
    opts = {0: [(0, 0, (), start)]}

    def dfs(site, now, mask, visits, legs, depth):
        if depth >= 5:
            return
        row = travel[site]
        for i, bit, jsite, dur, windows, jid in feasible:
            if mask & bit:
                continue
            leg = row[jsite]
            arr = now + leg
            best = None
            for lo, hi in windows:
                t = arr if arr > lo else lo
                if t + dur <= hi and (best is None or t < best):
                    best = t
            if best is None:
                continue
            fin = best + dur
            back = travel[jsite][base]
            ret = fin + back
            if ret > end:
                continue
            nvis = visits + ((jid, best),)
            nm = mask | bit
            opts.setdefault(nm, []).append(
                (ret - start, legs + leg + back, nvis, ret))
            dfs(jsite, fin, nm, nvis, legs + leg, depth + 1)

    dfs(base, start, 0, (), 0, 0)

    pruned = {}
    for mask, entries in opts.items():
        groups = {}
        for entry in entries:
            groups.setdefault(entry[0], []).append(entry)
        keep = []
        run = None
        for duty in sorted(groups):
            group = groups[duty]
            gmin = min(e[1] for e in group)
            if run is None or gmin < run:
                keep.extend(e for e in group if e[1] == gmin)
                run = gmin
        pruned[mask] = keep
    return pruned


def prune_states(new):
    """Per mask keep min reassignments, then the (duty, travel) Pareto front."""
    out = {}
    for mask, bucket in new.items():
        mr = min(e[0] for e in bucket)
        bucket = [e for e in bucket if e[0] == mr]
        groups = {}
        for entry in bucket:
            groups.setdefault(entry[1], []).append(entry)
        keep = []
        run = None
        for duty in sorted(groups):
            group = groups[duty]
            gmin = min(e[2] for e in group)
            if run is None or gmin < run:
                keep.extend(e for e in group if e[2] == gmin)
                run = gmin
        out[mask] = keep
    return out


def dispatch(req):
    travel = req['travel']
    crews = sorted(req['crews'], key=lambda c: c['id'])
    jobs = req['jobs']
    n = len(jobs)
    value = [job['value'] for job in jobs]
    preferred = [job.get('preferred') for job in jobs]

    crew_data = []
    for crew in crews:
        pruned = crew_options(crew, jobs, travel)
        radd = {}
        for mask in pruned:
            radd[mask] = sum(
                1 for i in range(n) if (mask >> i) & 1
                and preferred[i] is not None and preferred[i] != crew['id'])
        crew_data.append((pruned, radd))

    # DP over crews: mask -> list of (reassign, duty, travel, routes).
    states = {0: [(0, 0, 0, ())]}
    for pruned, radd in crew_data:
        new = {}
        items = list(pruned.items())
        for mask, entries in states.items():
            for omask, olist in items:
                if mask & omask:
                    continue
                nm = mask | omask
                ra = radd[omask]
                bucket = new.get(nm)
                if bucket is None:
                    bucket = new[nm] = []
                for r, d, t, routes in entries:
                    for od, ot, visits, ret in olist:
                        bucket.append((r + ra, d if d > od else od, t + ot,
                                       routes + ((visits, ret),)))
        states = prune_states(new)

    def mvalue(mask):
        total = 0
        for i in range(n):
            if (mask >> i) & 1:
                total += value[i]
        return total

    # Best plan: value, served, reassign, duty, travel, then route sequences.
    best = None
    for mask, entries in states.items():
        v = mvalue(mask)
        c = mask.bit_count()
        for r, d, t, routes in entries:
            seqs = tuple(tuple(jid for jid, _ in vis) for vis, _ in routes)
            key = (-v, -c, r, d, t, seqs)
            if best is None or key < best[0]:
                best = (key, mask, routes)

    negv, negc, r, d, t, _seqs = best[0]
    mask = best[1]
    routes_out = []
    for crew, (visits, ret) in zip(crews, best[2]):
        routes_out.append([crew['id'], [[jid, at] for jid, at in visits], ret])
    unserved = sorted(jobs[i]['id'] for i in range(n) if not (mask >> i) & 1)

    # Essential: served by every plan tied on value, served count, reassign.
    top = max(mvalue(m) for m in states)
    cand = [m for m in states if mvalue(m) == top]
    served = max(m.bit_count() for m in cand)
    cand = [m for m in cand if m.bit_count() == served]
    least = min(states[m][0][0] for m in cand)
    inter = None
    for m in cand:
        if states[m][0][0] != least:
            continue
        jobs_in = {i for i in range(n) if (m >> i) & 1}
        inter = jobs_in if inter is None else (inter & jobs_in)
    essential = sorted(jobs[i]['id'] for i in (inter or set()))

    return {
        'score': [-negv, -negc, r, d, t],
        'routes': routes_out,
        'unserved': unserved,
        'essential': essential,
    }


def main():
    json.dump([dispatch(req) for req in json.load(sys.stdin)], sys.stdout)


if __name__ == '__main__':
    main()
