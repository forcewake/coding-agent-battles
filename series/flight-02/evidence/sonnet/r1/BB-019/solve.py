"""Rebuild marketplace payout statements from the processor journal."""

import heapq
import json
import sys
from fractions import Fraction


def round_even(num, den):
    q, r = divmod(num, den)
    if 2 * r > den or (2 * r == den and q % 2):
        q += 1
    return q


def split(total, weights):
    weight_sum = sum(weights.values())
    shares, remainders = {}, {}
    for name, weight in weights.items():
        shares[name], remainders[name] = divmod(total * weight, weight_sum)
    leftover = total - sum(shares.values())
    for name in sorted(shares, key=lambda n: (-remainders[n], n))[:leftover]:
        shares[name] += 1
    return shares


def prefix_counts(shares, total, debit):
    """Count each payee's units among the first `debit` merged units."""
    if debit <= 0:
        return dict.fromkeys(shares, 0)
    if debit >= total:
        return dict(shares)
    # Jump close to the answer: at most debit units lie at or below `start`.
    start = max(0, debit - len(shares))
    counts = {name: (2 * n * start + total) // (2 * total) for name, n in shares.items()}
    heap = [
        (Fraction(2 * counts[name] + 1, 2 * n), name)
        for name, n in shares.items()
        if counts[name] < n
    ]
    heapq.heapify(heap)
    for _ in range(debit - sum(counts.values())):
        _, name = heapq.heappop(heap)
        counts[name] += 1
        if counts[name] < shares[name]:
            heapq.heappush(heap, (Fraction(2 * counts[name] + 1, 2 * shares[name]), name))
    return counts


def snapshot(events, query):
    seen, through = query
    winners = {}
    for position, event in enumerate(events[:seen]):
        current = winners.get(event["id"])
        if current is None or event["rev"] > current[1]["rev"]:
            winners[event["id"]] = (position, event)
    replay = sorted(
        (
            (event["at"], position, event)
            for position, event in winners.values()
            if event["op"] != "void" and event["at"] <= through
        ),
        key=lambda item: item[:2],
    )

    net = {}
    lots = {}  # (order, src) -> outstanding lots in replay order
    rejected = []
    for _, _, event in replay:
        key = (event["order"], event["src"])
        amount = event["amount"]
        if event["op"] == "capture":
            p, q = event["rate"]
            total = round_even(amount * p, q)
            shares = split(total, event["weights"])
            balances = net.setdefault(event["dst"], {})
            for name, units in shares.items():
                balances[name] = balances.get(name, 0) + units
            lots.setdefault(key, []).append(
                {
                    "id": event["id"],
                    "amount": amount,
                    "used": 0,
                    "total": total,
                    "shares": shares,
                    "debited": dict.fromkeys(shares, 0),
                    "balances": balances,
                }
            )
            continue
        outstanding = lots.get(key, [])
        if sum(lot["amount"] - lot["used"] for lot in outstanding) < amount:
            rejected.append(event["id"])
            continue
        while amount:
            lot = outstanding[0]
            used = min(amount, lot["amount"] - lot["used"])
            amount -= used
            lot["used"] += used
            debit = round_even(lot["total"] * lot["used"], lot["amount"])
            counts = prefix_counts(lot["shares"], lot["total"], debit)
            for name, count in counts.items():
                lot["balances"][name] -= count - lot["debited"][name]
            lot["debited"] = counts
            if lot["used"] == lot["amount"]:
                outstanding.pop(0)

    remaining = {
        lot["id"]: lot["amount"] - lot["used"]
        for group in lots.values()
        for lot in group
    }
    return {"net": net, "open": remaining, "rejected": rejected}


def report(data):
    return [snapshot(data["events"], query) for query in data["queries"]]


if __name__ == "__main__":
    json.dump([report(data) for data in json.load(sys.stdin)], sys.stdout)
