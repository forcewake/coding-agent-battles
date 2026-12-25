import json
import sys
from collections import defaultdict


def round_ratio(n, d):
    q, r = divmod(n, d)
    twice = r * 2
    if twice > d:
        return q + 1
    if twice < d:
        return q
    return q if q % 2 == 0 else q + 1


def strict_count(n, r_num, r_den):
    """Number of j=1..n with (2*j-1)/(2*n) < r_num/r_den."""
    return (r_num * 2 * n + r_den - 1) // (2 * r_den)


def exact_tie(j_num, j_den, n_payee):
    """Whether (2*j-1)/(2*n) equals j_num/j_den, returning j or 0."""
    x = j_num * 2 * n_payee
    if x % j_den:
        return 0
    odd = x // j_den
    if odd < 1 or odd % 2 == 0:
        return 0
    return (odd + 1) // 2


def debit_rank(payees, j_payee, j_index, limit):
    """Rank of one unit in the merged unit sequence; 1-based."""
    n = payees[j_payee]
    r_num = 2 * j_index - 1
    r_den = 2 * n

    less = 0
    for name in payees:
        less += strict_count(payees[name], r_num, r_den)

    ties_before = 0
    for name in sorted(payees):
        if exact_tie(r_num, r_den, payees[name]) == 0:
            continue
        if name < j_payee:
            ties_before += 1
    return less + ties_before + 1


def cumulative_payee_debits(payees, total, consumed, source_amount):
    """Cumulative debit counts for all payees, without iterating over units."""
    debit = round_ratio(total * consumed, source_amount)
    names = sorted(payees)

    if debit == 0:
        return {name: 0 for name in names}

    candidates = []
    for name in names:
        n = payees[name]
        lo = 1
        hi = n
        found = None
        while lo <= hi:
            mid = (lo + hi) // 2
            rank = debit_rank(payees, name, mid, debit)
            if rank >= debit:
                found = mid
                hi = mid - 1
            else:
                lo = mid + 1
        if found is not None:
            r_num = 2 * found - 1
            r_den = 2 * n
            candidates.append((r_num, r_den, name))

    if not candidates:
        return {name: 0 for name in names}

    # The smallest candidate threshold is the debit-th unit fraction.
    r_num, r_den, _ = min(candidates, key=lambda c: (c[0] * 2, c[1]))

    # Compare fractions exactly when selecting the minimum.
    threshold = None
    for r1, d1, name in candidates:
        if threshold is None:
            threshold = (r1, d1)
        else:
            a, b = threshold
            if r1 * b < a * d1:
                threshold = (r1, d1)
    r_num, r_den = threshold

    result = {name: strict_count(payees[name], r_num, r_den) for name in names}
    ties_before = 0
    for name in names:
        if exact_tie(r_num, r_den, payees[name]):
            tie_rank = strict_count(payees[name], r_num, r_den)
            # Reconstruct the global rank; add this payee only if its unit is
            # among the first debit units.
            less_all = sum(strict_count(payees[q], r_num, r_den) for q in names)
            rank = less_all + ties_before + 1
            if rank <= debit:
                result[name] += 1
            ties_before += 1

    return result


def split_amount(total, weights):
    weight_total = sum(weights.values())
    base = {}
    remainders = {}
    for payee, weight in weights.items():
        floor, rem = divmod(total * weight, weight_total)
        base[payee] = floor
        remainders[payee] = rem

    remaining = total - sum(base.values())
    order = sorted(weights, key=lambda name: (-remainders[name] * 1, name))
    order.sort(key=lambda name: (-remainders[name], name))
    for name in order[:remaining]:
        base[name] += 1
    return base


def snapshot(events, query):
    seen, through = query

    winners = {}
    arrival = {}
    for pos, event in enumerate(events[:seen]):
        event_id = event['id']
        old = winners.get(event_id)
        if old is None or event['rev'] > old['rev']:
            winners[event_id] = event
            arrival[event_id] = pos
        elif event['rev'] == old['rev']:
            # Keep the first arrival at this revision.
            pass

    replay = []
    for event_id, event in winners.items():
        if event['op'] != 'void' and event['at'] <= through:
            replay.append((event['at'], arrival[event_id], event_id, event))
    replay.sort(key=lambda item: (item[0], item[1]))

    net = defaultdict(lambda: defaultdict(int))
    lots = []
    remaining_by_id = {}
    rejected = []

    for at, pos, event_id, event in replay:
        op = event['op']
        if op == 'capture':
            p, q = event['rate']
            total = round_ratio(event['amount'] * p, q)
            credits = split_amount(total, event['weights'])

            for payee in event['weights']:
                net[event['dst']][payee] += credits[payee]

            lot = {
                'id': event_id,
                'order': event['order'],
                'src': event['src'],
                'amount': event['amount'],
                'dst': event['dst'],
                'total': total,
                'credits': credits,
                'consumed': 0,
            }
            lots.append(lot)
            remaining_by_id[event_id] = event['amount']

        elif op == 'refund':
            matching = [lot for lot in lots
                        if lot['order'] == event['order']
                        and lot['src'] == event['src']
                        and remaining_by_id.get(lot['id'], 0) > 0]
            available = sum(remaining_by_id[lot['id']] for lot in matching)
            if available < event['amount']:
                rejected.append(event_id)
                continue

            left = event['amount']
            for lot in matching:
                if left == 0:
                    break
                rem = remaining_by_id[lot['id']]
                used = min(left, rem)
                if used == 0:
                    continue

                old_consumed = lot['consumed']
                new_consumed = old_consumed + used
                old_counts = cumulative_payee_debits(
                    lot['credits'], lot['total'], old_consumed, lot['amount'])
                new_counts = cumulative_payee_debits(
                    lot['credits'], lot['total'], new_consumed, lot['amount'])

                for payee in lot['credits']:
                    net[lot['dst']][payee] -= new_counts[payee] - old_counts[payee]

                lot['consumed'] = new_consumed
                remaining_by_id[lot['id']] = rem - used
                left -= used

    net_output = {}
    for dst in sorted(net):
        payees = net[dst]
        net_output[dst] = {name: payees[name] for name in sorted(payees)}

    open_output = {}
    for lot in lots:
        rem = remaining_by_id.get(lot['id'], 0)
        if rem > 0:
            open_output[lot['id']] = rem

    return {'net': net_output, 'open': open_output, 'rejected': rejected}


def report(data):
    events = data['events']
    return [snapshot(events, query) for query in data['queries']]


json.dump([report(data) for data in json.load(sys.stdin)], sys.stdout)
