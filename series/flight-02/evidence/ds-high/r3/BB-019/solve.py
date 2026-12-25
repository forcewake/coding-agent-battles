"""Reconstruct marketplace settlement snapshots with exact arithmetic."""

import json
import sys
from collections import defaultdict
from functools import cmp_to_key


def round_ratio(num, den):
    """Round nonnegative rational num/den to nearest integer, ties to even."""
    q, r = divmod(num, den)
    twice = r << 1
    if twice > den:
        return q + 1
    if twice < den:
        return q
    return q if (q & 1) == 0 else q + 1


def fraction_cmp(a, b):
    # tuple: (odd numerator, denominator, payee name, index)
    left = a[0] * b[1]
    right = b[0] * a[1]
    if left < right:
        return -1
    if left > right:
        return 1
    if a[2] < b[2]:
        return -1
    if a[2] > b[2]:
        return 1
    return 0


FRAC_KEY = cmp_to_key(fraction_cmp)


def cumulative_debits(T, credits, D, cache=None, cache_id=None):
    """Counts per active payee among the first D units of a lot."""
    count = len(credits)
    if D <= 0:
        return (0,) * count
    if D >= T:
        return tuple(n for _, n in credits)

    if cache is not None and cache_id is not None:
        key = (cache_id[0], cache_id[1], D)
        hit = cache.get(key)
        if hit is not None:
            return hit
    else:
        key = None

    P = count
    K = P + 3
    base = [0] * P
    Lnum = D - K
    if Lnum > 0:
        for i, (_, n) in enumerate(credits):
            Q = (Lnum * (2 * n)) // T
            c = (Q + 1) // 2
            if c > n:
                c = n
            base[i] = c

    Hnum = D + K
    candidates = []
    include_all = Hnum >= T
    for i, (name, n) in enumerate(credits):
        k = base[i] + 1
        den = 2 * n
        while k <= n:
            num = 2 * k - 1
            if not include_all and num * T > Hnum * den:
                break
            candidates.append((num, den, name, i))
            k += 1

    candidates.sort(key=FRAC_KEY)
    need = D - sum(base)
    counts = base
    for j in range(need):
        counts[candidates[j][3]] += 1

    result = tuple(counts)
    if cache is not None and key is not None:
        cache[key] = result
    return result


def snapshot(events, query, debit_cache):
    seen, through = query
    latest = {}
    for pos in range(seen):
        event = events[pos]
        eid = event["id"]
        rev = event["rev"]
        cur = latest.get(eid)
        if cur is None or rev > cur[0]:
            latest[eid] = (rev, pos, event)

    replay = []
    for rev, pos, event in latest.values():
        if event.get("op") == "void":
            continue
        if event["at"] > through:
            continue
        replay.append((event["at"], pos, event))
    replay.sort(key=lambda item: (item[0], item[1]))

    net = {}
    lots_by_key = defaultdict(list)
    rejected = []

    for _, _, event in replay:
        op = event["op"]
        if op == "capture":
            cid = event["id"]
            order = event["order"]
            src = event["src"]
            dst = event["dst"]
            A = event["amount"]
            p, q = event["rate"]
            T = round_ratio(A * p, q)

            weights = event["weights"]
            total_weight = sum(weights.values())
            parts = []
            sum_base = 0
            for payee, weight in weights.items():
                product = T * weight
                b = product // total_weight
                rem = product - b * total_weight
                parts.append((rem, payee, b))
                sum_base += b
            leftover = T - sum_base
            parts.sort(key=lambda item: (-item[0], item[1]))
            credits = {payee: b for _, payee, b in parts}
            for i in range(leftover):
                credits[parts[i][1]] += 1

            currency = net.get(dst)
            if currency is None:
                currency = {}
                net[dst] = currency
            for payee in weights:
                currency.setdefault(payee, 0)
            for payee, value in credits.items():
                if value:
                    currency[payee] += value

            active = sorted(
                ((name, value) for name, value in credits.items() if value > 0),
                key=lambda item: item[0],
            )
            lot = {
                "id": cid,
                "rev": event["rev"],
                "order": order,
                "src": src,
                "dst": dst,
                "A": A,
                "T": T,
                "F": 0,
                "credits": active,
                "debited": [0] * len(active),
                "lastD": 0,
            }
            lots_by_key[(order, src)].append(lot)

        elif op == "refund":
            amount = event["amount"]
            key = (event["order"], event["src"])
            lots = lots_by_key.get(key)
            available = 0
            if lots:
                for lot in lots:
                    rem = lot["A"] - lot["F"]
                    if rem > 0:
                        available += rem
            if available < amount:
                rejected.append(event["id"])
                continue

            left = amount
            if not lots:
                continue
            for lot in lots:
                if left <= 0:
                    break
                avail = lot["A"] - lot["F"]
                if avail <= 0:
                    continue
                take = avail if avail < left else left
                left -= take
                lot["F"] += take
                T = lot["T"]
                A = lot["A"]
                newD = round_ratio(T * lot["F"], A)
                if newD != lot["lastD"]:
                    counts = cumulative_debits(
                        T, lot["credits"], newD,
                        debit_cache, (lot["id"], lot["rev"])
                    )
                    currency = net[lot["dst"]]
                    debited = lot["debited"]
                    for idx, (payee, _) in enumerate(lot["credits"]):
                        delta = counts[idx] - debited[idx]
                        if delta:
                            currency[payee] -= delta
                            debited[idx] = counts[idx]
                    lot["lastD"] = newD

    open_map = {}
    for lots in lots_by_key.values():
        for lot in lots:
            rem = lot["A"] - lot["F"]
            if rem > 0:
                open_map[lot["id"]] = rem

    return {"net": net, "open": open_map, "rejected": rejected}


def report(data):
    debit_cache = {}
    return [snapshot(data["events"], query, debit_cache)
            for query in data["queries"]]


if __name__ == "__main__":
    json.dump([report(item) for item in json.load(sys.stdin)], sys.stdout)
