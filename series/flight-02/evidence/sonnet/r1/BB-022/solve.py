"""Dependency resolver behind the package manager's install command.

Each package is a variable whose values are "absent" (0) or one of its releases,
newest first. Requirements and conflicts are binary constraints; requests only
narrow domains. Reachability needs no constraint: dropping unreachable packages
never breaks a plan and always improves it.

The exact search is branch and bound with arc consistency, splitting into
independent components, a spanning-tree relaxation as bound, and caching.
"""

import heapq
import json
import operator
import sys

OPS = {
    "=": operator.eq, "!=": operator.ne, "<": operator.lt,
    "<=": operator.le, ">": operator.gt, ">=": operator.ge,
}
INF = float("inf")
RANGES = {}


def parse(version):
    return tuple(int(part) for part in version.split("."))


def compile_range(spec):
    compiled = RANGES.get(spec)
    if compiled is None:
        options = []
        for option in spec.split(" || "):
            comparators = []
            for item in option.split():
                if item == "*":
                    continue
                text = item.lstrip("<>=!^")
                op, bound = item[: len(item) - len(text)], parse(text)
                if op == "^":
                    comparators.append((operator.ge, bound))
                    comparators.append((operator.lt, (bound[0] + 1, 0, 0)))
                else:
                    comparators.append((OPS[op], bound))
            options.append(comparators)
        compiled = RANGES[spec] = options
    return compiled


def matches(version, spec):
    return any(all(op(version, bound) for op, bound in option)
               for option in compile_range(spec))


def bits(mask):
    while mask:
        low = mask & -mask
        yield low.bit_length() - 1
        mask ^= low


class Arc:
    """Constraint seen from one end: rows[a] is the set of compatible b."""

    __slots__ = ("rows", "memo")

    def __init__(self, rows):
        self.rows = rows
        self.memo = {}

    def summary(self, mask):
        found = self.memo.get(mask)
        if found is None:
            union, common = 0, -1
            for value in bits(mask):
                union |= self.rows[value]
                common &= self.rows[value]
            found = self.memo[mask] = (union, common)
        return found


