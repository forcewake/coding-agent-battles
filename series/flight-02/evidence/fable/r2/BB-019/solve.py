"""Rebuild marketplace payout statements from the processor journal."""

import json
import sys

SCALE = 256  # bits of precision, enough to order any two distinct unit fractions


def round_even(num, den):
    """num / den rounded to the nearest integer, exact halves to even."""
    whole, rest = divmod(num, den)
    if 2 * rest > den or (2 * rest == den and whole & 1):
        whole += 1
    return whole


def split(total, weights):
    """Payee names in ASCII order and the units each one is credited."""
    names = sorted(weights)
    weight_sum = sum(weights.values())
    units = []
    order = []
    for i, name in enumerate(names):
        whole, rest = divmod(total * weights[name], weight_sum)
        units.append(whole)
        order.append((-rest, i))
    order.sort()
    for _, i in order[:total - sum(units)]:
        units[i] += 1
    return names, units


def reached(units, total, debit):
    """Per payee, how many of its units are among the first `debit` units.

    Payee i owns the fractions (2k-1)/(2n_i).  The debit-th unit sits within
    m/total of debit/total, where m is the number of payees, so only the few
    units inside that window need to be ordered explicitly.
    """
    if debit <= 0:
        return [0] * len(units)
    if debit >= total:
        return list(units)
    payees = sum(1 for n in units if n)
    low, high = debit - payees, debit + payees
    counts = []
    window = []
    for i, n in enumerate(units):
        if not n:
            counts.append(0)
            continue
        below = min((2 * n * low + total) // (2 * total), n) if low > 0 else 0
        upto = min((2 * n * high + total) // (2 * total), n)
        counts.append(below)
        for k in range(below + 1, upto + 1):
            window.append((((2 * k - 1) << SCALE) // (2 * n), i))
    window.sort()
    for _, i in window[:debit - sum(counts)]:
        counts[i] += 1
    return counts


def snapshot(events, query, cache):
    seen, through = query
    # Highest revision per id, first arrival at that revision.
    winner = {}
    for pos in range(seen):
        event = events[pos]
        held = winner.get(event["id"])
        if held is None or event["rev"] > held[0]:
            winner[event["id"]] = (event["rev"], pos)
    replay = sorted((events[pos]["at"], pos) for _, pos in winner.values()
                    if events[pos]["op"] != "void" and events[pos]["at"] <= through)

    net = {}
    lots = {}      # (order, src) -> [lots in replay order, index of first open lot, source left]
    opened = []
    rejected = []
    for _, pos in replay:
        event = events[pos]
        key = (event["order"], event["src"])
        amount = event["amount"]
        if event["op"] == "capture":
            info = cache.get(pos)
            if info is None:
                p, q = event["rate"]
                total = round_even(amount * p, q)
                names, units = split(total, event["weights"])
                info = cache[pos] = (total, names, units)
            total, names, units = info
            book = net.setdefault(event["dst"], {})
            for name, n in zip(names, units):
                book[name] = book.get(name, 0) + n
            lot = {"id": event["id"], "pos": pos, "amount": amount, "left": amount,
                   "book": book, "debited": [0] * len(units)}
            group = lots.setdefault(key, [[], 0, 0])
            group[0].append(lot)
            group[2] += amount
            opened.append(lot)
            continue
        group = lots.get(key)
        if group is None or group[2] < amount:
            rejected.append(event["id"])
            continue
        group[2] -= amount
        while amount:
            lot = group[0][group[1]]
            used = min(amount, lot["left"])
            amount -= used
            lot["left"] -= used
            if not lot["left"]:
                group[1] += 1
            total, names, units = cache[lot["pos"]]
            debit = round_even(total * (lot["amount"] - lot["left"]), lot["amount"])
            tag = (lot["pos"], debit)
            now = cache.get(tag)
            if now is None:
                now = cache[tag] = reached(units, total, debit)
            book, before = lot["book"], lot["debited"]
            for name, new, old in zip(names, now, before):
                if new != old:
                    book[name] -= new - old
            lot["debited"] = now
    return {
        "net": net,
        "open": {lot["id"]: lot["left"] for lot in opened if lot["left"]},
        "rejected": rejected,
    }


def report(data):
    cache = {}
    return [snapshot(data["events"], query, cache) for query in data["queries"]]


if __name__ == "__main__":
    json.dump([report(data) for data in json.load(sys.stdin)], sys.stdout)
