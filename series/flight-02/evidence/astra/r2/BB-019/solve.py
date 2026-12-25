"""Rebuild marketplace payout statements from the processor journal."""

import json
import sys
from collections import Counter, defaultdict, deque
from fractions import Fraction


def rounded(numerator, denominator):
    whole, rem = divmod(numerator, denominator)
    return whole + (2 * rem > denominator or
                    (2 * rem == denominator and whole % 2 == 1))


def allocate(total, weights):
    denominator = sum(weights.values())
    shares = {}
    order = []
    for name, weight in weights.items():
        shares[name], rem = divmod(total * weight, denominator)
        order.append((-rem, name))
    for _, name in sorted(order)[:total - sum(shares.values())]:
        shares[name] += 1
    return shares


def debits(shares, total, target):
    if not target:
        return dict.fromkeys(shares, 0)
    # Count all labels <= target / total. Each count differs from the
    # proportional quota by at most 1/2, so at most 8 corrections remain.
    counts = {name: (2 * n * target + total) // (2 * total)
              for name, n in shares.items()}
    difference = target - sum(counts.values())
    while difference > 0:
        _, name = min((Fraction(2 * counts[k] + 1, 2 * n), k)
                      for k, n in shares.items() if counts[k] < n)
        counts[name] += 1
        difference -= 1
    while difference < 0:
        _, name = max((Fraction(2 * counts[k] - 1, 2 * n), k)
                      for k, n in shares.items() if counts[k])
        counts[name] -= 1
        difference += 1
    return counts


def snapshot(events, query):
    seen, through = query
    winners = {}
    for pos, event in enumerate(events[:seen]):
        key = event["id"]
        if key not in winners or event["rev"] > winners[key][1]["rev"]:
            winners[key] = (pos, event)
    timeline = sorted((e["at"], pos, e) for pos, e in winners.values()
                      if e["op"] != "void" and e["at"] <= through)

    queues = defaultdict(deque)
    available = Counter()
    captures = []
    remaining = {}
    rejected = []
    for _, _, event in timeline:
        key = event["id"]
        group = (event["order"], event["src"])
        amount = event["amount"]
        if event["op"] == "capture":
            captures.append(event)
            queues[group].append(key)
            remaining[key] = amount
            available[group] += amount
        elif amount > available[group]:
            rejected.append(key)
        else:
            available[group] -= amount
            queue = queues[group]
            while amount:
                lot = queue[0]
                used = min(amount, remaining[lot])
                amount -= used
                remaining[lot] -= used
                if remaining[lot] == 0:
                    queue.popleft()
                    del remaining[lot]

    # Only source balances determine refund acceptance. Incremental debits
    # telescope to the final prefix of each lot's original allocation.
    net = defaultdict(Counter)
    for capture in captures:
        amount = capture["amount"]
        used = amount - remaining.get(capture["id"], 0)
        p, q = capture["rate"]
        total = rounded(amount * p, q)
        shares = allocate(total, capture["weights"])
        spent = debits(shares, total, rounded(total * used, amount))
        for name, credit in shares.items():
            net[capture["dst"]][name] += credit - spent[name]
    return {"net": net, "open": remaining, "rejected": rejected}


def report(data):
    return [snapshot(data["events"], query) for query in data["queries"]]


if __name__ == "__main__":
    json.dump([report(data) for data in json.load(sys.stdin)], sys.stdout)
