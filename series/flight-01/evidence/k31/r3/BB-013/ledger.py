"""Warehouse stock report for the picking desk."""

import json
import sys
from collections import Counter


def retained_events(events):
    seen = set()
    retained = []
    for event in events:
        key = (event["warehouse"], event["id"])
        if key in seen:
            continue
        seen.add(key)
        retained.append(event)
    return sorted(retained, key=lambda event: event["at"])


def snapshot(events, query):
    on_hand, held = Counter(), Counter()
    order_holds = {}
    rejected = []
    for event in events:
        if event["warehouse"] != query["warehouse"] or event["at"] > query["at"]:
            continue
        op = event["op"]
        lines = event["lines"]
        if op == "reserve":
            valid = all(on_hand[sku] - held[sku] >= qty for sku, qty in lines.items())
        elif op in ("release", "ship"):
            order = event["order"]
            valid = all(order_holds.get(order, Counter())[sku] >= qty for sku, qty in lines.items())
        else:
            valid = True
        if not valid:
            rejected.append(event["id"])
            continue

        if op == "receive":
            for sku, qty in lines.items():
                on_hand[sku] += qty
            continue
        order = event["order"]
        holds = order_holds.setdefault(order, Counter())
        for sku, qty in lines.items():
            if op == "reserve":
                holds[sku] += qty
                held[sku] += qty
            else:
                holds[sku] -= qty
                held[sku] -= qty
                if op == "ship":
                    on_hand[sku] -= qty

    stock = {sku: [n, held[sku], n - held[sku]] for sku, n in on_hand.items()}
    return {"stock": stock, "rejected": rejected}


def report(data):
    events = retained_events(data["events"])
    return [snapshot(events, query) for query in data["queries"]]


if __name__ == "__main__":
    json.dump([report(data) for data in json.load(sys.stdin)], sys.stdout)
