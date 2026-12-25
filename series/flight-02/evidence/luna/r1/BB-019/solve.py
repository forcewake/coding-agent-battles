"""Rebuild marketplace payout statements from the processor journal."""

import json
import sys
from collections import defaultdict
from math import gcd


def round_ratio(n, d):
    q, r = divmod(n, d)
    if 2 * r > d or (2 * r == d and q % 2):
        q += 1
    return q


def split_total(total, weights):
    names = sorted(weights)
    weight_sum = sum(weights.values())
    shares, remainders = {}, []
    assigned = 0
    for name in names:
        q, r = divmod(total * weights[name], weight_sum)
        shares[name] = q
        assigned += q
        remainders.append((r, name))
    for _, name in sorted(remainders, key=lambda x: (-x[0], x[1]))[:total - assigned]:
        shares[name] += 1
    return shares


def unit_counts_leq(value, scale, credits):
    result = {}
    for name, n in credits.items():
        if n:
            t = value * (2 * n) // scale
            result[name] = min(n, max(0, (t + 1) // 2))
        else:
            result[name] = 0
    return result


def cumulative_debits(credits, amount):
    if amount <= 0:
        return {name: 0 for name in credits}
    total = sum(credits.values())
    if amount >= total:
        return dict(credits)
    scale = 1
    for n in credits.values():
        if n:
            den = 2 * n
            scale = scale // gcd(scale, den) * den
    lo, hi = 0, scale
    while lo < hi:
        mid = (lo + hi) // 2
        if sum(unit_counts_leq(mid, scale, credits).values()) >= amount:
            hi = mid
        else:
            lo = mid + 1
    before = unit_counts_leq(lo - 1, scale, credits)
    after = unit_counts_leq(lo, scale, credits)
    need = amount - sum(before.values())
    for name in sorted(credits):
        if after[name] > before[name] and need:
            before[name] += 1
            need -= 1
    return before


def snapshot(events, query):
    seen, through = query
    winners = {}
    for position, event in enumerate(events[:seen]):
        old = winners.get(event["id"])
        if old is None or event["rev"] > old[0]:
            winners[event["id"]] = (event["rev"], position, event)
    replay = sorted(((event["at"], position, event)
                     for _, position, event in winners.values()
                     if event["op"] != "void" and event["at"] <= through),
                    key=lambda item: (item[0], item[1]))
    net, lots, open_amounts, rejected = defaultdict(dict), [], {}, []
    for _, _, event in replay:
        if event["op"] == "capture":
            source_amount = event["amount"]
            p, q = event["rate"]
            total = round_ratio(source_amount * p, q)
            credits = split_total(total, event["weights"])
            currency = event["dst"]
            for name, value in credits.items():
                net[currency].setdefault(name, 0)
                net[currency][name] += value
            lot = {"id": event["id"], "order": event["order"], "src": event["src"],
                   "amount": source_amount, "remaining": source_amount,
                   "credits": credits, "consumed": 0, "currency": currency}
            lots.append(lot)
            open_amounts[lot["id"]] = source_amount
            continue
        candidates = [lot for lot in lots if lot["remaining"] and
                      lot["order"] == event["order"] and lot["src"] == event["src"]]
        if sum(lot["remaining"] for lot in candidates) < event["amount"]:
            rejected.append(event["id"])
            continue
        left = event["amount"]
        for lot in candidates:
            used = min(left, lot["remaining"])
            total_credit = sum(lot["credits"].values())
            old_debit = round_ratio(total_credit * lot["consumed"], lot["amount"])
            lot["consumed"] += used
            new_debit = round_ratio(total_credit * lot["consumed"], lot["amount"])
            old_split = cumulative_debits(lot["credits"], old_debit)
            new_split = cumulative_debits(lot["credits"], new_debit)
            for name in lot["credits"]:
                net[lot["currency"]][name] -= new_split[name] - old_split[name]
            lot["remaining"] -= used
            if lot["remaining"]:
                open_amounts[lot["id"]] = lot["remaining"]
            else:
                open_amounts.pop(lot["id"], None)
            left -= used
            if not left:
                break
    return {"net": {currency: payees for currency, payees in net.items()},
            "open": open_amounts, "rejected": rejected}


def report(data):
    return [snapshot(data["events"], query) for query in data["queries"]]


if __name__ == "__main__":
    json.dump([report(data) for data in json.load(sys.stdin)], sys.stdout)
