"""Warehouse stock report for the picking desk."""

from collections import defaultdict
import json
import sys


def _apply_event(
    event: dict,
    received: dict[str, None],
    on_hand: dict[str, int],
    total_held: dict[str, int],
    order_held: dict[tuple[str, str], int],
    rejected: list[str],
) -> None:
    op = event["op"]
    lines = event["lines"]
    if op == "receive":
        for sku, qty in lines.items():
            received[sku] = None
            on_hand[sku] = on_hand.get(sku, 0) + qty
        return

    order = event["order"]
    if op == "reserve":
        for sku, qty in lines.items():
            if on_hand.get(sku, 0) - total_held.get(sku, 0) < qty:
                rejected.append(event["id"])
                return
        for sku, qty in lines.items():
            order_held[(order, sku)] = order_held.get((order, sku), 0) + qty
            total_held[sku] = total_held.get(sku, 0) + qty
    elif op == "release":
        for sku, qty in lines.items():
            if order_held.get((order, sku), 0) < qty:
                rejected.append(event["id"])
                return
        for sku, qty in lines.items():
            order_held[(order, sku)] -= qty
            total_held[sku] -= qty
    elif op == "ship":
        for sku, qty in lines.items():
            if order_held.get((order, sku), 0) < qty:
                rejected.append(event["id"])
                return
        for sku, qty in lines.items():
            order_held[(order, sku)] -= qty
            total_held[sku] -= qty
            on_hand[sku] -= qty
    else:
        rejected.append(event["id"])


def report(data: dict) -> list[dict]:
    seen: set[tuple[str, str]] = set()
    by_warehouse: dict[str, list[tuple[int, int, dict]]] = defaultdict(list)
    for arrival_idx, event in enumerate(data["events"]):
        key = (event["warehouse"], event["id"])
        if key in seen:
            continue
        seen.add(key)
        by_warehouse[event["warehouse"]].append((event["at"], arrival_idx, event))

    for wh_events in by_warehouse.values():
        wh_events.sort(key=lambda item: (item[0], item[1]))

    queries = data["queries"]
    queries_by_wh: dict[str, list[tuple[int, int]]] = defaultdict(list)
    for q_idx, query in enumerate(queries):
        queries_by_wh[query["warehouse"]].append((query["at"], q_idx))

    results: list[dict] = [{} for _ in range(len(queries))]
    for warehouse, wh_queries in queries_by_wh.items():
        wh_queries.sort(key=lambda item: item[0])
        wh_events = by_warehouse.get(warehouse, ())
        received: dict[str, None] = {}
        on_hand: dict[str, int] = {}
        total_held: dict[str, int] = {}
        order_held: dict[tuple[str, str], int] = {}
        rejected: list[str] = []
        ev_idx = 0
        ev_len = len(wh_events)

        for q_at, q_idx in wh_queries:
            while ev_idx < ev_len and wh_events[ev_idx][0] <= q_at:
                _apply_event(
                    wh_events[ev_idx][2],
                    received,
                    on_hand,
                    total_held,
                    order_held,
                    rejected,
                )
                ev_idx += 1

            stock = {
                sku: [
                    on_hand[sku],
                    total_held.get(sku, 0),
                    on_hand[sku] - total_held.get(sku, 0),
                ]
                for sku in received
            }
            results[q_idx] = {"stock": stock, "rejected": list(rejected)}

    return results


def snapshot(events: list[dict], query: dict) -> dict:
    return report({"events": events, "queries": [query]})[0]


if __name__ == "__main__":
    json.dump([report(data) for data in json.load(sys.stdin)], sys.stdout)
