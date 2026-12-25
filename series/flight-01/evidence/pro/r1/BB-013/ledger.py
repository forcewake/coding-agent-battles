"""Warehouse stock report for the picking desk."""

import json
import sys
from collections import Counter, defaultdict


def snapshot(events, query):
    # Keep only the first arrival of each (warehouse, id); retries are ignored.
    seen = set()
    retained = []
    for event in events:
        key = (event["warehouse"], event["id"])
        if key not in seen:
            seen.add(key)
            retained.append(event)
    # Replay by increasing time; ties keep arrival order (stable sort).
    retained.sort(key=lambda e: e["at"])

    on_hand = Counter()
    held = Counter()
    by_order = defaultdict(Counter)
    rejected = []
    for event in retained:
        if event["warehouse"] != query["warehouse"] or event["at"] > query["at"]:
            continue
        op = event["op"]
        lines = event["lines"]
        if op == "receive":
            for sku, qty in lines.items():
                on_hand[sku] += qty
            continue
        order = event["order"]
        if op == "reserve":
            if not all(on_hand[sku] - held[sku] >= qty for sku, qty in lines.items()):
                rejected.append(event["id"])
                continue
            for sku, qty in lines.items():
                held[sku] += qty
                by_order[order][sku] += qty
        else:
            if not all(by_order[order].get(sku, 0) >= qty for sku, qty in lines.items()):
                rejected.append(event["id"])
                continue
            for sku, qty in lines.items():
                held[sku] -= qty
                by_order[order][sku] -= qty
                if op == "ship":
                    on_hand[sku] -= qty
    stock = {sku: [n, held[sku], n - held[sku]] for sku, n in on_hand.items()}
    return {"stock": stock, "rejected": rejected}


def report(data):
    return [snapshot(data["events"], query) for query in data["queries"]]


if __name__ == "__main__":
    json.dump([report(data) for data in json.load(sys.stdin)], sys.stdout)
