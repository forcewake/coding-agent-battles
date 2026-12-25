"""Rebuild marketplace payout statements from the processor journal."""

import json
import sys


def rnd(num, den):
    """Round num/den to the nearest integer, exact halves to even."""
    q, r = divmod(num, den)
    if 2 * r > den or (2 * r == den and (q & 1)):
        q += 1
    return q


def rank(lot, p_idx, k):
    """Position of payee p_idx's k-th unit in the lot's merged debit order."""
    nlist = lot['nlist']
    dbl = lot['dbl']
    names = lot['names']
    fn = 2 * k - 1
    fd = dbl[p_idx]
    r = k
    for q in range(len(nlist)):
        if q == p_idx:
            continue
        x = dbl[q] * fn
        c = (x - 1) // fd
        c = (c + 1) >> 1
        nq = nlist[q]
        if c > nq:
            c = nq
        r += c
        if x >= fd and x % fd == 0 and names[q] < names[p_idx]:
            r += 1
    return r


def count_at(lot, p_idx, D):
    """Units of payee p_idx among the first D units of the merged order."""
    if D <= 0:
        return 0
    n_p = lot['nlist'][p_idx]
    if n_p <= 0:
        return 0
    T = lot['T']
    if D >= T:
        return n_p
    k0 = D * n_p // T
    lo = k0 - 48
    if lo < 1:
        lo = 1
    hi = k0 + 48
    if hi > n_p:
        hi = n_p
    if lo > hi:
        lo = hi
    if rank(lot, p_idx, 1) > D:
        return 0
    while lo < hi:
        mid = (lo + hi + 1) >> 1
        if rank(lot, p_idx, mid) <= D:
            lo = mid
        else:
            hi = mid - 1
    return lo


def process(replay):
    net = {}
    lots = {}
    lot_order = []
    rejected = []
    for _, _, e in replay:
        if e['op'] == 'capture':
            A = e['amount']
            T = rnd(A * e['rate'][0], e['rate'][1])
            weights = e['weights']
            total = sum(weights.values())
            pay = []
            fsum = 0
            for name, w in weights.items():
                f = (T * w) // total
                pay.append([name, f, (T * w) % total])
                fsum += f
            extra = T - fsum
            pay.sort(key=lambda t: (-t[2], t[0]))
            credits = {}
            for i, (name, f, _rem) in enumerate(pay):
                credits[name] = f + (1 if i < extra else 0)
            dstmap = net.setdefault(e['dst'], {})
            for name, c in credits.items():
                dstmap[name] = dstmap.get(name, 0) + c
            payees = sorted(credits.items())
            lots[e['id']] = {
                'A': A, 'T': T, 'rem': A, 'D': 0,
                'dst': e['dst'], 'order': e['order'], 'src': e['src'],
                'names': [p[0] for p in payees],
                'nlist': [p[1] for p in payees],
                'dbl': [2 * p[1] for p in payees],
                'klist': [0] * len(payees),
            }
            lot_order.append(e['id'])
        else:
            amount = e['amount']
            avail = 0
            for lot in lots.values():
                if lot['order'] == e['order'] and lot['src'] == e['src']:
                    avail += lot['rem']
            if avail < amount:
                rejected.append(e['id'])
                continue
            for cid in lot_order:
                lot = lots.get(cid)
                if lot is None:
                    continue
                if lot['order'] != e['order'] or lot['src'] != e['src'] or lot['rem'] <= 0:
                    continue
                use = amount if amount < lot['rem'] else lot['rem']
                F = lot['A'] - lot['rem'] + use
                D = rnd(lot['T'] * F, lot['A'])
                if D != lot['D']:
                    names = lot['names']
                    klist = lot['klist']
                    dstmap = net[lot['dst']]
                    for i in range(len(names)):
                        if lot['nlist'][i] <= 0:
                            continue
                        k_new = count_at(lot, i, D)
                        delta = k_new - klist[i]
                        if delta:
                            dstmap[names[i]] -= delta
                            klist[i] = k_new
                    lot['D'] = D
                lot['rem'] -= use
                amount -= use
                if lot['rem'] == 0:
                    del lots[cid]
                if amount == 0:
                    break
    return {'net': net,
            'open': {cid: lot['rem'] for cid, lot in lots.items()},
            'rejected': rejected}


def snapshot(events, queries):
    out = []
    for seen, through in queries:
        winners = {}
        for pos in range(seen):
            e = events[pos]
            cur = winners.get(e['id'])
            if cur is None or e['rev'] > cur[0]:
                winners[e['id']] = (e['rev'], pos, e)
        replay = []
        for rev, pos, e in winners.values():
            if e['op'] == 'void' or e['at'] > through:
                continue
            replay.append((e['at'], pos, e))
        replay.sort(key=lambda t: (t[0], t[1]))
        out.append(process(replay))
    return out


if __name__ == '__main__':
    json.dump([snapshot(d['events'], d['queries']) for d in json.load(sys.stdin)],
              sys.stdout)
