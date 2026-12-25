"""Warehouse stock report for the picking desk."""

import json
import sys
from collections import Counter, defaultdict


def snapshot(events, query):
    warehouse = query["warehouse"]
    retained = {}
    for arrival, event in enumerate(events):
        key = (event["warehouse"], event["id"])
        if key not in retained:
            retained[key] = (arrival, event)

    selected = [
        (event["at"], arrival, event)
        for arrival, event in retained.values()
        if event["warehouse"] == warehouse and event["at"] <= query["at"]
    ]
    selected.sort(key=lambda item: (item[0], item[1]))

    on_hand = Counter()
    held = Counter()
    holds = defaultdict(Counter)
    rejected = []

    for _, _, event in selected:
        op = event["op"]
        lines = event["lines"]
        if op == "receive":
            for sku, qty in lines.items():
                on_hand[sku] += qty
            continue

        order = event["order"]
        if op == "reserve":
            valid = all(
                on_hand[sku] - held[sku] >= qty
                for sku, qty in lines.items()
            )
        else:
            valid = all(holds[order][sku] >= qty for sku, qty in lines.items())

        if not valid:
            rejected.append(event["id"])
            continue

        for sku, qty in lines.items():
            if op == "reserve":
                holds[order][sku] += qty
                held[sku] += qty
            else:
                holds[order][sku] -= qty
                held[sku] -= qty
                if op == "ship":
                    on_hand[sku] -= qty

    stock = {
        sku: [quantity, held[sku], quantity - held[sku]]
        for sku, quantity in on_hand.items()
    }
    return {"stock": stock, "rejected": rejected}


def report(data):
    return [snapshot(data["events"], query) for query in data["queries"]]


if __name__ == "__main__":
    json.dump([report(data) for data in json.load(sys.stdin)], sys.stdout)
