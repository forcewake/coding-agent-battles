"""Warehouse stock report for the picking desk."""

import json
import sys


def snapshot(events, query):
    seen = set()
    retained = []
    for arrival, event in enumerate(events):
        key = (event["warehouse"], event["id"])
        if key in seen:
            continue
        seen.add(key)
        if event["warehouse"] == query["warehouse"] and event["at"] <= query["at"]:
            retained.append((event["at"], arrival, event))

    on_hand = {}
    held = {}
    rejected = []
    for _, _, event in sorted(retained):
        op = event["op"]
        order = event.get("order")
        lines = event["lines"]
        valid = True
        for sku, qty in lines.items():
            total_held = sum(orders.get(sku, 0) for orders in held.values())
            if op == "receive":
                continue
            if op == "reserve":
                if on_hand.get(sku, 0) - total_held < qty:
                    valid = False
                    break
            elif op in ("release", "ship"):
                if held.get(order, {}).get(sku, 0) < qty:
                    valid = False
                    break
            else:
                valid = False
                break
        if not valid:
            rejected.append(event["id"])
            continue
        for sku, qty in lines.items():
            if op == "receive":
                on_hand[sku] = on_hand.get(sku, 0) + qty
            elif op == "reserve":
                order_hold = held.setdefault(order, {})
                order_hold[sku] = order_hold.get(sku, 0) + qty
            elif op == "release":
                order_hold = held[order]
                order_hold[sku] -= qty
            elif op == "ship":
                held[order][sku] -= qty
                on_hand[sku] -= qty

    held_total = {}
    for order_hold in held.values():
        for sku, qty in order_hold.items():
            held_total[sku] = held_total.get(sku, 0) + qty
    stock = {sku: [qty, held_total.get(sku, 0), qty - held_total.get(sku, 0)]
             for sku, qty in on_hand.items()}
    return {"stock": stock, "rejected": rejected}


def report(data):
    return [snapshot(data["events"], query) for query in data["queries"]]


if __name__ == "__main__":
    json.dump([report(data) for data in json.load(sys.stdin)], sys.stdout)
