"""Warehouse stock report for the picking desk."""

import json
import sys
from collections import Counter


def retained_events(events):
    """Keep first arrival for each (warehouse, id), ignoring retries."""
    seen = set()
    kept = []
    for arrival, event in enumerate(events):
        key = (event["warehouse"], event["id"])
        if key in seen:
            continue
        seen.add(key)
        kept.append((arrival, event))
    return kept


def snapshot(ordered_events, query):
    on_hand, held = Counter(), Counter()
    order_held = Counter()
    products = set()
    rejected = []
    for _arrival, event in ordered_events:
        if event["warehouse"] != query["warehouse"] or event["at"] > query["at"]:
            continue
        op = event["op"]
        if op == "receive":
            for sku, qty in event["lines"].items():
                on_hand[sku] += qty
                products.add(sku)
            continue
        order = event["order"]
        if op == "reserve":
            ok = all(on_hand[sku] - held[sku] >= qty for sku, qty in event["lines"].items())
        else:
            ok = all(order_held[(order, sku)] >= qty for sku, qty in event["lines"].items())
        if not ok:
            rejected.append(event["id"])
            continue
        for sku, qty in event["lines"].items():
            if op == "reserve":
                held[sku] += qty
                order_held[(order, sku)] += qty
            elif op == "release":
                held[sku] -= qty
                order_held[(order, sku)] -= qty
            elif op == "ship":
                held[sku] -= qty
                order_held[(order, sku)] -= qty
                on_hand[sku] -= qty

    stock = {sku: [on_hand[sku], held[sku], on_hand[sku] - held[sku]] for sku in products}
    return {"stock": stock, "rejected": rejected}


def report(data):
    kept = retained_events(data["events"])
    ordered = sorted(kept, key=lambda pair: (pair[1]["at"], pair[0]))
    return [snapshot(ordered, query) for query in data["queries"]]


if __name__ == "__main__":
    json.dump([report(data) for data in json.load(sys.stdin)], sys.stdout)
