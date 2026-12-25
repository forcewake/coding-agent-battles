"""Rebuild marketplace payout statements from the processor journal."""

import json
import sys
from collections import Counter, defaultdict, deque
from fractions import Fraction


def rounded(n, d):
    whole, rem = divmod(n, d)
    return whole + (2 * rem > d or (2 * rem == d and whole % 2 == 1))


def split(capture):
    p, q = capture["rate"]
    total = rounded(capture["amount"] * p, q)
    weights = capture["weights"]
    divisor = sum(weights.values())
    credits, remainders = {}, {}
    for name, weight in weights.items():
        credits[name], remainders[name] = divmod(total * weight, divisor)
    priority = sorted(weights, key=lambda name: (-remainders[name], name))
    for name in priority[:total - sum(credits.values())]:
        credits[name] += 1
    return credits


def prefix(credits, target):
    total = sum(credits.values())
    if target == total:
        return credits
    # Count labels <= target/total. The aggregate error is at most
    # half the number of payees, so only a few boundary labels need fixing.
    counts = {s: (2 * n * target + total) // (2 * total)
              for s, n in credits.items()}
    difference = target - sum(counts.values())
    for _ in range(abs(difference)):
        if difference > 0:
            _, name = min((Fraction(2 * counts[s] + 1, n), s)
                          for s, n in credits.items() if counts[s] < n)
            counts[name] += 1
        else:
            _, name = max((Fraction(2 * counts[s] - 1, n), s)
                          for s, n in credits.items() if counts[s])
            counts[name] -= 1
    return counts


def snapshot(events, query):
    seen, through = query
    latest = {}
    for pos, event in enumerate(events[:seen]):
        key = event["id"]
        if key not in latest or event["rev"] > latest[key][1]["rev"]:
            latest[key] = (pos, event)
    queue = defaultdict(deque)
    available = Counter()
    captures = {}
    remaining = {}
    rejected = []
    for _, event in sorted(latest.values(), key=lambda pair: (pair[1]["at"], pair[0])):
        if event["op"] == "void" or event["at"] > through:
            continue
        key = event["id"]
        group = (event["order"], event["src"])
        amount = event["amount"]
        if event["op"] == "capture":
            captures[key] = event
            remaining[key] = amount
            queue[group].append(key)
            available[group] += amount
        elif amount > available[group]:
            rejected.append(key)
        else:
            available[group] -= amount
            while amount:
                lot = queue[group][0]
                used = min(amount, remaining[lot])
                amount -= used
                remaining[lot] -= used
                if remaining[lot] == 0:
                    queue[group].popleft()
                    del remaining[lot]

    # Only final cumulative consumption affects the statement.
    net = defaultdict(Counter)
    for key, event in captures.items():
        credits = split(event)
        amount = event["amount"]
        used = amount - remaining.get(key, 0)
        debits = prefix(credits, rounded(sum(credits.values()) * used, amount))
        for name, units in credits.items():
            net[event["dst"]][name] += units - debits[name]
    return {"net": net, "open": remaining, "rejected": rejected}


def report(data):
    return [snapshot(data["events"], query) for query in data["queries"]]


if __name__ == "__main__":
    json.dump([report(data) for data in json.load(sys.stdin)], sys.stdout)
