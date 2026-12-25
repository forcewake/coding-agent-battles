"""Warehouse stock report for the picking desk."""

import json
import sys
from collections import Counter, defaultdict


def snapshot(events, query):
    on_hand, held = Counter(), Counter()
    orders = defaultdict(Counter)
    rejected = []
    for event in events:
        if event["at"] > query["at"]:
            break
        op, lines = event["op"], event["lines"]
        if op == "receive":
            on_hand.update(lines)
            continue

        order = orders[event["order"]]
        if op == "reserve":
            if any(on_hand[sku] - held[sku] < qty for sku, qty in lines.items()):
                rejected.append(event["id"])
                continue
            order.update(lines)
            held.update(lines)
        else:
            if any(order[sku] < qty for sku, qty in lines.items()):
                rejected.append(event["id"])
                continue
            order.subtract(lines)
            held.subtract(lines)
            if op == "ship":
                on_hand.subtract(lines)

    stock = {sku: [n, held[sku], n - held[sku]] for sku, n in on_hand.items()}
    return {"stock": stock, "rejected": rejected}


def report(data):
    history = defaultdict(list)
    seen = set()
    for event in data["events"]:
        key = event["warehouse"], event["id"]
        if key not in seen:
            seen.add(key)
            history[event["warehouse"]].append(event)
    for events in history.values():
        events.sort(key=lambda event: event["at"])
    return [snapshot(history[query["warehouse"]], query) for query in data["queries"]]


if __name__ == "__main__":
    json.dump([report(data) for data in json.load(sys.stdin)], sys.stdout)
