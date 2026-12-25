"""Warehouse stock report for the picking desk."""

import json
import sys
from collections import Counter, defaultdict


def warehouse_snapshots(events, queries, results):
    on_hand = Counter()
    held = Counter()
    order_holds = defaultdict(Counter)
    rejected = []
    events = sorted(events, key=lambda event: event["at"])
    event_index = 0

    for result_index, cutoff in sorted(queries, key=lambda query: query[1]):
        while event_index < len(events) and events[event_index]["at"] <= cutoff:
            event = events[event_index]
            event_index += 1
            op = event["op"]
            lines = event["lines"]
            if op == "receive":
                on_hand.update(lines)
                continue

            order_hold = order_holds[event["order"]]
            if op == "reserve":
                if any(on_hand[sku] - held[sku] < qty for sku, qty in lines.items()):
                    rejected.append(event["id"])
                    continue
                held.update(lines)
                order_hold.update(lines)
            else:
                if any(order_hold[sku] < qty for sku, qty in lines.items()):
                    rejected.append(event["id"])
                    continue
                held.subtract(lines)
                order_hold.subtract(lines)
                if op == "ship":
                    on_hand.subtract(lines)

        results[result_index] = {
            "stock": {sku: [qty, held[sku], qty - held[sku]] for sku, qty in on_hand.items()},
            "rejected": rejected.copy(),
        }


def report(data):
    events = defaultdict(list)
    seen = set()
    for event in data["events"]:
        warehouse = event["warehouse"]
        key = warehouse, event["id"]
        if key not in seen:
            seen.add(key)
            events[warehouse].append(event)

    queries = defaultdict(list)
    results = [None] * len(data["queries"])
    for index, query in enumerate(data["queries"]):
        queries[query["warehouse"]].append((index, query["at"]))
    for warehouse, warehouse_queries in queries.items():
        warehouse_snapshots(events[warehouse], warehouse_queries, results)
    return results


if __name__ == "__main__":
    json.dump([report(data) for data in json.load(sys.stdin)], sys.stdout)
