"""Warehouse stock report for the picking desk."""

import json
import sys
from collections import Counter, defaultdict


def replay(events, queries, results):
    on_hand, held = Counter(), Counter()
    orders = defaultdict(Counter)
    rejected = []
    cursor = 0
    events.sort(key=lambda event: event["at"])  # Stable for equal timestamps.
    for at, index in sorted(queries):
        while cursor < len(events) and events[cursor]["at"] <= at:
            event = events[cursor]
            cursor += 1
            op, lines = event["op"], event["lines"]
            if op == "receive":
                on_hand.update(lines)
                continue

            order = orders[event["order"]]
            if op == "reserve":
                if any(on_hand[k] - held[k] < q for k, q in lines.items()):
                    rejected.append(event["id"])
                    continue
                order.update(lines)
                held.update(lines)
            else:
                if any(order[k] < q for k, q in lines.items()):
                    rejected.append(event["id"])
                    continue
                order.subtract(lines)
                held.subtract(lines)
                if op == "ship":
                    on_hand.subtract(lines)

        stock = {sku: [n, held[sku], n - held[sku]] for sku, n in on_hand.items()}
        results[index] = {"stock": stock, "rejected": rejected.copy()}


def report(data):
    events = defaultdict(dict)
    for event in data["events"]:
        events[event["warehouse"]].setdefault(event["id"], event)

    queries = defaultdict(list)
    for index, query in enumerate(data["queries"]):
        queries[query["warehouse"]].append((query["at"], index))

    results = [None] * len(data["queries"])
    for warehouse, requests in queries.items():
        replay(list(events[warehouse].values()), requests, results)
    return results


if __name__ == "__main__":
    json.dump([report(data) for data in json.load(sys.stdin)], sys.stdout)
