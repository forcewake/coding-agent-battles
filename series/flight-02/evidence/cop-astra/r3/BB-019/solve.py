"""Rebuild marketplace payout statements from the processor journal."""
import json
import sys
from collections import Counter, defaultdict, deque
from fractions import Fraction


def rounded(num, den):
    whole, rem = divmod(num, den)
    return whole + (2 * rem > den or (2 * rem == den and whole % 2 == 1))


def split(total, weights):
    denominator = sum(weights.values())
    amounts = {}
    remainders = []
    for name, weight in weights.items():
        amounts[name], rem = divmod(total * weight, denominator)
        remainders.append((-rem, name))
    for _, name in sorted(remainders)[:total - sum(amounts.values())]:
        amounts[name] += 1
    return amounts


def debits(credits, total, debit):
    if debit == total:
        return credits
    # Count the midpoints at or below debit / total. Each count differs
    # from its proportional quota by at most half, so only a few boundary
    # units need to be added or removed, independent of the lot size.
    counts = {name: (2 * n * debit + total) // (2 * total)
              for name, n in credits.items()}
    delta = debit - sum(counts.values())
    for _ in range(abs(delta)):
        if delta > 0:
            _, name = min((Fraction(2 * counts[k] + 1, 2 * n), k)
                          for k, n in credits.items() if counts[k] < n)
            counts[name] += 1
        else:
            _, name = max((Fraction(2 * counts[k] - 1, 2 * n), k)
                          for k, n in credits.items() if counts[k])
            counts[name] -= 1
    return counts


def snapshot(events, query):
    seen, through = query
    latest = {}
    for pos, event in enumerate(events[:seen]):
        key = event['id']
        if key not in latest or event['rev'] > latest[key][1]['rev']:
            latest[key] = (pos, event)
    replay = sorted((e['at'], pos, e) for pos, e in latest.values()
                    if e['op'] != 'void' and e['at'] <= through)
    remaining = {}
    available = Counter()
    outstanding = defaultdict(deque)
    rejected = []
    captures = []
    for _, _, event in replay:
        key = event['id']
        group = event['order'], event['src']
        amount = event['amount']
        if event['op'] == 'capture':
            captures.append(event)
            remaining[key] = amount
            outstanding[group].append(key)
            available[group] += amount
        elif available[group] < amount:
            rejected.append(key)
        else:
            available[group] -= amount
            queue = outstanding[group]
            while amount:
                lot = queue[0]
                used = min(amount, remaining[lot])
                remaining[lot] -= used
                amount -= used
                if not remaining[lot]:
                    queue.popleft()
                    del remaining[lot]

    # Each lot's debits telescope to its final cumulative consumption.
    net = defaultdict(Counter)
    for event in captures:
        amount = event['amount']
        p, q = event['rate']
        total = rounded(amount * p, q)
        consumed = amount - remaining.get(event['id'], 0)
        credits = split(total, event['weights'])
        spent = debits(credits, total, rounded(total * consumed, amount))
        for name, credit in credits.items():
            net[event['dst']][name] += credit - spent[name]
    return {'net': net, 'open': remaining, 'rejected': rejected}


def report(data):
    return [snapshot(data['events'], query) for query in data['queries']]


if __name__ == '__main__':
    json.dump([report(data) for data in json.load(sys.stdin)], sys.stdout)
