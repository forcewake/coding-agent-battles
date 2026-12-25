"""Rebuild marketplace payout statements from the processor journal."""

import json
import sys
from collections import defaultdict, deque


def round_half_even(num, den):
    q, r = divmod(num, den)
    twice = r << 1
    if twice > den or (twice == den and (q & 1)):
        q += 1
    return q


def cumulative_debits(credits, total_units, debit_units):
    """Counts, per payee (sorted by name), of the first debit_units units."""
    size = len(credits)
    if debit_units <= 0 or total_units <= 0:
        return [0] * size
    if debit_units >= total_units:
        return credits.copy()

    nz_idx = []
    nz = []
    for idx, n in enumerate(credits):
        if n > 0:
            nz_idx.append(idx)
            nz.append(n)
    if not nz:
        return [0] * size
    if len(nz) == 1:
        result = [0] * size
        result[nz_idx[0]] = debit_units
        return result

    max_n = max(nz)
    shift = (2 * max_n * max_n).bit_length()
    den = 1 << shift
    two_n = [n << 1 for n in nz]
    p = len(nz)
    total = total_units
    D = debit_units

    lo = ((2 * D - p) * den) // (2 * total) - 4
    if lo < 0:
        lo = 0
    hi_num = (2 * D + p) * den
    hi_den = 2 * total
    hi = (hi_num + hi_den - 1) // hi_den + 4
    if hi > den:
        hi = den

    while hi - lo > 1:
        mid = (lo + hi) >> 1
        s = 0
        for tn in two_n:
            s += (((tn * mid) >> shift) + 1) >> 1
        if s >= D:
            hi = mid
        else:
            lo = mid

    result = [0] * size
    sum_lt = 0
    equal = []
    for k, idx in enumerate(nz_idx):
        tn = two_n[k]
        le = (((tn * hi) >> shift) + 1) >> 1
        lt = (((tn * lo) >> shift) + 1) >> 1
        result[idx] = lt
        sum_lt += lt
        if le > lt:
            equal.append((idx, le - lt))

    need = D - sum_lt
    for idx, eq in equal:
        if need <= 0:
            break
        add = eq if eq < need else need
        result[idx] += add
        need -= add
    return result


def replay(events, through):
    # events entries are (event, arrival_position)
    net = {}
    lots = {}
    open_by_key = defaultdict(deque)
    available_by_key = defaultdict(int)
    rejected = []

    for event, _pos in events:
        op = event["op"]
        if op == "void" or event["at"] > through:
            continue
        if op == "capture":
            cap_id = event["id"]
            order = event["order"]
            src = event["src"]
            dst = event["dst"]
            A = event["amount"]
            p, q = event["rate"]
            T = round_half_even(A * p, q)
            weights = event["weights"]
            total_weight = sum(weights.values())
            base = {}
            remainders = []
            base_sum = 0
            for payee, weight in weights.items():
                product = T * weight
                b, r = divmod(product, total_weight)
                base[payee] = b
                base_sum += b
                remainders.append((r, payee))
            remaining_units = T - base_sum
            if remaining_units:
                remainders.sort(key=lambda item: (-item[0], item[1]))
                for idx in range(remaining_units):
                    base[remainders[idx][1]] += 1

            payees = sorted(base.keys())
            credits = [base[payee] for payee in payees]
            net_currency = net.setdefault(dst, {})
            for payee, credit in zip(payees, credits):
                net_currency[payee] = net_currency.get(payee, 0) + credit

            lot = {
                "id": cap_id,
                "order": order,
                "src": src,
                "dst": dst,
                "A": A,
                "T": T,
                "payees": payees,
                "credits": credits,
                "debited": [0] * len(payees),
                "remaining": A,
                "F": 0,
            }
            lots[cap_id] = lot
            key = (order, src)
            open_by_key[key].append(cap_id)
            available_by_key[key] += A
            continue

        # refund
        key = (event["order"], event["src"])
        amount = event["amount"]
        if available_by_key[key] < amount:
            rejected.append(event["id"])
            continue
        available_by_key[key] -= amount
        need = amount
        dq = open_by_key[key]
        while need > 0:
            lot_id = dq[0]
            lot = lots[lot_id]
            take = lot["remaining"]
            if take > need:
                take = need
            new_f = lot["F"] + take
            lot["F"] = new_f
            lot["remaining"] -= take
            need -= take
            if new_f >= lot["A"]:
                new_counts = lot["credits"]
            else:
                debit_units = round_half_even(lot["T"] * new_f, lot["A"])
                new_counts = cumulative_debits(lot["credits"], lot["T"], debit_units)
            old_counts = lot["debited"]
            net_currency = net[lot["dst"]]
            for payee, new_count, old_count in zip(lot["payees"], new_counts, old_counts):
                delta = new_count - old_count
                if delta:
                    net_currency[payee] -= delta
            lot["debited"] = new_counts
            if lot["remaining"] == 0:
                dq.popleft()
                del lots[lot_id]
        if not dq:
            open_by_key.pop(key, None)

    net_out = {
        currency: {payee: net[currency][payee] for payee in sorted(net[currency])}
        for currency in sorted(net)
    }
    open_out = {lot_id: lots[lot_id]["remaining"] for lot_id in sorted(lots)}
    return {"net": net_out, "open": open_out, "rejected": rejected}


def snapshot(full_events, query):
    seen, through = query
    winners = {}
    for pos in range(seen):
        event = full_events[pos]
        key = event["id"]
        previous = winners.get(key)
        if previous is None or event["rev"] > previous[0]["rev"]:
            winners[key] = (event, pos)
    surviving = [
        (event, pos) for event, pos in winners.values()
        if event["op"] != "void" and event["at"] <= through
    ]
    surviving.sort(key=lambda item: (item[0]["at"], item[1]))
    return replay(surviving, through)


def report(data):
    events = data["events"]
    return [snapshot(events, query) for query in data["queries"]]


def main():
    reports = json.load(sys.stdin)
    json.dump([report(data) for data in reports], sys.stdout)


if __name__ == "__main__":
    main()
