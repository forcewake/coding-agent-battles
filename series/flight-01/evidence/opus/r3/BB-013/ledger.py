"""Warehouse stock report for the picking desk."""

import json
import sys
from collections import Counter


def retained(events):
    """Group first arrivals by warehouse, in replay order."""
    seen = set()
    by_warehouse = {}
    for event in events:
        key = (event["warehouse"], event["id"])
        if key not in seen:
            seen.add(key)
            by_warehouse.setdefault(event["warehouse"], []).append(event)
    for group in by_warehouse.values():
        group.sort(key=lambda event: event["at"])  # stable: ties keep arrival order
    return by_warehouse


def snapshot(events, until):
    on_hand, held = Counter(), Counter()
    order_held = Counter()  # (order, sku) -> units
    rejected = []
    for event in events:
        if event["at"] > until:
            break
        op, lines = event["op"], event["lines"]
        if op == "receive":
            for sku, qty in lines.items():
                on_hand[sku] += qty
            continue

        order = event["order"]
        if op == "reserve":
            ok = all(on_hand[sku] - held[sku] >= qty for sku, qty in lines.items())
        else:
            ok = all(order_held[order, sku] >= qty for sku, qty in lines.items())
        if not ok:
            rejected.append(event["id"])
            continue

        for sku, qty in lines.items():
            change = qty if op == "reserve" else -qty
            held[sku] += change
            order_held[order, sku] += change
            if op == "ship":
                on_hand[sku] -= qty

    stock = {sku: [n, held[sku], n - held[sku]] for sku, n in on_hand.items()}
    return {"stock": stock, "rejected": rejected}


def report(data):
    events = retained(data["events"])
    return [snapshot(events.get(q["warehouse"], []), q["at"]) for q in data["queries"]]


if __name__ == "__main__":
    json.dump([report(data) for data in json.load(sys.stdin)], sys.stdout)
