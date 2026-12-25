"""Warehouse stock report for the picking desk."""

import json
import sys
from collections import Counter


def total_held(holds, sku):
    return sum(hold[sku] for hold in holds.values())


def snapshot(events, query):
    kept = []
    seen = set()
    for index, event in enumerate(events):
        key = (event["warehouse"], event["id"])
        if key in seen:
            continue
        seen.add(key)
        kept.append((event["at"], index, event))

    warehouse = query["warehouse"]
    horizon = query["at"]
    kept = [
        (at, index, event)
        for at, index, event in kept
        if event["warehouse"] == warehouse and at <= horizon
    ]
    kept.sort(key=lambda item: (item[0], item[1]))

    on_hand = Counter()
    holds = {}
    rejected = []
    for _, _, event in kept:
        op = event["op"]
        lines = event["lines"]
        if op == "receive":
            for sku, qty in lines.items():
                on_hand[sku] += qty
            continue
        order = event["order"]
        hold = holds.get(order)
        if op == "reserve":
            if any(on_hand[sku] - total_held(holds, sku) < qty for sku, qty in lines.items()):
                rejected.append(event["id"])
                continue
            if hold is None:
                hold = holds[order] = Counter()
            for sku, qty in lines.items():
                hold[sku] += qty
        elif op in ("release", "ship"):
            if hold is None or any(hold[sku] < qty for sku, qty in lines.items()):
                rejected.append(event["id"])
                continue
            for sku, qty in lines.items():
                hold[sku] -= qty
                if op == "ship":
                    on_hand[sku] -= qty

    stock = {
        sku: [count, total_held(holds, sku), count - total_held(holds, sku)]
        for sku, count in on_hand.items()
    }
    return {"stock": stock, "rejected": rejected}


def report(data):
    return [snapshot(data["events"], query) for query in data["queries"]]


if __name__ == "__main__":
    json.dump([report(data) for data in json.load(sys.stdin)], sys.stdout)
