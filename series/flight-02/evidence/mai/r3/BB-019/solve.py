"""Rebuild marketplace payout statements from the processor journal."""

import json
import math
import sys


def round_even(numerator, denominator):
    whole, remainder = divmod(numerator, denominator)
    twice = remainder * 2
    if twice > denominator or (twice == denominator and whole % 2):
        whole += 1
    return whole


def split_credit(total, weights):
    weight_total = sum(weights.values())
    allocations = {name: total * weight // weight_total for name, weight in weights.items()}
    remainder = total - sum(allocations.values())
    ranked = sorted(weights, key=lambda name: (-((total * weights[name]) % weight_total), name))
    for name in ranked[:remainder]:
        allocations[name] += 1
    return allocations


def counts_le(payee, x, scale):
    n = payee[1]
    return min(n, max(0, (2 * n * x + scale) // (2 * scale)))


def counts_strict(payee, x, scale):
    n = payee[1]
    return min(n, max(0, (2 * n * x + 3 * scale - 1) // (2 * scale) - 1))


def cumulative_debits(payees, target, scale):
    if target == 0:
        return {name: 0 for name, _ in payees}
    lo, hi = 0, scale
    while lo < hi:
        middle = (lo + hi) // 2
        ranked = sum(counts_le(payee, middle, scale) for payee in payees)
        if ranked >= target:
            hi = middle
        else:
            lo = middle + 1
    cutoff = lo
    result = {name: counts_strict((name, n), cutoff, scale) for name, n in payees}
    left = target - sum(result.values())
    for name, n in payees:
        if left == 0:
            break
        at_cutoff = counts_le((name, n), cutoff, scale) - counts_strict((name, n), cutoff, scale)
        if at_cutoff:
            result[name] += 1
            left -= 1
    return result


class Lot:
    def __init__(self, capture):
        self.capture = capture
        self.remaining = capture["amount"]
        self.amount = capture["amount"]
        self.total_credit = round_even(self.amount * capture["rate"][0], capture["rate"][1])
        self.credits = split_credit(self.total_credit, capture["weights"])
        self.payees = sorted((name, units) for name, units in self.credits.items() if units)
        self.scale = 1
        for _, units in self.payees:
            self.scale = math.lcm(self.scale, 2 * units)
        self.debited = {name: 0 for name in self.credits}
        self.consumed = 0

    def consume(self, amount):
        self.remaining -= amount
        self.consumed += amount
        total_debit = round_even(self.total_credit * self.consumed, self.amount)
        target = cumulative_debits(self.payees, total_debit, self.scale)
        delta = {name: target[name] - self.debited[name] for name in self.credits if name in target}
        self.debited.update(target)
        return delta


def snapshot(events, query):
    seen, through = query
    winners = {}
    for position, event in enumerate(events[:seen]):
        current = winners.get(event["id"])
        if current is None or event["rev"] > current[1]["rev"]:
            winners[event["id"]] = (position, event)

    replay = [(position, event) for position, event in winners.values()
              if event["op"] != "void" and event["at"] <= through]
    replay.sort(key=lambda item: (item[1]["at"], item[0]))

    net = {}
    lots = []
    rejected = []
    for _, event in replay:
        if event["op"] == "capture":
            lot = Lot(event)
            lots.append(lot)
            currency = net.setdefault(event["dst"], {})
            for payee, units in lot.credits.items():
                currency[payee] = currency.get(payee, 0) + units
            continue

        matching = [lot for lot in lots
                    if lot.remaining and
                    lot.capture["order"] == event["order"] and
                    lot.capture["src"] == event["src"]]
        if sum(lot.remaining for lot in matching) < event["amount"]:
            rejected.append(event["id"])
            continue
        amount = event["amount"]
        for lot in matching:
            used = min(amount, lot.remaining)
            delta = lot.consume(used)
            currency = net[lot.capture["dst"]]
            for payee, units in delta.items():
                currency[payee] -= units
            amount -= used
            if not amount:
                break

    return {
        "net": net,
        "open": {lot.capture["id"]: lot.remaining for lot in lots if lot.remaining},
        "rejected": rejected,
    }


def report(data):
    return [snapshot(data["events"], query) for query in data["queries"]]


if __name__ == "__main__":
    json.dump([report(data) for data in json.load(sys.stdin)], sys.stdout)
