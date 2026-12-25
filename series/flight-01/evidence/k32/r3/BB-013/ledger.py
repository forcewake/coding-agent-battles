"""Warehouse stock report for the picking desk."""

import json
import sys
from collections import Counter


def snapshot(ordered_events, query):
    on_hand = {}
    total_held = Counter()
    order_held = {}
    rejected = []
    warehouse = query["warehouse"]
    at_limit = query["at"]

    for event in ordered_events:
        if event["warehouse"] != warehouse or event["at"] > at_limit:
            continue
        op = event["op"]
        lines = event["lines"]

        if op == "receive":
            for sku, qty in lines.items():
                on_hand[sku] = on_hand.get(sku, 0) + qty
            continue

        order = event["order"]
        if op == "reserve":
            ok = all(on_hand.get(sku, 0) - total_held[sku] >= qty for sku, qty in lines.items())
            if ok:
                holds = order_held.setdefault(order, Counter())
                for sku, qty in lines.items():
                    holds[sku] += qty
                    total_held[sku] += qty
            else:
                rejected.append(event["id"])
        elif op in ("release", "ship"):
            holds = order_held.get(order, {})
            ok = all(holds.get(sku, 0) >= qty for sku, qty in lines.items())
            if ok:
                target = order_held.setdefault(order, Counter())
                for sku, qty in lines.items():
                    target[sku] -= qty
                    total_held[sku] -= qty
                    if op == "ship":
                        on_hand[sku] -= qty
            else:
                rejected.append(event["id"])

    stock = {sku: [n, total_held[sku], n - total_held[sku]] for sku, n in on_hand.items()}
    return {"stock": stock, "rejected": rejected}


def report(data):
    seen = set()
    retained = []
    for index, event in enumerate(data["events"]):
        key = (event["warehouse"], event["id"])
        if key not in seen:
            seen.add(key)
            retained.append((event["at"], index, event))
    retained.sort(key=lambda item: (item[0], item[1]))
    ordered_events = [item[2] for item in retained]
    return [snapshot(ordered_events, query) for query in data["queries"]]


if __name__ == "__main__":
    json.dump([report(data) for data in json.load(sys.stdin)], sys.stdout)