class Solver:
    def __init__(self, adj, cost):
        self.adj = adj  # adj[i][j] = Arc from i to j
        self.cost = cost
        self.cache = ({}, {})

    def propagate(self, dom, changed):
        stack = list(changed)
        while stack:
            i = stack.pop()
            for j, arc in self.adj[i].items():
                narrowed = dom[j] & arc.summary(dom[i])[0]
                if narrowed != dom[j]:
                    if not narrowed:
                        return False
                    dom[j] = narrowed
                    stack.append(j)
        return True

    def components(self, variables, dom):
        """Split by constraints that can still be violated."""
        left = set(variables)
        result = []
        for start in variables:
            if start not in left:
                continue
            left.remove(start)
            group, stack, links = [start], [start], {start: []}
            while stack:
                i = stack.pop()
                for j, arc in self.adj[i].items():
                    if j in links or j in left:
                        if dom[j] & ~arc.summary(dom[i])[1]:
                            links[i].append(j)
                            if j in left:
                                left.remove(j)
                                links[j] = []
                                group.append(j)
                                stack.append(j)
            result.append((sorted(group), links))
        return result

    def relax(self, group, links, dom):
        """Exact minimum over a spanning tree of the tightest constraints."""
        root = max(group, key=lambda v: len(links[v]))
        parent = {root: None}
        order = []
        frontier = [(0, 0, root, None)]
        done = set()
        tick = 0
        while frontier:
            _, _, v, above = heapq.heappop(frontier)
            if v in done:
                continue
            done.add(v)
            parent[v] = above
            order.append(v)
            for w in links[v]:
                if w not in done:
                    tick += 1
                    arc = self.adj[v][w]
                    loose = sum((arc.rows[a] & dom[w]).bit_count() for a in bits(dom[v]))
                    ratio = loose / (dom[v].bit_count() * dom[w].bit_count())
                    heapq.heappush(frontier, (ratio, tick, w, v))

        total = {v: {a: self.cost[v][a] for a in bits(dom[v])} for v in group}
        choice = {}
        for v in reversed(order):
            above = parent[v]
            if above is None:
                continue
            ranked = sorted(total[v], key=total[v].__getitem__)
            rows = self.adj[above][v].rows
            best = choice[v] = {}
            for a in total[above]:
                for b in ranked:
                    if rows[a] >> b & 1:
                        best[a] = b
                        total[above][a] += total[v][b]
                        break
                else:
                    total[above][a] = INF
        value = min(total[root], key=total[root].__getitem__)
        bound = total[root][value]
        if bound == INF:
            return INF, None
        assign = {root: value}
        for v in order[1:]:
            assign[v] = choice[v][assign[parent[v]]]
        return bound, assign

    def solve(self, variables, dom, upper, first):
        """Best (cost, assignment) below upper, or the first one if asked."""
        total, assign, hard = 0, {}, []
        for group, links in self.components(variables, dom):
            if len(group) == 1:
                v = group[0]
                value = min(bits(dom[v]), key=self.cost[v].__getitem__)
                assign[v] = value
                total += self.cost[v][value]
                continue
            key = tuple((v, dom[v]) for v in group)
            known = self.cache[first].get(key)
            if known is not None and known[1] is not None:
                total += known[0]
                assign.update(known[1])
                continue
            bound, guess = self.relax(group, links, dom)
            if known is not None:
                bound = max(bound, known[0])
            if guess is None:
                return None
            hard.append((group, links, key, bound, guess))
        pending = sum(item[3] for item in hard)
        if total + pending >= upper:
            return None
        for group, links, key, bound, guess in hard:
            pending -= bound
            found = self.branch(group, links, key, dom, bound, guess,
                                upper - total - pending, first)
            if found is None:
                return None
            total += found[0]
            assign.update(found[1])
        return (total, assign) if total < upper else None

    def branch(self, group, links, key, dom, bound, guess, upper, first):
        if bound >= upper:
            return None
        broken = dict.fromkeys(group, 0)
        for v in group:
            for w in links[v]:
                if not self.adj[v][w].rows[guess[v]] >> guess[w] & 1:
                    broken[v] += 1
        pick = max(group, key=lambda v: (broken[v], len(links[v]), -dom[v].bit_count()))
        if not broken[pick]:
            self.cache[first][key] = (bound, guess)
            return bound, guess

        best = None
        limit = upper
        values = sorted(bits(dom[pick]),
                        key=lambda a: (a != guess[pick], self.cost[pick][a]))
        for value in values:
            child = dom[:]
            child[pick] = 1 << value
            if not self.propagate(child, [pick]):
                continue
            found = self.solve(group, child, limit, first)
            if found is not None:
                best, limit = found, found[0]
                if first or limit <= bound:
                    break
        if best is None:
            previous = self.cache[first].get(key)
            floor = upper if previous is None else max(upper, previous[0])
            self.cache[first][key] = (floor, None)
        else:
            self.cache[first][key] = best
        return best


