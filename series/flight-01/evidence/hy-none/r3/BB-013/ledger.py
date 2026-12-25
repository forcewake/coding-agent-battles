"""Warehouse stock report for the picking desk."""

import json
import sys
from collections import Counter


def dedupe(events):
    """Keep the first arrival for each (warehouse, id), in arrival order."""
    seen = set()
    kept = []
    for event in events:
        key = (event["warehouse"], event["id"])
        if key in seen:
            continue
        seen.add(key)
        kept.append(event)
    return kept


def snapshot(events, query):
    on_hand = Counter()
    held = Counter()
    order_held = Counter()
    received = set()
    rejected = []
    for index, event in enumerate(events):
        if event["warehouse"] != query["warehouse"] or event["at"] > query["at"]:
            continue
        op = event["op"]
        order = event.get("order")
        lines = event["lines"]

        # Validate every line before applying any change.
        ok = True
        for sku, qty in lines.items():
            if op == "receive":
                continue
            elif op == "reserve":
                if on_hand[sku] - held[sku] < qty:
                    ok = False
                    break
            elif op in ("release", "ship"):
                if order_held[(order, sku)] < qty:
                    ok = False
                    break
        if not ok:
            rejected.append(event["id"])
            continue

        for sku, qty in lines.items():
            if op == "receive":
                on_hand[sku] += qty
                received.add(sku)
            elif op == "reserve":
                held[sku] += qty
                order_held[(order, sku)] += qty
            elif op == "release":
                held[sku] -= qty
                order_held[(order, sku)] -= qty
            elif op == "ship":
                held[sku] -= qty
                order_held[(order, sku)] -= qty
                on_hand[sku] -= qty

    stock = {
        sku: [on_hand[sku], held[sku], on_hand[sku] - held[sku]]
        for sku in sorted(received)
    }
    return {"stock": stock, "rejected": rejected}


def report(data):
    events = dedupe(data["events"])
    results = []
    for query in data["queries"]:
        relevant = [
            (event["at"], index, event)
            for index, event in enumerate(events)
            if event["warehouse"] == query["warehouse"]
            and event["at"] <= query["at"]
        ]
        relevant.sort(key=lambda item: (item[0], item[1]))
        results.append(snapshot([event for _, _, event in relevant], query))
    return results


if __name__ == "__main__":
    json.dump([report(data) for data in json.load(sys.stdin)], sys.stdout)
