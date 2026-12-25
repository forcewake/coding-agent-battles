"""Reconcile marketplace settlements without iterating over monetary units."""

import json
import sys


def round_half_even(num, den):
    sign = -1 if num < 0 else 1
    num = abs(num)
    q, r = divmod(num, den)
    twice = 2 * r
    if twice > den or (twice == den and (q & 1)):
        q += 1
    return sign * q


def unit_less(names, ns, i, ki, j, kj):
    left = (2 * ki - 1) * ns[j]
    right = (2 * kj - 1) * ns[i]
    if left != right:
        return left < right
    return names[i] < names[j]


def unit_greater(names, ns, i, ki, j, kj):
    left = (2 * ki - 1) * ns[j]
    right = (2 * kj - 1) * ns[i]
    if left != right:
        return left > right
    return names[i] > names[j]


def cumulative_debits(names, ns, total, d):
    """Per-payee counts among the first d units in merged fraction order."""
    k = len(ns)
    if d <= 0 or total <= 0:
        return [0] * k
    if d >= total:
        return list(ns)

    counts = [(2 * ns[i] * d + total) // (2 * total) for i in range(k)]
    current = sum(counts)

    while current < d:
        best = None
        for i in range(k):
            kk = counts[i] + 1
            if kk > ns[i]:
                continue
            if best is None or unit_less(names, ns, i, kk, best, counts[best] + 1):
                best = i
        counts[best] += 1
        current += 1

    while current > d:
        best = None
        for i in range(k):
            kk = counts[i]
            if kk <= 0:
                continue
            if best is None or unit_greater(names, ns, i, kk, best, counts[best]):
                best = i
        counts[best] -= 1
        current -= 1

    return counts


def split_credit(total, weights):
    payees = list(weights.keys())
    wsum = sum(weights.values())
    alloc = []
    remainders = []
    used = 0
    for name in payees:
        w = weights[name]
        prod = total * w
        q, r = divmod(prod, wsum)
        alloc.append(q)
        used += q
        remainders.append((r, name))
    left = total - used
    if left:
        order = sorted(range(len(payees)), key=lambda i: (-remainders[i][0], payees[i]))
        for idx in order[:left]:
            alloc[idx] += 1
    return payees, alloc


def snapshot(events, query):
    seen, through = query
    winners = {}
    for pos, event in enumerate(events[:seen]):
        cur = winners.get(event["id"])
        if cur is None or event["rev"] > cur[0]:
            winners[event["id"]] = (event["rev"], pos, event)

    replay = []
    for rev, pos, event in winners.values():
        if event["op"] == "void" or event["at"] > through:
            continue
        replay.append((event["at"], pos, event))
    replay.sort(key=lambda item: (item[0], item[1]))

    net = {}
    lots = []
    rejected = []

    for _at, _pos, event in replay:
        if event["op"] == "capture":
            amount = event["amount"]
            p, q = event["rate"]
            total = round_half_even(amount * p, q)
            names, alloc = split_credit(total, event["weights"])
            dst = event["dst"]
            bucket = net.setdefault(dst, {})
            for name, units in zip(names, alloc):
                bucket[name] = bucket.get(name, 0) + units
            lots.append(
                {
                    "id": event["id"],
                    "order": event["order"],
                    "src": event["src"],
                    "amount": amount,
                    "rem": amount,
                    "dst": dst,
                    "total": total,
                    "names": names,
                    "orig": alloc,
                    "counts": [0] * len(names),
                    "consumed": 0,
                }
            )
        else:
            order = event["order"]
            src = event["src"]
            amount = event["amount"]
            matching = [
                lot
                for lot in lots
                if lot["order"] == order and lot["src"] == src and lot["rem"] > 0
            ]
            available = sum(lot["rem"] for lot in matching)
            if available < amount:
                rejected.append(event["id"])
                continue

            need = amount
            for lot in matching:
                if need <= 0:
                    break
                take = lot["rem"] if lot["rem"] < need else need
                lot["rem"] -= take
                lot["consumed"] += take
                need -= take

                new_d = round_half_even(lot["total"] * lot["consumed"], lot["amount"])
                new_counts = cumulative_debits(
                    lot["names"], lot["orig"], lot["total"], new_d
                )
                bucket = net[lot["dst"]]
                for i, name in enumerate(lot["names"]):
                    diff = new_counts[i] - lot["counts"][i]
                    if diff:
                        bucket[name] -= diff
                lot["counts"] = new_counts

    open_map = {
        lot["id"]: lot["rem"] for lot in lots if lot["rem"] > 0
    }
    return {"net": net, "open": open_map, "rejected": rejected}


def report(data):
    return [snapshot(data["events"], query) for query in data["queries"]]


if __name__ == "__main__":
    json.dump([report(data) for data in json.load(sys.stdin)], sys.stdout)
