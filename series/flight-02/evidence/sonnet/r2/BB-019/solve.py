"""Rebuild marketplace payout statements from the processor journal."""

import json
import sys
from fractions import Fraction


def round_even(numerator, denominator):
    quotient, remainder = divmod(numerator, denominator)
    if 2 * remainder > denominator or (2 * remainder == denominator and quotient & 1):
        quotient += 1
    return quotient


def split(total, weights):
    """Largest remainder apportionment, ties by ascending payee name."""
    scale = sum(weights.values())
    shares = {name: total * weight // scale for name, weight in weights.items()}
    order = sorted(weights, key=lambda name: (-(total * weights[name] % scale), name))
    for name in order[:total - sum(shares.values())]:
        shares[name] += 1
    return shares


def debited(shares, total, count):
    """Units per payee among the first `count` of the merged unit order.

    Taking every unit with fraction <= count/total is a prefix of that order and
    is off by at most half a unit per payee, so only a few steps remain.
    """
    if not count:
        return dict.fromkeys(shares, 0)
    taken = {name: (2 * count * units + total) // (2 * total)
             for name, units in shares.items()}
    excess = sum(taken.values()) - count
    while excess > 0:
        last = max((name for name in shares if taken[name]),
                   key=lambda name: (Fraction(2 * taken[name] - 1, 2 * shares[name]), name))
        taken[last] -= 1
        excess -= 1
    while excess < 0:
        following = min((name for name in shares if taken[name] < shares[name]),
                        key=lambda name: (Fraction(2 * taken[name] + 1, 2 * shares[name]), name))
        taken[following] += 1
        excess += 1
    return taken


def winners(events, through):
    best = {}
    for position, event in enumerate(events):
        current = best.get(event["id"])
        if current is None or event["rev"] > current[1]["rev"]:
            best[event["id"]] = position, event
    kept = [(event["at"], position, event) for position, event in best.values()
            if event["op"] != "void" and event["at"] <= through]
    return [event for _, _, event in sorted(kept, key=lambda item: item[:2])]


def snapshot(events, query):
    seen, through = query
    net = {}
    lots = {}
    pools = {}
    rejected = []
    for event in winners(events[:seen], through):
        amount = event["amount"]
        pool = pools.setdefault((event["order"], event["src"]), [])
        if event["op"] == "capture":
            p, q = event["rate"]
            total = round_even(amount * p, q)
            shares = split(total, event["weights"])
            balances = net.setdefault(event["dst"], {})
            for name, units in shares.items():
                balances[name] = balances.get(name, 0) + units
            lot = {
                "id": event["id"], "amount": amount, "left": amount,
                "total": total, "shares": shares, "balances": balances,
                "taken": dict.fromkeys(shares, 0),
            }
            lots[event["id"]] = lot
            pool.append(lot)
            continue
        if amount > sum(lot["left"] for lot in pool):
            rejected.append(event["id"])
            continue
        for lot in pool:
            used = min(amount, lot["left"])
            if not used:
                continue
            lot["left"] -= used
            amount -= used
            consumed = lot["amount"] - lot["left"]
            count = round_even(lot["total"] * consumed, lot["amount"])
            taken = debited(lot["shares"], lot["total"], count)
            for name, units in taken.items():
                lot["balances"][name] -= units - lot["taken"][name]
            lot["taken"] = taken
            if not amount:
                break
    open_lots = {key: lot["left"] for key, lot in lots.items() if lot["left"]}
    return {"net": net, "open": open_lots, "rejected": rejected}


def report(data):
    return [snapshot(data["events"], query) for query in data["queries"]]


if __name__ == "__main__":
    json.dump([report(data) for data in json.load(sys.stdin)], sys.stdout)
