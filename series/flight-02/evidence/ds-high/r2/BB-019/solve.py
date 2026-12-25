"""Reconstruct exact marketplace settlement statements from journal entries."""

import json
import sys
from collections import defaultdict, deque


def round_half_even(num, den):
    q, r = divmod(num, den)
    twice = r * 2
    if twice < den:
        return q
    if twice > den:
        return q + 1
    return q if (q & 1) == 0 else q + 1


def prefix_debit_counts(names, credits, want):
    """Counts per payee among the first 'want' units in merged fraction order."""
    count = len(credits)
    result = [0] * count
    total_units = sum(credits)
    if want <= 0 or total_units == 0:
        return result
    if want >= total_units:
        return list(credits)

    current_total = 0
    for i, n in enumerate(credits):
        if n == 0:
            continue
        # Units with fraction <= want / total_units.
        m = (2 * n * want) // total_units
        c = (m + 1) // 2
        if c > n:
            c = n
        result[i] = c
        current_total += c

    # The starting prefix is within ceil(P/2) units of the target rank.
    while current_total > want:
        best = -1
        for i, n in enumerate(credits):
            c = result[i]
            if c <= 0:
                continue
            if best < 0:
                best = i
                continue
            b = best
            cb = result[b]
            nb = credits[b]
            # Compare (2c-1)/(2n) with (2cb-1)/(2nb).
            left = (2 * c - 1) * nb
            right = (2 * cb - 1) * n
            if left > right or (left == right and names[i] > names[b]):
                best = i
        result[best] -= 1
        current_total -= 1

    while current_total < want:
        best = -1
        for i, n in enumerate(credits):
            c = result[i]
            if c >= n:
                continue
            k = c + 1
            if best < 0:
                best = i
                continue
            b = best
            kb = result[b] + 1
            nb = credits[b]
            # Compare (2k-1)/(2n) with (2kb-1)/(2nb).
            left = (2 * k - 1) * nb
            right = (2 * kb - 1) * n
            if left < right or (left == right and names[i] < names[b]):
                best = i
        result[best] += 1
        current_total += 1

    return result


def make_snapshot(events, query):
    seen, through = query
    winners = {}
    for pos, event in enumerate(events[:seen]):
        ident = event["id"]
        previous = winners.get(ident)
        if previous is None or event["rev"] > previous[0]["rev"]:
            winners[ident] = (event, pos)

    active = []
    for event, pos in winners.values():
        if event["op"] == "void" or event["at"] > through:
            continue
        active.append((event, pos))
    active.sort(key=lambda item: (item[0]["at"], item[1]))

    net = {}
    lot_queues = defaultdict(deque)
    open_lots = {}
    rejected = []

    for event, _pos in active:
        if event["op"] == "capture":
            amount = event["amount"]
            p, q = event["rate"]
            total_credit = round_half_even(amount * p, q)
            weights = event["weights"]
            total_weight = sum(weights.values())
            names = list(weights.keys())
            credits = []
            remainders = []
            assigned = 0
            for name in names:
                weight = weights[name]
                numer = total_credit * weight
                floor = numer // total_weight
                credits.append(floor)
                remainders.append((numer % total_weight, name))
                assigned += floor
            leftover = total_credit - assigned
            if leftover:
                order = sorted(range(len(names)),
                               key=lambda i: (-remainders[i][0], names[i]))
                for idx in order[:leftover]:
                    credits[idx] += 1

            dst = event["dst"]
            if dst not in net:
                net[dst] = {}
            for name, credit in zip(names, credits):
                net[dst][name] = net[dst].get(name, 0) + credit

            lot = {
                "id": event["id"],
                "order": event["order"],
                "src": event["src"],
                "dst": dst,
                "original": amount,
                "remaining": amount,
                "credit": total_credit,
                "names": names,
                "credits": credits,
                "debits": [0] * len(names),
                "debited": 0,
            }
            key = (event["order"], event["src"])
            lot_queues[key].append(lot)
            open_lots[event["id"]] = lot

        elif event["op"] == "refund":
            key = (event["order"], event["src"])
            queue = lot_queues.get(key)
            amount = event["amount"]
            available = 0
            if queue:
                for lot in queue:
                    available += lot["remaining"]
            if available < amount:
                rejected.append(event["id"])
                continue

            left = amount
            while left > 0:
                lot = queue[0]
                used = left if left < lot["remaining"] else lot["remaining"]
                lot["remaining"] -= used
                left -= used

                consumed = lot["original"] - lot["remaining"]
                cumulative = round_half_even(lot["credit"] * consumed,
                                             lot["original"])
                if cumulative > lot["debited"]:
                    new_counts = prefix_debit_counts(
                        lot["names"], lot["credits"], cumulative
                    )
                    currency_net = net[lot["dst"]]
                    old_counts = lot["debits"]
                    for i, name in enumerate(lot["names"]):
                        delta = new_counts[i] - old_counts[i]
                        if delta:
                            currency_net[name] -= delta
                    lot["debits"] = new_counts
                    lot["debited"] = cumulative

                if lot["remaining"] == 0:
                    queue.popleft()
                    del open_lots[lot["id"]]

    open_map = {lot_id: lot["remaining"]
                for lot_id, lot in open_lots.items()
                if lot["remaining"] > 0}
    return {"net": net, "open": open_map, "rejected": rejected}


def report(data):
    events = data["events"]
    return [make_snapshot(events, query) for query in data["queries"]]


def main():
    reports = json.load(sys.stdin)
    json.dump([report(data) for data in reports], sys.stdout)


if __name__ == "__main__":
    main()
