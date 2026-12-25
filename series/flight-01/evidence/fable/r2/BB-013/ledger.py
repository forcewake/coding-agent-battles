"""Warehouse stock report for the picking desk."""

import json
import sys


def retained_by_warehouse(events):
    """Keep the first arrival of each (warehouse, id), ordered for replay."""
    seen = set()
    grouped = {}
    for event in events:
        key = (event["warehouse"], event["id"])
        if key in seen:
            continue
        seen.add(key)
        grouped.setdefault(event["warehouse"], []).append(event)
    for kept in grouped.values():
        # The sort is stable, so equal times stay in arrival order.
        kept.sort(key=lambda event: event["at"])
    return grouped


def apply(event, on_hand, held, holds, rejected):
    """Apply one event to the running state, or reject it as a whole."""
    op = event["op"]
    lines = event["lines"]
    if op == "receive":
        for sku, qty in lines.items():
            on_hand[sku] = on_hand.get(sku, 0) + qty
        return

    order = event["order"]
    if op == "reserve":
        accepted = all(
            on_hand.get(sku, 0) - held.get(sku, 0) >= qty for sku, qty in lines.items()
        )
    elif op in ("release", "ship"):
        accepted = all(holds.get((order, sku), 0) >= qty for sku, qty in lines.items())
    else:
        accepted = False
    if not accepted:
        rejected.append(event["id"])
        return

    for sku, qty in lines.items():
        if op == "reserve":
            holds[(order, sku)] = holds.get((order, sku), 0) + qty
            held[sku] = held.get(sku, 0) + qty
        else:
            holds[(order, sku)] -= qty
            held[sku] -= qty
            if op == "ship":
                on_hand[sku] -= qty


def report(data):
    grouped = retained_by_warehouse(data["events"])
    queries = data["queries"]
    results = [None] * len(queries)

    by_warehouse = {}
    for position, query in enumerate(queries):
        by_warehouse.setdefault(query["warehouse"], []).append(position)

    for warehouse, positions in by_warehouse.items():
        events = grouped.get(warehouse, [])
        on_hand, held, holds, rejected = {}, {}, {}, []
        applied = 0
        positions.sort(key=lambda position: queries[position]["at"])
        for position in positions:
            limit = queries[position]["at"]
            while applied < len(events) and events[applied]["at"] <= limit:
                apply(events[applied], on_hand, held, holds, rejected)
                applied += 1
            stock = {
                sku: [units, held.get(sku, 0), units - held.get(sku, 0)]
                for sku, units in on_hand.items()
            }
            results[position] = {"stock": stock, "rejected": list(rejected)}
    return results


if __name__ == "__main__":
    json.dump([report(data) for data in json.load(sys.stdin)], sys.stdout)
