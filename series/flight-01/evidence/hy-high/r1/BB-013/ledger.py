"""Warehouse stock report for the picking desk."""

import json
import sys
from collections import defaultdict


def replay(events, queries):
    """Replay retained events in time order, answering queries for one warehouse."""
    results = {}
    on_hand = {}
    held = {}
    holds = {}
    products = set()
    rejected = []

    def validate(event):
        op = event["op"]
        order = event.get("order")
        for sku, qty in event["lines"].items():
            if op == "receive":
                continue
            if op == "reserve":
                if on_hand.get(sku, 0) - held.get(sku, 0) < qty:
                    return False
            elif holds.get((order, sku), 0) < qty:
                return False
        return True

    def apply(event):
        op = event["op"]
        order = event.get("order")
        for sku, qty in event["lines"].items():
            if op == "receive":
                on_hand[sku] = on_hand.get(sku, 0) + qty
                products.add(sku)
            elif op == "reserve":
                held[sku] = held.get(sku, 0) + qty
                holds[(order, sku)] = holds.get((order, sku), 0) + qty
            elif op == "release":
                held[sku] -= qty
                holds[(order, sku)] -= qty
            elif op == "ship":
                on_hand[sku] -= qty
                held[sku] -= qty
                holds[(order, sku)] -= qty

    def snapshot():
        return {
            "stock": {
                sku: [on_hand[sku], held.get(sku, 0), on_hand[sku] - held.get(sku, 0)]
                for sku in products
            },
            "rejected": list(rejected),
        }

    qi = 0
    queries = sorted(queries, key=lambda q: q[0])
    for at, arrival, event in events:
        while qi < len(queries) and queries[qi][0] < at:
            results[queries[qi][1]] = snapshot()
            qi += 1
        if validate(event):
            apply(event)
        else:
            rejected.append(event["id"])

    while qi < len(queries):
        results[queries[qi][1]] = snapshot()
        qi += 1
    return results


def report(data):
    by_warehouse = defaultdict(list)
    seen = set()
    for arrival, event in enumerate(data["events"]):
        key = (event["warehouse"], event["id"])
        if key in seen:
            continue
        seen.add(key)
        by_warehouse[event["warehouse"]].append((event["at"], arrival, event))

    queries_by_warehouse = defaultdict(list)
    for idx, query in enumerate(data["queries"]):
        queries_by_warehouse[query["warehouse"]].append((query["at"], idx))

    result = [{"stock": {}, "rejected": []} for _ in data["queries"]]
    for warehouse, events in by_warehouse.items():
        events.sort(key=lambda item: (item[0], item[1]))
        for idx, snap in replay(events, queries_by_warehouse.get(warehouse, [])).items():
            result[idx] = snap
    return result


if __name__ == "__main__":
    json.dump([report(data) for data in json.load(sys.stdin)], sys.stdout)
