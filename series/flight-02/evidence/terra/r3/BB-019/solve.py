import json, sys
from functools import cmp_to_key

def rnd(a, b):
    q, r = divmod(a, b)
    return q + (2*r > b or (2*r == b and q % 2 == 1))

def allocations(credit, d):
    if not d: return {k: 0 for k in credit}
    total = sum(credit.values())
    if d == total: return credit.copy()
    den = 1 << (2 * total.bit_length() + 4)
    def count(num, n): return min(n, (2*n*num // den + 1) // 2)
    lo, hi = 0, den
    while lo + 1 < hi:
        mid = (lo + hi) // 2
        if sum(count(mid, n) for n in credit.values()) >= d: hi = mid
        else: lo = mid
    result = {k: count(lo, n) for k, n in credit.items()}
    candidates = [(k, 2*result[k]+1, 2*n) for k, n in credit.items() if result[k] < n]
    def cmp(a,b):
        x = a[1]*b[2] - b[1]*a[2]
        return (x > 0) - (x < 0) or ((a[0] > b[0]) - (a[0] < b[0]))
    candidates.sort(key=cmp_to_key(cmp))
    for k, _, _ in candidates[:d - sum(result.values())]: result[k] += 1
    return result

def snapshot(events, query):
    seen, through = query; winners = {}
    for pos, event in enumerate(events[:seen]):
        old = winners.get(event['id'])
        if old is None or event['rev'] > old[1]['rev']: winners[event['id']] = (pos, event)
    selected = sorted((e['at'], pos, e) for pos, e in winners.values() if e['op'] != 'void' and e['at'] <= through)
    net = {}; lots = []; rejected = []
    for _, _, e in selected:
        if e['op'] == 'capture':
            amount = e['amount']; p, q = e['rate']; total = rnd(amount*p, q); weights = e['weights']; w = sum(weights.values())
            credits = {k: total*v // w for k, v in weights.items()}
            order = sorted(weights, key=lambda k: (-(total*weights[k] % w), k))
            for k in order[:total-sum(credits.values())]: credits[k] += 1
            currency = net.setdefault(e['dst'], {})
            for k, v in credits.items(): currency[k] = currency.get(k, 0) + v
            lots.append({'id': e['id'], 'order': e['order'], 'src': e['src'], 'dst': e['dst'], 'amount': amount, 'used': 0, 'total': total, 'credit': credits, 'debited': {k: 0 for k in credits}})
        else:
            matching = [l for l in lots if l['order'] == e['order'] and l['src'] == e['src'] and l['used'] < l['amount']]
            if sum(l['amount']-l['used'] for l in matching) < e['amount']:
                rejected.append(e['id']); continue
            remaining = e['amount']
            for lot in matching:
                used = min(remaining, lot['amount'] - lot['used']); lot['used'] += used; remaining -= used
                debit = allocations(lot['credit'], rnd(lot['total']*lot['used'], lot['amount']))
                for k, v in debit.items(): net[lot['dst']][k] -= v - lot['debited'][k]
                lot['debited'] = debit
                if not remaining: break
    return {'net': net, 'open': {l['id']: l['amount'] - l['used'] for l in lots if l['used'] < l['amount']}, 'rejected': rejected}

json.dump([[snapshot(r['events'], q) for q in r['queries']] for r in json.load(sys.stdin)], sys.stdout)
