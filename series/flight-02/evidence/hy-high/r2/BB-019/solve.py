"""Rebuild marketplace payout statements from the processor journal."""

import json
import sys


def round_half_even(num, den):
    q, r = divmod(num, den)
    twice = 2 * r
    if twice > den or (twice == den and (q & 1)):
        q += 1
    return q


def cumulative_debits(payees, D):
    """Cumulative debit per payee among the first D units of a lot.

    payees: list of (name, n) with n > 0. Units are ordered by fraction
    (2k-1)/(2n), ties by ascending payee name.
    """
    n0 = max(n for _, n in payees)

    def count_le_y(Y):
        total = 0
        den = 2 * n0
        for _, n in payees:
            c = (Y * n + n0) // den
            total += n if c > n else c
        return total

    lo, hi = 0, 2 * n0
    while lo < hi:
        mid = (lo + hi) // 2
        if count_le_y(mid) >= D:
            hi = mid
        else:
            lo = mid + 1
    Y = lo

    cands = []
    for _, n in payees:
        low = (Y * n + n0 - 1) // n0
        high = ((Y + 1) * n - 1) // n0
        start = max(1, low)
        if start & 1 == 0:
            start += 1
        end = min(2 * n - 1, high)
        if start <= end:
            cands.append((start, n))

    bo, bn = cands[0]
    for o, n in cands[1:]:
        if o * bn < bo * n:
            bo, bn = o, n

    denom = 2 * bn
    result = {}
    c_less = 0
    ties = []
    for name, n in payees:
        c = (bo * n + bn - 1) // denom
        if c > n:
            c = n
        result[name] = c
        c_less += c
        prod = bo * n
        if prod % bn == 0:
            odd = prod // bn
            if odd & 1 and 1 <= odd <= 2 * n - 1:
                ties.append(name)

    ties.sort()
    result[ties[D - c_less - 1]] += 1
    return result


class Lot:
    __slots__ = ('cid', 'order', 'src', 'dst', 'A', 'T', 'remaining', 'F',
                 'payees', 'prev_debits')

    def __init__(self, cid, order, src, dst, A, T, payees):
        self.cid = cid
        self.order = order
        self.src = src
        self.dst = dst
        self.A = A
        self.T = T
        self.remaining = A
        self.F = 0
        self.payees = payees
        self.prev_debits = {}


def snapshot(events, query):
    seen, through = query
    winners = {}
    for idx in range(seen):
        ev = events[idx]
        cur = winners.get(ev["id"])
        if cur is None or ev["rev"] > cur[1]:
            winners[ev["id"]] = (idx, ev["rev"], ev)

    active = [(ev["at"], idx, ev)
              for idx, rev, ev in winners.values()
              if ev["op"] != "void" and ev["at"] <= through]
    active.sort(key=lambda item: (item[0], item[1]))

    net = {}
    lots = []
    rejected = []

    for _, _, ev in active:
        if ev["op"] == "capture":
            A = ev["amount"]
            p, q = ev["rate"]
            T = round_half_even(A * p, q)
            weights = ev["weights"]
            W = sum(weights.values())
            credits = {}
            remainders = []
            total_floor = 0
            for name in sorted(weights):
                num = T * weights[name]
                fl = num // W
                credits[name] = fl
                total_floor += fl
                remainders.append((-(num % W), name))
            remainders.sort()
            for i in range(T - total_floor):
                credits[remainders[i][1]] += 1

            dst_net = net.setdefault(ev["dst"], {})
            for name in credits:
                dst_net.setdefault(name, 0)
            for name, c in credits.items():
                dst_net[name] += c

            payees = [(name, c) for name, c in sorted(credits.items()) if c > 0]
            lots.append(Lot(ev["id"], ev["order"], ev["src"], ev["dst"], A, T, payees))
        else:
            order, src, amount = ev["order"], ev["src"], ev["amount"]
            available = 0
            for lot in lots:
                if lot.order == order and lot.src == src:
                    available += lot.remaining
            if available < amount:
                rejected.append(ev["id"])
                continue
            need = amount
            for lot in lots:
                if need == 0:
                    break
                if lot.order != order or lot.src != src or lot.remaining == 0:
                    continue
                used = need if need < lot.remaining else lot.remaining
                old_F = lot.F
                new_F = old_F + used
                old_D = round_half_even(lot.T * old_F, lot.A)
                new_D = round_half_even(lot.T * new_F, lot.A)
                if new_D > old_D:
                    cur = cumulative_debits(lot.payees, new_D)
                    prev = lot.prev_debits
                    dst_net = net[lot.dst]
                    for name, c in cur.items():
                        delta = c - prev.get(name, 0)
                        if delta:
                            dst_net[name] -= delta
                    lot.prev_debits = cur
                lot.F = new_F
                lot.remaining -= used
                need -= used

    return {
        "net": net,
        "open": {lot.cid: lot.remaining for lot in lots if lot.remaining > 0},
        "rejected": rejected,
    }


def report(data):
    events = data["events"]
    return [snapshot(events, q) for q in data["queries"]]


if __name__ == "__main__":
    json.dump([report(data) for data in json.load(sys.stdin)], sys.stdout)
