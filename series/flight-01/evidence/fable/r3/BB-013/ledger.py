"""Warehouse stock report for the picking desk."""

import json
import sys


class Replay:
    """Stock of one warehouse while its retained events are replayed."""

    def __init__(self):
        self.on_hand = {}   # product -> units in the warehouse
        self.held = {}      # product -> units held across all orders
        self.holds = {}     # (order, product) -> units held by that order
        self.rejected = []

    def apply(self, event):
        op, lines = event["op"], event["lines"]
        if op == "receive":
            for sku, qty in lines.items():
                self.on_hand[sku] = self.on_hand.get(sku, 0) + qty
            return

        # Check every line before touching anything, so a failure leaves no trace.
        order = event["order"]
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
        if not accepted:
            self.rejected.append(event["id"])
            return

        sign = 1 if op == "reserve" else -1
        for sku, qty in lines.items():
            self.holds[order, sku] = self.holds.get((order, sku), 0) + sign * qty
            self.held[sku] = self.held.get(sku, 0) + sign * qty
            if op == "ship":
                self.on_hand[sku] -= qty

    def snapshot(self):
        stock = {}
        for sku, units in self.on_hand.items():
            held = self.held.get(sku, 0)
            stock[sku] = [units, held, units - held]
        return {"stock": stock, "rejected": list(self.rejected)}


def report(data):
    # Only the first arrival of each (warehouse, id) counts, whatever its time or outcome.
    seen = set()
    retained = {}
    for event in data["events"]:
        key = (event["warehouse"], event["id"])
        if key in seen:
            continue
        seen.add(key)
        retained.setdefault(event["warehouse"], []).append(event)
    for events in retained.values():
        events.sort(key=lambda event: event["at"])  # stable, so ties keep arrival order

    queries = data["queries"]
    by_warehouse = {}
    for index, query in enumerate(queries):
        by_warehouse.setdefault(query["warehouse"], []).append(index)

    # Answer each warehouse's queries in time order with a single replay.
    results = [None] * len(queries)
    for warehouse, indexes in by_warehouse.items():
        indexes.sort(key=lambda index: queries[index]["at"])
        events = retained.get(warehouse, [])
        replay, done = Replay(), 0
        for index in indexes:
            until = queries[index]["at"]
            while done < len(events) and events[done]["at"] <= until:
                replay.apply(events[done])
                done += 1
            results[index] = replay.snapshot()
    return results


if __name__ == "__main__":
    json.dump([report(data) for data in json.load(sys.stdin)], sys.stdout)
