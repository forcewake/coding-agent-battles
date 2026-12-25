"""Warehouse stock report for the picking desk."""

import json
import sys
from collections import Counter, defaultdict


def replay(events, queries, results):
    on_hand, held, orders = Counter(), Counter(), Counter()
    rejected = []
    events.sort(key=lambda event: event["at"])  # Stable for equal timestamps.
    cursor = 0
    for cutoff, index in sorted(queries):
        while cursor < len(events) and events[cursor]["at"] <= cutoff:
            event = events[cursor]
            cursor += 1
            op, lines = event["op"], event["lines"]
            if op == "receive":
                on_hand.update(lines)
                continue

            order = event["order"]
            if op == "reserve":
                valid = all(on_hand[p] - held[p] >= n for p, n in lines.items())
            else:
                valid = all(orders[order, p] >= n for p, n in lines.items())
            if not valid:
                rejected.append(event["id"])
                continue

            for product, qty in lines.items():
                change = qty if op == "reserve" else -qty
                orders[order, product] += change
                held[product] += change
                if op == "ship":
                    on_hand[product] -= qty

        stock = {p: [n, held[p], n - held[p]] for p, n in on_hand.items()}
        results[index] = {"stock": stock, "rejected": rejected.copy()}


def report(data):
    events = defaultdict(list)
    seen = set()
    for event in data["events"]:
        key = event["warehouse"], event["id"]
        if key not in seen:
            seen.add(key)
            events[event["warehouse"]].append(event)

    queries = defaultdict(list)
    results = [None] * len(data["queries"])
    for index, query in enumerate(data["queries"]):
        queries[query["warehouse"]].append((query["at"], index))
    for warehouse, batch in queries.items():
        replay(events[warehouse], batch, results)
    return results


if __name__ == "__main__":
    json.dump([report(data) for data in json.load(sys.stdin)], sys.stdout)
