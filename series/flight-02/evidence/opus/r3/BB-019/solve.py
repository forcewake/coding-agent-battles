"""Rebuild marketplace payout statements from the processor journal."""

import heapq
import json
import sys
from fractions import Fraction


def round_even(num, den):
    """Round num / den to the nearest integer, exact halves to even."""
    whole, rest = divmod(num, den)
    if 2 * rest > den or (2 * rest == den and whole % 2):
        whole += 1
    return whole


def split(total, weights):
    """Largest-remainder split of total, as a payee-to-units dict."""
    scale = sum(weights.values())
    shares, order = {}, []
    left = total
    for payee, weight in weights.items():
        shares[payee], rest = divmod(total * weight, scale)
        left -= shares[payee]
        order.append((-rest, payee))
    for _, payee in sorted(order)[:left]:
        shares[payee] += 1
    return shares


def first_units(shares, total, count):
    """How many of the first count units in the lot's merged order each payee has."""
    if not count:
        return dict.fromkeys(shares, 0)
    # All units labelled at most count/total form a prefix of the merged order.
    # Its length is within one unit per payee of count, so few steps remain.
    taken = {payee: (2 * n * count + total) // (2 * total) for payee, n in shares.items()}
    gap = count - sum(taken.values())
    if gap > 0:
        heap = [(Fraction(2 * taken[p] + 1, 2 * n), p)
                for p, n in shares.items() if taken[p] < n]
        heapq.heapify(heap)
        for _ in range(gap):
            _, payee = heapq.heappop(heap)
            taken[payee] += 1
            if taken[payee] < shares[payee]:
                label = Fraction(2 * taken[payee] + 1, 2 * shares[payee])
                heapq.heappush(heap, (label, payee))
    for _ in range(-gap):
        payee = max((p for p in shares if taken[p]),
                    key=lambda p: (Fraction(2 * taken[p] - 1, 2 * shares[p]), p))
        taken[payee] -= 1
    return taken


class Report:
    def __init__(self, events):
        self.events = events
        self.credits = {}
        self.balances = {}

    def balance(self, position, consumed):
        """Each payee's remaining credit once a capture has lost consumed units."""
        key = position, consumed
        if key not in self.balances:
            event = self.events[position]
            if position not in self.credits:
                p, q = event["rate"]
                total = round_even(event["amount"] * p, q)
                self.credits[position] = total, split(total, event["weights"])
            total, shares = self.credits[position]
            debits = first_units(shares, total, round_even(total * consumed, event["amount"]))
            self.balances[key] = {p: n - debits[p] for p, n in shares.items()}
        return self.balances[key]

    def replay_order(self, seen, through):
        winners = {}
        for position, event in enumerate(self.events[:seen]):
            best = winners.get(event["id"])
            if best is None or event["rev"] > self.events[best]["rev"]:
                winners[event["id"]] = position
        kept = [i for i in winners.values()
                if self.events[i]["op"] != "void" and self.events[i]["at"] <= through]
        return sorted(kept, key=lambda i: (self.events[i]["at"], i))

    def snapshot(self, seen, through):
        lots = {}       # (order, src) -> capture positions, oldest first
        remaining = {}  # capture position -> outstanding source amount
        rejected = []
        for position in self.replay_order(seen, through):
            event = self.events[position]
            group = lots.setdefault((event["order"], event["src"]), [])
            amount = event["amount"]
            if event["op"] == "capture":
                group.append(position)
                remaining[position] = amount
            elif sum(remaining[lot] for lot in group) < amount:
                rejected.append(event["id"])
            else:
                for lot in group:
                    used = min(amount, remaining[lot])
                    remaining[lot] -= used
                    amount -= used

        # A lot's debits depend only on its cumulative consumption.
        net = {}
        for position, left in remaining.items():
            event = self.events[position]
            totals = net.setdefault(event["dst"], {})
            for payee, units in self.balance(position, event["amount"] - left).items():
                totals[payee] = totals.get(payee, 0) + units
        return {
            "net": net,
            "open": {self.events[i]["id"]: left for i, left in remaining.items() if left},
            "rejected": rejected,
        }


def report(data):
    state = Report(data["events"])
    return [state.snapshot(seen, through) for seen, through in data["queries"]]


if __name__ == "__main__":
    json.dump([report(data) for data in json.load(sys.stdin)], sys.stdout)
