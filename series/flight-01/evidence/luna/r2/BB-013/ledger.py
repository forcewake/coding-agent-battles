"""Warehouse stock report for the picking desk."""

import json
import sys


def snapshot(events, query):
    on_hand = {}
    held_by_order = {}
    held_total = {}
    rejected = []

    selected = [
        event for event in events
        if event["warehouse"] == query["warehouse"] and event["at"] <= query["at"]
    ]
    selected.sort(key=lambda event: event["at"])

    for event in selected:
        op = event["op"]
        order = event.get("order")
        lines = event["lines"]
        order_holds = held_by_order.get(order, {})
        valid = True

        for sku, qty in lines.items():
            if op == "receive":
                continue
            if op == "reserve":
                if on_hand.get(sku, 0) - held_total.get(sku, 0) < qty:
                    valid = False
                    break
            elif op in ("release", "ship"):
                if order_holds.get(sku, 0) < qty:
                    valid = False
                    break
                if op == "ship" and on_hand.get(sku, 0) < qty:
                    valid = False
                    break

        if not valid:
            rejected.append(event["id"])
            continue

        if op == "receive":
            for sku, qty in lines.items():
                on_hand[sku] = on_hand.get(sku, 0) + qty
        elif op == "reserve":
            if order not in held_by_order:
                held_by_order[order] = {}
            order_holds = held_by_order[order]
            for sku, qty in lines.items():
                order_holds[sku] = order_holds.get(sku, 0) + qty
                held_total[sku] = held_total.get(sku, 0) + qty
        else:
            for sku, qty in lines.items():
                order_holds[sku] -= qty
                held_total[sku] -= qty
                if op == "ship":
                    on_hand[sku] -= qty

    stock = {
        sku: [qty, held_total.get(sku, 0), qty - held_total.get(sku, 0)]
        for sku, qty in on_hand.items()
    }
    return {"stock": stock, "rejected": rejected}


def report(data):
    first_events = []
    seen = set()
    for event in data["events"]:
        key = (event["warehouse"], event["id"])
        if key in seen:
            continue
        seen.add(key)
        first_events.append(event)
    return [snapshot(first_events, query) for query in data["queries"]]


if __name__ == "__main__":
    json.dump([report(data) for data in json.load(sys.stdin)], sys.stdout)
