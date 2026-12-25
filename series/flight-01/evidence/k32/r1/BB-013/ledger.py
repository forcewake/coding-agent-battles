"""Warehouse stock report for the picking desk."""

import json
import sys
from collections import Counter, defaultdict


def snapshot(retained, query):
    on_hand = {}
    held_all = Counter()
    holds_by_order = defaultdict(Counter)
    rejected = []
    warehouse = query["warehouse"]
    upto = query["at"]

    chosen = [
        (event["at"], arrival, event)
        for arrival, event in retained
        if event["warehouse"] == warehouse and event["at"] <= upto
    ]
    chosen.sort(key=lambda item: (item[0], item[1]))

    for _, _, event in chosen:
        op = event["op"]
        lines = event["lines"]
        if op == "receive":
            for sku, qty in lines.items():
                on_hand[sku] = on_hand.get(sku, 0) + qty
            continue

        holds = holds_by_order[event["order"]]
        if op == "reserve":
            ok = all(on_hand.get(sku, 0) - held_all[sku] >= qty for sku, qty in lines.items())
        else:
            ok = all(holds[sku] >= qty for sku, qty in lines.items())

        if not ok:
            rejected.append(event["id"])
            continue

        for sku, qty in lines.items():
            if op == "reserve":
                holds[sku] += qty
                held_all[sku] += qty
            elif op == "release":
                holds[sku] -= qty
                held_all[sku] -= qty
            elif op == "ship":
                holds[sku] -= qty
                held_all[sku] -= qty
                on_hand[sku] -= qty

    stock = {
        sku: [count, held_all[sku], count - held_all[sku]]
        for sku, count in on_hand.items()
    }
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
