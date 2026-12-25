"""Rebuild marketplace payout statements from the processor journal."""
import json
import sys
from fractions import Fraction


def round_half_even(num, den):
    q, r = divmod(num, den)
    r2 = r * 2
    if r2 > den or (r2 == den and (q & 1)):
        q += 1
    return q


def Lcount(n, x):
    # #{k in [1,n]: (2k-1)/(2n) < x}  <=>  #{k: k < n*x + 1/2}
    num = 2 * n * x.numerator + x.denominator
    den = 2 * x.denominator
    c = -(-num // den) - 1
    if c < 0:
        c = 0
    elif c > n:
        c = n
    return c


def unit_at(n, x):
    # payee with n units has a unit exactly at fraction x?
    num = 2 * n * x.numerator + x.denominator
    den = 2 * x.denominator
    return num % den == 0 and 1 <= num // den <= n


def Hval(sig, x):
    total = 0
    for _, n in sig:
        total += Lcount(n, x)
        if unit_at(n, x):
            total += 1
    return total


def prefix_counts(sig, D, T, memo, order_memo):
    # Cumulative debits per payee after the first D units of the merged order.
    key = (sig, D)
    hit = memo.get(key)
    if hit is not None:
        return hit
    if D <= 0:
        res = {}
    elif D >= T:
        res = dict(sig)
    elif T <= 512:
        order = order_memo.get(sig)
        if order is None:
            units = []
            for name, n in sig:
                for k in range(1, n + 1):
                    units.append((Fraction(2 * k - 1, 2 * n), name))
            units.sort()
            order = [name for _, name in units]
            order_memo[sig] = order
        res = {}
        for name in order[:D]:
            res[name] = res.get(name, 0) + 1
    else:
        m = len(sig)
        nmax = max(n for _, n in sig)
        lo = Fraction(D - 2 * m if D > 2 * m else 0, T)
        hi = Fraction(D + 2 * m if D + 2 * m < T else T, T)
        limit = Fraction(1, nmax)
        while hi - lo >= limit:
            mid = (lo + hi) / 2
            if Hval(sig, mid) >= D:
                hi = mid
            else:
                lo = mid
        cands = set()
        half = Fraction(1, 2)
        for name, n in sig:
            kmin = (n * lo + half).__floor__() + 1
            kmax = (n * hi + half).__floor__()
            if kmin <= kmax:
                cands.add(Fraction(2 * kmin - 1, 2 * n))
        xstar = None
        for v in sorted(cands):
            if Hval(sig, v) >= D:
                xstar = v
                break
        Ls = {}
        G = 0
        group = []
        for name, n in sig:
            L = Lcount(n, xstar)
            Ls[name] = L
            G += L
            if unit_at(n, xstar):
                group.append(name)
        r = D - G
        gset = set(group)
        named = group[r - 1]
        res = {}
        for name, n in sig:
            c = Ls[name]
            if name in gset and name <= named:
                c += 1
            res[name] = c
    memo[key] = res
    return res


def snapshot(events, query, memo, order_memo):
    seen, through = query
    win = {}
    for pos, e in enumerate(events[:seen]):
        eid = e['id']
        cur = win.get(eid)
        if cur is None or e['rev'] > cur[0]:
            win[eid] = (e['rev'], pos, e)
    active = []
    for rev, pos, e in win.values():
        if e['op'] != 'void' and e['at'] <= through:
            active.append((e['at'], pos, e))
    active.sort(key=lambda t: (t[0], t[1]))

    net = {}
    lots = {}
    by_pair = {}
    rejected = []
    for at, pos, e in active:
        if e['op'] == 'capture':
            A = e['amount']
            p, q = e['rate']
            T = round_half_even(A * p, q)
            weights = e['weights']
            W = sum(weights.values())
            ns = {name: (T * w) // W for name, w in weights.items()}
            R = T - sum(ns.values())
            if R:
                fr = sorted(weights.items(),
                            key=lambda it: (-((T * it[1]) % W), it[0]))
                for i in range(R):
                    ns[fr[i][0]] += 1
            dst = e['dst']
            bucket = net.setdefault(dst, {})
            for name, w in weights.items():
                bucket[name] = bucket.get(name, 0) + ns[name]
            sig = tuple(sorted((name, n) for name, n in ns.items() if n > 0))
            lots[e['id']] = {
                'order': e['order'], 'src': e['src'], 'dst': dst,
                'A': A, 'T': T, 'sig': sig, 'remaining': A,
                'debited': {}, 'Dcum': 0,
            }
            by_pair.setdefault((e['order'], e['src']), []).append(e['id'])
        else:
            amt = e['amount']
            matching = [lid for lid in by_pair.get((e['order'], e['src']), [])
                        if lots[lid]['remaining'] > 0]
            if sum(lots[lid]['remaining'] for lid in matching) < amt:
                rejected.append(e['id'])
                continue
            left = amt
            for lid in matching:
                lot = lots[lid]
                take = lot['remaining']
                if take > left:
                    take = left
                lot['remaining'] -= take
                left -= take
                F = lot['A'] - lot['remaining']
                Dnew = round_half_even(lot['T'] * F, lot['A'])
                if Dnew > lot['Dcum']:
                    cs = prefix_counts(lot['sig'], Dnew, lot['T'],
                                       memo, order_memo)
                    bucket = net[lot['dst']]
                    debited = lot['debited']
                    for name, c in cs.items():
                        delta = c - debited.get(name, 0)
                        if delta:
                            bucket[name] -= delta
                    lot['debited'] = cs
                    lot['Dcum'] = Dnew
                if not left:
                    break
    open_out = {lid: lot['remaining']
                for lid, lot in lots.items() if lot['remaining'] > 0}
    return {'net': net, 'open': open_out, 'rejected': rejected}


def report(data):
    memo = {}
    order_memo = {}
    return [snapshot(data['events'], query, memo, order_memo)
            for query in data['queries']]


json.dump([report(data) for data in json.load(sys.stdin)], sys.stdout)
