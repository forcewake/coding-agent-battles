"""Warehouse stock report for the picking desk."""

import json
import sys
from collections import Counter, defaultdict


def apply_event(event, on_hand, held, orders):
    op = event["op"]
    lines = event["lines"]
    if op == "receive":
        on_hand.update(lines)
        return True

    order = orders[event["order"]]
    if op == "reserve":
        if any(on_hand[sku] - held[sku] < qty for sku, qty in lines.items()):
            return False
        order.update(lines)
        held.update(lines)
    else:
        if any(order[sku] < qty for sku, qty in lines.items()):
            return False
        order.subtract(lines)
        held.subtract(lines)
        if op == "ship":
            on_hand.subtract(lines)
    return True


def report(data):
    events = defaultdict(dict)
    for event in data["events"]:
        events[event["warehouse"]].setdefault(event["id"], event)

    queries = defaultdict(list)
    for index, query in enumerate(data["queries"]):
        queries[query["warehouse"]].append((query["at"], index))

    results = [None] * len(data["queries"])
    for warehouse, times in queries.items():
        timeline = sorted(events[warehouse].values(), key=lambda event: event["at"])
        on_hand, held = Counter(), Counter()
        orders = defaultdict(Counter)
        rejected = []
        cursor = 0
        for at, index in sorted(times):
            while cursor < len(timeline) and timeline[cursor]["at"] <= at:
                event = timeline[cursor]
                if not apply_event(event, on_hand, held, orders):
                    rejected.append(event["id"])
                cursor += 1
            stock = {sku: [n, held[sku], n - held[sku]] for sku, n in on_hand.items()}
            results[index] = {"stock": stock, "rejected": rejected.copy()}
    return results


if __name__ == "__main__":
    json.dump([report(data) for data in json.load(sys.stdin)], sys.stdout)
