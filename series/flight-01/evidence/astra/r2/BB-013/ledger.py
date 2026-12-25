"""Warehouse stock report for the picking desk."""

import json
import sys
from collections import Counter, defaultdict


class Ledger:
    def __init__(self):
        self.on_hand = Counter()
        self.held = Counter()
        self.by_order = Counter()
        self.rejected = []

    def apply(self, event):
        op = event["op"]
        lines = event["lines"]
        if op == "receive":
            self.on_hand.update(lines)
            return

        # Validate the entire event against the same pre-event balances.
        order = event["order"]
        if op == "reserve":
            valid = all(self.on_hand[sku] - self.held[sku] >= qty
                        for sku, qty in lines.items())
        else:
            valid = all(self.by_order[order, sku] >= qty
                        for sku, qty in lines.items())
        if not valid:
            self.rejected.append(event["id"])
            return

        for sku, qty in lines.items():
            delta = qty if op == "reserve" else -qty
            self.by_order[order, sku] += delta
            self.held[sku] += delta
            if op == "ship":
                self.on_hand[sku] -= qty

    def snapshot(self):
        stock = {sku: [n, self.held[sku], n - self.held[sku]]
                 for sku, n in self.on_hand.items()}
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
    for warehouse, requests in queries.items():
        # Stable sorting preserves arrival order for simultaneous scans.
        scans = sorted(events[warehouse], key=lambda event: event["at"])
        ledger = Ledger()
        cursor = 0
        for at, index in sorted(requests):
            while cursor < len(scans) and scans[cursor]["at"] <= at:
                ledger.apply(scans[cursor])
                cursor += 1
            results[index] = ledger.snapshot()
    return results


if __name__ == "__main__":
    json.dump([report(data) for data in json.load(sys.stdin)], sys.stdout)
