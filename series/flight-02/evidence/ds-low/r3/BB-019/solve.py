"""Rebuild marketplace payout statements from the processor journal."""
import heapq
import json
import sys


def round_half_even(num, den):
    q, r = divmod(num, den)
    twice = r * 2
    if twice > den:
        return q + 1
    if twice < den:
        return q
    return q if (q & 1) == 0 else q + 1


class Unit:
    __slots__ = ("num", "den", "name", "k", "n")

    def __init__(self, num, den, name, k, n):
        self.num = num
        self.den = den
        self.name = name
        self.k = k
        self.n = n

    def __lt__(self, other):
        left = self.num * other.den
        right = other.num * self.den
        if left != right:
            return left < right
        return self.name < other.name


class Lot:
    __slots__ = ("id", "order", "src", "remaining", "original", "total", "dst",
                 "names", "credit", "pos", "alloc", "current_d")

    def __init__(self, event):
        self.id = event["id"]
        self.order = event["order"]
        self.src = event["src"]
        self.original = event["amount"]
        self.remaining = event["amount"]
        self.dst = event["dst"]
        p, q = event["rate"]
        total = round_half_even(self.original * p, q)
        self.total = total
        weights = event["weights"]
        total_weight = sum(weights.values())
        self.names = list(weights.keys())
        credits = {name: 0 for name in self.names}
        rems = []
        assigned = 0
        for name, weight in weights.items():
            base, rem = divmod(total * weight, total_weight)
            credits[name] = base
            assigned += base
            rems.append((rem, name))
        leftover = total - assigned
        if leftover:
            rems.sort(key=lambda pair: (-pair[0], pair[1]))
            for _, name in rems[:leftover]:
                credits[name] += 1
        self.credit = credits
        self.pos = [(name, n) for name, n in credits.items() if n > 0]
        self.alloc = {name: 0 for name in self.names}
        self.current_d = 0

    def allocation(self, d):
        if d <= 0:
            return {name: 0 for name in self.names}
        if d >= self.total:
            return dict(self.credit)
        positive = self.pos
        if not positive:
            return {name: 0 for name in self.names}
        total = self.total
        pcount = len(positive)
        counts = {}
        served = 0
        lnum = d - pcount
        if lnum > 0:
            den2 = 2 * total
            for name, n in positive:
                c = (2 * n * lnum + total) // den2
                if c < 0:
                    c = 0
                elif c > n:
                    c = n
                counts[name] = c
                served += c
        else:
            for name, _ in positive:
                counts[name] = 0
        heap = []
        for name, n in positive:
            c = counts.get(name, 0)
            k = c + 1
            if k <= n:
                heapq.heappush(heap, Unit(2 * k - 1, 2 * n, name, k, n))
        need = d - served
        for _ in range(need):
            unit = heapq.heappop(heap)
            counts[unit.name] += 1
            nk = unit.k + 1
            if nk <= unit.n:
                heapq.heappush(heap, Unit(2 * nk - 1, 2 * unit.n, unit.name, nk, unit.n))
        result = {}
        for name in self.names:
            result[name] = counts.get(name, 0)
        return result


def snapshot(events, query):
    seen, through = query
    winners = {}
    for idx in range(seen):
        event = events[idx]
        eid = event["id"]
        current = winners.get(eid)
        if current is None or event["rev"] > current[1]["rev"]:
            winners[eid] = (idx, event)

    replay = []
    for idx, event in winners.values():
        if event["op"] == "void" or event["at"] > through:
            continue
        replay.append((event["at"], idx, event))
    replay.sort(key=lambda item: (item[0], item[1]))

    net = {}
    lots = []
    rejected = []

    for _, _, event in replay:
        if event["op"] == "capture":
            lot = Lot(event)
            lots.append(lot)
            dst = net.get(lot.dst)
            if dst is None:
                dst = {}
                net[lot.dst] = dst
            for name in lot.names:
                if name not in dst:
                    dst[name] = 0
                dst[name] += lot.credit[name]
            continue

        amount = event["amount"]
        matching = [
            lot for lot in lots
            if lot.remaining > 0 and lot.order == event["order"] and lot.src == event["src"]
        ]
        available = sum(lot.remaining for lot in matching)
        if available < amount:
            rejected.append(event["id"])
            continue
        remaining = amount
        for lot in matching:
            if remaining == 0:
                break
            used = lot.remaining if lot.remaining < remaining else remaining
            lot.remaining -= used
            remaining -= used
            consumed = lot.original - lot.remaining
            new_d = round_half_even(lot.total * consumed, lot.original)
            if new_d != lot.current_d:
                new_alloc = lot.allocation(new_d)
                old_alloc = lot.alloc
                dst = net[lot.dst]
                for name in lot.names:
                    diff = new_alloc[name] - old_alloc[name]
                    if diff:
                        dst[name] -= diff
                lot.alloc = new_alloc
                lot.current_d = new_d

    open_lots = {}
    for lot in lots:
        if lot.remaining > 0:
            open_lots[lot.id] = lot.remaining

    return {"net": net, "open": open_lots, "rejected": rejected}


def report(data):
    events = data["events"]
    return [snapshot(events, query) for query in data["queries"]]


def main():
    reports = json.load(sys.stdin)
    json.dump([report(data) for data in reports], sys.stdout)


if __name__ == "__main__":
    main()
