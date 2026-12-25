"""Warehouse stock report for the picking desk."""

import json
import sys
from collections import Counter


def snapshot(events, query):
    retained = []
    seen_ids = set()
    for arrival, event in enumerate(events):
        key = (event["warehouse"], event["id"])
        if key in seen_ids:
            continue
        seen_ids.add(key)
        if event["warehouse"] == query["warehouse"] and event["at"] <= query["at"]:
            retained.append((event["at"], arrival, event))
    retained.sort(key=lambda entry: (entry[0], entry[1]))

    on_hand = Counter()
    holds = Counter()
    products = set()
    rejected = []

    for _, _, event in retained:
        op = event["op"]
        lines = event["lines"]
        order = event.get("order")
        valid = True
        if op == "reserve":
            total_held = Counter()
            for (held_order, sku), quantity in holds.items():
                total_held[sku] += quantity
            valid = all(on_hand[sku] - total_held[sku] >= qty for sku, qty in lines.items())
        elif op in ("release", "ship"):
            valid = all(holds[(order, sku)] >= qty for sku, qty in lines.items())

        if not valid:
            rejected.append(event["id"])
            continue

        if op == "receive":
            for sku, qty in lines.items():
                products.add(sku)
                on_hand[sku] += qty
        elif op == "reserve":
            for sku, qty in lines.items():
                holds[(order, sku)] += qty
        elif op == "release":
            for sku, qty in lines.items():
                holds[(order, sku)] -= qty
        elif op == "ship":
            for sku, qty in lines.items():
                holds[(order, sku)] -= qty
                on_hand[sku] -= qty

    total_held = Counter()
    for (_, sku), quantity in holds.items():
        total_held[sku] += quantity
    stock = {
        sku: [on_hand[sku], total_held[sku], on_hand[sku] - total_held[sku]]
        for sku in products
    }
    return {"stock": stock, "rejected": rejected}


def report(data):
    return [snapshot(data["events"], query) for query in data["queries"]]


if __name__ == "__main__":
    json.dump([report(data) for data in json.load(sys.stdin)], sys.stdout)
