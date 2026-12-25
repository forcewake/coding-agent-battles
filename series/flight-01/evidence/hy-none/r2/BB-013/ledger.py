"""Warehouse stock report for the picking desk."""

import json
import sys
from collections import Counter, defaultdict


def apply_event(event, on_hand, held, order_holds, products, rejected):
    op = event["op"]
    lines = event["lines"]
    if op == "receive":
        for sku, qty in lines.items():
            products.add(sku)
            on_hand[sku] += qty
        return

    order = event["order"]
    if op == "reserve":
        for sku, qty in lines.items():
            if on_hand[sku] - held[sku] < qty:
                rejected.append(event["id"])
                return
        for sku, qty in lines.items():
            order_holds[order, sku] += qty
            held[sku] += qty
        return

    if op in ("release", "ship"):
        for sku, qty in lines.items():
            if order_holds[order, sku] < qty:
                rejected.append(event["id"])
                return
        for sku, qty in lines.items():
            order_holds[order, sku] -= qty
            held[sku] -= qty
            if op == "ship":
                on_hand[sku] -= qty


def report(data):
    seen = set()
    events_by_warehouse = defaultdict(list)
    for arrival, event in enumerate(data["events"]):
        key = (event["warehouse"], event["id"])
        if key in seen:
            continue
        seen.add(key)
        events_by_warehouse[event["warehouse"]].append((event["at"], arrival, event))
    for timeline in events_by_warehouse.values():
        timeline.sort(key=lambda item: (item[0], item[1]))

    queries_by_warehouse = defaultdict(list)
    for index, query in enumerate(data["queries"]):
        queries_by_warehouse[query["warehouse"]].append((query["at"], index))

    results = [None] * len(data["queries"])
    for warehouse, queries in queries_by_warehouse.items():
        timeline = events_by_warehouse[warehouse]
        on_hand = Counter()
        held = Counter()
        order_holds = Counter()
        products = set()
        rejected = []
        pos = 0
        for at, index in sorted(queries, key=lambda item: item[0]):
            while pos < len(timeline) and timeline[pos][0] <= at:
                apply_event(
                    timeline[pos][2], on_hand, held, order_holds, products, rejected
                )
                pos += 1
            results[index] = {
                "stock": {
                    sku: [on_hand[sku], held[sku], on_hand[sku] - held[sku]]
                    for sku in products
                },
                "rejected": list(rejected),
            }
    return results


if __name__ == "__main__":
    json.dump([report(data) for data in json.load(sys.stdin)], sys.stdout)
