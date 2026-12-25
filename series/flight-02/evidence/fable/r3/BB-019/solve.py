"""Rebuild marketplace payout statements from the processor journal."""

import json
import sys
from functools import cmp_to_key


def round_div(num, den):
    """Round num/den to the nearest integer, exact halves to even (den > 0)."""
    q, r = divmod(num, den)
    twice = 2 * r
    if twice > den or (twice == den and q & 1):
        q += 1
    return q


def split(total, weights):
    """Largest-remainder split of total by weights."""
    weight_sum = sum(weights.values())
    out = {}
    order = []
    for name in sorted(weights):
        q, r = divmod(total * weights[name], weight_sum)
        out[name] = q
        order.append((-r, name))
    left = total - sum(out.values())
    order.sort()
    for _, name in order[:left]:
        out[name] += 1
    return out


def _unit_cmp(a, b):
    # a, b = (2k-1, n, name), fraction (2k-1)/(2n)
    x = a[0] * b[1] - b[0] * a[1]
    if x:
        return -1 if x < 0 else 1
    return -1 if a[2] < b[2] else (1 if a[2] > b[2] else 0)


_UNIT_KEY = cmp_to_key(_unit_cmp)


def cumulative(units, total, debit):
    """Per-payee count among the first `debit` units of the merged order.

    units: [(name, n)] with n > 0. A payee has floor(n*x + 1/2) units at or
    below fraction x, so the count of all units at or below x lies within m/2
    of total*x. Hence everything at or below (debit-m)/total is taken and
    nothing above (debit+m)/total is; only the few units between need sorting.
    """
    if debit <= 0:
        return {name: 0 for name, _ in units}
    if debit >= total:
        return {name: n for name, n in units}
    m = len(units)
    lo = debit - m
    hi = debit + m
    twice = 2 * total
    counts = {}
    cand = []
    taken = 0
    for name, n in units:
        b = 0 if lo <= 0 else min(n, (2 * n * lo + total) // twice)
        t = n if hi >= total else min(n, (2 * n * hi + total) // twice)
        counts[name] = b
        taken += b
        for k in range(b + 1, t + 1):
            cand.append((2 * k - 1, n, name))
    need = debit - taken
    if need > 0:
        cand.sort(key=_UNIT_KEY)
        for _, _, name in cand[:need]:
            counts[name] += 1
    return counts


def snapshot(events, query):
    seen, through = query
    winners = {}
    for pos in range(min(seen, len(events))):
        event = events[pos]
        cur = winners.get(event["id"])
        if cur is None or event["rev"] > cur[1]["rev"]:
            winners[event["id"]] = (pos, event)
    replay = [(event["at"], pos, event) for pos, event in winners.values()
              if event["op"] != "void" and event["at"] <= through]
    replay.sort(key=lambda item: (item[0], item[1]))

    net = {}
    lots = {}      # (order, src) -> list of lots in replay order
    heads = {}     # (order, src) -> index of first lot that may be outstanding
    all_lots = []
    rejected = []

    for _, _, event in replay:
        op = event["op"]
        key = (event["order"], event["src"])
        if op == "capture":
            amount = event["amount"]
            p, q = event["rate"]
            total = round_div(amount * p, q)
            credits = split(total, event["weights"])
            book = net.setdefault(event["dst"], {})
            for name, units in credits.items():
                book[name] = book.get(name, 0) + units
            lot = {
                "id": event["id"], "amount": amount, "total": total, "dst": event["dst"],
                "units": [(name, n) for name, n in sorted(credits.items()) if n > 0],
                "used": 0, "debited": {},
            }
            lots.setdefault(key, []).append(lot)
            all_lots.append(lot)
        elif op == "refund":
            amount = event["amount"]
            queue = lots.get(key, [])
            head = heads.get(key, 0)
            outstanding = sum(lot["amount"] - lot["used"] for lot in queue[head:])
            if outstanding < amount:
                rejected.append(event["id"])
                continue
            while amount > 0:
                lot = queue[head]
                free = lot["amount"] - lot["used"]
                if free <= 0:
                    head += 1
                    continue
                take = free if free < amount else amount
                lot["used"] += take
                amount -= take
                debit = round_div(lot["total"] * lot["used"], lot["amount"])
                counts = cumulative(lot["units"], lot["total"], debit)
                book = net[lot["dst"]]
                before = lot["debited"]
                for name, count in counts.items():
                    delta = count - before.get(name, 0)
                    if delta:
                        book[name] -= delta
                lot["debited"] = counts
                if lot["used"] >= lot["amount"]:
                    head += 1
            heads[key] = head

    remaining = {lot["id"]: lot["amount"] - lot["used"]
                 for lot in all_lots if lot["used"] < lot["amount"]}
    return {"net": net, "open": remaining, "rejected": rejected}


def report(data):
    return [snapshot(data["events"], query) for query in data["queries"]]


if __name__ == "__main__":
    json.dump([report(data) for data in json.load(sys.stdin)], sys.stdout)
