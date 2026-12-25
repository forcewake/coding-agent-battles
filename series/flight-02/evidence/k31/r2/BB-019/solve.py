"""Rebuild marketplace payout statements from the processor journal."""

from functools import cmp_to_key
import json
import sys


def rounded(numerator, denominator):
    whole, remainder = divmod(numerator, denominator)
    twice = remainder * 2
    if twice > denominator or (twice == denominator and whole & 1):
        whole += 1
    return whole


def compare_units(a, b):
    # A unit is (fraction numerator, fraction denominator, payee, index).
    left = a[0] * b[1]
    right = b[0] * a[1]
    if left != right:
        return -1 if left < right else 1
    if a[2] != b[2]:
        return -1 if a[2] < b[2] else 1
    return (a[3] > b[3]) - (a[3] < b[3])


def around(n, numerator, denominator):
    """Counts of a payee's units below a fraction and exactly at it."""
    scaled = 2 * n * numerator
    below = (scaled - 1) // denominator
    at_most = scaled // denominator
    less = min(n, (below + 1) // 2)
    inclusive = min(n, (at_most + 1) // 2)
    return less, inclusive - less


def unit_counts(lot, amount):
    """Return each payee's count among the first amount merged units."""
    if amount == 0:
        return {payee: 0 for payee in lot["credits"]}
    credits = lot["credits"]
    payees = list(credits)
    m = len(payees)
    total = lot["credit"]
    candidates = []

    # At fraction amount/total, each payee contributes within one unit of
    # its proportional share. Thus the wanted order statistic is at most m
    # places away, and only a small neighborhood of each arithmetic sequence
    # needs to be inspected.
    for payee in payees:
        n = credits[payee]
        if not n:
            continue
        scaled = 2 * n * amount
        at_most = min(n, (scaled // total + 1) // 2)
        lo = max(1, at_most - m - 1)
        hi = min(n, at_most + m + 1)
        for k in range(lo, hi + 1):
            candidates.append((2 * k - 1, 2 * n, payee, k))
    candidates.sort(key=cmp_to_key(compare_units))

    chosen_unit = None
    for unit in candidates:
        numerator, denominator, chosen, _ = unit
        before = 0
        for payee in payees:
            n = credits[payee]
            if not n:
                continue
            less, equal = around(n, numerator, denominator)
            before += less + (equal if payee < chosen else 0)
        if before == amount - 1:
            chosen_unit = unit
            break
    numerator, denominator, chosen, _ = chosen_unit

    result = {}
    for payee in payees:
        n = credits[payee]
        if not n:
            result[payee] = 0
            continue
        less, equal = around(n, numerator, denominator)
        result[payee] = less + (equal if payee <= chosen else 0)
    return result


def post_capture(net, lots, event):
    amount = event["amount"]
    p, q = event["rate"]
    credit = rounded(amount * p, q)
    weights = event["weights"]
    weight_total = sum(weights.values())
    shares = {}
    remainders = {}
    for payee, weight in weights.items():
        product = credit * weight
        shares[payee], remainders[payee] = divmod(product, weight_total)
    left = credit - sum(shares.values())
    order = sorted(weights, key=lambda payee: (-remainders[payee], payee))
    for payee in order[:left]:
        shares[payee] += 1

    currency = net.setdefault(event["dst"], {})
    for payee in weights:
        currency.setdefault(payee, 0)
        currency[payee] += shares[payee]
    lots[event["id"]] = {
        "id": event["id"], "order": event["order"], "src": event["src"],
        "dst": event["dst"], "amount": amount, "remaining": amount,
        "credit": credit, "credits": shares, "used": 0,
        "debited": {payee: 0 for payee in weights},
    }


def post_refund(net, lots, event):
    matching = [lot for lot in lots.values()
                if lot["remaining"] and lot["order"] == event["order"]
                and lot["src"] == event["src"]]
    if event["amount"] > sum(lot["remaining"] for lot in matching):
        return False

    amount = event["amount"]
    for lot in matching:
        used = min(amount, lot["remaining"])
        if not used:
            continue
        lot["remaining"] -= used
        lot["used"] += used
        debit = rounded(lot["credit"] * lot["used"], lot["amount"])
        selected = unit_counts(lot, debit)
        balances = net[lot["dst"]]
        for payee, count in selected.items():
            delta = count - lot["debited"][payee]
            balances[payee] -= delta
            lot["debited"][payee] = count
        amount -= used
        if not amount:
            break
    return True


def snapshot(events, query):
    seen, through = query
    winners = {}
    for position, event in enumerate(events[:seen]):
        old = winners.get(event["id"])
        if old is None or event["rev"] > old[1]["rev"]:
            winners[event["id"]] = (position, event)
    replay = sorted(
        (record for record in winners.values()
         if record[1]["op"] != "void" and record[1]["at"] <= through),
        key=lambda record: (record[1]["at"], record[0]),
    )

    net = {}
    lots = {}
    rejected = []
    for _, event in replay:
        if event["op"] == "capture":
            post_capture(net, lots, event)
        elif not post_refund(net, lots, event):
            rejected.append(event["id"])
    return {
        "net": net,
        "open": {key: lot["remaining"] for key, lot in lots.items() if lot["remaining"]},
        "rejected": rejected,
    }


def report(data):
    return [snapshot(data["events"], query) for query in data["queries"]]


if __name__ == "__main__":
    json.dump([report(data) for data in json.load(sys.stdin)], sys.stdout)
