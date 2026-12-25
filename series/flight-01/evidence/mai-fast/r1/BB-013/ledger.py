"""Warehouse stock report for the picking desk."""

import json
import sys
from collections import Counter, defaultdict


def snapshot(events, query):
    on_hand = Counter()
    held_by_order = defaultdict(Counter)
    held = Counter()
    received = set()
    rejected = []

    warehouse_events = []
    for event in events:
        if event["warehouse"] == query["warehouse"] and event["at"] <= query["at"]:
            warehouse_events.append(event)
    warehouse_events.sort(key=lambda event: event["at"])

    seen_rejected = set()
    for event in warehouse_events:
        op = event["op"]
        lines = event["lines"]

        if op == "receive":
            for sku, qty in lines.items():
                on_hand[sku] += qty
                received.add(sku)
            continue

        order = event["order"]

        if op == "reserve":
            for sku, qty in lines.items():
                available = on_hand[sku] - held[sku]
                accepted = min(qty, max(0, available))
                held_by_order[order][sku] += accepted
                held[sku] += accepted
            continue

        if op in ("release", "ship"):
            if any(held_by_order[order][sku] < qty for sku, qty in lines.items()):
                if event["id"] not in seen_rejected:
                    rejected.append(event["id"])
                    seen_rejected.add(event["id"])
                continue

            for sku, qty in lines.items():
                held_by_order[order][sku] -= qty
                held[sku] -= qty
                if op == "ship":
                    on_hand[sku] -= qty

    stock = {
        sku: [on_hand[sku], held[sku], on_hand[sku] - held[sku]]
        for sku in received
    }
    return {"stock": stock, "rejected": rejected}


def report(data):
    retained = []
    first = set()
    for arrival, event in enumerate(data["events"]):
        key = (event["warehouse"], event["id"])
        if key in first:
            continue
        first.add(key)
        retained.append(event)

    return [snapshot(retained, query) for query in data["queries"]]


if __name__ == "__main__":
    json.dump([report(data) for data in json.load(sys.stdin)], sys.stdout)
