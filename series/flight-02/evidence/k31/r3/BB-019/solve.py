"""Rebuild marketplace payout statements from the processor journal."""

import json
import sys


def rounded(numerator, denominator):
    """Round a nonnegative exact fraction to nearest, with ties to even."""
    whole, remainder = divmod(numerator, denominator)
    twice = remainder * 2
    if twice > denominator or (twice == denominator and whole & 1):
        whole += 1
    return whole


def split_credit(total, weights):
    divisor = sum(weights.values())
    credits = {}
    remainders = []
    for payee, weight in weights.items():
        product = total * weight
        credits[payee], remainder = divmod(product, divisor)
        remainders.append((-remainder, payee))
    left = total - sum(credits.values())
    remainders.sort()
    for _, payee in remainders[:left]:
        credits[payee] += 1
    return credits


def debit_counter(credits):
    """Build a counter for each payee's units in a merged fractional order."""
    entries = sorted(credits.items())
    total = sum(amount for _, amount in entries)

    def counts(debit):
        if debit <= 0:
            return [0] * len(entries)
        if debit >= total:
            return [amount for _, amount in entries]

        answer = []
        for i, (name, amount) in enumerate(entries):
            ni = amount
            if ni == 0:
                answer.append(0)
                continue

            def rank(k):
                odd = 2 * k - 1
                result = 1
                for j, (other_name, nj) in enumerate(entries):
                    if nj == 0:
                        continue
                    product = odd * nj
                    # Positive odd b with b / (2nj) < odd / (2ni).
                    result += ((product + ni - 1) // ni) // 2
                    if j < i and product % ni == 0:
                        other_odd = product // ni
                        if other_odd & 1:
                            result += 1
                return result

            low, high = 0, ni
            while low < high:
                middle = (low + high + 1) // 2
                if rank(middle) <= debit:
                    low = middle
                else:
                    high = middle - 1
            answer.append(low)
        return answer

    return entries, counts


def snapshot(events, query):
    seen, through = query
    winners = {}
    for arrival, event in enumerate(events[:seen]):
        previous = winners.get(event["id"])
        if previous is None or event["rev"] > previous[0]:
            winners[event["id"]] = (event["rev"], arrival, event)

    replay = [record for record in winners.values()
              if record[2]["op"] != "void" and record[2]["at"] <= through]
    replay.sort(key=lambda record: (record[2]["at"], record[1]))

    net = {}
    lots = []
    rejected = []
    for _, _, event in replay:
        if event["op"] == "capture":
            amount = event["amount"]
            p, q = event["rate"]
            total = rounded(amount * p, q)
            credits = split_credit(total, event["weights"])
            balances = net.setdefault(event["dst"], {})
            for payee, credit in credits.items():
                balances[payee] = balances.get(payee, 0) + credit
            entries, counter = debit_counter(credits)
            lots.append({
                "id": event["id"], "order": event["order"], "src": event["src"],
                "dst": event["dst"], "amount": amount, "total": total,
                "remaining": amount, "entries": entries, "counter": counter,
            })
            continue

        needed = event["amount"]
        available = sum(lot["remaining"] for lot in lots
                        if lot["order"] == event["order"]
                        and lot["src"] == event["src"])
        if available < needed:
            rejected.append(event["id"])
            continue

        for lot in lots:
            if needed == 0:
                break
            if (lot["remaining"] == 0 or lot["order"] != event["order"]
                    or lot["src"] != event["src"]):
                continue
            consumed = min(needed, lot["remaining"])
            before = lot["amount"] - lot["remaining"]
            after = before + consumed
            old_debit = rounded(lot["total"] * before, lot["amount"])
            new_debit = rounded(lot["total"] * after, lot["amount"])
            old_counts = lot["counter"](old_debit)
            new_counts = lot["counter"](new_debit)
            balances = net[lot["dst"]]
            for index, (payee, _) in enumerate(lot["entries"]):
                balances[payee] -= new_counts[index] - old_counts[index]
            lot["remaining"] -= consumed
            needed -= consumed

    return {
        "net": net,
        "open": {lot["id"]: lot["remaining"] for lot in lots if lot["remaining"]},
        "rejected": rejected,
    }


def report(data):
    return [snapshot(data["events"], query) for query in data["queries"]]


if __name__ == "__main__":
    json.dump([report(data) for data in json.load(sys.stdin)], sys.stdout)
