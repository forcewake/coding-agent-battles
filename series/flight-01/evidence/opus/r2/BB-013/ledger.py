"""Warehouse stock report for the picking desk."""

import json
import sys
from collections import Counter, defaultdict


class Ledger:
    """Running stock of one warehouse."""

    def __init__(self):
        self.on_hand = Counter()
        self.held = Counter()  # sku -> units held across all orders
        self.holds = Counter()  # (order, sku) -> units held by that order
        self.rejected = []

    def apply(self, event):
        op, lines = event["op"], event["lines"]
        if op == "receive":
            for sku, qty in lines.items():
                self.on_hand[sku] += qty
            return

        order = event["order"]
        # Check every line before changing anything.
        if op == "reserve":
            ok = all(self.on_hand[s] - self.held[s] >= q for s, q in lines.items())
        else:
            ok = all(self.holds[order, s] >= q for s, q in lines.items())
        if not ok:
            self.rejected.append(event["id"])
            return

        for sku, qty in lines.items():
            change = qty if op == "reserve" else -qty
            self.held[sku] += change
            self.holds[order, sku] += change
            if op == "ship":
                self.on_hand[sku] -= qty

    def snapshot(self):
        stock = {
            sku: [n, self.held[sku], n - self.held[sku]]
            for sku, n in self.on_hand.items()
        }
        return {"stock": stock, "rejected": list(self.rejected)}


def report(data):
    # The first arrival wins, whatever the timestamps of its retries.
    retained = defaultdict(dict)
    for event in data["events"]:
        retained[event["warehouse"]].setdefault(event["id"], event)

    queries = data["queries"]
    by_warehouse = defaultdict(list)
    for index, query in enumerate(queries):
        by_warehouse[query["warehouse"]].append(index)

    results = [None] * len(queries)
    for warehouse, indexes in by_warehouse.items():
        # Stable sort keeps arrival order for equal times.
        events = sorted(retained.get(warehouse, {}).values(), key=lambda e: e["at"])
        ledger, done = Ledger(), 0
        for index in sorted(indexes, key=lambda i: queries[i]["at"]):
            while done < len(events) and events[done]["at"] <= queries[index]["at"]:
                ledger.apply(events[done])
                done += 1
            results[index] = ledger.snapshot()
    return results


if __name__ == "__main__":
    json.dump([report(data) for data in json.load(sys.stdin)], sys.stdout)
