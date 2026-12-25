"""Rebuild marketplace payout statements from the processor journal."""

import json
import sys
from collections import Counter, defaultdict, deque
from fractions import Fraction


def credits(capture):
    p, q = capture['rate']
    total = round(Fraction(capture['amount'] * p, q))
    weights = capture['weights']
    scale = sum(weights.values())
    shares = {}
    remainders = []
    for name, weight in weights.items():
        shares[name], remainder = divmod(total * weight, scale)
        remainders.append((-remainder, name))
    for _, name in sorted(remainders)[:total - sum(shares.values())]:
        shares[name] += 1
    return shares


def balance(capture, left):
    shares = credits(capture)
    total = sum(shares.values())
    amount = capture['amount']
    if not total or left == amount:
        return shares
    target = round(Fraction(total * (amount - left), amount))
    # Count labels <= target/total. Each count differs from its quota by
    # at most half a unit, so only a few boundary labels need adjustment.
    taken = {name: (2 * n * target + total) // (2 * total)
             for name, n in shares.items()}
    delta = target - sum(taken.values())
    for _ in range(abs(delta)):
        if delta > 0:
            _, name = min((Fraction(2 * taken[k] + 1, 2 * n), k)
                          for k, n in shares.items() if taken[k] < n)
            taken[name] += 1
        else:
            _, name = max((Fraction(2 * taken[k] - 1, 2 * n), k)
                          for k, n in shares.items() if taken[k])
            taken[name] -= 1
    return {name: n - taken[name] for name, n in shares.items()}


def snapshot(events, query):
    seen, through = query
    winners = {}
    for pos, event in enumerate(events[:seen]):
        key = event['id']
        if key not in winners or event['rev'] > winners[key][2]['rev']:
            winners[key] = (event['at'], pos, event)

    lots = defaultdict(deque)
    available = Counter()
    remaining = {}
    rejected = []
    captures = []
    for at, _, event in sorted(winners.values()):
        if at > through or event['op'] == 'void':
            continue
        key = event['id']
        group = event['order'], event['src']
        amount = event['amount']
        if event['op'] == 'capture':
            captures.append(event)
            lots[group].append(key)
            remaining[key] = amount
            available[group] += amount
        elif amount > available[group]:
            rejected.append(key)
        else:
            available[group] -= amount
            while amount:
                lot = lots[group][0]
                used = min(amount, remaining[lot])
                amount -= used
                remaining[lot] -= used
                if not remaining[lot]:
                    lots[group].popleft()
                    del remaining[lot]

    net = defaultdict(Counter)
    for capture in captures:
        left = remaining.get(capture['id'], 0)
        net[capture['dst']].update(balance(capture, left))
    return {'net': net, 'open': remaining, 'rejected': rejected}


def report(data):
    return [snapshot(data['events'], query) for query in data['queries']]


if __name__ == '__main__':
    json.dump([report(data) for data in json.load(sys.stdin)], sys.stdout)
