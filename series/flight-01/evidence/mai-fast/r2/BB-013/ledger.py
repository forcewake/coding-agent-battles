"""Warehouse stock report for the picking desk."""

import json
import sys
from collections import Counter, defaultdict


def snapshot(events, query):
    on_hand = Counter()
    held = Counter()
    order_held = defaultdict(Counter)
    received = set()
    rejected = []

    selected = []
    for arrival, event in events:
        if event["warehouse"] == query["warehouse"] and event["at"] <= query["at"]:
            selected.append((arrival, event))

    for _, event in sorted(selected, key=lambda item: (item[1]["at"], item[0])):
        op = event["op"]
        lines = event["lines"]

        if op == "receive":
            for sku, qty in lines.items():
                received.add(sku)
                on_hand[sku] += qty
            continue

        order = event["order"]

        if op == "reserve":
            valid = all(on_hand[sku] - held[sku] >= qty for sku, qty in lines.items())
            if not valid:
                rejected.append(event["id"])
                continue
            for sku, qty in lines.items():
                held[sku] += qty
                order_held[order][sku] += qty

        elif op == "release":
            valid = all(order_held[order][sku] >= qty for sku, qty in lines.items())
            if not valid:
                rejected.append(event["id"])
                continue
            for sku, qty in lines.items():
                held[sku] -= qty
                order_held[order][sku] -= qty

        elif op == "ship":
            valid = all(order_held[order][sku] >= qty for sku, qty in lines.items())
            if not valid:
                rejected.append(event["id"])
                continue
            for sku, qty in lines.items():
                held[sku] -= qty
                order_held[order][sku] -= qty
                on_hand[sku] -= qty

    stock = {
        sku: [on_hand[sku], held[sku], on_hand[sku] - held[sku]]
        for sku in received
    }
    return {"stock": stock, "rejected": rejected}


def report(data):
    seen = set()
    retained = []
    for arrival, event in enumerate(data["events"]):
        key = (event["warehouse"], event["id"])
        if key in seen:
            continue
        seen.add(key)
        retained.append((arrival, event))

    return [snapshot(retained, query) for query in data["queries"]]


if __name__ == "__main__":
    json.dump([report(data) for data in json.load(sys.stdin)], sys.stdout)
