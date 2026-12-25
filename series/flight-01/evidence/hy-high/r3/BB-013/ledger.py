"""Warehouse stock report for the picking desk."""

import json
import sys
from collections import Counter, defaultdict


def report(data):
    seen_ids = set()
    by_warehouse = defaultdict(list)
    for arrival, event in enumerate(data["events"]):
        key = (event["warehouse"], event["id"])
        if key in seen_ids:
            continue
        seen_ids.add(key)
        by_warehouse[event["warehouse"]].append((event["at"], arrival, event))
    for events in by_warehouse.values():
        events.sort(key=lambda item: (item[0], item[1]))

    results = []
    for query in data["queries"]:
        on_hand = Counter()
        held = Counter()
        order_held = defaultdict(Counter)
        received = set()
        rejected = []
        for at, _, event in by_warehouse.get(query["warehouse"], ()):
            if at > query["at"]:
                break
            op = event["op"]
            lines = event["lines"]
            if op == "receive":
                for sku, qty in lines.items():
                    on_hand[sku] += qty
                    received.add(sku)
                continue
            if op == "reserve":
                ok = all(on_hand[sku] - held[sku] >= qty for sku, qty in lines.items())
            else:
                order = order_held[event["order"]]
                ok = all(order[sku] >= qty for sku, qty in lines.items())
            if not ok:
                rejected.append(event["id"])
                continue
            order = order_held[event["order"]]
            for sku, qty in lines.items():
                if op == "reserve":
                    held[sku] += qty
                    order[sku] += qty
                elif op == "release":
                    held[sku] -= qty
                    order[sku] -= qty
                else:  # ship
                    held[sku] -= qty
                    order[sku] -= qty
                    on_hand[sku] -= qty

        stock = {
            sku: [on_hand[sku], held[sku], on_hand[sku] - held[sku]]
            for sku in sorted(received)
        }
        results.append({"stock": stock, "rejected": rejected})
    return results


if __name__ == "__main__":
    json.dump([report(data) for data in json.load(sys.stdin)], sys.stdout)
