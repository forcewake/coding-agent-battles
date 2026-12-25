"""Rebuild marketplace payout statements from the processor journal."""

import json
import math
import sys
from collections import Counter, defaultdict


def round_ratio_even(numerator, denominator):
    """Round numerator / denominator to an integer, ties to even."""
    quotient, remainder = divmod(numerator, denominator)
    twice = remainder * 2
    if twice > denominator:
        return quotient + 1
    if twice < denominator:
        return quotient
    if quotient % 2:
        return quotient + 1
    return quotient


def split_capture(capture):
    amount = capture["amount"]
    p, q = capture["rate"]
    total = round_ratio_even(amount * p, q)
    weights = capture["weights"]
    weight_total = sum(weights.values())

    credits = {}
    remainders = {}
    handed_out = 0
    for payee, weight in weights.items():
        product = total * weight
        credits[payee], remainders[payee] = divmod(product, weight_total)
        handed_out += credits[payee]

    remaining = total - handed_out
    ranking = sorted(weights, key=lambda payee: (-remainders[payee], payee))
    for payee in ranking[:remaining]:
        credits[payee] += 1
    return total, credits


def debit_prefix(total, credit_counts, count):
    """Return the payee counts among the first count merged units."""
    if count <= 0:
        return {}
    if count >= total:
        return dict(credit_counts)

    scale = 1
    for numerator in credit_counts.values():
        scale = math.lcm(scale, numerator)

    def count_at_or_below(m):
        result = 0
        for numerator in credit_counts.values():
            z = m * numerator
            result += (z + scale) // (2 * scale)
        return result

    low = 0
    high = 2 * scale
    while low < high:
        middle = (low + high) // 2
        if count_at_or_below(middle) >= count:
            high = middle
        else:
            low = middle + 1
    threshold = low

    below = 0
    at_threshold = {}
    for payee in sorted(credit_counts):
        numerator = credit_counts[payee]
        z = threshold * numerator
        below_count = (z + scale - 1) // (2 * scale)
        at_or_below_count = (z + scale) // (2 * scale)
        below += below_count
        exact = at_or_below_count - below_count
        if exact:
            at_threshold[payee] = exact

    remaining = count - below
    debits = {}
    if remaining > 0:
        for payee in sorted(at_threshold):
            take = min(remaining, at_threshold[payee])
            if take:
                debits[payee] = take
                remaining -= take
            if remaining == 0:
                break

    for payee in sorted(credit_counts):
        numerator = credit_counts[payee]
        z = threshold * numerator
        below_count = (z + scale - 1) // (2 * scale)
        if below_count:
            debits[payee] = debits.get(payee, 0) + below_count
    return debits


def snapshot(events, query):
    seen, through = query

    latest = {}
    for position, event in enumerate(events[:seen]):
        event_id = event["id"]
        current = latest.get(event_id)
        if current is None or event["rev"] > current[0]:
            latest[event_id] = (event["rev"], position, event)

    replay = []
    for revision, position, event in latest.values():
        if event["op"] != "void" and event["at"] <= through:
            replay.append((event["at"], position, event))
    replay.sort(key=lambda item: (item[0], item[1]))

    net = defaultdict(Counter)
    lots = {}
    capture_order = []
    rejected = []

    for at, position, event in replay:
        event_id = event["id"]
        op = event["op"]

        if op == "capture":
            total, credits = split_capture(event)
            for payee, credit in credits.items():
                net[event["dst"]][payee] += credit

            lots[event_id] = {
                "event": event,
                "source_amount": event["amount"],
                "remaining": event["amount"],
                "total": total,
                "credits": credits,
                "consumed": 0,
            }
            capture_order.append(event_id)

        elif op == "refund":
            needed = event["amount"]
            matching = []
            available = 0
            for capture_id in capture_order:
                lot = lots.get(capture_id)
                if lot is None:
                    continue
                capture = lot["event"]
                if capture["order"] == event["order"] and capture["src"] == event["src"]:
                    matching.append(capture_id)
                    available += lot["remaining"]

            if available < needed:
                rejected.append(event_id)
                continue

            remaining_refund = needed
            for capture_id in matching:
                if remaining_refund == 0:
                    break
                lot = lots[capture_id]
                used = min(remaining_refund, lot["remaining"])
                if used == 0:
                    continue

                old_consumed = lot["consumed"]
                new_consumed = old_consumed + used
                source_amount = lot["source_amount"]
                total = lot["total"]

                old_debit = round_ratio_even(total * old_consumed, source_amount)
                new_debit = round_ratio_even(total * new_consumed, source_amount)

                old_units = debit_prefix(total, lot["credits"], old_debit)
                new_units = debit_prefix(total, lot["credits"], new_debit)
                for payee, new_count in new_units.items():
                    difference = new_count - old_units.get(payee, 0)
                    if difference:
                        net[lot["event"]["dst"]][payee] -= difference

                lot["consumed"] = new_consumed
                lot["remaining"] -= used
                remaining_refund -= used
                if lot["remaining"] == 0:
                    lots.pop(capture_id, None)

    open_lots = {}
    for capture_id in capture_order:
        lot = lots.get(capture_id)
        if lot is not None:
            open_lots[capture_id] = lot["remaining"]

    plain_net = {}
    for currency, payees in net.items():
        plain_net[currency] = dict(payees)

    return {"net": plain_net, "open": open_lots, "rejected": rejected}


def report(data):
    return [snapshot(data["events"], query) for query in data["queries"]]


if __name__ == "__main__":
    json.dump([report(data) for data in json.load(sys.stdin)], sys.stdout)
