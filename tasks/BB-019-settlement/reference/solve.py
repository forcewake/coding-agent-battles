"""Rebuild marketplace payout statements from the processor journal."""

import json
import sys
from collections import Counter, defaultdict, deque
from fractions import Fraction


def split(total, weights):
    denominator = sum(weights.values())
    shares = {key: divmod(total * w, denominator) for key, w in weights.items()}
    parts = {key: value[0] for key, value in shares.items()}
    ranked = sorted(shares, key=lambda key: (-shares[key][1], key))
    for key in ranked[:total - sum(parts.values())]:
        parts[key] += 1
    return parts


def prefix(count, total, credits):
    if count == 0:
        return dict.fromkeys(credits, 0)
    # Start with all midpoints <= count/total. The discrepancy is at
    # most half a unit per payee. Adjust the boundary one unit at a time.
    taken = {k: (2 * n * count + total) // (2 * total) for k, n in credits.items()}
    delta = count - sum(taken.values())
    for _ in range(max(0, delta)):
        _, key = min((Fraction(2 * taken[k] + 1, 2 * n), k)
                     for k, n in credits.items() if taken[k] < n)
        taken[key] += 1
    for _ in range(max(0, -delta)):
        _, key = max((Fraction(2 * taken[k] - 1, 2 * n), k)
                     for k, n in credits.items() if taken[k] > 0)
        taken[key] -= 1
    return taken


class Lot:
    def __init__(self, event):
        self.id = event["id"]
        self.dst = event["dst"]
        self.amount = self.left = event["amount"]
        p, q = event["rate"]
        self.total = round(Fraction(self.amount * p, q))
        self.credits = split(self.total, event["weights"])

    def outstanding(self):
        debit = round(Fraction(self.total * (self.amount - self.left), self.amount))
        taken = prefix(debit, self.total, self.credits)
        return {key: n - taken[key] for key, n in self.credits.items()}


def replay(events, seen, through):
    winners = {}
    for i, event in enumerate(events[:seen]):
        key = event["id"]
        if key not in winners or event["rev"] > winners[key][2]["rev"]:
            winners[key] = (event["at"], i, event)
    for at, _, event in sorted(winners.values()):
        if at <= through and event["op"] != "void":
            yield event


def snapshot(events, query):
    lots, rejected = [], []
    queues = defaultdict(deque)
    available = Counter()
    for event in replay(events, *query):
        key = event["order"], event["src"]
        amount = event["amount"]
        if event["op"] == "capture":
            lot = Lot(event)
            lots.append(lot)
            queues[key].append(lot)
            available[key] += amount
        elif amount > available[key]:
            rejected.append(event["id"])
        else:
            available[key] -= amount
            while amount:
                lot = queues[key][0]
                used = min(amount, lot.left)
                lot.left -= used
                amount -= used
                if not lot.left:
                    queues[key].popleft()

    # Nothing tests a payee balance during replay, so apply cumulative
    # debits once at the statement boundary, including for exhausted lots.
    net = defaultdict(Counter)
    for lot in lots:
        net[lot.dst].update(lot.outstanding())
    remaining = {lot.id: lot.left for lot in lots if lot.left}
    return {"net": net, "open": remaining, "rejected": rejected}


def report(data):
    return [snapshot(data["events"], query) for query in data["queries"]]


if __name__ == "__main__":
    json.dump([report(data) for data in json.load(sys.stdin)], sys.stdout)
