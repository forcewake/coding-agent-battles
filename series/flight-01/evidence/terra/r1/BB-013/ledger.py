"""Warehouse stock report for the picking desk."""
import json
import sys
from collections import Counter, defaultdict


def snapshot(events, query):
    on_hand, held = Counter(), Counter()
    orders = defaultdict(Counter)
    rejected = []
    for event in events:
        if event['warehouse'] != query['warehouse'] or event['at'] > query['at']:
            continue
        op, lines = event['op'], event['lines']
        if op == 'receive':
            on_hand.update(lines)
            continue
        order = orders[event['order']]
        if op == 'reserve':
            valid = all(on_hand[sku] - held[sku] >= qty for sku, qty in lines.items())
        else:
            valid = all(order[sku] >= qty for sku, qty in lines.items())
        if not valid:
            rejected.append(event['id'])
            continue
        for sku, qty in lines.items():
            if op == 'reserve':
                order[sku] += qty
                held[sku] += qty
            else:
                order[sku] -= qty
                held[sku] -= qty
                if op == 'ship':
                    on_hand[sku] -= qty
    return {'stock': {sku: [n, held[sku], n - held[sku]] for sku, n in on_hand.items()}, 'rejected': rejected}


def report(data):
    seen = set()
    retained = []
    for event in data['events']:
        key = event['warehouse'], event['id']
        if key not in seen:
            seen.add(key)
            retained.append(event)
    retained.sort(key=lambda event: event['at'])
    return [snapshot(retained, query) for query in data['queries']]


if __name__ == '__main__':
    json.dump([report(data) for data in json.load(sys.stdin)], sys.stdout)
