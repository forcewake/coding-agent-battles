"""Warehouse stock report for the picking desk."""

import json
import sys
from collections import Counter


def apply(event, on_hand, held, holds):
    """Apply a whole event, or change nothing and return False."""
    op, lines = event["op"], event["lines"]
    if op == "receive":
        for sku, qty in lines.items():
            on_hand[sku] += qty
        return True

    order = event["order"]
    if op == "reserve":
        if any(on_hand[sku] - held[sku] < qty for sku, qty in lines.items()):
            return False
        for sku, qty in lines.items():
            held[sku] += qty
            holds[order, sku] += qty
        return True

    # release and ship both consume the order's own hold
    if any(holds[order, sku] < qty for sku, qty in lines.items()):
        return False
    for sku, qty in lines.items():
        held[sku] -= qty
        holds[order, sku] -= qty
        if op == "ship":
            on_hand[sku] -= qty
    return True


def report(data):
    # The first arrival of each id wins, whatever its timestamp or outcome.
    retained = {}
    for event in data["events"]:
        retained.setdefault((event["warehouse"], event["id"]), event)

    by_warehouse = {}
    for event in retained.values():
        by_warehouse.setdefault(event["warehouse"], []).append(event)
    for events in by_warehouse.values():
        events.sort(key=lambda event: event["at"])  # stable: ties keep arrival order

    queries = data["queries"]
    wanted = {}
    for index, query in enumerate(queries):
        wanted.setdefault(query["warehouse"], []).append(index)

    results = [None] * len(queries)
    for warehouse, indexes in wanted.items():
        events = by_warehouse.get(warehouse, [])
        on_hand, held, holds = Counter(), Counter(), Counter()
        rejected = []
        done = 0
        for index in sorted(indexes, key=lambda i: queries[i]["at"]):
            while done < len(events) and events[done]["at"] <= queries[index]["at"]:
                if not apply(events[done], on_hand, held, holds):
                    rejected.append(events[done]["id"])
                done += 1
            results[index] = {
                "stock": {sku: [n, held[sku], n - held[sku]] for sku, n in on_hand.items()},
                "rejected": list(rejected),
            }
    return results


if __name__ == "__main__":
    json.dump([report(data) for data in json.load(sys.stdin)], sys.stdout)
