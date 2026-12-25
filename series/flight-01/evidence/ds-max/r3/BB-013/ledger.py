"""Warehouse stock report for the picking desk."""

import json
import sys
from collections import defaultdict


def report(data):
    retained = defaultdict(list)
    seen = set()
    for index, event in enumerate(data["events"]):
        key = (event["warehouse"], event["id"])
        if key in seen:
            continue
        seen.add(key)
        retained[event["warehouse"]].append((event["at"], index, event))

    for events in retained.values():
        events.sort(key=lambda item: (item[0], item[1]))

    queries = data["queries"]
    results = [None] * len(queries)
    by_warehouse = defaultdict(list)
    for query_index, query in enumerate(queries):
        by_warehouse[query["warehouse"]].append((query["at"], query_index))

    for warehouse, warehouse_queries in by_warehouse.items():
        warehouse_queries.sort(key=lambda item: item[0])
        events = retained.get(warehouse, [])
        on_hand = {}
        total_held = {}
        order_held = defaultdict(lambda: defaultdict(int))
        rejected = []
        position = 0

        for at, query_index in warehouse_queries:
            while position < len(events) and events[position][0] <= at:
                event = events[position][2]
                position += 1
                op = event["op"]
                lines = event["lines"]

                if op == "receive":
                    for sku, qty in lines.items():
                        on_hand[sku] = on_hand.get(sku, 0) + qty
                    continue

                order = event["order"]

                if op == "reserve":
                    if any(
                        on_hand.get(sku, 0) - total_held.get(sku, 0) < qty
                        for sku, qty in lines.items()
                    ):
                        rejected.append(event["id"])
                        continue
                    for sku, qty in lines.items():
                        order_held[order][sku] += qty
                        total_held[sku] = total_held.get(sku, 0) + qty
                elif op == "release":
                    if any(
                        order_held[order].get(sku, 0) < qty
                        for sku, qty in lines.items()
                    ):
                        rejected.append(event["id"])
                        continue
                    for sku, qty in lines.items():
                        order_held[order][sku] -= qty
                        total_held[sku] = total_held.get(sku, 0) - qty
                elif op == "ship":
                    if any(
                        order_held[order].get(sku, 0) < qty
                        for sku, qty in lines.items()
                    ):
                        rejected.append(event["id"])
                        continue
                    for sku, qty in lines.items():
                        order_held[order][sku] -= qty
                        total_held[sku] = total_held.get(sku, 0) - qty
                        on_hand[sku] = on_hand.get(sku, 0) - qty

            stock = {
                sku: [qty, total_held.get(sku, 0), qty - total_held.get(sku, 0)]
                for sku, qty in on_hand.items()
            }
            results[query_index] = {"stock": stock, "rejected": list(rejected)}

    return results


if __name__ == "__main__":
    json.dump([report(data) for data in json.load(sys.stdin)], sys.stdout)
