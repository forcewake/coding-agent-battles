"""Warehouse stock report for the picking desk."""

import json
import sys
from collections import Counter


def report(data):
    # Keep the first arrival for each (warehouse, id); ignore retries.
    seen = set()
    retained = []
    for ev in data["events"]:
        key = (ev["warehouse"], ev["id"])
        if key in seen:
            continue
        seen.add(key)
        retained.append(ev)

    results = []
    for query in data["queries"]:
        relevant = [ev for ev in retained
                    if ev["warehouse"] == query["warehouse"]
                    and ev["at"] <= query["at"]]
        # Increasing time, ties broken by arrival order (stable sort).
        relevant.sort(key=lambda ev: ev["at"])

        on_hand = Counter()
        held_total = Counter()
        holds = {}
        rejected = []
        for ev in relevant:
            op = ev["op"]
            lines = ev["lines"]
            if op == "receive":
                for sku, qty in lines.items():
                    on_hand[sku] += qty
                continue
            ohold = holds.setdefault(ev["order"], Counter())
            if op == "reserve":
                if any(on_hand[sku] - held_total[sku] < qty
                       for sku, qty in lines.items()):
                    rejected.append(ev["id"])
                    continue
                for sku, qty in lines.items():
                    ohold[sku] += qty
                    held_total[sku] += qty
            else:  # release or ship: the order must hold enough of each line
                if any(ohold[sku] < qty for sku, qty in lines.items()):
                    rejected.append(ev["id"])
                    continue
                for sku, qty in lines.items():
                    ohold[sku] -= qty
                    held_total[sku] -= qty
                    if op == "ship":
                        on_hand[sku] -= qty

        stock = {sku: [on_hand[sku], held_total[sku],
                       on_hand[sku] - held_total[sku]]
                 for sku in on_hand}
        results.append({"stock": stock, "rejected": rejected})
    return results


if __name__ == "__main__":
    json.dump([report(data) for data in json.load(sys.stdin)], sys.stdout)
