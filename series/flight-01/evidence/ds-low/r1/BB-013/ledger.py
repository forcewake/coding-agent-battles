"""Warehouse stock report for the picking desk."""

import json
import sys


def snapshot(events, query):
    warehouse = query["warehouse"]
    limit = query["at"]
    selected = []
    for index, event in enumerate(events):
        if event["warehouse"] == warehouse and event["at"] <= limit:
            selected.append((event["at"], index, event))
    selected.sort(key=lambda item: (item[0], item[1]))

    on_hand = {}
    total_held = {}
    order_held = {}
    rejected = []

    for _, _, event in selected:
        op = event["op"]
        lines = event["lines"]
        if op == "receive":
            for sku, qty in lines.items():
                on_hand[sku] = on_hand.get(sku, 0) + qty
        elif op == "reserve":
            order = event["order"]
            ok = True
            for sku, qty in lines.items():
                if on_hand.get(sku, 0) - total_held.get(sku, 0) < qty:
                    ok = False
                    break
            if ok:
                for sku, qty in lines.items():
                    order_held[(order, sku)] = order_held.get((order, sku), 0) + qty
                    total_held[sku] = total_held.get(sku, 0) + qty
            else:
                rejected.append(event["id"])
        elif op in ("release", "ship"):
            order = event["order"]
            ok = True
            for sku, qty in lines.items():
                if order_held.get((order, sku), 0) < qty:
                    ok = False
                    break
            if ok:
                for sku, qty in lines.items():
                    order_held[(order, sku)] -= qty
                    total_held[sku] -= qty
                    if op == "ship":
                        on_hand[sku] -= qty
            else:
                rejected.append(event["id"])
        else:
            rejected.append(event["id"])

    stock = {
        sku: [on_hand[sku], total_held.get(sku, 0), on_hand[sku] - total_held.get(sku, 0)]
        for sku in on_hand
    }
    return {"stock": stock, "rejected": rejected}


def report(data):
    kept = []
    seen = set()
    for event in data["events"]:
        key = (event["warehouse"], event["id"])
        if key in seen:
            continue
        seen.add(key)
        kept.append(event)
    return [snapshot(kept, query) for query in data["queries"]]


if __name__ == "__main__":
    json.dump([report(data) for data in json.load(sys.stdin)], sys.stdout)
