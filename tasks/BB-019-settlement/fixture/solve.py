"""Rebuild marketplace payout statements from the processor journal."""

import json
import sys
from collections import Counter, defaultdict


def post(net, capture, amount):
    p, q = capture["rate"]
    weights = capture["weights"]
    total = sum(weights.values())
    for key, weight in weights.items():
        net[capture["dst"]][key] += round(amount * p / q * weight / total)


def snapshot(events, query):
    seen, through = query
    net = defaultdict(Counter)
    remaining = {}
    rejected = []
    latest = {e["id"]: e for e in events[:seen] if e["at"] <= through}
    for key, event in latest.items():
        if event["op"] == "void":
            continue
        amount = event["amount"]
        if event["op"] == "capture":
            remaining[key] = amount
            post(net, event, amount)
            continue
        for lot in list(remaining):
            capture = latest[lot]
            if capture["order"] != event["order"] or capture["src"] != event["src"]:
                continue
            used = min(amount, remaining[lot])
            post(net, capture, -used)
            remaining[lot] -= used
            if not remaining[lot]:
                del remaining[lot]
            amount -= used
            if not amount:
                break
        if amount:
            rejected.append(key)
    return {"net": net, "open": remaining, "rejected": rejected}


def report(data):
    return [snapshot(data["events"], query) for query in data["queries"]]


if __name__ == "__main__":
    json.dump([report(data) for data in json.load(sys.stdin)], sys.stdout)
