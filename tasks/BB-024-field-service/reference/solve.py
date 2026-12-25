"""Enumerate crew routes, then combine disjoint subsets under a duty ceiling."""
import json
import sys
from collections import defaultdict


def solve(req):
    travel = req['travel']
    crews = sorted(req['crews'], key=lambda c: c['id'])
    jobs = sorted(req['jobs'], key=lambda j: j['id'])
    names = [j['id'] for j in jobs]
    size = 1 << len(jobs)

    def options(crew):
        by_mask = defaultdict(list)
        base = crew['base']
        start, end = crew['shift']
        eligible = [(i, j) for i, j in enumerate(jobs) if set(j['skills']) <= set(crew['skills'])]

        def extend(mask, site, now, cost, changes, visits):
            home = now + travel[site][base]
            if home <= end:
                by_mask[mask].append((changes, home - start, cost + travel[site][base], visits))
            # Direct times need not satisfy the triangle inequality.
            if len(visits) == 5:
                return
            for i, job in eligible:
                if mask & (1 << i):
                    continue
                leg = travel[site][job['site']]
                arrival = now + leg
                when = min((max(lo, arrival) for lo, hi in job['windows']
                            if max(lo, arrival) + job['duration'] <= hi), default=None)
                if when is not None and when + job['duration'] <= end:
                    extend(mask | (1 << i), job['site'], when + job['duration'], cost + leg,
                           changes + (job['preferred'] not in (None, crew['id'])),
                           visits + ((job['id'], when),))

        extend(0, base, start, 0, 0, ())
        return by_mask

    choices = [options(crew) for crew in crews]
    values = [sum(job['value'] for i, job in enumerate(jobs) if m >> i & 1)
              for m in range(size)]

    def combine(ceiling):
        # Keep the best additive secondary cost per served mask.
        states = {0: (0, 0, (), ())}
        for routes in choices:
            table = {}
            for mask, alternatives in routes.items():
                for change, duty, distance, visits in alternatives:
                    if duty <= ceiling:
                        key = (change, distance, tuple(n for n, _ in visits), (visits, duty))
                        if mask not in table or key < table[mask]:
                            table[mask] = key
            nxt = {}
            for used, old in states.items():
                free = (size - 1) ^ used
                mask = free
                while True:
                    if mask in table:
                        change, cost, ids, result = table[mask]
                        path = (old[0] + change, old[1] + cost, old[2] + (ids,), old[3] + (result,))
                        if used | mask not in nxt or path < nxt[used | mask]:
                            nxt[used | mask] = path
                    if not mask:
                        break
                    mask = (mask - 1) & free
            states = nxt
        def quality(m):
            return (-values[m], -m.bit_count(), states[m][0])
        score = min(map(quality, states))
        frontier = [m for m in states if quality(m) == score]
        winners = min(frontier, key=states.get)
        common = size - 1
        for m in frontier:
            common &= m
        return score, common, winners, states[winners]

    goal, must, _, _ = combine(1440)
    left, right = -1, 1440
    while left + 1 < right:
        mid = (left + right) // 2
        if combine(mid)[0] == goal:
            right = mid
        else:
            left = mid
    _, _, used, (_, cost, _, plan) = combine(right)
    return dict(score=[-goal[0], -goal[1], goal[2], right, cost],
                routes=[[c['id'], visits, c['shift'][0] + duty]
                        for c, (visits, duty) in zip(crews, plan)],
                unserved=[n for i, n in enumerate(names) if not used >> i & 1],
                essential=[n for i, n in enumerate(names) if must >> i & 1])


if __name__ == '__main__':
    json.dump([solve(r) for r in json.load(sys.stdin)], sys.stdout)
