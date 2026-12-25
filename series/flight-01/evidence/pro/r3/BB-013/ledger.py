"""Warehouse stock report for the picking desk."""

import json
import sys


def retain(events):
    kept = []
    seen = set()
    for index, event in enumerate(events):
        key = (event["warehouse"], event["id"])
        if key in seen:
            continue
        seen.add(key)
        kept.append((index, event))
    return kept


def snapshot(retained, query):
    warehouse = query["warehouse"]
    until = query["at"]
    events = [pair for pair in retained
              if pair[1]["warehouse"] == warehouse and pair[1]["at"] <= until]
    events.sort(key=lambda pair: pair[1]["at"])

    on_hand = {}
    held_by = {}
    held_total = {}
    rejected = []
    for _, event in events:
        op = event["op"]
        order = event.get("order")
        lines = event["lines"]
        for sku, qty in lines.items():
            if op == "receive":
                continue
            if op == "reserve":
                if on_hand.get(sku, 0) - held_total.get(sku, 0) < qty:
                    rejected.append(event["id"])
                    break
            elif op in ("release", "ship"):
                if held_by.get((order, sku), 0) < qty:
                    rejected.append(event["id"])
                    break
            else:
                rejected.append(event["id"])
                break
        else:
            for sku, qty in lines.items():
                if op == "receive":
                    on_hand[sku] = on_hand.get(sku, 0) + qty
                elif op == "reserve":
                    held_by[(order, sku)] = held_by.get((order, sku), 0) + qty
                    held_total[sku] = held_total.get(sku, 0) + qty
                elif op == "release":
                    held_by[(order, sku)] -= qty
                    held_total[sku] -= qty
                elif op == "ship":
                    held_by[(order, sku)] -= qty
                    held_total[sku] -= qty
                    on_hand[sku] -= qty

    stock = {sku: [on_hand[sku], held_total.get(sku, 0),
                   on_hand[sku] - held_total.get(sku, 0)]
             for sku in on_hand}
    return {"stock": stock, "rejected": rejected}


def report(data):
    retained = retain(data["events"])
    return [snapshot(retained, query) for query in data["queries"]]


if __name__ == "__main__":
    json.dump([report(data) for data in json.load(sys.stdin)], sys.stdout)
