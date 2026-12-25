"""Warehouse stock report for the picking desk."""

import json
import sys
from collections import defaultdict


class Ledger:
    """Stock of one warehouse while its events are replayed in order."""

    def __init__(self):
        self.on_hand = {}   # sku -> units in the building, for every sku received
        self.held = {}      # sku -> units held across all orders
        self.holds = {}     # (order, sku) -> units held by that order
        self.rejected = []

    def apply(self, event):
        op, lines = event["op"], event["lines"]
        if op == "receive":
            for sku, qty in lines.items():
                self.on_hand[sku] = self.on_hand.get(sku, 0) + qty
            return

        order = event.get("order")
        if op == "reserve":
            accepted = all(
                self.on_hand.get(sku, 0) - self.held.get(sku, 0) >= qty
                for sku, qty in lines.items()
            )
        elif op in ("release", "ship"):
            accepted = all(
                self.holds.get((order, sku), 0) >= qty for sku, qty in lines.items()
            )
        else:
            accepted = False

        # Validate every line before touching stock, so a failure consumes nothing.
        if not accepted:
            self.rejected.append(event["id"])
            return

        sign = 1 if op == "reserve" else -1
        for sku, qty in lines.items():
            self.holds[(order, sku)] = self.holds.get((order, sku), 0) + sign * qty
            self.held[sku] = self.held.get(sku, 0) + sign * qty
            if op == "ship":
                self.on_hand[sku] -= qty

    def snapshot(self):
        stock = {}
        for sku, units in self.on_hand.items():
            held = self.held.get(sku, 0)
            stock[sku] = [units, held, units - held]
        return {"stock": stock, "rejected": list(self.rejected)}


def retained(events):
    """Group the first arrival of each (warehouse, id) by warehouse, in replay order."""
    seen = set()
    groups = defaultdict(list)
    for event in events:
        key = (event["warehouse"], event["id"])
        if key in seen:
            continue
        seen.add(key)
        groups[event["warehouse"]].append(event)
    for group in groups.values():
        group.sort(key=lambda event: event["at"])  # stable, so ties keep arrival order
    return groups


def report(data):
    groups = retained(data["events"])
    queries = data["queries"]
    results = [None] * len(queries)

    positions = defaultdict(list)
    for position, query in enumerate(queries):
        positions[query["warehouse"]].append(position)

    # Answer each warehouse's queries in time order with a single replay.
    for warehouse, wanted in positions.items():
        events = groups.get(warehouse, [])
        wanted.sort(key=lambda position: queries[position]["at"])
        ledger, done = Ledger(), 0
        for position in wanted:
            through = queries[position]["at"]
            while done < len(events) and events[done]["at"] <= through:
                ledger.apply(events[done])
                done += 1
            results[position] = ledger.snapshot()
    return results


if __name__ == "__main__":
    json.dump([report(data) for data in json.load(sys.stdin)], sys.stdout)
