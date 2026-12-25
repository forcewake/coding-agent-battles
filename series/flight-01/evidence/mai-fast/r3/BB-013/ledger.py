"""Warehouse stock report for the picking desk."""

import json
import sys


def snapshot(events, query):
    on_hand = {}
    held = {}
    order_held = {}
    rejected = []

    warehouse_events = []
    for arrival, event in events:
        if event["warehouse"] == query["warehouse"] and event["at"] <= query["at"]:
            warehouse_events.append((event["at"], arrival, event))

    for _, _, event in sorted(warehouse_events, key=lambda item: (item[0], item[1])):
        op = event["op"]
        lines = event["lines"]

        if op == "receive":
            for sku, qty in lines.items():
                on_hand[sku] = on_hand.get(sku, 0) + qty
            continue

        order = event["order"]
        current = order_held.setdefault(order, {})
        failed = False

        if op == "reserve":
            for sku, qty in lines.items():
                available = on_hand.get(sku, 0) - held.get(sku, 0)
                if available < qty:
                    failed = True
                    break
            if not failed:
                for sku, qty in lines.items():
                    held[sku] = held.get(sku, 0) + qty
                    current[sku] = current.get(sku, 0) + qty

        elif op == "release":
            for sku, qty in lines.items():
                if current.get(sku, 0) < qty:
                    failed = True
                    break
            if not failed:
                for sku, qty in lines.items():
                    held[sku] -= qty
                    current[sku] -= qty

        elif op == "ship":
            for sku, qty in lines.items():
                if current.get(sku, 0) < qty:
                    failed = True
                    break
            if not failed:
                for sku, qty in lines.items():
                    held[sku] -= qty
                    current[sku] -= qty
                    on_hand[sku] -= qty

        else:
            failed = True

        if failed:
            rejected.append(event["id"])

    stock = {
        sku: [n, held.get(sku, 0), n - held.get(sku, 0)]
        for sku, n in on_hand.items()
    }
    return {"stock": stock, "rejected": rejected}


def report(data):
    seen = set()
    retained = []
    for arrival, event in enumerate(data["events"]):
        key = (event["warehouse"], event["id"])
        if key in seen:
            continue
        seen.add(key)
        retained.append((arrival, event))

    return [snapshot(retained, query) for query in data["queries"]]


if __name__ == "__main__":
    json.dump([report(data) for data in json.load(sys.stdin)], sys.stdout)
