"""Rebuild marketplace payout statements from the processor journal."""

import json
import sys


def round_he(num, den):
    q, r = divmod(num, den)
    r2 = r + r
    if r2 > den or (r2 == den and (q & 1)):
        return q + 1
    return q


class LotSpec:
    __slots__ = ("A", "T", "payees", "ns", "twons", "B", "twoB", "dcache")

    def __init__(self, event):
        A = event["amount"]
        self.A = A
        p, q = event["rate"]
        T = round_he(A * p, q)
        self.T = T
        weights = event["weights"]
        total_w = sum(weights.values())
        bases = {}
        rems = {}
        for payee, w in weights.items():
            prod = T * w
            b, r = divmod(prod, total_w)
            bases[payee] = b
            rems[payee] = r
        R = T - sum(bases.values())
        order_rem = sorted(weights.keys(), key=lambda name: (-rems[name], name))
        for i in range(R):
            bases[order_rem[i]] += 1

        self.payees = sorted(bases.keys())
        self.ns = [bases[payee] for payee in self.payees]
        self.twons = [2 * n for n in self.ns]
        maxn = max(self.ns) if self.ns else 0
        self.B = 4 * maxn * maxn if maxn > 0 else 1
        self.twoB = 2 * self.B
        self.dcache = {0: tuple([0] * len(self.ns))}

    def debits_at_D(self, D):
        cached = self.dcache.get(D)
        if cached is not None:
            return cached
        if D >= self.T:
            res = tuple(self.ns)
            self.dcache[D] = res
            return res

        B = self.B
        twoB = self.twoB
        twons = self.twons
        ns = self.ns
        P = len(ns)

        lo = 0
        hi = B
        while lo + 1 < hi:
            mid = (lo + hi) >> 1
            tot = 0
            for i in range(P):
                c = (mid * twons[i] + B) // twoB
                if c > ns[i]:
                    c = ns[i]
                tot += c
            if tot >= D:
                hi = mid
            else:
                lo = mid

        less = [0] * P
        has = [0] * P
        c_lt = 0
        for i in range(P):
            n = ns[i]
            l_cnt = (lo * twons[i] + B) // twoB
            if l_cnt > n:
                l_cnt = n
            h_cnt = (hi * twons[i] + B) // twoB
            if h_cnt > n:
                h_cnt = n
            less[i] = l_cnt
            has[i] = h_cnt - l_cnt
            c_lt += l_cnt

        deb = [0] * P
        rank = c_lt
        for i in range(P):
            if has[i]:
                if rank < D:
                    deb[i] = less[i] + 1
                else:
                    deb[i] = less[i]
                rank += 1
            else:
                deb[i] = less[i]
        res = tuple(deb)
        self.dcache[D] = res
        return res


def snapshot(spec_cache, events, query):
    seen, through = query
    winners = {}
    for idx in range(seen):
        e = events[idx]
        eid = e["id"]
        cur = winners.get(eid)
        if cur is None or e["rev"] > cur[1]["rev"]:
            winners[eid] = (idx, e)

    replay_events = []
    for eid, (idx, e) in winners.items():
        if e["op"] == "void" or e["at"] > through:
            continue
        replay_events.append((e["at"], idx, e))
    replay_events.sort(key=lambda t: (t[0], t[1]))

    net = {}
    rejected = []
    lots = []

    for _, idx, e in replay_events:
        op = e["op"]
        if op == "capture":
            dst = e["dst"]
            net_dst = net.get(dst)
            if net_dst is None:
                net_dst = {}
                net[dst] = net_dst
            spec = spec_cache.get(idx)
            if spec is None:
                spec = LotSpec(e)
                spec_cache[idx] = spec
            for i, payee in enumerate(spec.payees):
                net_dst[payee] = net_dst.get(payee, 0) + spec.ns[i]
            lots.append({
                "id": e["id"],
                "order": e["order"],
                "src": e["src"],
                "dst": dst,
                "spec": spec,
                "rem_src": spec.A,
                "F": 0,
                "applied": (0,) * len(spec.payees),
            })
        elif op == "refund":
            order = e["order"]
            src = e["src"]
            amount = e["amount"]
            avail = 0
            for lot in lots:
                if lot["order"] == order and lot["src"] == src and lot["rem_src"] > 0:
                    avail += lot["rem_src"]
            if avail < amount:
                rejected.append(e["id"])
                continue
            to_consume = amount
            for lot in lots:
                if to_consume == 0:
                    break
                if lot["order"] != order or lot["src"] != src or lot["rem_src"] == 0:
                    continue
                take = lot["rem_src"] if lot["rem_src"] < to_consume else to_consume
                lot["rem_src"] -= take
                to_consume -= take
                F_new = lot["F"] + take
                lot["F"] = F_new
                spec = lot["spec"]
                D = round_he(spec.T * F_new, spec.A)
                cur_deb = spec.debits_at_D(D)
                prev_deb = lot["applied"]
                lot["applied"] = cur_deb
                net_dst = net[lot["dst"]]
                for i, payee in enumerate(spec.payees):
                    delta = cur_deb[i] - prev_deb[i]
                    if delta:
                        net_dst[payee] -= delta

    open_map = {lot["id"]: lot["rem_src"] for lot in lots if lot["rem_src"] > 0}
    return {"net": net, "open": open_map, "rejected": rejected}


def report(data):
    events = data["events"]
    spec_cache = {}
    return [snapshot(spec_cache, events, q) for q in data["queries"]]


if __name__ == "__main__":
    json.dump([report(data) for data in json.load(sys.stdin)], sys.stdout)
