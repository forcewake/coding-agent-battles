"""Replay settlement journals using exact integer amounts."""
import json
import sys
from collections import defaultdict, deque
from fractions import Fraction


def rounded(n, d):
    q, r = divmod(n, d)
    return q + (2 * r > d or (2 * r == d and q % 2 == 1))


def allocate(total, weights):
    denominator = sum(weights.values())
    shares = {k: total * w // denominator for k, w in weights.items()}
    ranked = sorted(weights, key=lambda k: (-(total * weights[k] % denominator), k))
    for k in ranked[:total - sum(shares.values())]:
        shares[k] += 1
    return shares


def debits(shares, total, target):
    if not total:
        return shares
    # Count midpoints at or below target/total. The discrepancy is at
    # most half a unit per payee. Adjust the boundary in exact tie order.
    used = {k: (2 * n * target + total) // (2 * total) for k, n in shares.items()}
    delta = target - sum(used.values())
    for _ in range(abs(delta)):
        if delta > 0:
            _, k = min((Fraction(2 * used[k] + 1, n), k)
                       for k, n in shares.items() if used[k] < n)
            used[k] += 1
        else:
            _, k = max((Fraction(2 * used[k] - 1, n), k)
                       for k, n in shares.items() if used[k])
            used[k] -= 1
    return used


def snapshot(events, query):
    seen, through = query
    winners = {}
    for i, event in enumerate(events[:seen]):
        key = event["id"]
        if key not in winners or event["rev"] > winners[key][1]["rev"]:
            winners[key] = (i, event)
    groups = defaultdict(deque)
    available = defaultdict(int)
    lots = {}
    remaining = {}
    rejected = []
    for _, e in sorted(winners.values(), key=lambda pair: (pair[1]["at"], pair[0])):
        if e["at"] > through or e["op"] == "void":
            continue
        key = e["id"]
        group = (e["order"], e["src"])
        amount = e["amount"]
        if e["op"] == "capture":
            groups[group].append(key)
            lots[key] = e
            remaining[key] = amount
            available[group] += amount
        elif available[group] < amount:
            rejected.append(key)
        else:
            available[group] -= amount
            while amount:
                lot = groups[group][0]
                take = min(remaining[lot], amount)
                remaining[lot] -= take
                amount -= take
                if not remaining[lot]:
                    groups[group].popleft()
    net = defaultdict(dict)
    for k, e in lots.items():
        p, q = e["rate"]
        total = rounded(e["amount"] * p, q)
        shares = allocate(total, e["weights"])
        target = rounded(total * (e["amount"] - remaining[k]), e["amount"])
        used = debits(shares, total, target)
        balances = net[e["dst"]]
        for name, n in shares.items():
            balances[name] = balances.get(name, 0) + n - used[name]
    return {"net": net, "open": {k: n for k, n in remaining.items() if n},
            "rejected": rejected}


def report(data):
    return [snapshot(data["events"], query) for query in data["queries"]]


if __name__ == "__main__":
    json.dump([report(data) for data in json.load(sys.stdin)], sys.stdout)
