"""Warehouse stock report for the picking desk.

Each report is replayed per query from zero stock. Retained events are the
first arrival of every (warehouse, id); retries are ignored completely. The
replay follows increasing time, ties broken by arrival order. An operation
is atomic: it is applied only when every line can succeed, and a failed
event is rejected without touching any stock.
"""
import json
import sys


def retained_by_warehouse(events):
    """First arrival per (warehouse, id), sorted by (time, arrival)."""
    seen = set()
    kept = []
    for arrival, event in enumerate(events):
        key = (event["warehouse"], event["id"])
        if key in seen:
            continue  # a retry, even with an earlier timestamp
        seen.add(key)
        kept.append((event["at"], arrival, event))
    buckets = {}
    for item in kept:
        buckets.setdefault(item[2]["warehouse"], []).append(item)
    for items in buckets.values():
        items.sort(key=lambda item: (item[0], item[1]))
    return buckets


def snapshot(timeline, query):
    """Replay one warehouse's retained events through the query time."""
    on_hand = {}
    held_total = {}
    held_by_order = {}
    rejected = []
    for at, arrival, event in timeline:
        if at > query["at"]:
            break  # timeline is sorted; nothing later can apply
        op = event["op"]
        lines = event["lines"]
        if op == "receive":
            ok = True  # receiving always succeeds
        elif op == "reserve":
            ok = all(
                on_hand.get(sku, 0) - held_total.get(sku, 0) >= qty
                for sku, qty in lines.items()
            )
        elif op in ("release", "ship"):
            holds = held_by_order.get(event["order"], {})
            ok = all(holds.get(sku, 0) >= qty for sku, qty in lines.items())
        else:
            ok = False
        if not ok:
            rejected.append(event["id"])
            continue
        if op == "receive":
            for sku, qty in lines.items():
                on_hand[sku] = on_hand.get(sku, 0) + qty
        elif op == "reserve":
            holds = held_by_order.setdefault(event["order"], {})
            for sku, qty in lines.items():
                holds[sku] = holds.get(sku, 0) + qty
                held_total[sku] = held_total.get(sku, 0) + qty
        elif op == "release":
            holds = held_by_order[event["order"]]
            for sku, qty in lines.items():
                holds[sku] -= qty
                held_total[sku] -= qty
        else:  # ship frees the order's hold and consumes on-hand units
            holds = held_by_order[event["order"]]
            for sku, qty in lines.items():
                holds[sku] -= qty
                held_total[sku] -= qty
                on_hand[sku] -= qty
    stock = {
        sku: [count, held_total.get(sku, 0), count - held_total.get(sku, 0)]
        for sku, count in on_hand.items()
    }
    return {"stock": stock, "rejected": rejected}


def report(data):
    buckets = retained_by_warehouse(data["events"])
    return [
        snapshot(buckets.get(query["warehouse"], []), query)
        for query in data["queries"]
    ]


if __name__ == "__main__":
    json.dump([report(item) for item in json.load(sys.stdin)], sys.stdout)
