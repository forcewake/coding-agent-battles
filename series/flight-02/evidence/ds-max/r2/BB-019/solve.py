"""Reconstruct marketplace payout statements from the journal."""

import json
import sys


def round_half_even(num, den):
    q, r = divmod(num, den)
    r2 = r * 2
    if r2 < den:
        return q
    if r2 > den:
        return q + 1
    return q if (q & 1) == 0 else q + 1


def split_credit(total, weights, names):
    total_weight = sum(weights[name] for name in names)
    credits = []
    remainders = []
    assigned = 0
    for name in names:
        base, rem = divmod(total * weights[name], total_weight)
        credits.append(base)
        remainders.append(rem)
        assigned += base
    leftover = total - assigned
    if leftover:
        order = sorted(range(len(names)), key=lambda i: (-remainders[i], names[i]))
        for pos in range(leftover):
            credits[order[pos]] += 1
    return credits


def distribution_for_d(counts_original, total, d):
    if d <= 0:
        return [0] * len(counts_original)
    if d >= total:
        return list(counts_original)

    m = len(counts_original)
    counts = [0] * m
    for i in range(m):
        n = counts_original[i]
        if n <= 0:
            continue
        # Number of k in [1, n] with (2k-1)/(2n) < d/total.
        numerator = 2 * n * d
        limit = (numerator - 1) // total
        max_odd = 2 * n - 1
        if limit > max_odd:
            limit = max_odd
        if limit >= 1:
            counts[i] = (limit + 1) // 2

    current = sum(counts)
    if current < d:
        # The estimate is within a few units; advance by exact merged order.
        for _ in range(d - current):
            best_i = -1
            best_num = 0
            best_den = 1
            for i in range(m):
                n = counts_original[i]
                k = counts[i] + 1
                if k > n:
                    continue
                num = 2 * k - 1
                den = 2 * n
                if best_i < 0:
                    best_i, best_num, best_den = i, num, den
                else:
                    left = num * best_den
                    right = best_num * den
                    if left < right or (left == right and i < best_i):
                        best_i, best_num, best_den = i, num, den
            counts[best_i] += 1
    elif current > d:
        # Remove the largest units from the prefix to get the first d units.
        for _ in range(current - d):
            best_i = -1
            best_num = 0
            best_den = 1
            for i in range(m):
                n = counts_original[i]
                k = counts[i]
                if k <= 0:
                    continue
                num = 2 * k - 1
                den = 2 * n
                if best_i < 0:
                    best_i, best_num, best_den = i, num, den
                else:
                    left = num * best_den
                    right = best_num * den
                    if left > right or (left == right and i > best_i):
                        best_i, best_num, best_den = i, num, den
            counts[best_i] -= 1
    return counts


def snapshot(events, query):
    seen, through = query
    winners = {}
    for pos, event in enumerate(events[:seen]):
        current = winners.get(event["id"])
        if current is None or event["rev"] > current[0]["rev"]:
            winners[event["id"]] = (event, pos)

    ordered = []
    for event, pos in winners.values():
        if event["op"] == "void" or event["at"] > through:
            continue
        ordered.append((event["at"], pos, event))
    ordered.sort(key=lambda item: (item[0], item[1]))

    net = {}
    lots = []
    lots_by_key = {}
    rejected = []

    def apply_debit(lot, used):
        old_d = lot["d"]
        lot["remaining"] -= used
        if lot["remaining"] == 0:
            new_d = lot["total"]
        else:
            consumed = lot["amount"] - lot["remaining"]
            new_d = round_half_even(lot["total"] * consumed, lot["amount"])
        if new_d == old_d:
            return
        if new_d <= 0:
            new_counts = [0] * len(lot["names"])
        elif new_d >= lot["total"]:
            new_counts = list(lot["credits"])
        else:
            new_counts = distribution_for_d(lot["credits"], lot["total"], new_d)
        old_counts = lot["debited"]
        currency_net = net[lot["dst"]]
        names = lot["names"]
        for i, name in enumerate(names):
            delta = new_counts[i] - old_counts[i]
            if delta:
                currency_net[name] -= delta
        lot["debited"] = new_counts
        lot["d"] = new_d

    for _, _, event in ordered:
        if event["op"] == "capture":
            amount = event["amount"]
            rate_p, rate_q = event["rate"]
            total = round_half_even(amount * rate_p, rate_q)
            weights = event["weights"]
            names = sorted(weights.keys())
            credits = split_credit(total, weights, names)
            dst = event["dst"]
            if dst not in net:
                net[dst] = {}
            currency_net = net[dst]
            for name, credit in zip(names, credits):
                currency_net[name] = currency_net.get(name, 0) + credit
            lot = {
                "id": event["id"],
                "order": event["order"],
                "src": event["src"],
                "amount": amount,
                "remaining": amount,
                "total": total,
                "dst": dst,
                "names": names,
                "credits": credits,
                "debited": [0] * len(names),
                "d": 0,
            }
            lots.append(lot)
            key = (event["order"], event["src"])
            lots_by_key.setdefault(key, []).append(lot)
        elif event["op"] == "refund":
            key = (event["order"], event["src"])
            matching = lots_by_key.get(key, ())
            available = sum(lot["remaining"] for lot in matching)
            amount = event["amount"]
            if available < amount:
                rejected.append(event["id"])
                continue
            need = amount
            for lot in matching:
                if need == 0:
                    break
                if lot["remaining"] == 0:
                    continue
                used = need if need < lot["remaining"] else lot["remaining"]
                apply_debit(lot, used)
                need -= used

    open_map = {}
    for lot in lots:
        if lot["remaining"] > 0:
            open_map[lot["id"]] = lot["remaining"]

    net_out = {}
    for currency in sorted(net):
        payees = net[currency]
        net_out[currency] = {name: payees[name] for name in sorted(payees)}

    return {
        "net": net_out,
        "open": {key: open_map[key] for key in sorted(open_map)},
        "rejected": rejected,
    }


def report(data):
    events = data["events"]
    return [snapshot(events, query) for query in data["queries"]]


def main():
    data = json.load(sys.stdin)
    json.dump([report(item) for item in data], sys.stdout)


if __name__ == "__main__":
    main()
