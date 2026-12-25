"""Rebuild marketplace payout statements from the processor journal."""

import json
import sys
from collections import defaultdict


def round_half_even(num, den):
    q, r = divmod(num, den)
    twice = 2 * r
    if twice > den or (twice == den and (q & 1)):
        return q + 1
    return q


def split_credits(total, weights):
    """Split total units by weights; remainders descending, name ascending."""
    names = sorted(weights)
    W = sum(weights.values())
    base = {}
    rems = []
    for name in names:
        num = total * weights[name]
        b, r = divmod(num, W)
        base[name] = b
        rems.append((-r, name))
    rems.sort()
    left = total - sum(base.values())
    for _, name in rems[:left]:
        base[name] += 1
    return base


def cumulative_debits(credits, total, d):
    """Units debited among the first d in ascending fraction, name order."""
    if d <= 0:
        return dict.fromkeys(credits, 0)
    if d >= total:
        return dict(credits)
    payees = sorted(credits)
    ns = [credits[p] for p in payees if credits[p] > 0]
    active = [p for p in payees if credits[p] > 0]
    lo, den = 0, 1  # cutoff lies in ((lo)/den, (lo+1)/den]
    for _ in range(130):
        mid_num = 2 * lo + 1
        mid_den = 2 * den
        cnt = 0
        for n in ns:
            c = ((2 * n * mid_num) // mid_den + 1) // 2
            cnt += c if c < n else n
        if cnt >= d:
            lo = 2 * lo
            den = mid_den
        else:
            lo = mid_num
            den = mid_den

    result = {p: 0 for p in credits}
    before = 0
    for p, n in zip(active, ns):
        b = ((2 * n * lo) // den + 1) // 2
        if b > n:
            b = n
        result[p] = b
        before += b
    need = d - before
    hi = lo + 1
    for p, n in zip(active, ns):
        if need <= 0:
            break
        c = ((2 * n * hi) // den + 1) // 2
        if c > n:
            c = n
        if c > result[p]:
            result[p] += 1
            need -= 1
    return result


class State:
    def __init__(self):
        self.net = defaultdict(lambda: defaultdict(int))
        self.lots = {}
        self.by_pair = defaultdict(list)
        self.rejected = []

    def capture(self, e):
        p, q = e['rate']
        total = round_half_even(e['amount'] * p, q)
        payees = split_credits(total, e['weights'])
        dst = e['dst']
        for name, value in payees.items():
            self.net[dst][name] += value
        lot = {
            'order': e['order'], 'src': e['src'], 'dst': dst,
            'A': e['amount'], 'T': total, 'payees': payees,
            'remaining': e['amount'], 'cum_D': 0, 'cum_debits': dict.fromkeys(payees, 0),
        }
        self.lots[e['id']] = lot
        self.by_pair[(e['order'], e['src'])].append(lot)

    def refund(self, e):
        amount = e['amount']
        pair = (e['order'], e['src'])
        candidates = self.by_pair.get(pair, [])
        avail = sum(lot['remaining'] for lot in candidates)
        if avail < amount:
            self.rejected.append(e['id'])
            return
        left = amount
        for lot in candidates:
            if left <= 0:
                break
            used = min(left, lot['remaining'])
            if used == 0:
                continue
            T, A = lot['T'], lot['A']
            new_D = round_half_even(T * (A - lot['remaining'] + used), A)
            new_debits = cumulative_debits(lot['payees'], T, new_D)
            old_debits = lot['cum_debits']
            for name, val in new_debits.items():
                delta = val - old_debits[name]
                if delta:
                    self.net[lot['dst']][name] -= delta
            lot['cum_debits'] = new_debits
            lot['cum_D'] = new_D
            lot['remaining'] -= used
            left -= used

    def snapshot(self):
        net = {}
        for dst, payees in self.net.items():
            net[dst] = {name: val for name, val in payees.items()}
        open_lots = {cid: lot['remaining'] for cid, lot in self.lots.items()
                     if lot['remaining'] > 0}
        return {'net': net, 'open': open_lots, 'rejected': list(self.rejected)}


def report(data):
    events = data['events']
    queries = data['queries']
    groups = defaultdict(list)
    for qi, (seen, through) in enumerate(queries):
        groups[seen].append((through, qi))
    answers = [None] * len(queries)
    for seen, qlist in groups.items():
        # Highest revision per id, first arrival at that revision.
        winners = {}
        for idx in range(seen):
            e = events[idx]
            eid = e['id']
            prev = winners.get(eid)
            if prev is None or e['rev'] > prev[0]:
                winners[eid] = (e['rev'], idx, e)
        seq = sorted((e for rev, idx, e in winners.values()
                      if e['op'] != 'void' and e['at'] <= qlist[-1][0]),
                     key=lambda e: (e['at'], winners[e['id']][1]))
        state = State()
        qlist.sort()
        qi = 0
        for e in seq:
            while qi < len(qlist) and qlist[qi][0] < e['at']:
                answers[qlist[qi][1]] = state.snapshot()
                qi += 1
            if e['op'] == 'capture':
                state.capture(e)
            else:
                state.refund(e)
        while qi < len(qlist):
            answers[qlist[qi][1]] = state.snapshot()
            qi += 1
    return answers


if __name__ == '__main__':
    json.dump([report(data) for data in json.load(sys.stdin)], sys.stdout)
