"""Rebuild marketplace payout statements from the processor journal."""

import json
import math
import sys
from collections import defaultdict


def round_even(numerator, denominator):
    quotient, remainder = divmod(numerator, denominator)
    twice = remainder * 2
    if twice > denominator or (twice == denominator and quotient % 2):
        quotient += 1
    return quotient


def allocate(total, weights):
    weight_sum = sum(weights.values())
    allocated = {name: total * weight // weight_sum for name, weight in weights.items()}
    left = total - sum(allocated.values())
    ranking = sorted(weights, key=lambda name: (
        -(total * weights[name] % weight_sum), name))
    for name in ranking[:left]:
        allocated[name] += 1
    return allocated


def make_lot(event, arrival):
    amount = event["amount"]
    p, q = event["rate"]
    total = round_even(amount * p, q)
    credits = allocate(total, event["weights"])
    positive = sorted(name for name, count in credits.items() if count)
    denominator = 1
    for name in positive:
        denominator = math.lcm(denominator, 2 * credits[name])
    return {
        "id": event["id"],
        "arrival": arrival,
        "order": event["order"],
        "src": event["src"],
        "dst": event["dst"],
        "amount": amount,
        "total": total,
        "credits": credits,
        "positive": positive,
        "remaining": amount,
        "consumed": 0,
        "debited": 0,
        "denominator": denominator,
    }


def debited_counts(lot, count):
    result = {name: 0 for name in lot["credits"]}
    if count == 0:
        return result
    if count == lot["total"]:
        return dict(lot["credits"])

    denominator = lot["denominator"]
    credits = lot["credits"]
    positive = lot["positive"]

    def at_or_before(value):
        total = 0
        for name in positive:
            limit = (2 * credits[name] * value) // denominator
            total += min(credits[name], (limit + 1) // 2)
        return total

    low, high = 0, denominator
    while low < high:
        middle = (low + high) // 2
        if at_or_before(middle) >= count:
            high = middle
        else:
            low = middle + 1
    threshold = low

    before = 0
    for name in positive:
        numerator = 2 * credits[name] * threshold
        strict_limit = (numerator + denominator - 1) // denominator
        result[name] = min(credits[name], strict_limit // 2)
        before += result[name]

    ties = count - before
    for name in positive:
        if ties == 0:
            break
        numerator = 2 * credits[name] * threshold
        quotient, remainder = divmod(numerator, denominator)
        if remainder == 0 and quotient % 2 == 1 and quotient <= 2 * credits[name] - 1:
            result[name] += 1
            ties -= 1
    return result


def snapshot(events, query):
    seen, through = query
    winners = {}
    for position, event in enumerate(events[:seen]):
        previous = winners.get(event["id"])
        if previous is None or event["rev"] > previous[0]["rev"]:
            winners[event["id"]] = (event, position)

    replay = sorted(
        ((event, position) for event, position in winners.values()
         if event["op"] != "void" and event["at"] <= through),
        key=lambda item: (item[0]["at"], item[1]),
    )

    net = defaultdict(dict)
    lots = []
    open_lots = {}
    rejected = []

    for event, arrival in replay:
        if event["op"] == "capture":
            lot = make_lot(event, arrival)
            lots.append(lot)
            open_lots[lot["id"]] = lot
            currency = net[event["dst"]]
            for name, amount in lot["credits"].items():
                currency[name] = currency.get(name, 0) + amount
            continue

        amount = event["amount"]
        matching = [lot for lot in lots
                    if lot["remaining"] and lot["order"] == event["order"]
                    and lot["src"] == event["src"]]
        if sum(lot["remaining"] for lot in matching) < amount:
            rejected.append(event["id"])
            continue

        for lot in matching:
            used = min(amount, lot["remaining"])
            lot["remaining"] -= used
            lot["consumed"] += used
            new_debit = round_even(lot["total"] * lot["consumed"], lot["amount"])
            old_counts = debited_counts(lot, lot["debited"])
            new_counts = debited_counts(lot, new_debit)
            for name in lot["credits"]:
                net[lot["dst"]][name] -= new_counts[name] - old_counts[name]
            lot["debited"] = new_debit
            if lot["remaining"] == 0:
                del open_lots[lot["id"]]
            amount -= used
            if amount == 0:
                break

    return {
        "net": dict(net),
        "open": {lot_id: lot["remaining"] for lot_id, lot in open_lots.items()},
        "rejected": rejected,
    }


def report(data):
    return [snapshot(data["events"], query) for query in data["queries"]]


if __name__ == "__main__":
    json.dump([report(data) for data in json.load(sys.stdin)], sys.stdout)
