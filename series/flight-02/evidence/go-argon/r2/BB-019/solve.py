"""Exact marketplace settlement statement reconstructor."""

import json
import sys


def round_half_even(num, den):
    q, r = divmod(num, den)
    twice_r = r << 1
    if twice_r < den:
        return q
    if twice_r > den:
        return q + 1
    return q + (q & 1)


def split_capture_credit(total_credit, weights):
    if total_credit == 0:
        return {payee: 0 for payee in weights}
    total_weight = sum(weights.values())
    alloc = {}
    rem_items = []
    allocated_sum = 0
    for payee, w in weights.items():
        q, r = divmod(total_credit * w, total_weight)
        alloc[payee] = q
        allocated_sum += q
        rem_items.append((-r, payee))
    leftover = total_credit - allocated_sum
    if leftover:
        rem_items.sort()
        for i in range(leftover):
            alloc[rem_items[i][1]] += 1
    return alloc


class Lot:
    __slots__ = (
        "id",
        "order",
        "src",
        "dst",
        "amount",
        "remaining",
        "consumed",
        "total_credit",
        "all_payees",
        "pos_payees",
        "pos_n",
        "cum_debits",
    )

    def __init__(self, cid, order, src, dst, amount, total_credit, credits_map):
        self.id = cid
        self.order = order
        self.src = src
        self.dst = dst
        self.amount = amount
        self.remaining = amount
        self.consumed = 0
        self.total_credit = total_credit
        self.all_payees = sorted(credits_map.keys())
        self.pos_payees = [p for p in self.all_payees if credits_map[p] > 0]
        self.pos_n = [credits_map[p] for p in self.pos_payees]
        self.cum_debits = [0] * len(self.pos_payees)

    def compute_debits(self, target_d):
        m = len(self.pos_payees)
        if target_d == 0 or m == 0:
            return [0] * m
        T = self.total_credit
        if target_d == T:
            return list(self.pos_n)

        n = self.pos_n

        def rank_of(i, k):
            num = (k << 1) - 1
            ni = n[i]
            two_ni = ni << 1
            tot = 0
            for j in range(m):
                if j <= i:
                    tot += (num * n[j] + ni) // two_ni
                else:
                    tot += (num * n[j] - 1 + ni) // two_ni
            return tot

        for i in range(m):
            ni = n[i]
            # Tight mathematical bracket of width <= 2*m around (target_d * ni) / T.
            lo = (((2 * target_d - m) * ni) // T) // 2 - 2
            if lo < 1:
                lo = 1
            hi = (((2 * target_d + m) * ni + T - 1) // T + 2) // 2 + 2
            if hi > ni:
                hi = ni

            while lo <= hi:
                mid = (lo + hi) >> 1
                rk = rank_of(i, mid)
                if rk == target_d:
                    num = (mid << 1) - 1
                    two_ni = ni << 1
                    out = [0] * m
                    for j in range(m):
                        if j <= i:
                            out[j] = (num * n[j] + ni) // two_ni
                        else:
                            out[j] = (num * n[j] - 1 + ni) // two_ni
                    return out
                if rk < target_d:
                    lo = mid + 1
                else:
                    hi = mid - 1

        # Fallback full-range binary search (mathematically unreachable, kept for safety).
        for i in range(m):
            lo, hi = 1, n[i]
            while lo <= hi:
                mid = (lo + hi) >> 1
                rk = rank_of(i, mid)
                if rk == target_d:
                    ni = n[i]
                    num = (mid << 1) - 1
                    two_ni = ni << 1
                    out = [0] * m
                    for j in range(m):
                        if j <= i:
                            out[j] = (num * n[j] + ni) // two_ni
                        else:
                            out[j] = (num * n[j] - 1 + ni) // two_ni
                    return out
                if rk < target_d:
                    lo = mid + 1
                else:
                    hi = mid - 1
        raise RuntimeError("Target debit rank not found")


def snapshot(events, query):
    seen, through = query

    # Per id, keep highest rev, taking the FIRST arrival at that revision.
    winners = {}
    for arr_idx in range(seen):
        ev = events[arr_idx]
        eid = ev["id"]
        prev = winners.get(eid)
        if prev is None or ev["rev"] > prev[1]["rev"]:
            winners[eid] = (arr_idx, ev)

    # Discard void winners or winners with at > through; sort by (at, winning arrival pos).
    replayed = [
        (ev["at"], arr_idx, ev)
        for arr_idx, ev in winners.values()
        if ev["op"] != "void" and ev["at"] <= through
    ]
    replayed.sort(key=lambda x: (x[0], x[1]))

    net = {}
    lots_by_bucket = {}
    open_lots_order = []
    rejected = []

    for _, _, ev in replayed:
        op = ev["op"]
        if op == "capture":
            cid = ev["id"]
            order = ev["order"]
            src = ev["src"]
            dst = ev["dst"]
            amount = ev["amount"]
            p, q = ev["rate"]
            weights = ev["weights"]

            total_credit = round_half_even(amount * p, q)
            credits_map = split_capture_credit(total_credit, weights)

            dst_balances = net.get(dst)
            if dst_balances is None:
                dst_balances = {}
                net[dst] = dst_balances
            for payee, cred in credits_map.items():
                dst_balances[payee] = dst_balances.get(payee, 0) + cred

            lot = Lot(cid, order, src, dst, amount, total_credit, credits_map)
            bucket_key = (order, src)
            bucket = lots_by_bucket.get(bucket_key)
            if bucket is None:
                lots_by_bucket[bucket_key] = [lot]
            else:
                bucket.append(lot)
            open_lots_order.append(lot)

        elif op == "refund":
            rid = ev["id"]
            bucket_key = (ev["order"], ev["src"])
            need = ev["amount"]
            bucket = lots_by_bucket.get(bucket_key)
            if not bucket:
                rejected.append(rid)
                continue

            avail = sum(lot.remaining for lot in bucket)
            if avail < need:
                rejected.append(rid)
                continue

            idx = 0
            while need > 0:
                lot = bucket[idx]
                take = need if need < lot.remaining else lot.remaining
                lot.remaining -= take
                lot.consumed += take
                need -= take

                target_d = round_half_even(lot.total_credit * lot.consumed, lot.amount)
                new_debits = lot.compute_debits(target_d)
                dst_balances = net[lot.dst]
                old_debits = lot.cum_debits
                for p_idx, payee in enumerate(lot.pos_payees):
                    delta = new_debits[p_idx] - old_debits[p_idx]
                    if delta:
                        dst_balances[payee] -= delta
                lot.cum_debits = new_debits

                if lot.remaining == 0:
                    idx += 1
                else:
                    break

            if idx > 0:
                del bucket[:idx]

    open_map = {lot.id: lot.remaining for lot in open_lots_order if lot.remaining > 0}
    return {"net": net, "open": open_map, "rejected": rejected}


def report(data):
    events = data["events"]
    return [snapshot(events, query) for query in data["queries"]]


def main():
    reports = json.load(sys.stdin)
    json.dump([report(data) for data in reports], sys.stdout)


if __name__ == "__main__":
    main()
