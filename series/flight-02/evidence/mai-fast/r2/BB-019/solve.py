"""Rebuild marketplace payout statements from the processor journal."""

import json
import sys
from math import gcd


def round_ratio(num, den):
    if num < 0:
        sign = -1
        num = -num
    else:
        sign = 1
    quotient, remainder = divmod(num, den)
    twice = remainder * 2
    if twice > den or (twice == den and quotient % 2 == 1):
        quotient += 1
    return sign * quotient


def lcm(a, b):
    return a // gcd(a, b) * b


def prefix_counts(payees, scale, count):
    """Counts of each payee among the first count merged unit fractions."""
    if count <= 0:
        return {name: 0 for name in payees}

    total = sum(payees.values())
    if count >= total:
        return dict(payees)

    low = 0
    high = scale
    while low < high:
        middle = (low + high) // 2
        cumulative = 0
        for units in payees.values():
            if units:
                numerator = middle * 2 * units
                cumulative += (numerator + scale) // (2 * scale)
                if cumulative >= count:
                    break
        if cumulative >= count:
            high = middle
        else:
            low = middle + 1

    threshold = low
    less = {}
    equal = {}
    less_total = 0

    for name in payees:
        units = payees[name]
        if units == 0:
            less[name] = 0
            equal[name] = 0
            continue

        numerator = threshold * 2 * units
        less_units = (numerator - 1) // scale
        less_units = max(0, less_units)
        less_units = ((less_units + 1) // 2)
        less_units = min(units, less_units)

        leq_units = (numerator + scale) // (2 * scale)
        leq_units = min(units, max(0, leq_units))

        less[name] = less_units
        equal[name] = leq_units - less_units
        less_total += less_units

    remaining = count - less_total
    result = dict(less)

    for name in sorted(payees):
        take = min(equal[name], remaining)
        result[name] += take
        remaining -= take
        if remaining == 0:
            break

    return result


def snapshot(events, query):
    seen, through = query

    latest = {}
    latest_position = {}
    for position, event in enumerate(events[:seen]):
        winner = latest.get(event["id"])
        if (winner is None or event["rev"] > winner["rev"]
                or (event["rev"] == winner["rev"]
                    and position < latest_position[event["id"]])):
            latest[event["id"]] = event
            latest_position[event["id"]] = position

    replay = []
    for event_id, event in latest.items():
        if event["op"] == "void" or event["at"] > through:
            continue
        replay.append((event["at"], latest_position[event_id], event))
    replay.sort(key=lambda item: (item[0], item[1]))

    net = {}
    open_lots = {}
    lots = []
    rejected = []

    def ensure_net(dst, payee):
        net.setdefault(dst, {})
        net[dst].setdefault(payee, 0)

    for at, position, event in replay:
        event_id = event["id"]
        if event["op"] == "capture":
            amount = event["amount"]
            p, q = event["rate"]
            total_credit = round_ratio(amount * p, q)

            weights = event["weights"]
            weight_total = sum(weights.values())
            allocated = {}
            fractional = {}

            for payee, weight in weights.items():
                base = total_credit * weight // weight_total
                allocated[payee] = base
                fractional[payee] = (total_credit * weight) % weight_total

            remaining_units = total_credit - sum(allocated.values())
            for payee in sorted(weights,
                                 key=lambda name: (-fractional[name], name)):
                if remaining_units == 0:
                    break
                allocated[payee] += 1
                remaining_units -= 1

            dst = event["dst"]
            for payee in weights:
                ensure_net(dst, payee)
                net[dst][payee] += allocated[payee]

            scale = 1
            for payee_units in allocated.values():
                if payee_units:
                    scale = lcm(scale, 2 * payee_units)

            lot = {
                "id": event_id,
                "order": event["order"],
                "src": event["src"],
                "amount": amount,
                "consumed": 0,
                "total": total_credit,
                "dst": dst,
                "payees": allocated,
                "scale": scale,
            }
            lots.append(lot)
            open_lots[event_id] = amount

        elif event["op"] == "refund":
            affected = []
            available = 0

            for lot in lots:
                if lot["order"] != event["order"] or lot["src"] != event["src"]:
                    continue
                lot_remaining = lot["amount"] - lot["consumed"]
                if lot_remaining:
                    available += lot_remaining
                    affected.append(lot)

            refund_amount = event["amount"]
            if available < refund_amount:
                rejected.append(event_id)
                continue

            for lot in affected:
                if refund_amount == 0:
                    break

                lot_remaining = lot["amount"] - lot["consumed"]
                consumed_now = min(refund_amount, lot_remaining)
                if consumed_now == 0:
                    continue

                old_consumed = lot["consumed"]
                new_consumed = old_consumed + consumed_now
                lot["consumed"] = new_consumed

                if lot_remaining == consumed_now:
                    open_lots.pop(lot["id"], None)
                else:
                    open_lots[lot["id"]] = lot["amount"] - new_consumed

                old_debit = round_ratio(lot["total"] * old_consumed,
                                        lot["amount"])
                new_debit = round_ratio(lot["total"] * new_consumed,
                                        lot["amount"])

                old_units = prefix_counts(lot["payees"], lot["scale"],
                                          old_debit)
                new_units = prefix_counts(lot["payees"], lot["scale"],
                                          new_debit)

                for payee in lot["payees"]:
                    debit = new_units[payee] - old_units[payee]
                    if debit:
                        net[lot["dst"]][payee] -= debit

                refund_amount -= consumed_now

    return {"net": net, "open": open_lots, "rejected": rejected}


def report(data):
    return [snapshot(data["events"], query) for query in data["queries"]]


if __name__ == "__main__":
    json.dump([report(data) for data in json.load(sys.stdin)], sys.stdout)
