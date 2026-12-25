"""Warehouse stock report for the picking desk."""

import json
import sys
from collections import Counter


def first_arrivals(events):
    kept = {}
    for event in events:
        kept.setdefault((event["warehouse"], event["id"]), event)
    return list(kept.values())


def snapshot(events, query):
    on_hand, held, order_held = Counter(), Counter(), Counter()
    rejected = []
    selected = [
        event for event in events
        if event["warehouse"] == query["warehouse"] and event["at"] <= query["at"]
    ]
    # The sort is stable, so ties keep arrival order.
    for event in sorted(selected, key=lambda event: event["at"]):
        op = event["op"]
        lines = event["lines"].items()

        if op == "receive":
            for sku, qty in lines:
                on_hand[sku] += qty
            continue

        order = event["order"]
        if op == "reserve":
            ok = all(on_hand[sku] - held[sku] >= qty for sku, qty in lines)
        else:
            ok = all(order_held[order, sku] >= qty for sku, qty in lines)
        if not ok:
            rejected.append(event["id"])
            continue

        for sku, qty in lines:
            change = qty if op == "reserve" else -qty
            held[sku] += change
            order_held[order, sku] += change
            if op == "ship":
                on_hand[sku] -= qty

    stock = {sku: [n, held[sku], n - held[sku]] for sku, n in on_hand.items()}
    return {"stock": stock, "rejected": rejected}


def report(data):
    events = first_arrivals(data["events"])
    return [snapshot(events, query) for query in data["queries"]]


if __name__ == "__main__":
    json.dump([report(data) for data in json.load(sys.stdin)], sys.stdout)
