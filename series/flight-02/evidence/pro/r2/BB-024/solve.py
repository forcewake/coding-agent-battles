"""Exact dispatcher: branch and bound over job assignments, crews in id order."""

import json
import sys


def dispatch(req):
    tmat = req['travel']
    crews = sorted(req['crews'], key=lambda c: c['id'])
    jobs = req['jobs']
    n = len(jobs)
    C = len(crews)
    cbases = [c['base'] for c in crews]
    cstarts = [c['shift'][0] for c in crews]
    cends = [c['shift'][1] for c in crews]
    cids = [c['id'] for c in crews]
    cskills = [set(c['skills']) for c in crews]
    jinfo = []
    for j in jobs:
        jinfo.append((j['site'], set(j['skills']), j['duration'],
                      sorted(j['windows']), j['value'], j['preferred'], j['id']))
    order = sorted(range(n), key=lambda i: (-jinfo[i][4], i))
    rem_val = [0] * (n + 1)
    for i in range(n - 1, -1, -1):
        rem_val[i] = rem_val[i + 1] + jinfo[order[i]][4]
    can = [[jinfo[ji][1] <= cskills[c] for ji in range(n)] for c in range(C)]

    def attempt(c, ji, t, site):
        """Return (leg, start, finish) for serving job ji with crew c now, or None."""
        site_j = jinfo[ji][0]
        leg = tmat[site][site_j]
        arrive = t + leg
        dur = jinfo[ji][2]
        for lo, hi in jinfo[ji][3]:
            s = arrive if arrive > lo else lo
            if s + dur <= hi:
                finish = s + dur
                if finish + tmat[site_j][cbases[c]] <= cends[c]:
                    return leg, s, finish
                return None
        return None

    def seq_lt(a, b):
        for x, y in zip(a, b):
            if x == y:
                continue
            m = min(len(x), len(y))
            for k in range(m):
                if x[k] != y[k]:
                    return x[k] < y[k]
            return len(x) < len(y)
        return False

    def better(s1, s2):
        if s1[0] != s2[0]:
            return s1[0] > s2[0]
        if s1[1] != s2[1]:
            return s1[1] > s2[1]
        if s1[2] != s2[2]:
            return s1[2] < s2[2]
        if s1[3] != s2[3]:
            return s1[3] < s2[3]
        if s1[4] != s2[4]:
            return s1[4] < s2[4]
        return seq_lt(s1[5], s2[5])

    best = None

    def dfs(i, value, count, reassign, travel, seqs, sites, times, starts):
        nonlocal best
        if i == n:
            duty = 0
            tt = travel
            for c in range(C):
                if seqs[c]:
                    d = times[c] + tmat[sites[c]][cbases[c]] - cstarts[c]
                    if d > duty:
                        duty = d
                    tt += tmat[sites[c]][cbases[c]]
            cand = (value, count, reassign, duty, tt,
                    tuple(tuple(s) for s in seqs))
            if best is None or better(cand, best[0]):
                best = (cand, ([list(s) for s in seqs],
                               [list(st) for st in starts],
                               times[:], sites[:]))
            return
        b = best
        if b is not None:
            rv = rem_val[i]
            rc = n - i
            if value + rv < b[0][0]:
                return
            if value + rv == b[0][0]:
                if count + rc < b[0][1]:
                    return
                if count + rc == b[0][1] and reassign > b[0][2]:
                    return
                if count + rc == b[0][1] and reassign == b[0][2]:
                    maxlb = 0
                    for c in range(C):
                        lb = times[c] - cstarts[c]
                        if lb > maxlb:
                            maxlb = lb
                    if maxlb > b[0][3]:
                        return
                    if maxlb == b[0][3] and travel > b[0][4]:
                        return
        ji = order[i]
        pref = jinfo[ji][5]
        jid = jinfo[ji][6]
        val = jinfo[ji][4]
        site_j = jinfo[ji][0]
        for c in range(C):
            if not can[c][ji] or len(seqs[c]) >= 5:
                continue
            res = attempt(c, ji, times[c], sites[c])
            if res is None:
                continue
            leg, s, finish = res
            seqs[c].append(jid)
            starts[c].append(s)
            old_site = sites[c]
            old_time = times[c]
            sites[c] = site_j
            times[c] = finish
            dfs(i + 1, value + val, count + 1,
                reassign + (1 if pref is not None and pref != cids[c] else 0),
                travel + leg, seqs, sites, times, starts)
            sites[c] = old_site
            times[c] = old_time
            seqs[c].pop()
            starts[c].pop()
        dfs(i + 1, value, count, reassign, travel, seqs, sites, times, starts)

    seqs = [[] for _ in range(C)]
    sites = cbases[:]
    times = cstarts[:]
    starts = [[] for _ in range(C)]
    dfs(0, 0, 0, 0, 0, seqs, sites, times, starts)

    cand = best[0]
    seqs_b, starts_b, times_b, sites_b = best[1]
    tv, tc, tr = cand[0], cand[1], cand[2]

    def exists_plan(skip):
        """True if some plan skipping this job reaches the optimal triple."""
        found = [False]
        seqs2 = [[] for _ in range(C)]
        sites2 = cbases[:]
        times2 = cstarts[:]

        def dfs2(i, value, count, reassign):
            if found[0]:
                return
            if i == n:
                if value == tv and count == tc and reassign == tr:
                    found[0] = True
                return
            rv = rem_val[i]
            rc = n - i
            if value + rv < tv:
                return
            if value + rv == tv:
                if count + rc < tc:
                    return
                if count + rc == tc and reassign > tr:
                    return
            ji = order[i]
            pref = jinfo[ji][5]
            val = jinfo[ji][4]
            site_j = jinfo[ji][0]
            for c in range(C):
                if ji == skip or not can[c][ji] or len(seqs2[c]) >= 5:
                    continue
                res = attempt(c, ji, times2[c], sites2[c])
                if res is None:
                    continue
                leg, s, finish = res
                seqs2[c].append(1)
                old_site = sites2[c]
                old_time = times2[c]
                sites2[c] = site_j
                times2[c] = finish
                dfs2(i + 1, value + val, count + 1,
                     reassign + (1 if pref is not None and pref != cids[c] else 0))
                sites2[c] = old_site
                times2[c] = old_time
                seqs2[c].pop()
            dfs2(i + 1, value, count, reassign)

        dfs2(0, 0, 0, 0)
        return found[0]

    essential = []
    for ji in range(n):
        if not exists_plan(ji):
            essential.append(jinfo[ji][6])
    essential.sort()

    routes = []
    served_ids = set()
    for c in range(C):
        vis = [[seqs_b[c][k], starts_b[c][k]] for k in range(len(seqs_b[c]))]
        if seqs_b[c]:
            rt = times_b[c] + tmat[sites_b[c]][cbases[c]]
        else:
            rt = cstarts[c]
        routes.append([cids[c], vis, rt])
        for jid in seqs_b[c]:
            served_ids.add(jid)
    unserved = sorted(j['id'] for j in jobs if j['id'] not in served_ids)

    return {'score': [cand[0], cand[1], cand[2], cand[3], cand[4]],
            'routes': routes, 'unserved': unserved, 'essential': essential}


json.dump([dispatch(r) for r in json.load(sys.stdin)], sys.stdout)
