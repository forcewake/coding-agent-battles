"""Rebuild marketplace payout statements from the processor journal."""

import json
import sys


def round_half_even(num, den):
    q, r = divmod(num, den)
    twice = r * 2
    if twice > den or (twice == den and (q & 1)):
        q += 1
    return q


def cumulative_debits(n_list, names, total_t, d_units):
    """Return per-payee cumulative debited units among first d_units of merged lot units."""
    m = len(n_list)
    if d_units <= 0:
        return [0] * m
    if d_units >= total_t:
        return list(n_list)

    max_q = 2 * max(n_list)
    two_n = [2 * n for n in n_list]

    l_num, l_den = 0, 1
    r_num, r_den = 1, 1
    while True:
        m_num = l_num + r_num
        m_den = l_den + r_den
        if m_den > max_q:
            break
        den2 = m_den + m_den
        cnt = 0
        for tn in two_n:
            cnt += (tn * m_num + m_den) // den2
        if cnt >= d_units:
            r_num, r_den = m_num, m_den
        else:
            l_num, l_den = m_num, m_den

    den2 = r_den + r_den
    lt = [(tn * r_num + r_den - 1) // den2 for tn in two_n]
    le = [(tn * r_num + r_den) // den2 for tn in two_n]

    cnt_lt_total = sum(lt)
    extra_budget = d_units - cnt_lt_total
    at_f = [i for i in range(m) if le[i] > lt[i]]
    at_f.sort(key=lambda i: names[i])

    res = list(lt)
    for i in at_f[:extra_budget]:
        res[i] += 1
    return res


def snapshot(events, query):
    seen, through = query
    winners = {}
    for pos, e in enumerate(events[:seen]):
        cur = winners.get(e["id"])
        if cur is None or e["rev"] > cur[0]:
            winners[e["id"]] = (e["rev"], pos, e)

    replay = [
        (e["at"], pos, e)
        for rev, pos, e in winners.values()
        if e["op"] != "void" and e["at"] <= through
    ]
    replay.sort(key=lambda x: (x[0], x[1]))

    net = {}
    lots = []
    lots_by_key = {}
    rejected = []

    for _at, _pos, e in replay:
        if e["op"] == "capture":
            a = e["amount"]
            p, q = e["rate"]
            dst = e["dst"]
            t_credit = round_half_even(a * p, q)
            weights = e["weights"]
            total_w = sum(weights.values())

            alloc = {}
            bases = {}
            rems = {}
            for name, w in weights.items():
                raw = t_credit * w
                b = raw // total_w
                bases[name] = b
                rems[name] = raw % total_w
                alloc[name] = b
            leftover = t_credit - sum(bases.values())
            order_payees = sorted(weights.keys(), key=lambda name: (-rems[name], name))
            for name in order_payees[:leftover]:
                alloc[name] += 1

            dst_net = net.setdefault(dst, {})
            for name, credit in alloc.items():
                dst_net[name] = dst_net.get(name, 0) + credit

            lot = {
                "id": e["id"],
                "A": a,
                "rem_src": a,
                "dst": dst,
                "T": t_credit,
                "names": list(alloc.keys()),
                "n_list": [alloc[name] for name in alloc],
                "alloc_sum": t_credit,
            }
            lots.append(lot)
            key = (e["order"], e["src"])
            lots_by_key.setdefault(key, []).append(lot)
        elif e["op"] == "refund":
            key = (e["order"], e["src"])
            cand_lots = lots_by_key.get(key, [])
            avail = sum(lot["rem_src"] for lot in cand_lots)
            need = e["amount"]
            if need > avail:
                rejected.append(e["id"])
                continue
            for lot in cand_lots:
                if need == 0:
                    break
                rem = lot["rem_src"]
                if rem == 0:
                    continue
                take = need if need < rem else rem
                lot["rem_src"] = rem - take
                need -= take

    for lot in lots:
        f_used = lot["A"] - lot["rem_src"]
        if f_used == 0 or lot["T"] == 0:
            continue
        d_units = round_half_even(lot["T"] * f_used, lot["A"])
        debits = cumulative_debits(lot["n_list"], lot["names"], lot["T"], d_units)
        dst_net = net[lot["dst"]]
        for name, deb in zip(lot["names"], debits):
            dst_net[name] -= deb

    open_map = {lot["id"]: lot["rem_src"] for lot in lots if lot["rem_src"] > 0}
    return {"net": net, "open": open_map, "rejected": rejected}


def report(data):
    return [snapshot(data["events"], query) for query in data["queries"]]


if __name__ == "__main__":
    json.dump([report(data) for data in json.load(sys.stdin)], sys.stdout)
