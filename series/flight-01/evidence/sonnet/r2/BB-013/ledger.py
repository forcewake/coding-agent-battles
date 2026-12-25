"""Warehouse stock report for the picking desk."""

import json
import sys
from collections import Counter


def retained(events):
    """First arrival per (warehouse, id), grouped by warehouse in replay order."""
    first = {}
    for event in events:
        first.setdefault((event["warehouse"], event["id"]), event)
    ledgers = {}
    for event in first.values():
        ledgers.setdefault(event["warehouse"], []).append(event)
    for ledger in ledgers.values():
        ledger.sort(key=lambda event: event["at"])  # stable: ties keep arrival order
    return ledgers


def snapshot(ledger, until):
    on_hand = Counter()
    held = Counter()  # per product, across all orders
    holds = Counter()  # per (order, product)
    rejected = []
    for event in ledger:
        if event["at"] > until:
            break
        op = event["op"]
        lines = event["lines"]
        if op == "receive":
            on_hand.update(lines)
            continue

        order = event["order"]
        if op == "reserve":
            ok = all(on_hand[sku] - held[sku] >= qty for sku, qty in lines.items())
        else:
            ok = all(holds[order, sku] >= qty for sku, qty in lines.items())
        if not ok:
            rejected.append(event["id"])
            continue

        for sku, qty in lines.items():
            change = qty if op == "reserve" else -qty
            held[sku] += change
            holds[order, sku] += change
            if op == "ship":
                on_hand[sku] -= qty

    stock = {sku: [n, held[sku], n - held[sku]] for sku, n in on_hand.items()}
    return {"stock": stock, "rejected": rejected}


def report(data):
    ledgers = retained(data["events"])
    return [
        snapshot(ledgers.get(query["warehouse"], []), query["at"])
        for query in data["queries"]
    ]


if __name__ == "__main__":
    json.dump([report(data) for data in json.load(sys.stdin)], sys.stdout)
