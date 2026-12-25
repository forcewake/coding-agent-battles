"""Rebuild marketplace payout statements from the processor journal."""

import json
import sys


def round_even(num, den):
    """Round num/den (den > 0, num >= 0) to nearest, halves to even."""
    q, r = divmod(num, den)
    twice = 2 * r
    if twice > den or (twice == den and q % 2 == 1):
        q += 1
    return q


def split(total, weights):
    """Largest-remainder split of total across payees."""
    wsum = sum(weights.values())
    shares = {}
    rems = []
    given = 0
    for name, weight in weights.items():
        q, r = divmod(total * weight, wsum)
        shares[name] = q
        given += q
        rems.append((-r, name))
    rems.sort()
    left = total - given
    for i in range(left):
        shares[rems[i][1]] += 1
    return shares


def count_le(n, a, b):
    """Units of a payee with n units whose fraction is <= a/b."""
    return min(n, (2 * n * a + b) // (2 * b))


def count_lt(n, a, b):
    """Units of a payee with n units whose fraction is < a/b."""
    return min(n, (2 * n * a + b - 1) // (2 * b))


def debits(shares, d):
    """Per-payee count among the first d units in merged order."""
    result = {name: 0 for name in shares}
    if d <= 0:
        return result
    total = sum(shares.values())
    if d >= total:
        return dict(shares)
    names = sorted(name for name, n in shares.items() if n > 0)
    counts = [shares[name] for name in names]

    def total_le(a, b):
        return sum(count_le(n, a, b) for n in counts)

    best = None
    for n in counts:
        if total_le(2 * n - 1, 2 * n) < d:
            continue
        lo, hi = 1, n
        while lo < hi:
            mid = (lo + hi) // 2
            if total_le(2 * mid - 1, 2 * n) >= d:
                hi = mid
            else:
                lo = mid + 1
        a, b = 2 * lo - 1, 2 * n
        if best is None or a * best[1] < best[0] * b:
            best = (a, b)
    a, b = best
    used = 0
    tied = []
    for name, n in zip(names, counts):
        less = count_lt(n, a, b)
        result[name] = less
        used += less
        if count_le(n, a, b) > less:
            tied.append(name)
    need = d - used
    for name in tied:
        if need <= 0:
            break
        result[name] += 1
        need -= 1
    return result


def snapshot(events, query):
    seen, through = query
    winners = {}
    for pos in range(min(seen, len(events))):
        event = events[pos]
        key = event["id"]
        current = winners.get(key)
        if current is None or event["rev"] > current[1]["rev"]:
            winners[key] = (pos, event)
    replay = [
        (event["at"], pos, event)
        for pos, event in winners.values()
        if event["op"] != "void" and event["at"] <= through
    ]
    replay.sort(key=lambda item: (item[0], item[1]))

    lots = []
    groups = {}
    rejected = []
    for _, _, event in replay:
        op = event["op"]
        if op == "capture":
            amount = event["amount"]
            p, q = event["rate"]
            credit = round_even(amount * p, q)
            lot = {
                "id": event["id"],
                "dst": event["dst"],
                "amount": amount,
                "credit": credit,
                "shares": split(credit, event["weights"]),
                "used": 0,
            }
            lots.append(lot)
            groups.setdefault((event["order"], event["src"]), []).append(lot)
        elif op == "refund":
            amount = event["amount"]
            group = groups.get((event["order"], event["src"]), [])
            available = sum(lot["amount"] - lot["used"] for lot in group)
            if available < amount:
                rejected.append(event["id"])
                continue
            for lot in group:
                if not amount:
                    break
                room = lot["amount"] - lot["used"]
                if not room:
                    continue
                take = min(room, amount)
                lot["used"] += take
                amount -= take

    net = {}
    remaining = {}
    for lot in lots:
        bucket = net.setdefault(lot["dst"], {})
        shares = lot["shares"]
        if lot["used"]:
            d = round_even(lot["credit"] * lot["used"], lot["amount"])
            taken = debits(shares, d)
        else:
            taken = {}
        for name, n in shares.items():
            bucket[name] = bucket.get(name, 0) + n - taken.get(name, 0)
        left = lot["amount"] - lot["used"]
        if left:
            remaining[lot["id"]] = left
    return {"net": net, "open": remaining, "rejected": rejected}


def report(data):
    events = data.get("events", [])
    return [snapshot(events, query) for query in data.get("queries", [])]


if __name__ == "__main__":
    json.dump([report(data) for data in json.load(sys.stdin)], sys.stdout)
