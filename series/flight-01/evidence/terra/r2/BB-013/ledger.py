import json
import sys
from collections import Counter, defaultdict


def report(data):
    seen = set()
    warehouses = defaultdict(list)
    for event in data['events']:
        key = (event['warehouse'], event['id'])
        if key not in seen:
            seen.add(key)
            warehouses[event['warehouse']].append(event)
    for events in warehouses.values():
        events.sort(key=lambda event: event['at'])

    def snapshot(query):
        on_hand = Counter()
        total_held = Counter()
        orders = defaultdict(Counter)
        rejected = []
        for event in warehouses.get(query['warehouse'], []):
            if event['at'] > query['at']:
                break
            op = event['op']
            lines = event['lines']
            if op == 'receive':
                for sku, qty in lines.items():
                    on_hand[sku] += qty
                continue
            held = orders[event['order']]
            if op == 'reserve':
                valid = all(on_hand[sku] - total_held[sku] >= qty for sku, qty in lines.items())
            else:
                valid = all(held[sku] >= qty for sku, qty in lines.items())
            if not valid:
                rejected.append(event['id'])
                continue
            for sku, qty in lines.items():
                if op == 'reserve':
                    held[sku] += qty
                    total_held[sku] += qty
                else:
                    held[sku] -= qty
                    total_held[sku] -= qty
                    if op == 'ship':
                        on_hand[sku] -= qty
        return {'stock': {sku: [n, total_held[sku], n - total_held[sku]] for sku, n in on_hand.items()}, 'rejected': rejected}

    return [snapshot(query) for query in data['queries']]


if __name__ == '__main__':
    json.dump([report(data) for data in json.load(sys.stdin)], sys.stdout)
