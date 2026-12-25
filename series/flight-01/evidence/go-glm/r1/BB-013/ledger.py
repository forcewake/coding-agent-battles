"""Warehouse stock report for the picking desk."""

import json
import sys
from collections import Counter, defaultdict


def retained(events):
    """First arrival for each (warehouse, id), tagged with arrival order."""
    seen = set()
    kept = []
    for arrival, event in enumerate(events):
        key = (event["warehouse"], event["id"])
        if key in seen:
            continue
        seen.add(key)
        kept.append((event["at"], arrival, event))
    return kept


def snapshot(events, query):
    on_hand, held = Counter(), Counter()
    by_order = defaultdict(Counter)
    rejected = []
    replay = sorted(item for item in retained(events)
                    if item[2]["warehouse"] == query["warehouse"]
                    and item[2]["at"] <= query["at"])
    for _, _, event in replay:
        op, lines = event["op"], event["lines"]
        if op == "receive":
            for sku, qty in lines.items():
                on_hand[sku] += qty
            continue
        holds = by_order[event["order"]]
        if op == "reserve":
            if any(on_hand[sku] - held[sku] < qty for sku, qty in lines.items()):
                rejected.append(event["id"])
                continue
            for sku, qty in lines.items():
                held[sku] += qty
                holds[sku] += qty
        else:
            if any(holds[sku] < qty for sku, qty in lines.items()):
                rejected.append(event["id"])
                continue
            for sku, qty in lines.items():
                holds[sku] -= qty
                held[sku] -= qty
                if op == "ship":
                    on_hand[sku] -= qty
    stock = {sku: [on_hand[sku], held[sku], on_hand[sku] - held[sku]]
             for sku in on_hand}
    return {"stock": stock, "rejected": rejected}


def report(data):
    return [snapshot(data["events"], query) for query in data["queries"]]


if __name__ == "__main__":
    json.dump([report(data) for data in json.load(sys.stdin)], sys.stdout)
