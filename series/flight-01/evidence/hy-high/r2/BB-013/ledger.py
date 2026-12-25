"""Warehouse stock report for the picking desk."""

import json
import sys
from collections import Counter, defaultdict


def apply_event(event, on_hand, held, by_order, rejected):
    op = event["op"]
    lines = event["lines"]
    if op == "receive":
        for sku, qty in lines.items():
            on_hand[sku] += qty
        return

    order = event["order"]
    hold = by_order.get(order)
    if op == "reserve":
        for sku, qty in lines.items():
            if on_hand[sku] - held[sku] < qty:
                rejected.append(event["id"])
                return
        hold = by_order[order]
        for sku, qty in lines.items():
            held[sku] += qty
            hold[sku] += qty
    elif op in ("release", "ship"):
        if hold is None:
            rejected.append(event["id"])
            return
        for sku, qty in lines.items():
            if hold[sku] < qty:
                rejected.append(event["id"])
                return
        for sku, qty in lines.items():
            hold[sku] -= qty
            held[sku] -= qty
            if op == "ship":
                on_hand[sku] -= qty


def report(data):
    seen = set()
    by_warehouse = defaultdict(list)
    for arrival, event in enumerate(data["events"]):
        key = (event["warehouse"], event["id"])
        if key in seen:
            continue
        seen.add(key)
        by_warehouse[event["warehouse"]].append((event["at"], arrival, event))
    for events in by_warehouse.values():
        events.sort(key=lambda item: (item[0], item[1]))

    queries_by_warehouse = defaultdict(list)
    for index, query in enumerate(data["queries"]):
        queries_by_warehouse[query["warehouse"]].append((query["at"], index))

    results = [None] * len(data["queries"])
    for warehouse, queries in queries_by_warehouse.items():
        queries.sort()
        events = by_warehouse.get(warehouse, [])
        on_hand = Counter()
        held = Counter()
        by_order = defaultdict(Counter)
        rejected = []
        pos = 0
        for at, index in queries:
            while pos < len(events) and events[pos][0] <= at:
                apply_event(events[pos][2], on_hand, held, by_order, rejected)
                pos += 1
            results[index] = {
                "stock": {
                    sku: [n, held[sku], n - held[sku]]
                    for sku, n in on_hand.items()
                },
                "rejected": list(rejected),
            }
    return results


if __name__ == "__main__":
    json.dump([report(data) for data in json.load(sys.stdin)], sys.stdout)
