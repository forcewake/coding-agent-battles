"""Exact dispatcher: enumerate each crew's sequences, then combine job sets."""
import json
import sys

MAX_VISITS = 5
RANK_BITS = 16      # a crew has at most 36,101 sequences
TRAVEL_BITS = 24
PEAK_BITS = 11      # duty times are at most 1,440


def start_table(job):
    """Earliest service start for every arrival minute (missing: too late)."""
    table = []
    for lo, hi in sorted(job['windows'], reverse=True):
        latest = hi - job['duration']
        if latest < lo:
            continue
        # Windows opening earlier never start later, so they overwrite.
        starts = [lo] * lo + list(range(lo, latest + 1))
        table[:len(starts)] = starts
    return table


def sequences(crew, jobs, tables, travel):
    """All feasible (mask, duty, travel, sequence), in lexicographic order.

    Jobs are sorted by ID, so a preorder walk lists sequences lexicographically.
    """
    begin, end = crew['shift']
    base = crew['base']
    skills = set(crew['skills'])
    home = [row[base] for row in travel]
    usable = [(i, 1 << i, job['site'], job['duration'], tables[i], len(tables[i]))
              for i, job in enumerate(jobs) if skills.issuperset(job['skills'])]
    found = [(0, 0, 0, ())]

    def extend(mask, now, site, distance, seq):
        legs = travel[site]
        deeper = len(seq) + 1 < MAX_VISITS
        for i, bit, place, duration, table, size in usable:
            if mask & bit:
                continue
            leg = legs[place]
            arrival = now + leg
            if arrival >= size:
                continue
            finish = table[arrival] + duration
            if finish > end:
                continue
            path = seq + (i,)
            back = home[place]
            if finish + back <= end:
                found.append((mask | bit, finish + back - begin, distance + leg + back, path))
            # A later job may still allow a quicker way home.
            if deeper:
                extend(mask | bit, finish, place, distance + leg, path)

    extend(0, begin, base, 0, ())
    return found


def combine(left, right, full, merge):
    """Best merged cost for each union of two disjoint job sets."""
    best = {}
    for a, x in left.items():
        free = full ^ a
        sub = free
        while True:
            y = right.get(sub)
            if y is not None:
                cost = merge(x, y)
                old = best.get(a | sub)
                if old is None or cost < old:
                    best[a | sub] = cost
            if not sub:
                break
            sub = (sub - 1) & free
    return best


def merge_peak(x, y):
    low = (1 << PEAK_BITS) - 1
    changes = (x >> PEAK_BITS) + (y >> PEAK_BITS)
    return changes << PEAK_BITS | max(x & low, y & low)


def merge_sum(x, y):
    return x + y


def dispatch(req):
    travel = req['travel']
    jobs = sorted(req['jobs'], key=lambda j: j['id'])
    crews = sorted(req['crews'], key=lambda c: c['id'])
    full = (1 << len(jobs)) - 1
    tables = [start_table(job) for job in jobs]

    def picked(mask):
        return [job for i, job in enumerate(jobs) if mask >> i & 1]

    options, changes = [], []
    for crew in crews:
        found = sequences(crew, jobs, tables, travel)
        options.append(found)
        changes.append({mask: sum(j['preferred'] not in (None, crew['id']) for j in picked(mask))
                        for mask in {row[0] for row in found}})

    # Criteria 1-4: reassignments, then peak duty, for each served set.
    total = {0: 0}
    for found, moved in zip(options, changes):
        duty = {}
        for mask, time, _, _ in found:
            if time < duty.get(mask, 1 << PEAK_BITS):
                duty[mask] = time
        costs = {mask: moved[mask] << PEAK_BITS | time for mask, time in duty.items()}
        total = combine(total, costs, full, merge_peak)

    def rank(mask):
        return (-sum(j['value'] for j in picked(mask)), -mask.bit_count(),
                total[mask] >> PEAK_BITS)

    ranks = {mask: rank(mask) for mask in total}
    top = min(ranks.values())
    tied = [mask for mask in total if ranks[mask] == top]
    peak = min(total[mask] for mask in tied) & ((1 << PEAK_BITS) - 1)
    essential = full
    for mask in tied:
        essential &= mask

    # Criteria 5-6 with the peak fixed: a cost packs reassignments, travel and
    # one sequence rank per crew, so plain addition compares lexicographically.
    count = len(crews)
    total = {0: 0}
    for k, (found, moved) in enumerate(zip(options, changes)):
        shift = RANK_BITS * (count - 1 - k)
        costs = {}
        for index, (mask, time, distance, _) in enumerate(found):
            if time <= peak:
                cost = ((moved[mask] << TRAVEL_BITS | distance) << RANK_BITS * count) \
                    + (index << shift)
                old = costs.get(mask)
                if old is None or cost < old:
                    costs[mask] = cost
        total = combine(total, costs, full, merge_sum)
    served = min((mask for mask in tied if mask in total), key=total.get)
    cost = total[served]

    routes, distance = [], 0
    for k, crew in enumerate(crews):
        index = cost >> RANK_BITS * (count - 1 - k) & ((1 << RANK_BITS) - 1)
        _, time, length, path = options[k][index]
        distance += length
        now, site = crew['shift'][0], crew['base']
        visits = []
        for i in path:
            start = tables[i][now + travel[site][jobs[i]['site']]]
            visits.append([jobs[i]['id'], start])
            now, site = start + jobs[i]['duration'], jobs[i]['site']
        routes.append([crew['id'], visits, crew['shift'][0] + time])
    return dict(score=[-top[0], -top[1], top[2], peak, distance], routes=routes,
                unserved=[j['id'] for j in picked(full ^ served)],
                essential=[j['id'] for j in picked(essential)])


if __name__ == '__main__':
    json.dump([dispatch(r) for r in json.load(sys.stdin)], sys.stdout)
