"""Rebuild marketplace payout statements from the processor journal."""

import json
import sys
from collections import defaultdict
from fractions import Fraction


def round_even(num, den):
    q, r = divmod(num, den)
    twice = r * 2
    if twice > den or (twice == den and (q & 1)):
        q += 1
    return q


def count_leq(n, u, v):
    """Units of a payee with n credits whose label (2k-1)/(2n) is <= u/v."""
    if n == 0:
        return 0
    k = (2 * n * u // v + 1) // 2
    return n if k > n else k


def cumulative_debits(lot, target):
    """Cumulative debit count per payee when the first `target` units are debited."""
    credits = lot['credits']
    total = lot['T']
    if target == 0:
        return {p: 0 for p in credits}
    if target == total:
        return dict(credits)
    payees = lot['names']
    pcount = len(payees)
    window = 4 * pcount + 8

    def count_all(u, v):
        return sum(count_leq(n, u, v) for n in credits.values())

    cands = set()
    for p, n in credits.items():
        if not n:
            continue
        center = (n * target) // total
        for k in range(max(1, center - window), min(n, center + window) + 1):
            cands.add(Fraction(2 * k - 1, 2 * n))
    fracs = sorted(cands)
    lo, hi = 0, len(fracs) - 1
    while lo < hi:
        mid = (lo + hi) // 2
        f = fracs[mid]
        if count_all(f.numerator, f.denominator) >= target:
            hi = mid
        else:
            lo = mid + 1
    f = fracs[lo]
    prev = fracs[lo - 1] if lo else Fraction(0)
    less = {p: count_leq(credits[p], prev.numerator, prev.denominator) for p in payees}
    leq = {p: count_leq(credits[p], f.numerator, f.denominator) for p in payees}
    need = target - sum(less.values())
    result = dict(less)
    for p in payees:
        extra = leq[p] - less[p]
        if extra:
            take = need if need < extra else extra
            result[p] += take
            need -= take
            if need == 0:
                break
    return result


def replay(winners):
    net = {}
    lots = {}
    all_lots = []
    rejected = []

    for e in winners:
        if e['op'] == 'capture':
            amount = e['amount']
            p, q = e['rate']
            total = round_even(amount * p, q)
            weights = e['weights']
            wsum = sum(weights.values())
            shares = {}
            remainders = {}
            used = 0
            for payee, w in weights.items():
                raw = total * w
                share, rem = divmod(raw, wsum)
                shares[payee] = share
                remainders[payee] = rem
                used += share
            leftover = total - used
            if leftover:
                order = sorted(weights, key=lambda payee: (-remainders[payee], payee))
                for payee in order[:leftover]:
                    shares[payee] += 1
            dst = e['dst']
            bucket = net.setdefault(dst, {})
            for payee in weights:
                bucket.setdefault(payee, 0)
                bucket[payee] += shares[payee]
            lot = {
                'id': e['id'],
                'A': amount,
                'T': total,
                'F': 0,
                'dst': dst,
                'credits': shares,
                'names': sorted(weights),
                'debits': {p: 0 for p in weights},
            }
            all_lots.append(lot)
            lots.setdefault((e['order'], e['src']), []).append(lot)
        else:
            amount = e['amount']
            matching = lots.get((e['order'], e['src']), ())
            available = sum(lot['A'] - lot['F'] for lot in matching)
            if available < amount:
                rejected.append(e['id'])
                continue
            for lot in matching:
                if amount == 0:
                    break
                used = min(amount, lot['A'] - lot['F'])
                if used == 0:
                    continue
                new_f = lot['F'] + used
                new_d = round_even(lot['T'] * new_f, lot['A'])
                debits = cumulative_debits(lot, new_d)
                bucket = net[lot['dst']]
                for p, d in debits.items():
                    bucket[p] -= d - lot['debits'][p]
                lot['debits'] = debits
                lot['F'] = new_f
                amount -= used

    return {
        'net': net,
        'open': {lot['id']: lot['A'] - lot['F'] for lot in all_lots if lot['F'] < lot['A']},
        'rejected': rejected,
    }


def report(data):
    events = data['events']
    cache = {}
    answers = []
    for seen, through in data['queries']:
        key = (seen, through)
        if key in cache:
            answers.append(cache[key])
            continue
        best = {}
        for pos in range(seen):
            e = events[pos]
            cur = best.get(e['id'])
            if cur is None or e['rev'] > cur[0]:
                best[e['id']] = (e['rev'], pos, e)
        winners = sorted(
            (rec[2] for rec in best.values()
             if rec[2]['op'] != 'void' and rec[2]['at'] <= through),
            key=lambda e: (e['at'], best[e['id']][1]),
        )
        snap = replay(winners)
        cache[key] = snap
        answers.append(snap)
    return answers


if __name__ == '__main__':
    json.dump([report(data) for data in json.load(sys.stdin)], sys.stdout)
