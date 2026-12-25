"""Warehouse stock report for the picking desk."""

import json
import sys
from collections import defaultdict


def build_snapshot(on_hand, total_held, rejected):
    stock = {
        sku: [qty, total_held.get(sku, 0), qty - total_held.get(sku, 0)]
        for sku, qty in on_hand.items()
    }
    return {"stock": stock, "rejected": list(rejected)}


def report(data):
    retained = {}
    seen = set()
    for arrival, event in enumerate(data["events"]):
        key = (event["warehouse"], event["id"])
        if key in seen:
            continue
        seen.add(key)
        retained.setdefault(event["warehouse"], []).append(
            (event["at"], arrival, event)
        )

    for events in retained.values():
        events.sort(key=lambda item: (item[0], item[1]))

    queries_by_warehouse = defaultdict(list)
    for index, query in enumerate(data["queries"]):
        queries_by_warehouse[query["warehouse"]].append(
            (query["at"], index)
        )

    results = [None] * len(data["queries"])

    for warehouse, queries in queries_by_warehouse.items():
        events = retained.get(warehouse, [])
        on_hand = {}
        total_held = {}
        held_by_order = {}
        rejected = []
        position = 0

        for query_at, query_index in sorted(queries):
            while position < len(events) and events[position][0] <= query_at:
                event = events[position][2]
                position += 1
                op = event["op"]
                lines = event["lines"]

                if op == "receive":
                    for sku, qty in lines.items():
                        on_hand[sku] = on_hand.get(sku, 0) + qty
                    continue

                order = event["order"]
                order_held = held_by_order.get(order, {})

                if op == "reserve":
                    accepted = all(
                        on_hand.get(sku, 0) - total_held.get(sku, 0) >= qty
                        for sku, qty in lines.items()
                    )
                elif op in ("release", "ship"):
                    accepted = all(
                        order_held.get(sku, 0) >= qty
                        for sku, qty in lines.items()
                    )
                else:
                    accepted = False

                if not accepted:
                    rejected.append(event["id"])
                    continue

                if op == "reserve":
                    if order not in held_by_order:
                        held_by_order[order] = {}
                    order_held = held_by_order[order]
                    for sku, qty in lines.items():
                        order_held[sku] = order_held.get(sku, 0) + qty
                        total_held[sku] = total_held.get(sku, 0) + qty
                elif op == "release":
                    for sku, qty in lines.items():
                        order_held[sku] -= qty
                        total_held[sku] -= qty
                elif op == "ship":
                    for sku, qty in lines.items():
                        order_held[sku] -= qty
                        total_held[sku] -= qty
                        on_hand[sku] -= qty

            results[query_index] = build_snapshot(on_hand, total_held, rejected)

    return results


if __name__ == "__main__":
    json.dump([report(item) for item in json.load(sys.stdin)], sys.stdout)
