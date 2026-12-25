"""Warehouse stock report for the picking desk."""

import json
import sys


def process_event(event, on_hand, held_total, held_by_order, rejected):
    op = event["op"]
    lines = event["lines"]
    if op == "receive":
        for sku, qty in lines.items():
            on_hand[sku] = on_hand.get(sku, 0) + qty
        return

    order = event["order"]
    if op == "reserve":
        for sku, qty in lines.items():
            if on_hand.get(sku, 0) - held_total.get(sku, 0) < qty:
                rejected.append(event["id"])
                return
        order_held = held_by_order.setdefault(order, {})
        for sku, qty in lines.items():
            held_total[sku] = held_total.get(sku, 0) + qty
            order_held[sku] = order_held.get(sku, 0) + qty
        return

    if op in ("release", "ship"):
        order_held = held_by_order.get(order, {})
        for sku, qty in lines.items():
            if order_held.get(sku, 0) < qty:
                rejected.append(event["id"])
                return
        for sku, qty in lines.items():
            order_held[sku] -= qty
            held_total[sku] -= qty
            if op == "ship":
                on_hand[sku] -= qty
        return

    rejected.append(event["id"])


def report(data):
    retained = {}
    seen = set()
    for index, event in enumerate(data["events"]):
        key = (event["warehouse"], event["id"])
        if key in seen:
            continue
        seen.add(key)
        retained.setdefault(event["warehouse"], []).append((index, event))

    for items in retained.values():
        items.sort(key=lambda item: (item[1]["at"], item[0]))

    by_warehouse = {}
    for query_index, query in enumerate(data["queries"]):
        by_warehouse.setdefault(query["warehouse"], []).append((query["at"], query_index))

    results = [None] * len(data["queries"])
    for warehouse, queries in by_warehouse.items():
        events = retained.get(warehouse, [])
        queries.sort(key=lambda item: item[0])
        on_hand = {}
        held_total = {}
        held_by_order = {}
        rejected = []
        position = 0
        for at, query_index in queries:
            while position < len(events) and events[position][1]["at"] <= at:
                process_event(events[position][1], on_hand, held_total, held_by_order, rejected)
                position += 1
            stock = {
                sku: [qty, held_total.get(sku, 0), qty - held_total.get(sku, 0)]
                for sku, qty in on_hand.items()
            }
            results[query_index] = {"stock": stock, "rejected": list(rejected)}
    return results


if __name__ == "__main__":
    json.dump([report(data) for data in json.load(sys.stdin)], sys.stdout)
