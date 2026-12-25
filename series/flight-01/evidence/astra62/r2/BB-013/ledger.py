"""Warehouse stock report for the picking desk."""
import json
import sys
from collections import Counter, defaultdict


class Ledger:
    def __init__(self):
        self.on_hand = Counter()
        self.held = Counter()
        self.orders = defaultdict(Counter)
        self.rejected = []

    def apply(self, event):
        op = event["op"]
        lines = event["lines"]
        if op == "receive":
            self.on_hand.update(lines)
            return

        order = self.orders[event["order"]]
        for sku, qty in lines.items():
            limit = self.on_hand[sku] - self.held[sku] if op == "reserve" else order[sku]
            if qty > limit:
                self.rejected.append(event["id"])
                return

        if op == "reserve":
            order.update(lines)
            self.held.update(lines)
        else:
            order.subtract(lines)
            self.held.subtract(lines)
            if op == "ship":
                self.on_hand.subtract(lines)

    def snapshot(self):
        stock = {sku: [qty, self.held[sku], qty - self.held[sku]]
                 for sku, qty in self.on_hand.items()}
        return {"stock": stock, "rejected": self.rejected.copy()}


def report(data):
    events = defaultdict(list)
    seen = set()
    for event in data["events"]:
        key = (event["warehouse"], event["id"])
        if key not in seen:
            seen.add(key)
            events[event["warehouse"]].append(event)

    queries = defaultdict(list)
    for index, query in enumerate(data["queries"]):
        queries[query["warehouse"]].append((query["at"], index))

    results = [None] * len(data["queries"])
    for warehouse, schedule in queries.items():
        timeline = sorted(events[warehouse], key=lambda event: event["at"])
        ledger = Ledger()
        cursor = 0
        for at, index in sorted(schedule):
            while cursor < len(timeline) and timeline[cursor]["at"] <= at:
                ledger.apply(timeline[cursor])
                cursor += 1
            results[index] = ledger.snapshot()
    return results


if __name__ == "__main__":
    json.dump([report(data) for data in json.load(sys.stdin)], sys.stdout)
