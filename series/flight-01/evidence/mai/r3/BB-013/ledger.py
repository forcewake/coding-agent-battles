"""Warehouse stock report for the picking desk."""

import json
import sys
from collections import Counter, defaultdict


def retain_events(events):
    retained = []
    seen = set()
    for arrival, event in enumerate(events):
        key = (event["warehouse"], event["id"])
        if key in seen:
            continue
        seen.add(key)
        retained.append((arrival, event))
    retained.sort(key=lambda item: (item[1]["at"], item[0]))
    return [event for _, event in retained]


def snapshot(events, query):
    warehouse = query["warehouse"]
    cutoff = query["at"]
    on_hand = Counter()
    held = Counter()
    order_held = defaultdict(Counter)
    received_products = set()
    rejected = []

    for event in events:
        if event["warehouse"] != warehouse:
            continue
        if event["at"] > cutoff:
            break

        op = event["op"]
        lines = event["lines"]
        if op == "reserve":
            valid = all(on_hand[sku] - held[sku] >= qty for sku, qty in lines.items())
        elif op in ("release", "ship"):
            order = event["order"]
            valid = all(order_held[order][sku] >= qty for sku, qty in lines.items())
        else:
            valid = True

        if not valid:
            rejected.append(event["id"])
            continue

        for sku, qty in lines.items():
            if op == "receive":
                on_hand[sku] += qty
                received_products.add(sku)
            elif op == "reserve":
                held[sku] += qty
                order_held[event["order"]][sku] += qty
            elif op == "release":
                held[sku] -= qty
                order_held[event["order"]][sku] -= qty
            elif op == "ship":
                held[sku] -= qty
                order_held[event["order"]][sku] -= qty
                on_hand[sku] -= qty

    stock = {
        sku: [on_hand[sku], held[sku], on_hand[sku] - held[sku]]
        for sku in received_products
    }
    return {"stock": stock, "rejected": rejected}


def report(data):
    events = retain_events(data["events"])
    return [snapshot(events, query) for query in data["queries"]]


if __name__ == "__main__":
    json.dump([report(data) for data in json.load(sys.stdin)], sys.stdout)