def answer(index, query, parsed):
    requests, overrides, locked = query["requests"], query["overrides"], query["locked"]
    locks = {name: parse(version) for name, version in locked.items()}

    # Packages that any install request could ever pull in.
    seen = set()
    stack = [r["name"] for r in requests if r["op"] == "install"]
    while stack:
        name = stack.pop()
        if name in seen or name not in parsed:
            continue
        seen.add(name)
        for _, release in parsed[name]:
            stack.extend(release["requires"])
    names = sorted(seen)
    number = {name: i for i, name in enumerate(names)}
    count = len(names)

    base = []
    needs, bans, cost = [], [], []
    width = 4 * count
    for i, name in enumerate(names):
        releases = parsed[name]
        mask = 1
        need_i, ban_i = [{}], [{}]
        cost_i = [0]
        lag = 0
        for a, (version, release) in enumerate(releases, 1):
            yanked = release.get("yanked", False)
            changed = name in locks and version != locks[name]
            primary = changed * 10**8 + lag * 10**4 + 1
            cost_i.append((primary << width) + (a << 4 * (count - 1 - i)))
            lag += not yanked
            usable = not yanked or locks.get(name) == version
            need, ban = {}, {}
            for other, spec in release["requires"].items():
                spec = overrides.get(other, spec)
                if other == name:
                    usable = usable and matches(version, spec)
                elif other not in number:
                    usable = False
                else:
                    allowed = 0
                    for b, (candidate, _) in enumerate(parsed[other], 1):
                        if matches(candidate, spec):
                            allowed |= 1 << b
                    need[number[other]] = allowed
            for other, spec in release["conflicts"].items():
                if other != name and other in number:
                    banned = 0
                    for b, (candidate, _) in enumerate(parsed[other], 1):
                        if matches(candidate, spec):
                            banned |= 1 << b
                    ban[number[other]] = banned
            if usable:
                mask |= 1 << a
            need_i.append(need)
            ban_i.append(ban)
        base.append(mask)
        needs.append(need_i)
        bans.append(ban_i)
        cost.append(cost_i)

    tables = {}

    def table(i, j):
        key = (i, j)
        if key not in tables:
            full = (1 << len(cost[j])) - 1
            tables[key] = [full] * len(cost[i])
        return tables[key]

    for i in range(count):
        for a in range(1, len(cost[i])):
            for j, allowed in needs[i][a].items():
                table(i, j)[a] &= allowed
                back = table(j, i)
                for b in range(len(cost[j])):
                    if not allowed >> b & 1:
                        back[b] &= ~(1 << a)
            for j, banned in bans[i][a].items():
                table(i, j)[a] &= ~banned
                back = table(j, i)
                for b in bits(banned):
                    back[b] &= ~(1 << a)
    adj = [{} for _ in range(count)]
    for (i, j), rows in tables.items():
        adj[i][j] = Arc(rows)
    solver = Solver(adj, cost)

    def domains(chosen):
        dom = base[:]
        for position in chosen:
            request = requests[position]
            name, spec = request["name"], request["range"]
            install = request["op"] == "install"
            if install:
                spec = overrides.get(name, spec)
                if name not in parsed:
                    return None
                if name not in number:  # not asked for by this subset's closure
                    return None
            elif name not in number:
                continue
            i = number[name]
            matching = 0
            for a, (version, _) in enumerate(parsed[name], 1):
                if matches(version, spec):
                    matching |= 1 << a
            dom[i] &= matching if install else ~matching
            if not dom[i]:
                return None
        if not solver.propagate(dom, range(count)):
            return None
        return dom

    def run(chosen, first):
        dom = domains(chosen)
        if dom is None:
            return None
        return solver.solve(list(range(count)), dom, INF, first)

    everything = range(len(requests))
    found = run(everything, False)
    if found is None:
        return {"core": smallest_core(len(requests), requests, names, parsed,
                                      lambda chosen: run(chosen, True))}

    plan, changed, lag, = {}, 0, 0
    for i, a in found[1].items():
        if a:
            name = names[i]
            version, release = parsed[name][a - 1]
            plan[name] = release["version"]
            changed += name in locks and locks[name] != version
            lag += sum(not other.get("yanked", False) for _, other in parsed[name][: a - 1])
    return {"plan": plan, "score": [changed, lag, len(plan)]}


def hitting_set(corrections, total):
    """Smallest, then lexicographically first, set meeting every correction set."""

    def extend(chosen, start, size, unmet):
        if not unmet:
            return chosen if not size else None
        if not size:
            return None
        used, disjoint = 0, 0
        for item in unmet:
            if not item & used:
                used |= item
                disjoint += 1
        if disjoint > size:
            return None
        last = min(item.bit_length() for item in unmet)  # must be hit by then
        for position in range(start, last):
            result = extend(chosen + [position], position + 1, size - 1,
                            [item for item in unmet if not item >> position & 1])
            if result is not None:
                return result
        return None

    for size in range(1, total + 1):
        result = extend([], 0, size, corrections)
        if result is not None:
            return result
    raise AssertionError("no hitting set")


def smallest_core(total, requests, names, parsed, run):
    """Implicit hitting sets over complements of maximal satisfiable subsets."""
    corrections = []
    while True:
        chosen = hitting_set(corrections, total) if corrections else [0]
        found = run(chosen)
        if found is None:
            return chosen
        kept = list(chosen)
        for position in range(total):
            if position not in kept:
                if run(kept + [position]) is not None:
                    kept.append(position)
        missing = 0
        for position in range(total):
            if position not in kept:
                missing |= 1 << position
        corrections.append(missing)


def resolve_job(job):
    parsed = {
        name: sorted(((parse(r["version"]), r) for r in releases),
                     key=lambda item: item[0], reverse=True)
        for name, releases in job["index"].items()
    }
    return [answer(job["index"], query, parsed) for query in job["queries"]]


def main():
    sys.setrecursionlimit(10000)
    jobs = json.load(sys.stdin)
    json.dump([resolve_job(job) for job in jobs], sys.stdout)


if __name__ == "__main__":
    main()
