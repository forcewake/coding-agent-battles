"""Warehouse stock report for the picking desk."""

import json
import sys
from collections import defaultdict


def apply_event(event, on_hand, held_total, held, rejected):
    op = event["op"]
    lines = event["lines"]

    if op == "receive":
        for sku, qty in lines.items():
            on_hand[sku] = on_hand.get(sku, 0) + qty
        return

    order = event["order"]
    order_held = held.get(order, {})

    if op == "reserve":
        if any(
            on_hand.get(sku, 0) - held_total.get(sku, 0) < qty
            for sku, qty in lines.items()
        ):
            rejected.append(event["id"])
            return
        order_held = held.setdefault(order, {})
        for sku, qty in lines.items():
            order_held[sku] = order_held.get(sku, 0) + qty
            held_total[sku] = held_total.get(sku, 0) + qty
        return

    if any(order_held.get(sku, 0) < qty for sku, qty in lines.items()):
        rejected.append(event["id"])
        return

    for sku, qty in lines.items():
        order_held[sku] -= qty
        held_total[sku] -= qty
        if op == "ship":
            on_hand[sku] -= qty


def report(data):
    retained = defaultdict(list)
    seen = set()
    for arrival, event in enumerate(data["events"]):
        key = (event["warehouse"], event["id"])
        if key in seen:
            continue
        seen.add(key)
        retained[event["warehouse"]].append((event["at"], arrival, event))

    for events in retained.values():
        events.sort(key=lambda item: (item[0], item[1]))

    grouped_queries = defaultdict(list)
    for index, query in enumerate(data["queries"]):
        grouped_queries[query["warehouse"]].append((query["at"], index))

    results = [None] * len(data["queries"])
    for warehouse, queries in grouped_queries.items():
        queries.sort(key=lambda item: item[0])
        events = retained.get(warehouse, [])
        on_hand = {}
        held_total = {}
        held = {}
        rejected = []
        event_index = 0

        for at, query_index in queries:
            while event_index < len(events) and events[event_index][0] <= at:
                apply_event(
                    events[event_index][2],
                    on_hand,
                    held_total,
                    held,
                    rejected,
                )
                event_index += 1

            stock = {
                sku: [units, held_total.get(sku, 0), units - held_total.get(sku, 0)]
                for sku, units in on_hand.items()
            }
            results[query_index] = {
                "stock": stock,
                "rejected": rejected.copy(),
            }

    return results


if __name__ == "__main__":
    json.dump([report(data) for data in json.load(sys.stdin)], sys.stdout)
