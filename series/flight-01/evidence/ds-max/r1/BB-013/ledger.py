"""Warehouse stock report for the picking desk."""

import json
import sys
from collections import Counter, defaultdict


def retained_events(events):
    seen = set()
    kept = []
    for arrival, event in enumerate(events):
        key = (event["warehouse"], event["id"])
        if key in seen:
            continue
        seen.add(key)
        kept.append((arrival, event))
    return kept


def snapshot(events, query):
    on_hand = Counter()
    total_held = Counter()
    order_held = defaultdict(Counter)
    rejected = []

    relevant = [
        (arrival, event)
        for arrival, event in events
        if event["warehouse"] == query["warehouse"] and event["at"] <= query["at"]
    ]
    relevant.sort(key=lambda item: (item[1]["at"], item[0]))

    for _, event in relevant:
        op = event["op"]
        lines = event["lines"]

        if op == "receive":
            for sku, qty in lines.items():
                on_hand[sku] += qty
            continue

        order = event["order"]
        holds = order_held[order]

        if op == "reserve":
            ok = all(on_hand[sku] - total_held[sku] >= qty for sku, qty in lines.items())
            if ok:
                for sku, qty in lines.items():
                    holds[sku] += qty
                    total_held[sku] += qty
        elif op in ("release", "ship"):
            ok = all(holds[sku] >= qty for sku, qty in lines.items())
            if ok:
                for sku, qty in lines.items():
                    holds[sku] -= qty
                    total_held[sku] -= qty
                    if op == "ship":
                        on_hand[sku] -= qty
        else:
            ok = False

        if not ok:
            rejected.append(event["id"])

    stock = {
        sku: [qty, total_held[sku], qty - total_held[sku]]
        for sku, qty in on_hand.items()
    }
    return {"stock": stock, "rejected": rejected}


def report(data):
    events = retained_events(data["events"])
    return [snapshot(events, query) for query in data["queries"]]


if __name__ == "__main__":
    json.dump([report(data) for data in json.load(sys.stdin)], sys.stdout)
