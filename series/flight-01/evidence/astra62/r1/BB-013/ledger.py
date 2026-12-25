"""Replay each warehouse ledger in event time for the requested snapshots."""

import json
import sys
from collections import Counter, defaultdict


def report(data):
    events = defaultdict(list)
    seen = set()
    for event in data["events"]:
        warehouse = event["warehouse"]
        key = warehouse, event["id"]
        if key not in seen:
            seen.add(key)
            events[warehouse].append(event)

    queries = defaultdict(list)
    results = [None] * len(data["queries"])
    for index, query in enumerate(data["queries"]):
        queries[query["warehouse"]].append((query["at"], index))

    for warehouse, deadlines in queries.items():
        timeline = sorted(events[warehouse], key=lambda event: event["at"])
        on_hand, held = Counter(), Counter()
        orders = defaultdict(Counter)
        rejected = []
        cursor = 0

        for at, index in sorted(deadlines):
            while cursor < len(timeline) and timeline[cursor]["at"] <= at:
                event = timeline[cursor]
                cursor += 1
                op, lines = event["op"], event["lines"]
                if op == "receive":
                    on_hand.update(lines)
                    continue

                order = orders[event["order"]]
                if op == "reserve":
                    if any(qty > on_hand[sku] - held[sku] for sku, qty in lines.items()):
                        rejected.append(event["id"])
                        continue
                    held.update(lines)
                    order.update(lines)
                else:
                    if any(qty > order[sku] for sku, qty in lines.items()):
                        rejected.append(event["id"])
                        continue
                    held.subtract(lines)
                    order.subtract(lines)
                    if op == "ship":
                        on_hand.subtract(lines)

            stock = {sku: [n, held[sku], n - held[sku]] for sku, n in on_hand.items()}
            results[index] = {"stock": stock, "rejected": rejected.copy()}

    return results


if __name__ == "__main__":
    json.dump([report(data) for data in json.load(sys.stdin)], sys.stdout)
