"""Warehouse stock report for the picking desk."""

import json
import sys


def snapshot(events):
    on_hand = {}
    total_held = {}
    by_order = {}
    rejected = []

    for event in events:
        op = event["op"]
        lines = event["lines"]

        if op == "receive":
            for sku, qty in lines.items():
                on_hand[sku] = on_hand.get(sku, 0) + qty
            continue

        order = event["order"]
        order_held = by_order.get(order, {})

        if op == "reserve":
            ok = all(
                on_hand.get(sku, 0) - total_held.get(sku, 0) >= qty
                for sku, qty in lines.items()
            )
            if not ok:
                rejected.append(event["id"])
                continue
            for sku, qty in lines.items():
                order_held[sku] = order_held.get(sku, 0) + qty
                total_held[sku] = total_held.get(sku, 0) + qty
            by_order[order] = order_held
        elif op in ("release", "ship"):
            ok = all(order_held.get(sku, 0) >= qty for sku, qty in lines.items())
            if not ok:
                rejected.append(event["id"])
                continue
            for sku, qty in lines.items():
                order_held[sku] -= qty
                total_held[sku] -= qty
                if op == "ship":
                    on_hand[sku] -= qty
            by_order[order] = order_held
        else:
            rejected.append(event["id"])

    stock = {
        sku: [qty, total_held.get(sku, 0), qty - total_held.get(sku, 0)]
        for sku, qty in on_hand.items()
    }
    return {"stock": stock, "rejected": rejected}


def report(data):
    seen = set()
    retained = []
    for index, event in enumerate(data["events"]):
        key = (event["warehouse"], event["id"])
        if key in seen:
            continue
        seen.add(key)
        retained.append((index, event))

    results = []
    for query in data["queries"]:
        selected = [
            (index, event)
            for index, event in retained
            if event["warehouse"] == query["warehouse"]
            and event["at"] <= query["at"]
        ]
        selected.sort(key=lambda pair: (pair[1]["at"], pair[0]))
        results.append(snapshot([event for _, event in selected]))
    return results


if __name__ == "__main__":
    json.dump([report(data) for data in json.load(sys.stdin)], sys.stdout)
