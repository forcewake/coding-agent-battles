"""Rebuild marketplace payout statements from the processor journal."""

import json
import sys
from collections import Counter, defaultdict, deque
from fractions import Fraction


def rounded(numerator, denominator):
    whole, remainder = divmod(numerator, denominator)
    if 2 * remainder > denominator or (2 * remainder == denominator and whole % 2):
        whole += 1
    return whole


def split(total, weights):
    denominator = sum(weights.values())
    credit = {}
    ranks = []
    for name, weight in weights.items():
        credit[name], remainder = divmod(total * weight, denominator)
        ranks.append((-remainder, name))
    for _, name in sorted(ranks)[:total - sum(credit.values())]:
        credit[name] += 1
    return credit


def debits(credit, total, target):
    if target == total:
        return credit
    # Count each payee's midpoints at or below target / total. Each count
    # differs from its proportional share by at most half a unit.
    counts = {name: (2 * n * target + total) // (2 * total)
              for name, n in credit.items()}
    difference = target - sum(counts.values())
    for _ in range(abs(difference)):
        if difference > 0:
            _, name = min((Fraction(2 * counts[p] + 1, n), p)
                          for p, n in credit.items() if counts[p] < n)
            counts[name] += 1
        else:
            _, name = max((Fraction(2 * counts[p] - 1, n), p)
                          for p, n in credit.items() if counts[p])
            counts[name] -= 1
    return counts


def snapshot(events, query):
    seen, through = query
    latest = {}
    for position, event in enumerate(events[:seen]):
        key = event['id']
        if key not in latest or event['rev'] > latest[key][1]['rev']:
            latest[key] = position, event

    lots = defaultdict(deque)
    available = Counter()
    remaining = {}
    rejected = []
    for _, event in sorted(latest.values(), key=lambda pair: (pair[1]['at'], pair[0])):
        if event['op'] == 'void' or event['at'] > through:
            continue
        key, amount = event['id'], event['amount']
        pool = event['order'], event['src']
        if event['op'] == 'capture':
            lots[pool].append(key)
            remaining[key] = amount
            available[pool] += amount
        elif amount > available[pool]:
            rejected.append(key)
        else:
            available[pool] -= amount
            while amount:
                lot = lots[pool][0]
                used = min(amount, remaining[lot])
                remaining[lot] -= used
                amount -= used
                if not remaining[lot]:
                    lots[pool].popleft()

    # Cumulative debits telescope, so only the final prefix of each lot matters.
    net = defaultdict(Counter)
    for key, left in remaining.items():
        capture = latest[key][1]
        amount = capture['amount']
        p, q = capture['rate']
        total = rounded(amount * p, q)
        credit = split(total, capture['weights'])
        target = rounded(total * (amount - left), amount)
        debit = debits(credit, total, target)
        for name, units in credit.items():
            net[capture['dst']][name] += units - debit[name]
    return {'net': net, 'open': {k: v for k, v in remaining.items() if v},
            'rejected': rejected}


def report(data):
    return [snapshot(data['events'], query) for query in data['queries']]


if __name__ == '__main__':
    json.dump([report(data) for data in json.load(sys.stdin)], sys.stdout)
