"""Rebuild marketplace payout statements from the processor journal."""

from fractions import Fraction
import json
import sys


def round_half_even(num: int, den: int) -> int:
    q, r = divmod(num, den)
    twice_r = r << 1
    if twice_r < den:
        return q
    if twice_r > den:
        return q + 1
    return q + (q & 1)


def split_capture(total_credit: int, weights: dict[str, int]) -> dict[str, int]:
    total_weight = sum(weights.values())
    credits = {}
    remainders = []
    allocated = 0
    for payee, weight in weights.items():
        base, rem = divmod(total_credit * weight, total_weight)
        credits[payee] = base
        allocated += base
        remainders.append((-rem, payee))
    leftover = total_credit - allocated
    if leftover:
        remainders.sort()
        for i in range(leftover):
            credits[remainders[i][1]] += 1
    return credits


class Lot:
    __slots__ = (
        "id",
        "dst",
        "amount",
        "remaining",
        "consumed",
        "total_credit",
        "payees",
        "anchor_idx",
        "cum_D",
        "cum_debits",
    )

    def __init__(self, lot_id: str, dst: str, amount: int, total_credit: int, credits: dict[str, int]):
        self.id = lot_id
        self.dst = dst
        self.amount = amount
        self.remaining = amount
        self.consumed = 0
        self.total_credit = total_credit
        # Keep only positive-credit payees sorted by ASCII name for unit merging
        pos = sorted((name, n) for name, n in credits.items() if n > 0)
        self.payees = pos
        anchor = 0
        best_n = -1
        for idx, (_, n) in enumerate(pos):
            if n > best_n:
                best_n = n
                anchor = idx
        self.anchor_idx = anchor
        self.cum_D = 0
        self.cum_debits = [0] * len(pos)

    def cumulative_debits_at(self, target_D: int) -> list[int]:
        m = len(self.payees)
        if target_D == 0 or m == 0:
            return [0] * m
        if target_D == self.total_credit:
            return [n for _, n in self.payees]
        if m == 1:
            return [target_D]

        a_idx = self.anchor_idx
        _, n_a = self.payees[a_idx]
        two_na = n_a << 1

        # Binary search largest k_a in [0, n_a] with rank(a_idx, k_a) <= target_D
        lo_k = 0
        hi_k = n_a
        while lo_k < hi_k:
            mid = (lo_k + hi_k + 1) >> 1
            odd = (mid << 1) - 1
            rk = 0
            for j, (_, n_j) in enumerate(self.payees):
                if j <= a_idx:
                    rk += (odd * n_j + n_a) // two_na
                else:
                    rk += (odd * n_j + n_a - 1) // two_na
            if rk <= target_D:
                lo_k = mid
            else:
                hi_k = mid - 1

        k_a = lo_k
        debits = [0] * m
        base_sum = 0
        if k_a > 0:
            odd_lo = (k_a << 1) - 1
            for j, (_, n_j) in enumerate(self.payees):
                if j <= a_idx:
                    c = (odd_lo * n_j + n_a) // two_na
                else:
                    c = (odd_lo * n_j + n_a - 1) // two_na
                debits[j] = c
                base_sum += c

        rem_D = target_D - base_sum
        if rem_D > 0:
            candidates = []
            if k_a < n_a:
                odd_hi = (k_a << 1) + 1
                for j, (name_j, n_j) in enumerate(self.payees):
                    if j < a_idx:
                        hi_c = (odd_hi * n_j + n_a) // two_na
                    else:
                        hi_c = (odd_hi * n_j + n_a - 1) // two_na
                    if hi_c > debits[j]:
                        candidates.append((Fraction((hi_c << 1) - 1, n_j << 1), name_j, j))
            else:
                for j, (name_j, n_j) in enumerate(self.payees):
                    if n_j > debits[j]:
                        candidates.append((Fraction((n_j << 1) - 1, n_j << 1), name_j, j))
            candidates.sort()
            for i in range(rem_D):
                debits[candidates[i][2]] += 1

        return debits


def snapshot(events: list[dict], query: list[int]) -> dict:
    seen, through = query
    winners = {}
    for idx in range(seen):
        ev = events[idx]
        eid = ev["id"]
        prev = winners.get(eid)
        if prev is None or ev["rev"] > prev[1]["rev"]:
            winners[eid] = (idx, ev)

    replayed = [
        (ev["at"], idx, ev)
        for idx, ev in winners.values()
        if ev["op"] != "void" and ev["at"] <= through
    ]
    replayed.sort(key=lambda item: (item[0], item[1]))

    net: dict[str, dict[str, int]] = {}
    all_lots: list[Lot] = []
    buckets: dict[tuple[str, str], list] = {}
    avail: dict[tuple[str, str], int] = {}
    rejected: list[str] = []

    for _, _, ev in replayed:
        if ev["op"] == "capture":
            A = ev["amount"]
            p, q = ev["rate"]
            T = round_half_even(A * p, q)
            credits = split_capture(T, ev["weights"])
            dst = ev["dst"]
            dst_net = net.get(dst)
            if dst_net is None:
                dst_net = {}
                net[dst] = dst_net
            for payee, cred in credits.items():
                dst_net[payee] = dst_net.get(payee, 0) + cred

            lot = Lot(ev["id"], dst, A, T, credits)
            all_lots.append(lot)
            key = (ev["order"], ev["src"])
            b = buckets.get(key)
            if b is None:
                buckets[key] = [0, [lot]]
                avail[key] = A
            else:
                b[1].append(lot)
                avail[key] += A
        else:
            key = (ev["order"], ev["src"])
            req = ev["amount"]
            if avail.get(key, 0) < req:
                rejected.append(ev["id"])
                continue
            avail[key] -= req
            b = buckets[key]
            head = b[0]
            lots_list = b[1]
            while req > 0:
                lot = lots_list[head]
                used = req if req < lot.remaining else lot.remaining
                lot.remaining -= used
                lot.consumed += used
                req -= used

                new_D = round_half_even(lot.total_credit * lot.consumed, lot.amount)
                if new_D != lot.cum_D:
                    new_debits = lot.cumulative_debits_at(new_D)
                    dst_net = net[lot.dst]
                    old_debits = lot.cum_debits
                    for j, (payee, _) in enumerate(lot.payees):
                        diff = new_debits[j] - old_debits[j]
                        if diff:
                            dst_net[payee] -= diff
                    lot.cum_debits = new_debits
                    lot.cum_D = new_D

                if lot.remaining == 0:
                    head += 1
            b[0] = head

    open_lots = {lot.id: lot.remaining for lot in all_lots if lot.remaining > 0}
    return {"net": net, "open": open_lots, "rejected": rejected}


def report(data: dict) -> list[dict]:
    events = data["events"]
    return [snapshot(events, query) for query in data["queries"]]


if __name__ == "__main__":
    json.dump([report(data) for data in json.load(sys.stdin)], sys.stdout)
