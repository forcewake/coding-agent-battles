"""Rebuild marketplace payout statements from the processor journal."""
import json
import sys


def rounded(a, b):
    q, r = divmod(a, b)
    return q + (2 * r > b or (2 * r == b and q % 2 == 1))


def debits(credits, target):
    if not target:
        return {name: 0 for name in credits}
    maximum = max(credits.values())
    scale = 1 << (2 * maximum.bit_length() + 2)
    def counts(x):
        return {name: min(n, ((2 * n * x // scale) + 1) // 2)
                for name, n in credits.items()}
    lo, hi = 0, scale
    while lo + 1 < hi:
        mid = (lo + hi) // 2
        if sum(counts(mid).values()) < target:
            lo = mid
        else:
            hi = mid
    result = counts(lo)
    needed = target - sum(result.values())
    candidates = [name for name, n in credits.items() if result[name] < n]
    best = candidates[0]
    for name in candidates[1:]:
        if (2 * result[name] + 1) * credits[best] < (2 * result[best] + 1) * credits[name]:
            best = name
    tied = sorted(name for name in candidates
                  if (2 * result[name] + 1) * credits[best] == (2 * result[best] + 1) * credits[name])
    for name in tied[:needed]:
        result[name] += 1
    return result


def snapshot(events, query):
    seen, through = query
    winners = {}
    for pos, event in enumerate(events[:seen]):
        old = winners.get(event['id'])
        if old is None or event['rev'] > old[1]['rev']:
            winners[event['id']] = (pos, event)
    replay = sorted((pos, event) for pos, event in winners.values()
                    if event['op'] != 'void' and event['at'] <= through)
    replay.sort(key=lambda pair: (pair[1]['at'], pair[0]))
    net, lots, rejected = {}, [], []
    for _, event in replay:
        if event['op'] == 'capture':
            amount = event['amount']
            p, q = event['rate']
            total = rounded(amount * p, q)
            weights = event['weights']
            divisor = sum(weights.values())
            credits = {name: total * weight // divisor for name, weight in weights.items()}
            remainder = total - sum(credits.values())
            order = sorted(weights, key=lambda name: (-(total * weights[name] % divisor), name))
            for name in order[:remainder]:
                credits[name] += 1
            currency = net.setdefault(event['dst'], {})
            for name, value in credits.items():
                currency[name] = currency.get(name, 0) + value
            lots.append({'event': event, 'remaining': amount, 'total': total,
                         'credits': credits, 'debited': {name: 0 for name in credits}})
        else:
            matching = [lot for lot in lots if lot['remaining'] and
                        lot['event']['order'] == event['order'] and lot['event']['src'] == event['src']]
            amount = event['amount']
            if sum(lot['remaining'] for lot in matching) < amount:
                rejected.append(event['id'])
                continue
            for lot in matching:
                used = min(amount, lot['remaining'])
                lot['remaining'] -= used
                amount -= used
                capture = lot['event']
                target = rounded(lot['total'] * (capture['amount'] - lot['remaining']), capture['amount'])
                current = debits(lot['credits'], target)
                currency = net[capture['dst']]
                for name, value in current.items():
                    currency[name] -= value - lot['debited'][name]
                lot['debited'] = current
                if not amount:
                    break
    return {'net': net, 'open': {lot['event']['id']: lot['remaining'] for lot in lots if lot['remaining']}, 'rejected': rejected}


def report(data):
    return [snapshot(data['events'], query) for query in data['queries']]


if __name__ == '__main__':
    json.dump([report(data) for data in json.load(sys.stdin)], sys.stdout)
