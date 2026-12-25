import json
import sys


def round_even(num, den):
    q, r = divmod(num, den)
    twice = 2 * r
    if twice > den or (twice == den and q % 2):
        q += 1
    return q


def split_credit(total, weights):
    weight_sum = sum(weights.values())
    result = {}
    remainders = []
    used = 0
    for name, weight in weights.items():
        q, r = divmod(total * weight, weight_sum)
        result[name] = q
        used += q
        remainders.append((r, name))
    for _, name in sorted(remainders, key=lambda x: (-x[0], x[1]))[:total - used]:
        result[name] += 1
    return result


def unit_counts(credits, debit):
    names = sorted(name for name, count in credits.items() if count > 0)
    total = sum(credits[name] for name in names)
    if debit <= 0 or total == 0:
        return {name: 0 for name in credits}
    if debit >= total:
        return dict(credits)

    def lt_count(n, num, den):
        # Number of (2k-1)/(2n) strictly below num/den.
        ceil_value = (num * 2 * n + den - 1) // den
        return max(0, min(n, (ceil_value - 1 + 1) // 2))

    def le_count(n, num, den):
        value = (num * 2 * n) // den
        return max(0, min(n, (value + 1) // 2))

    def rank(name, k):
        n = credits[name]
        num, den = 2 * k - 1, 2 * n
        result = 0
        for other in names:
            m = credits[other]
            result += le_count(m, num, den) if other <= name else lt_count(m, num, den)
        return result

    candidates = []
    for name in names:
        lo, hi = 1, credits[name]
        found = None
        while lo <= hi:
            mid = (lo + hi) // 2
            if rank(name, mid) >= debit:
                found = mid
                hi = mid - 1
            else:
                lo = mid + 1
        if found is not None:
            n = credits[name]
            candidates.append((name, found, 2 * found - 1, 2 * n))
    target = min(candidates, key=lambda c: (c[2] / c[3], c[0]))
    # Compare fractions exactly when selecting the boundary item.
    for candidate in candidates:
        if candidate[2] * target[3] < target[2] * candidate[3] or (
            candidate[2] * target[3] == target[2] * candidate[3] and candidate[0] < target[0]
        ):
            target = candidate
    name, k, num, den = target
    result = {}
    for other, count in credits.items():
        if count <= 0:
            result[other] = 0
            continue
        result[other] = lt_count(count, num, den)
        if other < name:
            result[other] = le_count(count, num, den)
    result[name] += 1
    return result


def snapshot(events, query):
    seen, through = query
    winners = {}
    for position, event in enumerate(events[:seen]):
        old = winners.get(event['id'])
        if old is None or event['rev'] > old[0]['rev']:
            winners[event['id']] = (event, position)
    replay = [(event, position) for event, position in winners.values()
              if event['op'] != 'void' and event['at'] <= through]
    replay.sort(key=lambda pair: (pair[0]['at'], pair[1]))

    net = {}
    lots = []
    rejected = []
    for event, _ in replay:
        if event['op'] == 'capture':
            amount = event['amount']
            p, q = event['rate']
            total = round_even(amount * p, q)
            credits = split_credit(total, event['weights'])
            currency = event['dst']
            account = net.setdefault(currency, {})
            for name in credits:
                account.setdefault(name, 0)
            lots.append({'id': event['id'], 'order': event['order'], 'src': event['src'],
                         'amount': amount, 'remaining': amount, 'total': total,
                         'credits': credits, 'consumed': 0, 'debited': {n: 0 for n in credits},
                         'currency': currency})
            for name, value in credits.items():
                account[name] += value
            continue

        need = event['amount']
        plan = []
        for lot in lots:
            if lot['remaining'] and lot['order'] == event['order'] and lot['src'] == event['src']:
                used = min(need, lot['remaining'])
                plan.append((lot, used))
                need -= used
                if need == 0:
                    break
        if need:
            rejected.append(event['id'])
            continue
        for lot, used in plan:
            before = lot['consumed']
            after = before + used
            debit_total = round_even(lot['total'] * after, lot['amount'])
            target = unit_counts(lot['credits'], debit_total)
            account = net[lot['currency']]
            for name, cumulative in target.items():
                delta = cumulative - lot['debited'][name]
                account[name] -= delta
                lot['debited'][name] = cumulative
            lot['consumed'] = after
            lot['remaining'] -= used

    open_lots = {lot['id']: lot['remaining'] for lot in lots if lot['remaining']}
    return {'net': net, 'open': open_lots, 'rejected': rejected}


def report(data):
    return [snapshot(data['events'], query) for query in data['queries']]


if __name__ == '__main__':
    json.dump([report(data) for data in json.load(sys.stdin)], sys.stdout)
