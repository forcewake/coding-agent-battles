"""Warehouse stock report for the picking desk."""

import json
import sys
from collections import Counter, defaultdict


def snapshot(events, query):
    on_hand = Counter()
    held = Counter()
    order_holds = defaultdict(Counter)
    rejected = []

    replay = sorted(
        (
            (at, arrival, event)
            for arrival, event in events
            if event["warehouse"] == query["warehouse"] and event["at"] <= query["at"]
            for at in (event["at"],)
        ),
        key=lambda item: (item[0], item[1]),
    )
    for _, _, event in replay:
        op = event["op"]
        lines = event["lines"]
        if op == "receive":
            for sku, qty in lines.items():
                on_hand[sku] += qty
            continue

        order = event["order"]
        order_hold = order_holds[order]
        if op == "reserve":
            valid = all(on_hand[sku] - held[sku] >= qty for sku, qty in lines.items())
        elif op in ("release", "ship"):
            valid = all(order_hold[sku] >= qty for sku, qty in lines.items())
        else:
            valid = False

        if not valid:
            rejected.append(event["id"])
            continue

        for sku, qty in lines.items():
            if op == "reserve":
                order_hold[sku] += qty
                held[sku] += qty
            else:
                order_hold[sku] -= qty
                held[sku] -= qty
                if op == "ship":
                    on_hand[sku] -= qty

    stock = {sku: [qty, held[sku], qty - held[sku]] for sku, qty in on_hand.items()}
    return {"stock": stock, "rejected": rejected}


def report(data):
    seen = set()
    retained = []
    for arrival, event in enumerate(data["events"]):
        key = (event["warehouse"], event["id"])
        if key not in seen:
            seen.add(key)
            retained.append((arrival, event))
    return [snapshot(retained, query) for query in data["queries"]]


if __name__ == "__main__":
    json.dump([report(data) for data in json.load(sys.stdin)], sys.stdout)
