"""Warehouse stock report for the picking desk."""

import json
import sys
from collections import Counter


def retained(events):
    """First arrival of each (warehouse, id), in arrival order."""
    first = {}
    for event in events:
        first.setdefault((event["warehouse"], event["id"]), event)
    return list(first.values())


def snapshot(events, query):
    on_hand, held = Counter(), Counter()
    order_held = Counter()  # (order, sku) -> units held
    rejected = []
    selected = (
        event for event in events
        if event["warehouse"] == query["warehouse"] and event["at"] <= query["at"]
    )
    # sorted() is stable, so equal times keep arrival order.
    for event in sorted(selected, key=lambda event: event["at"]):
        op, lines = event["op"], event["lines"]
        if op == "receive":
            on_hand.update(lines)
            continue

        order = event["order"]
        # Check every line before changing anything: events are all or nothing.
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
    return [snapshot(events, query) for query in data["queries"]]


if __name__ == "__main__":
    json.dump([report(data) for data in json.load(sys.stdin)], sys.stdout)
