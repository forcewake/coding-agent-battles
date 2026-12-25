"""Warehouse stock report for the picking desk."""

import json
import sys


def retain_events(events):
    seen = set()
    grouped = {}
    for arrival, event in enumerate(events):
        key = (event["warehouse"], event["id"])
        if key in seen:
            continue
        seen.add(key)
        grouped.setdefault(event["warehouse"], []).append((event["at"], arrival, event))
    for entries in grouped.values():
        entries.sort(key=lambda item: (item[0], item[1]))
    return grouped


def apply_event(event, on_hand, held_total, order_holds):
    op = event["op"]
    lines = event["lines"]

    if op == "receive":
        for sku, qty in lines.items():
            on_hand[sku] = on_hand.get(sku, 0) + qty
        return True

    order = event["order"]
    holds = order_holds.get(order, {})

    if op == "reserve":
        for sku, qty in lines.items():
            available = on_hand.get(sku, 0) - held_total.get(sku, 0)
            if available < qty:
                return False
        if order not in order_holds:
            order_holds[order] = {}
        order_holds_for_order = order_holds[order]
        for sku, qty in lines.items():
            order_holds_for_order[sku] = order_holds_for_order.get(sku, 0) + qty
            held_total[sku] = held_total.get(sku, 0) + qty
        return True

    if op == "release":
        for sku, qty in lines.items():
            if holds.get(sku, 0) < qty:
                return False
        for sku, qty in lines.items():
            holds[sku] -= qty
            held_total[sku] -= qty
        return True

    if op == "ship":
        for sku, qty in lines.items():
            if holds.get(sku, 0) < qty:
                return False
        for sku, qty in lines.items():
            holds[sku] -= qty
            held_total[sku] -= qty
            on_hand[sku] = on_hand.get(sku, 0) - qty
        return True

    return False


def report(data):
    grouped = retain_events(data["events"])
    needed = {}
    for query in data["queries"]:
        needed.setdefault(query["warehouse"], set()).add(query["at"])

    snapshots = {}
    for warehouse, times in needed.items():
        entries = grouped.get(warehouse, [])
        on_hand = {}
        held_total = {}
        order_holds = {}
        rejected = []
        index = 0
        for at in sorted(times):
            while index < len(entries) and entries[index][0] <= at:
                event = entries[index][2]
                if not apply_event(event, on_hand, held_total, order_holds):
                    rejected.append(event["id"])
                index += 1
            stock = {}
            for sku, qty in on_hand.items():
                held = held_total.get(sku, 0)
                stock[sku] = [qty, held, qty - held]
            snapshots[(warehouse, at)] = {
                "stock": stock,
                "rejected": list(rejected),
            }

    return [
        snapshots[(query["warehouse"], query["at"])]
        for query in data["queries"]
    ]


if __name__ == "__main__":
    json.dump([report(data) for data in json.load(sys.stdin)], sys.stdout)
