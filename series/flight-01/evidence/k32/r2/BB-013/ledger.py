"""Warehouse stock report for the picking desk."""

import json
import sys


def snapshot(entries, query_at):
    on_hand = {}
    total_held = {}
    order_held = {}
    rejected = []

    for at, _index, event in entries:
        if at > query_at:
            break
        op = event["op"]
        lines = event["lines"]

        if op == "receive":
            for sku, qty in lines.items():
                on_hand[sku] = on_hand.get(sku, 0) + qty
            continue

        order = event["order"]
        if op == "reserve":
            ok = all(
                on_hand.get(sku, 0) - total_held.get(sku, 0) >= qty
                for sku, qty in lines.items()
            )
            if ok:
                for sku, qty in lines.items():
                    key = (order, sku)
                    order_held[key] = order_held.get(key, 0) + qty
                    total_held[sku] = total_held.get(sku, 0) + qty
        else:
            ok = all(
                order_held.get((order, sku), 0) >= qty
                for sku, qty in lines.items()
            )
            if ok:
                for sku, qty in lines.items():
                    key = (order, sku)
                    order_held[key] -= qty
                    total_held[sku] -= qty
                    if op == "ship":
                        on_hand[sku] -= qty

        if not ok:
            rejected.append(event["id"])

    stock = {
        sku: [n, total_held.get(sku, 0), n - total_held.get(sku, 0)]
        for sku, n in on_hand.items()
    }
    return {"stock": stock, "rejected": rejected}


def report(data):
    seen = set()
    by_warehouse = {}
    for index, event in enumerate(data["events"]):
        key = (event["warehouse"], event["id"])
        if key in seen:
            continue
        seen.add(key)
        by_warehouse.setdefault(event["warehouse"], []).append(
            (event["at"], index, event)
        )

    for entries in by_warehouse.values():
        entries.sort(key=lambda item: (item[0], item[1]))

    return [
        snapshot(by_warehouse.get(query["warehouse"], []), query["at"])
        for query in data["queries"]
    ]


if __name__ == "__main__":
    json.dump([report(data) for data in json.load(sys.stdin)], sys.stdout)
