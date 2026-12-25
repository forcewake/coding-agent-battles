"""Rebuild marketplace payout statements from the processor journal."""

import json
import math
import sys
from collections import Counter, defaultdict


def round_even(numerator, denominator):
    whole, remainder = divmod(numerator, denominator)
    twice = remainder * 2
    if twice > denominator or (twice == denominator and whole % 2):
        whole += 1
    return whole


def split_credit(amount, weights):
    total_weight = sum(weights.values())
    base = {}
    remainders = {}
    for payee, weight in weights.items():
        quotient, remainder = divmod(amount * weight, total_weight)
        base[payee] = quotient
        remainders[payee] = remainder
    left = amount - sum(base.values())
    for payee in sorted(weights, key=lambda name: (-remainders[name], name))[:left]:
        base[payee] += 1
    return base


def make_lot(event, arrival):
    source_amount = event["amount"]
    p, q = event["rate"]
    credit = round_even(source_amount * p, q)
    shares = split_credit(credit, event["weights"])
    positive = {name: units for name, units in shares.items() if units}
    scale = 1
    for units in positive.values():
        scale = math.lcm(scale, 2 * units)
    return {
        "id": event["id"],
        "order": event["order"],
        "src": event["src"],
        "dst": event["dst"],
        "source_amount": source_amount,
        "credit": credit,
        "shares": shares,
        "remaining": source_amount,
        "consumed": 0,
        "debited": 0,
        "debit_counts": Counter(),
        "scale": scale,
        "arrival": arrival,
    }


def first_debits(lot, count):
    if not count:
        return Counter()

    scale = lot["scale"]
    positive = {name: units for name, units in lot["shares"].items() if units}

    def at_most(point):
        total = 0
        for units in positive.values():
            step = scale // (2 * units)
            quotient, remainder = divmod(point, step)
            total += min(units, (quotient + (1 if remainder else 0)) // 2)
        return total

    low, high = 0, scale
    while low < high:
        middle = (low + high) // 2
        if at_most(middle) >= count:
            high = middle
        else:
            low = middle + 1

    threshold = low
    result = Counter()
    tied = []
    for name, units in positive.items():
        step = scale // (2 * units)
        quotient, remainder = divmod(threshold, step)
        if remainder:
            result[name] = min(units, (quotient + 1) // 2)
        else:
            result[name] = min(units, quotient // 2)
            if quotient % 2 and quotient // 2 + 1 <= units:
                tied.append(name)
    for name in sorted(tied):
        if sum(result.values()) == count:
            break
        result[name] += 1
    return result


def winner_events(events, seen, through):
    winners = {}
    for arrival, event in enumerate(events[:seen]):
        current = winners.get(event["id"])
        if current is None or event["rev"] > current[1]["rev"]:
            winners[event["id"]] = (arrival, event)
    replay = [(arrival, event) for arrival, event in winners.values()
              if event["op"] != "void" and event["at"] <= through]
    replay.sort(key=lambda item: (item[1]["at"], item[0]))
    return replay


def snapshot(events, query):
    seen, through = query
    net = defaultdict(Counter)
    lots = []
    rejected = []

    for arrival, event in winner_events(events, seen, through):
        if event["op"] == "capture":
            lot = make_lot(event, arrival)
            lots.append(lot)
            for payee, units in lot["shares"].items():
                net[lot["dst"]][payee] += units
            continue

        matching = [lot for lot in lots
                    if lot["remaining"] and lot["order"] == event["order"]
                    and lot["src"] == event["src"]]
        if sum(lot["remaining"] for lot in matching) < event["amount"]:
            rejected.append(event["id"])
            continue

        outstanding = event["amount"]
        for lot in matching:
            used = min(outstanding, lot["remaining"])
            lot["consumed"] += used
            debit_total = round_even(lot["credit"] * lot["consumed"],
                                     lot["source_amount"])
            next_counts = first_debits(lot, debit_total)
            for payee, previous in lot["debit_counts"].items():
                net[lot["dst"]][payee] -= next_counts[payee] - previous
            for payee in next_counts.keys() - lot["debit_counts"].keys():
                net[lot["dst"]][payee] -= next_counts[payee]
            lot["debit_counts"] = next_counts
            lot["debited"] = debit_total
            lot["remaining"] -= used
            outstanding -= used
            if not outstanding:
                break

    return {
        "net": dict(net),
        "open": {lot["id"]: lot["remaining"] for lot in lots if lot["remaining"]},
        "rejected": rejected,
    }


def report(data):
    return [snapshot(data["events"], query) for query in data["queries"]]


if __name__ == "__main__":
    json.dump([report(data) for data in json.load(sys.stdin)], sys.stdout)
