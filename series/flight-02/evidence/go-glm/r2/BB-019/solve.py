"""Rebuild marketplace payout statements from the processor journal."""

import json
import sys


def rhe(num, den):
    """Round num/den to the nearest integer, exact halves to even."""
    quot, rem = divmod(num, den)
    if 2 * rem > den or (2 * rem == den and quot & 1):
        quot += 1
    return quot


def units_in_range(names, credits, total, i, d_lo, d_hi):
    """Count payee i's units sitting at merged positions in (d_lo, d_hi].

    Unit (i, c) carries the fraction (2c-1)/(2*credits[i]); the merged order
    sorts by fraction with ties on ascending payee name. The position of a
    unit is computed in closed form, so no monetary unit is ever iterated.
    """
    n_i = credits[i]
    if d_hi <= 0 or n_i <= 0:
        return 0
    m = len(names)
    name_i = names[i]

    def pos(c):
        acc = c
        vnum = 2 * c - 1
        for j in range(m):
            if j == i:
                continue
            mark = vnum * credits[j]
            acc += ((mark - 1) // n_i + 1) // 2
            if mark % n_i == 0 and (mark // n_i) & 1 and names[j] < name_i:
                acc += 1
        return acc

    hi = ((2 * d_hi + 3 * m) * n_i + total) // (2 * total) + 1
    if hi > n_i:
        hi = n_i
    stop_hi = ((2 * d_hi - 3 * m - 4) * n_i + total) // (2 * total)
    if stop_hi < 1:
        stop_hi = 1
    seen_hi = 0
    c = hi
    while c >= stop_hi:
        if pos(c) <= d_hi:
            seen_hi = c
            break
        c -= 1
    if not seen_hi:
        return 0
    if d_lo <= 0:
        return seen_hi
    stop_lo = ((2 * d_lo - 3 * m - 4) * n_i + total) // (2 * total)
    if stop_lo < 1:
        stop_lo = 1
    c = seen_hi
    while c >= stop_lo:
        if pos(c) <= d_lo:
            return seen_hi - c
        c -= 1
    return seen_hi


def snapshot(events, seen, through):
    """Rebuild the statement for the first `seen` arrivals up to `through`."""
    win = {}
    for idx, event in enumerate(events[:seen]):
        held = win.get(event["id"])
        if held is None or event["rev"] > held[0]:
            win[event["id"]] = (event["rev"], idx, event)
    replay = sorted(
        (event["at"], idx, event)
        for _rev, idx, event in win.values()
        if event["op"] != "void" and event["at"] <= through
    )

    net = {}
    lots = []
    rejected = []

    for _at, _idx, event in replay:
        if event["op"] == "capture":
            p, q = event["rate"]
            amount = event["amount"]
            total = rhe(amount * p, q)
            weights = event["weights"]
            weight_sum = sum(weights.values())
            names = sorted(weights)
            base = {}
            for name in names:
                product = total * weights[name]
                base[name] = product // weight_sum
            extra = total - sum(base.values())
            if extra:
                ranked = sorted(
                    names,
                    key=lambda nm: (-(total * weights[nm]) % weight_sum, nm),
                )
                for k in range(extra):
                    base[ranked[k]] += 1
            book = net.setdefault(event["dst"], {})
            for name in names:
                book[name] = book.get(name, 0) + base[name]
            lots.append({
                "id": event["id"],
                "order": event["order"],
                "src": event["src"],
                "dst": event["dst"],
                "amount": amount,
                "total": total,
                "names": names,
                "credits": [base[name] for name in names],
                "used": 0,
            })
            continue

        need = event["amount"]
        order_id = event["order"]
        src = event["src"]
        avail = 0
        for lot in lots:
            if lot["order"] == order_id and lot["src"] == src:
                avail += lot["amount"] - lot["used"]
                if avail >= need:
                    break
        if avail < need:
            rejected.append(event["id"])
            continue
        for lot in lots:
            if need == 0:
                break
            if lot["order"] != order_id or lot["src"] != src:
                continue
            free = lot["amount"] - lot["used"]
            if free == 0:
                continue
            take = need if need < free else free
            used_old = lot["used"]
            used_new = used_old + take
            d_old = rhe(lot["total"] * used_old, lot["amount"])
            d_new = rhe(lot["total"] * used_new, lot["amount"])
            if d_new > d_old:
                book = net[lot["dst"]]
                names = lot["names"]
                credits = lot["credits"]
                for i, name in enumerate(names):
                    if credits[i] == 0:
                        continue
                    delta = units_in_range(names, credits, lot["total"],
                                           i, d_old, d_new)
                    if delta:
                        book[name] -= delta
            lot["used"] = used_new
            need -= take

    open_lots = {
        lot["id"]: lot["amount"] - lot["used"]
        for lot in lots
        if lot["used"] < lot["amount"]
    }
    return {"net": net, "open": open_lots, "rejected": rejected}


def main():
    reports = json.load(sys.stdin)
    json.dump(
        [[snapshot(data["events"], seen, through) for seen, through in data["queries"]]
         for data in reports],
        sys.stdout,
    )


if __name__ == "__main__":
    main()
