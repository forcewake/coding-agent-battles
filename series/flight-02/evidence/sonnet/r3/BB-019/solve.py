"""Rebuild marketplace payout statements from the processor journal."""

import json
import sys


def round_even(numerator, denominator):
    quotient, remainder = divmod(numerator, denominator)
    twice = 2 * remainder
    if twice > denominator or (twice == denominator and quotient % 2):
        quotient += 1
    return quotient


def split(capture):
    """Rounded destination total and each payee's share of it."""
    p, q = capture["rate"]
    total = round_even(capture["amount"] * p, q)
    weights = capture["weights"]
    scale = sum(weights.values())
    shares, fractions = {}, {}
    for name, weight in weights.items():
        shares[name], fractions[name] = divmod(total * weight, scale)
    spare = total - sum(shares.values())
    for name in sorted(weights, key=lambda n: (-fractions[n], n))[:spare]:
        shares[name] += 1
    return total, shares


def before(first, second):
    """Order units (odd numerator, payee units, name) at odd / (2 * units)."""
    left = first[0] * second[1]
    right = second[0] * first[1]
    return left < right or (left == right and first[2] < second[2])


def debited(shares, total, amount):
    """How many of each payee's units are among the first `amount` merged units."""
    if amount >= total:
        return dict(shares)
    # All units up to amount/total form a prefix that is only a few units off.
    counts = {name: (2 * n * amount + total) // (2 * total) for name, n in shares.items()}
    have = sum(counts.values())
    while have < amount:
        best = None
        for name, n in shares.items():
            if counts[name] < n:
                unit = (2 * counts[name] + 1, n, name)
                if best is None or before(unit, best):
                    best = unit
        counts[best[2]] += 1
        have += 1
    while have > amount:
        worst = None
        for name, n in shares.items():
            if counts[name]:
                unit = (2 * counts[name] - 1, n, name)
                if worst is None or before(worst, unit):
                    worst = unit
        counts[worst[2]] -= 1
        have -= 1
    return counts


def snapshot(events, query, splits):
    seen, through = query
    latest = {}
    for position, event in enumerate(events[:seen]):
        held = latest.get(event["id"])
        if held is None or event["rev"] > held[1]["rev"]:
            latest[event["id"]] = (position, event)
    replay = sorted(
        ((event["at"], position, event) for position, event in latest.values()
         if event["op"] != "void" and event["at"] <= through),
        key=lambda item: item[:2],
    )

    net = {}
    lots = {}  # (order, src) -> open lots, oldest first
    rejected = []
    for _, position, event in replay:
        key = (event["order"], event["src"])
        amount = event["amount"]
        if event["op"] == "capture":
            if position not in splits:
                splits[position] = split(event)
            total, shares = splits[position]
            credit = net.setdefault(event["dst"], {})
            for name, units in shares.items():
                credit[name] = credit.get(name, 0) + units
            lots.setdefault(key, []).append({
                "id": event["id"], "amount": amount, "used": 0, "total": total,
                "shares": shares, "taken": dict.fromkeys(shares, 0), "credit": credit,
            })
            continue
        queue = lots.get(key, [])
        if sum(lot["amount"] - lot["used"] for lot in queue) < amount:
            rejected.append(event["id"])
            continue
        while amount:
            lot = queue[0]
            used = min(amount, lot["amount"] - lot["used"])
            amount -= used
            lot["used"] += used
            target = round_even(lot["total"] * lot["used"], lot["amount"])
            taken = debited(lot["shares"], lot["total"], target)
            for name, units in taken.items():
                lot["credit"][name] -= units - lot["taken"][name]
            lot["taken"] = taken
            if lot["used"] == lot["amount"]:
                queue.pop(0)

    remaining = {lot["id"]: lot["amount"] - lot["used"]
                 for queue in lots.values() for lot in queue}
    return {"net": net, "open": remaining, "rejected": rejected}


def report(data):
    splits = {}
    return [snapshot(data["events"], query, splits) for query in data["queries"]]


if __name__ == "__main__":
    json.dump([report(data) for data in json.load(sys.stdin)], sys.stdout)
