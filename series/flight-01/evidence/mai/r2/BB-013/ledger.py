"""Warehouse stock report for the picking desk."""

import json
import sys
from collections import Counter


def snapshot(events, query):
    on_hand = Counter()
    held = Counter()
    order_holds = Counter()
    rejected = []

    for event in events:
        if event["warehouse"] != query["warehouse"] or event["at"] > query["at"]:
            continue

        op = event["op"]
        lines = event["lines"]

        if op == "reserve":
            valid = all(
                on_hand[sku] - held[sku] >= qty for sku, qty in lines.items()
            )
        elif op in ("release", "ship"):
            order = event["order"]
            valid = all(
                order_holds[order, sku] >= qty for sku, qty in lines.items()
            )
        else:
            valid = True

        if not valid:
            rejected.append(event["id"])
            continue

        if op == "receive":
            for sku, qty in lines.items():
                on_hand[sku] += qty
        elif op == "reserve":
            order = event["order"]
            for sku, qty in lines.items():
                held[sku] += qty
                order_holds[order, sku] += qty
        else:
            order = event["order"]
            for sku, qty in lines.items():
                held[sku] -= qty
                order_holds[order, sku] -= qty
                if op == "ship":
                    on_hand[sku] -= qty

    stock = {sku: [n, held[sku], n - held[sku]] for sku, n in on_hand.items()}
    return {"stock": stock, "rejected": rejected}


def report(data):
    seen = set()
    retained = []
    for event in data["events"]:
        key = (event["warehouse"], event["id"])
        if key in seen:
            continue
        seen.add(key)
        retained.append(event)

    retained.sort(key=lambda event: event["at"])
    return [snapshot(retained, query) for query in data["queries"]]


if __name__ == "__main__":
    json.dump([report(data) for data in json.load(sys.stdin)], sys.stdout)
