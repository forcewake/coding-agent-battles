"""Rebuild marketplace payout statements from the processor journal."""

import json
import sys


def round_ratio(numerator, denominator):
    """Nearest integer to a ratio, with exact halves going to the even one."""
    whole, rest = divmod(numerator, denominator)
    if 2 * rest > denominator or (2 * rest == denominator and whole % 2):
        whole += 1
    return whole


def split(total, weights):
    """Largest-remainder split of total units, ties by payee name."""
    parts = sum(weights.values())
    credit, order = {}, []
    for payee, weight in weights.items():
        credit[payee], rest = divmod(total * weight, parts)
        order.append((-rest, payee))
    order.sort()
    for _, payee in order[:total - sum(credit.values())]:
        credit[payee] += 1
    return credit


def debits(credit, total, count):
    """Units per payee among the first `count` of the lot's merged units.

    Unit k of n sits at (2k - 1) / 2n. All units at or before count / total
    form a prefix of the merged order whose size misses count by at most half
    a unit per payee, so a few single steps correct it.
    """
    payees = sorted(payee for payee, units in credit.items() if units)
    if not count:
        return dict.fromkeys(payees, 0)
    taken = {payee: (2 * credit[payee] * count + total) // (2 * total) for payee in payees}
    excess = sum(taken.values()) - count
    while excess > 0:
        # Drop the last unit taken. Later names come last among equals.
        last = None
        for payee in payees:
            if taken[payee]:
                place, size = 2 * taken[payee] - 1, credit[payee]
                if last is None or place * last[1] >= last[0] * size:
                    last = place, size, payee
        taken[last[2]] -= 1
        excess -= 1
    while excess < 0:
        # Take the next unit. Earlier names come first among equals.
        first = None
        for payee in payees:
            if taken[payee] < credit[payee]:
                place, size = 2 * taken[payee] + 1, credit[payee]
                if first is None or place * first[1] < first[0] * size:
                    first = place, size, payee
        taken[first[2]] += 1
        excess += 1
    return taken


class Lot:
    def __init__(self, event):
        self.id = event["id"]
        self.amount = self.left = event["amount"]
        self.currency = event["dst"]
        p, q = event["rate"]
        self.total = round_ratio(self.amount * p, q)
        self.credit = split(self.total, event["weights"])
        self.debited = {}

    def consume(self, amount, balances):
        self.left -= amount
        count = round_ratio(self.total * (self.amount - self.left), self.amount)
        debited = debits(self.credit, self.total, count)
        for payee, units in debited.items():
            balances[payee] -= units - self.debited.get(payee, 0)
        self.debited = debited


def winners(events):
    """Highest revision per id, first arrival at it, in replay order."""
    latest = {}
    for position, event in enumerate(events):
        held = latest.get(event["id"])
        if held is None or event["rev"] > held[1]["rev"]:
            latest[event["id"]] = position, event
    ranked = sorted(latest.values(), key=lambda item: (item[1]["at"], item[0]))
    return [event for _, event in ranked]


def snapshot(events, query):
    seen, through = query
    net, rejected = {}, []
    lots, captures = {}, []
    for event in winners(events[:seen]):
        if event["op"] == "void" or event["at"] > through:
            continue
        key = event["order"], event["src"]
        if event["op"] == "capture":
            lot = Lot(event)
            balances = net.setdefault(lot.currency, {})
            for payee, units in lot.credit.items():
                balances[payee] = balances.get(payee, 0) + units
            lots.setdefault(key, []).append(lot)
            captures.append(lot)
            continue
        amount = event["amount"]
        available = [lot for lot in lots.get(key, ()) if lot.left]
        if sum(lot.left for lot in available) < amount:
            rejected.append(event["id"])
            continue
        for lot in available:
            used = min(amount, lot.left)
            lot.consume(used, net[lot.currency])
            amount -= used
            if not amount:
                break
    return {
        "net": net,
        "open": {lot.id: lot.left for lot in captures if lot.left},
        "rejected": rejected,
    }


def report(data):
    return [snapshot(data["events"], query) for query in data["queries"]]


if __name__ == "__main__":
    json.dump([report(data) for data in json.load(sys.stdin)], sys.stdout)
