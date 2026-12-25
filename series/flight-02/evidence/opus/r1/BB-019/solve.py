"""Rebuild marketplace payout statements from the processor journal."""

import json
import sys

# Fractions with denominators below 2**120 stay distinct at this precision.
SCALE = 256


def round_ratio(num, den):
    """Round num / den to the nearest integer, exact halves to even."""
    whole, rest = divmod(num, den)
    if 2 * rest > den or (2 * rest == den and whole & 1):
        whole += 1
    return whole


def split(total, weights):
    """Share total by largest remainder, ties by payee name."""
    whole = sum(weights.values())
    shares, order = {}, []
    for name, weight in weights.items():
        shares[name], rest = divmod(total * weight, whole)
        order.append((-rest, name))
    order.sort()
    for _, name in order[:total - sum(shares.values())]:
        shares[name] += 1
    return shares


def debits(shares, total, count):
    """Return how many of the first count merged units belong to each payee."""
    if count == 0:
        return dict.fromkeys(shares, 0)
    if count == total:
        return dict(shares)

    def rank(name, k):
        return ((2 * k - 1) << SCALE) // shares[name], name

    # All units labelled at most count / total form a prefix of the merge
    # whose length is within half a unit per payee of the target.
    taken = {name: (2 * n * count + total) // (2 * total) for name, n in shares.items()}
    excess = sum(taken.values()) - count
    while excess > 0:
        _, name = max(rank(name, k) for name, k in taken.items() if k)
        taken[name] -= 1
        excess -= 1
    while excess < 0:
        _, name = min(rank(name, k + 1) for name, k in taken.items() if k < shares[name])
        taken[name] += 1
        excess += 1
    return taken


def snapshot(events, query):
    seen, through = query
    latest = {}
    for position, event in enumerate(events[:seen]):
        old = latest.get(event["id"])
        if old is None or event["rev"] > old[1]["rev"]:
            latest[event["id"]] = (position, event)
    replay = sorted(
        (event["at"], position, event) for position, event in latest.values()
        if event["op"] != "void" and event["at"] <= through
    )

    captures, remaining, lots, rejected = [], {}, {}, []
    for _, _, event in replay:
        group = lots.setdefault((event["order"], event["src"]), [])
        amount = event["amount"]
        if event["op"] == "capture":
            captures.append(event)
            remaining[event["id"]] = amount
            group.append(event["id"])
            continue
        if sum(remaining[lot] for lot in group) < amount:
            rejected.append(event["id"])
            continue
        for lot in group:
            used = min(amount, remaining[lot])
            remaining[lot] -= used
            amount -= used
            if not amount:
                break

    # Cumulative debits depend only on each lot's cumulative consumption.
    net = {}
    for event in captures:
        amount = event["amount"]
        p, q = event["rate"]
        total = round_ratio(amount * p, q)
        shares = split(total, event["weights"])
        used = amount - remaining[event["id"]]
        gone = debits(shares, total, round_ratio(total * used, amount))
        balances = net.setdefault(event["dst"], {})
        for name, share in shares.items():
            balances[name] = balances.get(name, 0) + share - gone[name]
    return {
        "net": net,
        "open": {lot: left for lot, left in remaining.items() if left},
        "rejected": rejected,
    }


def report(data):
    return [snapshot(data["events"], query) for query in data["queries"]]


if __name__ == "__main__":
    json.dump([report(data) for data in json.load(sys.stdin)], sys.stdout)
