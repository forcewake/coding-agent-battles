"""Warehouse stock report for the picking desk."""

import json
import sys


def report(data):
    events = data["events"]
    queries = data["queries"]

    seen = set()
    by_warehouse = {}
    for arrival, event in enumerate(events):
        key = (event["warehouse"], event["id"])
        if key in seen:
            continue
        seen.add(key)
        by_warehouse.setdefault(event["warehouse"], []).append((event["at"], arrival, event))

    for items in by_warehouse.values():
        items.sort(key=lambda item: (item[0], item[1]))

    grouped_queries = {}
    for query_index, query in enumerate(queries):
        grouped_queries.setdefault(query["warehouse"], []).append((query["at"], query_index))

    results = [None] * len(queries)

    for warehouse, query_list in grouped_queries.items():
        query_list.sort(key=lambda item: item[0])
        retained = by_warehouse.get(warehouse, [])

        on_hand = {}
        total_held = {}
        order_held = {}
        rejected = []
        event_pos = 0

        for query_at, query_index in query_list:
            while event_pos < len(retained) and retained[event_pos][0] <= query_at:
                event = retained[event_pos][2]
                event_pos += 1
                op = event["op"]
                lines = event["lines"]

                if op == "receive":
                    for sku, qty in lines.items():
                        on_hand[sku] = on_hand.get(sku, 0) + qty
                    continue

                order = event["order"]
                holds = order_held.setdefault(order, {})
                ok = True
                if op == "reserve":
                    for sku, qty in lines.items():
                        available = on_hand.get(sku, 0) - total_held.get(sku, 0)
                        if available < qty:
                            ok = False
                            break
                    if ok:
                        for sku, qty in lines.items():
                            holds[sku] = holds.get(sku, 0) + qty
                            total_held[sku] = total_held.get(sku, 0) + qty
                elif op == "release":
                    for sku, qty in lines.items():
                        if holds.get(sku, 0) < qty:
                            ok = False
                            break
                    if ok:
                        for sku, qty in lines.items():
                            holds[sku] = holds.get(sku, 0) - qty
                            total_held[sku] = total_held.get(sku, 0) - qty
                elif op == "ship":
                    for sku, qty in lines.items():
                        if holds.get(sku, 0) < qty:
                            ok = False
                            break
                    if ok:
                        for sku, qty in lines.items():
                            holds[sku] = holds.get(sku, 0) - qty
                            total_held[sku] = total_held.get(sku, 0) - qty
                            on_hand[sku] = on_hand.get(sku, 0) - qty

                if not ok:
                    rejected.append(event["id"])

            stock = {
                sku: [qty, total_held.get(sku, 0), qty - total_held.get(sku, 0)]
                for sku, qty in on_hand.items()
            }
            results[query_index] = {"stock": stock, "rejected": list(rejected)}

    return results


if __name__ == "__main__":
    json.dump([report(data) for data in json.load(sys.stdin)], sys.stdout)
