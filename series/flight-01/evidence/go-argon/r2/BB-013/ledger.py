"""Warehouse stock report for the picking desk."""

import json
import sys
from collections import Counter, defaultdict


def can_apply(op, lines, order, on_hand, total_held, order_held):
    if op == "receive":
        return True
    if op == "reserve":
        return all(on_hand[sku] - total_held[sku] >= qty for sku, qty in lines.items())
    if op in ("release", "ship"):
        holds = order_held.get(order)
        if not holds:
            return not lines
        return all(holds[sku] >= qty for sku, qty in lines.items())
    return False


def apply_event(event, on_hand, total_held, order_held, received_set, received_list, rejected):
    op = event["op"]
    lines = event["lines"]
    order = event.get("order")

    if not can_apply(op, lines, order, on_hand, total_held, order_held):
        rejected.append(event["id"])
        return

    if op == "receive":
        for sku, qty in lines.items():
            if sku not in received_set:
                received_set.add(sku)
                received_list.append(sku)
            on_hand[sku] += qty
    elif op == "reserve":
        holds = order_held[order]
        for sku, qty in lines.items():
            holds[sku] += qty
            total_held[sku] += qty
    elif op == "release":
        holds = order_held[order]
        for sku, qty in lines.items():
            holds[sku] -= qty
            total_held[sku] -= qty
    elif op == "ship":
        holds = order_held[order]
        for sku, qty in lines.items():
            holds[sku] -= qty
            total_held[sku] -= qty
            on_hand[sku] -= qty


def report(data):
    seen_ids = set()
    events_by_wh = defaultdict(list)

    for arrival_idx, event in enumerate(data["events"]):
        key = (event["warehouse"], event["id"])
        if key in seen_ids:
            continue
        seen_ids.add(key)
        events_by_wh[event["warehouse"]].append((event["at"], arrival_idx, event))

    queries = data["queries"]
    results = [None] * len(queries)
    queries_by_wh = defaultdict(list)
    for q_idx, query in enumerate(queries):
        queries_by_wh[query["warehouse"]].append((query["at"], q_idx))

    for wh, wh_queries in queries_by_wh.items():
        wh_events = events_by_wh.get(wh, [])
        wh_events.sort(key=lambda item: (item[0], item[1]))
        wh_queries.sort(key=lambda item: item[0])

        on_hand = Counter()
        total_held = Counter()
        order_held = defaultdict(Counter)
        received_set = set()
        received_list = []
        rejected = []

        ev_idx = 0
        num_events = len(wh_events)

        for q_at, q_idx in wh_queries:
            while ev_idx < num_events and wh_events[ev_idx][0] <= q_at:
                apply_event(
                    wh_events[ev_idx][2],
                    on_hand,
                    total_held,
                    order_held,
                    received_set,
                    received_list,
                    rejected,
                )
                ev_idx += 1

            stock = {
                sku: [on_hand[sku], total_held[sku], on_hand[sku] - total_held[sku]]
                for sku in received_list
            }
            results[q_idx] = {"stock": stock, "rejected": list(rejected)}

    return results


if __name__ == "__main__":
    json.dump([report(data) for data in json.load(sys.stdin)], sys.stdout)
