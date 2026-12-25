"""Warehouse stock report for the picking desk."""

import json
import sys
from collections import Counter, defaultdict


def snapshot(events, query):
    on_hand, held = Counter(), Counter()
    holds = defaultdict(Counter)
    rejected = []
    selected = [
        event for event in events
        if event["warehouse"] == query["warehouse"] and event["at"] <= query["at"]
    ]
    selected.sort(key=lambda event: event["at"])

    for event in selected:
        op = event["op"]
        lines = event["lines"]
        if op == "receive":
            for sku, qty in lines.items():
                on_hand[sku] += qty
            continue

        order = event["order"]
        order_held = holds[order]
        if op == "reserve":
            valid = all(
                on_hand.get(sku, 0) - held.get(sku, 0) >= qty
                for sku, qty in lines.items()
            )
        else:
            valid = all(
                order_held.get(sku, 0) >= qty
                for sku, qty in lines.items()
            )

        if not valid:
            rejected.append(event["id"])
            continue

        for sku, qty in lines.items():
            if op == "reserve":
                held[sku] += qty
                order_held[sku] += qty
            else:
                held[sku] -= qty
                order_held[sku] -= qty
                if op == "ship":
                    on_hand[sku] -= qty

    stock = {
        sku: [quantity, held.get(sku, 0), quantity - held.get(sku, 0)]
        for sku, quantity in on_hand.items()
    }
    return {"stock": stock, "rejected": rejected}


def report(data):
    retained = {}
    for event in data["events"]:
        key = (event["warehouse"], event["id"])
        if key not in retained:
            retained[key] = event
    events = list(retained.values())
    return [snapshot(events, query) for query in data["queries"]]


if __name__ == "__main__":
    json.dump([report(data) for data in json.load(sys.stdin)], sys.stdout)
