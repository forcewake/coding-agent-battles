"""Warehouse stock report for the picking desk."""

import json
import sys
from collections import Counter


def snapshot(events, query):
    on_hand, held = Counter(), Counter()
    rejected = []
    for event in events:
        if event["warehouse"] != query["warehouse"] or event["at"] > query["at"]:
            continue
        op = event["op"]
        for sku, qty in event["lines"].items():
            if op == "receive":
                on_hand[sku] += qty
            elif op == "reserve" and on_hand[sku] - held[sku] >= qty:
                held[sku] += qty
            elif op in ("release", "ship") and held[sku] >= qty:
                held[sku] -= qty
                if op == "ship":
                    on_hand[sku] -= qty
            else:
                rejected.append(event["id"])
                break

    stock = {sku: [n, held[sku], n - held[sku]] for sku, n in on_hand.items()}
    return {"stock": stock, "rejected": rejected}


def report(data):
    return [snapshot(data["events"], query) for query in data["queries"]]


if __name__ == "__main__":
    json.dump([report(data) for data in json.load(sys.stdin)], sys.stdout)
