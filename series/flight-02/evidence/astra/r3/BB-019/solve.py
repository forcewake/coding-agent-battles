"""Rebuild marketplace payout statements from the processor journal."""
import json
import sys
from collections import Counter, defaultdict, deque
from fractions import Fraction


def rounded(numerator, denominator):
    whole, remainder = divmod(numerator, denominator)
    twice = 2 * remainder
    return whole + (twice > denominator or (twice == denominator and whole % 2 == 1))


def allocation(capture):
    p, q = capture["rate"]
    total = rounded(capture["amount"] * p, q)
    weights = capture["weights"]
    divisor = sum(weights.values())
    credits = {}
    ranking = []
    for name, weight in weights.items():
        credits[name], remainder = divmod(total * weight, divisor)
        ranking.append((-remainder, name))
    for _, name in sorted(ranking)[:total - sum(credits.values())]:
        credits[name] += 1
    return total, credits


def balances(capture, left):
    total, credits = allocation(capture)
    amount = capture["amount"]
    debit = rounded(total * (amount - left), amount)
    if not debit:
        return credits
    if debit == total:
        return dict.fromkeys(credits, 0)

    # Count all labels <= debit / total. Each count differs from the
    # proportional share by at most 1/2, so only O(payees) fixes are needed.
    taken = {name: (2 * n * debit + total) // (2 * total)
             for name, n in credits.items()}
    difference = debit - sum(taken.values())
    for _ in range(abs(difference)):
        if difference > 0:
            _, name = min((Fraction(2 * taken[k] + 1, 2 * n), k)
                          for k, n in credits.items() if taken[k] < n)
            taken[name] += 1
        else:
            _, name = max((Fraction(2 * taken[k] - 1, 2 * n), k)
                          for k, n in credits.items() if taken[k])
            taken[name] -= 1
    return {name: n - taken[name] for name, n in credits.items()}


def snapshot(events, query):
    seen, through = query
    winners = {}
    for position, event in enumerate(events[:seen]):
        key = event["id"]
        if key not in winners or event["rev"] > winners[key][1]["rev"]:
            winners[key] = (position, event)

    queues = defaultdict(deque)
    available = Counter()
    remaining = {}
    rejected = []
    captures = []
    for _, event in sorted(winners.values(), key=lambda pair: (pair[1]["at"], pair[0])):
        if event["op"] == "void" or event["at"] > through:
            continue
        key = event["id"]
        group = (event["order"], event["src"])
        amount = event["amount"]
        if event["op"] == "capture":
            captures.append(event)
            queues[group].append(key)
            remaining[key] = amount
            available[group] += amount
        elif available[group] < amount:
            rejected.append(key)
        else:
            available[group] -= amount
            queue = queues[group]
            while amount:
                lot = queue[0]
                used = min(amount, remaining[lot])
                amount -= used
                remaining[lot] -= used
                if not remaining[lot]:
                    del remaining[lot]
                    queue.popleft()

    # Refund acceptance depends only on source balances. Settle each
    # destination once at the final cumulative consumption of its lot.
    net = defaultdict(Counter)
    for capture in captures:
        net[capture["dst"]].update(balances(capture, remaining.get(capture["id"], 0)))
    return {"net": net, "open": remaining, "rejected": rejected}


def report(data):
    return [snapshot(data["events"], query) for query in data["queries"]]


if __name__ == "__main__":
    json.dump([report(data) for data in json.load(sys.stdin)], sys.stdout)
