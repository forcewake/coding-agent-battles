"""Warehouse stock report for the picking desk."""

import json
import sys
from collections import Counter, defaultdict


def report(data: dict) -> list[dict]:
    seen: set[tuple[str, str]] = set()
    by_warehouse: dict[str, list[tuple[int, int, dict]]] = defaultdict(list)

    for arrival_idx, event in enumerate(data["events"]):
        key = (event["warehouse"], event["id"])
        if key in seen:
            continue
        seen.add(key)
        by_warehouse[event["warehouse"]].append((event["at"], arrival_idx, event))

    for events_w in by_warehouse.values():
        events_w.sort(key=lambda item: (item[0], item[1]))

    queries = data["queries"]
    results: list[dict | None] = [None] * len(queries)
    queries_by_warehouse: dict[str, list[tuple[int, int]]] = defaultdict(list)
    for q_idx, query in enumerate(queries):
        queries_by_warehouse[query["warehouse"]].append((query["at"], q_idx))

    for warehouse, w_queries in queries_by_warehouse.items():
        w_queries.sort(key=lambda item: item[0])
        events_w = by_warehouse.get(warehouse, ())
        ev_pos = 0
        ev_len = len(events_w)

        on_hand: Counter[str] = Counter()
        total_held: Counter[str] = Counter()
        order_held: Counter[tuple[str, str]] = Counter()
        received_order: list[str] = []
        received_set: set[str] = set()
        rejected: list[str] = []

        for q_at, q_idx in w_queries:
            while ev_pos < ev_len and events_w[ev_pos][0] <= q_at:
                event = events_w[ev_pos][2]
                ev_pos += 1
                op = event["op"]
                lines = event["lines"]

                if op == "receive":
                    for sku, qty in lines.items():
                        if sku not in received_set:
                            received_set.add(sku)
                            received_order.append(sku)
                        on_hand[sku] += qty
                elif op == "reserve":
                    order = event["order"]
                    if all(on_hand[sku] - total_held[sku] >= qty for sku, qty in lines.items()):
                        for sku, qty in lines.items():
                            order_held[(order, sku)] += qty
                            total_held[sku] += qty
                    else:
                        rejected.append(event["id"])
                elif op == "release":
                    order = event["order"]
                    if all(order_held[(order, sku)] >= qty for sku, qty in lines.items()):
                        for sku, qty in lines.items():
                            order_held[(order, sku)] -= qty
                            total_held[sku] -= qty
                    else:
                        rejected.append(event["id"])
                elif op == "ship":
                    order = event["order"]
                    if all(order_held[(order, sku)] >= qty for sku, qty in lines.items()):
                        for sku, qty in lines.items():
                            order_held[(order, sku)] -= qty
                            total_held[sku] -= qty
                            on_hand[sku] -= qty
                    else:
                        rejected.append(event["id"])

            stock = {
                sku: [on_hand[sku], total_held[sku], on_hand[sku] - total_held[sku]]
                for sku in received_order
            }
            results[q_idx] = {"stock": stock, "rejected": list(rejected)}

    return results  # type: ignore[return-value]


if __name__ == "__main__":
    json.dump([report(data) for data in json.load(sys.stdin)], sys.stdout)
