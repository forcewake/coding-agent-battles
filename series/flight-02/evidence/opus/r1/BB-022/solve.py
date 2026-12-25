"""Dependency resolver behind the package manager's install command."""

import json
import operator
import sys
from functools import lru_cache
from itertools import combinations

OPS = {
    "=": operator.eq, "!=": operator.ne, "<": operator.lt,
    "<=": operator.le, ">": operator.gt, ">=": operator.ge,
}
HUGE = 1 << 600
MISSING = object()


def parse(version):
    return tuple(int(part) for part in version.split("."))


@lru_cache(maxsize=None)
def parse_range(spec):
    """Alternatives, each a list of (operator, bound) tests."""
    options = []
    for option in spec.split(" || "):
        tests = []
        for item in option.split():
            if item == "*":
                continue
            text = item.lstrip("<>=!^")
            op, bound = item[:-len(text)], parse(text)
            if op == "^":
                tests.append((operator.ge, bound))
                tests.append((operator.lt, (bound[0] + 1, 0, 0)))
            else:
                tests.append((OPS[op], bound))
        options.append(tests)
    return options


def bits(mask):
    while mask:
        low = mask & -mask
        yield low.bit_length() - 1
        mask ^= low


class Edge:
    """Allowed target values for each source value, with unions memoised."""

    def __init__(self, rows):
        self.rows = rows
        self.memo = {}

    def look(self, domain):
        union, common = 0, -1
        for value in bits(domain):
            union |= self.rows[value]
            common &= self.rows[value]
        self.memo[domain] = found = (union, common)
        return found


class Catalog:
    """One index. Value 0 means absent, value k the k-th newest release."""

    def __init__(self, index):
        self.names = sorted(index)
        self.ids = {name: i for i, name in enumerate(self.names)}
        self.releases, self.versions, self.full = [], [], []
        self.yanked, self.lag, self.value = [], [], []
        for name in self.names:
            ordered = sorted(index[name], key=lambda r: parse(r["version"]), reverse=True)
            self.releases.append(ordered)
            self.versions.append([parse(r["version"]) for r in ordered])
            self.value.append({r["version"]: i for i, r in enumerate(ordered, 1)})
            self.full.append((2 << len(ordered)) - 1)
            yanked, lag, newer = 0, [0], 0
            for i, release in enumerate(ordered, 1):
                lag.append(newer)
                if release.get("yanked"):
                    yanked |= 1 << i
                else:
                    newer += 1
            self.yanked.append(yanked)
            self.lag.append(lag)
        self.masks = {}
        self.pairs = {}
        self.networks = {}
        self.linked = [set() for _ in self.names]
        for p, releases in enumerate(self.releases):
            for release in releases:
                for other in (*release["requires"], *release["conflicts"]):
                    q = self.ids.get(other)
                    if q is not None and q != p:
                        self.linked[p].add(q)
                        self.linked[q].add(p)

    def mask(self, p, spec):
        """Bits of the releases of p inside a range."""
        key = p, spec
        found = self.masks.get(key)
        if found is None:
            found = 0
            options = parse_range(spec)
            for i, version in enumerate(self.versions[p], 1):
                if any(all(op(version, bound) for op, bound in tests) for tests in options):
                    found |= 1 << i
            self.masks[key] = found
        return found

    def rows(self, p, q, override):
        """What the releases of p alone demand of q."""
        name, full = self.names[q], self.full[q]
        rows = [full]
        for release in self.releases[p]:
            allowed = full
            if name in release["requires"]:
                spec = release["requires"][name] if override is None else override
                allowed = self.mask(q, spec)
            if name in release["conflicts"]:
                allowed &= ~self.mask(q, release["conflicts"][name])
            rows.append(allowed)
        return rows

    def pair(self, p, q, over_p, over_q):
        """The combined constraint between p and q, seen from both ends."""
        key = p, q, over_p, over_q
        found = self.pairs.get(key)
        if found is None:
            forward, back = self.rows(p, q, over_q), self.rows(q, p, over_p)
            ahead, behind = forward[:], back[:]
            for v, allowed in enumerate(forward):
                for w in bits(self.full[q] & ~allowed):
                    behind[w] &= ~(1 << v)
            for w, allowed in enumerate(back):
                for v in bits(self.full[p] & ~allowed):
                    ahead[v] &= ~(1 << w)
            found = self.pairs[key] = Edge(ahead), Edge(behind)
        return found

    def network(self, overrides):
        chosen = {self.ids[n]: spec for n, spec in overrides.items() if n in self.ids}
        key = tuple(sorted(chosen.items()))
        if key not in self.networks:
            self.networks[key] = Network(self, chosen)
        return self.networks[key]


class Network:
    """All pairwise constraints of an index under one set of overrides.

    A state is a list of domains, one bitmask of values per package.
    """

    def __init__(self, catalog, overrides):
        self.catalog = catalog
        self.overrides = overrides
        count = len(catalog.names)
        self.links = [[] for _ in range(count)]
        self.usable = []
        self.needs = []
        self.need_memo = [{} for _ in range(count)]
        self.sat_cache = {}
        self.bases = {}
        for p in range(count):
            usable, needs = 1, [0]
            for value, release in enumerate(catalog.releases[p], 1):
                ok, need = True, 0
                for name, spec in release["requires"].items():
                    q = catalog.ids.get(name)
                    if q is None:
                        ok = False
                    elif q == p:
                        ok = ok and catalog.mask(p, overrides.get(p, spec)) >> value & 1
                    else:
                        need |= 1 << q
                needs.append(need)
                if ok:
                    usable |= 1 << value
            self.usable.append(usable)
            self.needs.append(needs)
            for q in catalog.linked[p]:
                if p < q:
                    ahead, behind = catalog.pair(p, q, overrides.get(p), overrides.get(q))
                    self.links[p].append((q, ahead, ahead.memo))
                    self.links[q].append((p, behind, behind.memo))

    def base(self, locked):
        """Domains before any request, made arc consistent."""
        catalog, domains = self.catalog, []
        for p, usable in enumerate(self.usable):
            barred = catalog.yanked[p]
            if barred:
                barred &= ~(1 << catalog.value[p].get(locked.get(catalog.names[p]), 0))
            domains.append(usable & ~barred)
        key = tuple(domains)
        if key not in self.bases:
            self.propagate(domains, list(range(len(domains))))
            self.bases[key] = domains
        return self.bases[key]

    def propagate(self, dom, stack):
        """Remove unsupported values; False when some package has none left."""
        links = self.links
        queued = 0
        for p in stack:
            queued |= 1 << p
        while stack:
            p = stack.pop()
            queued ^= 1 << p
            domain = dom[p]
            for q, edge, memo in links[p]:
                found = memo.get(domain) or edge.look(domain)
                old = dom[q]
                new = old & found[0]
                if new != old:
                    if not new:
                        return False
                    dom[q] = new
                    if not queued >> q & 1:
                        queued |= 1 << q
                        stack.append(q)
        return True

    def split(self, dom, group):
        """Drop packages nothing can require, then find independent parts."""
        open_mask = 0
        reached = []
        for v in group:
            if dom[v] & 1:
                open_mask |= 1 << v
            else:
                reached.append(v)
        for p in reached:
            memo, domain = self.need_memo[p], dom[p]
            need = memo.get(domain)
            if need is None:
                need = 0
                for value in bits(domain):
                    need |= self.needs[p][value]
                memo[domain] = need
            need &= open_mask
            if need:
                open_mask ^= need
                reached.extend(bits(need))
        for v in bits(open_mask):
            dom[v] = 1
        todo = 0
        for v in reached:
            if dom[v] & (dom[v] - 1):
                todo |= 1 << v
        parts = []
        for v in reached:
            if not todo >> v & 1:
                continue
            todo ^= 1 << v
            part = [v]
            for p in part:
                if not todo:
                    break
                domain = dom[p]
                for q, edge, memo in self.links[p]:
                    if todo >> q & 1:
                        found = memo.get(domain) or edge.look(domain)
                        if dom[q] & ~found[1]:
                            todo ^= 1 << q
                            part.append(q)
            part.sort()
            parts.append(part)
        if len(parts) > 1:
            parts.sort(key=len)
        return parts

    # Feasibility only. Plans are lists of (package, value).

    def satisfy(self, dom, group):
        parts = self.split(dom, group)
        plan = [(v, dom[v].bit_length() - 1) for v in group
                if dom[v] > 1 and not dom[v] & (dom[v] - 1)]
        for part in parts:
            found = self.satisfy_part(dom, part)
            if found is None:
                return None
            plan += found
        return plan

    def satisfy_part(self, dom, part):
        key = tuple([v << 16 | dom[v] for v in part])
        found = self.sat_cache.get(key, MISSING)
        if found is not MISSING:
            return found
        links = self.links
        pick = min((v for v in part if not dom[v] & 1),
                   key=lambda v: (dom[v].bit_count(), -len(links[v])))
        found = None
        for value in bits(dom[pick]):
            trial = dom[:]
            trial[pick] = 1 << value
            if self.propagate(trial, [pick]):
                found = self.satisfy(trial, part)
                if found is not None:
                    break
        self.sat_cache[key] = found
        return found


class Optimizer:
    """Branch and bound over independent parts.

    Every objective, tie-break included, is one integer that sums over
    packages, so parts can be solved separately. The bound solves a spanning
    tree of the part's constraints exactly and ignores the others.
    """

    def __init__(self, net, cost):
        self.net = net
        self.cost = cost
        self.exact = {}
        self.lower = {}
        self.cheapest = [{} for _ in cost]

    def floor(self, dom, part):
        """A quick lower bound for one part."""
        key = tuple([v << 16 | dom[v] for v in part])
        found = self.exact.get(key)
        if found:
            return found[0]
        total = 0
        for v in part:
            memo, domain = self.cheapest[v], dom[v]
            least = memo.get(domain)
            if least is None:
                least = memo[domain] = min(self.cost[v][b] for b in bits(domain))
            total += least
        return max(total, self.lower.get(key, 0))

    def solve(self, dom, group, limit):
        """Cheapest completion of a consistent state costing under limit."""
        parts = self.net.split(dom, group)
        plan, total = [], 0
        for v in group:
            domain = dom[v]
            if domain > 1 and not domain & (domain - 1):
                value = domain.bit_length() - 1
                plan.append((v, value))
                total += self.cost[v][value]
        floors = [self.floor(dom, part) for part in parts]
        total += sum(floors)
        for part, floor in zip(parts, floors):
            if total >= limit:
                return None
            total -= floor
            found = self.solve_part(dom, part, limit - total)
            if found is None:
                return None
            total += found[0]
            plan += found[1]
        return (total, plan) if total < limit else None

    def solve_part(self, dom, part, limit):
        key = tuple([v << 16 | dom[v] for v in part])
        found = self.exact.get(key, MISSING)
        if found is not MISSING:
            return found if found and found[0] < limit else None
        if self.lower.get(key, 0) >= limit:
            return None
        inside = 0
        for v in part:
            inside |= 1 << v
        active = {}
        for p in part:
            domain = dom[p]
            row = active[p] = []
            for q, edge, memo in self.net.links[p]:
                if inside >> q & 1:
                    found = memo.get(domain) or edge.look(domain)
                    if dom[q] & ~found[1]:
                        row.append((q, edge.rows))
        cost = self.cost
        ranked = {v: sorted([(cost[v][b], b) for b in bits(dom[v])]) for v in part}

        trimmed = self.trim(dom, part, active, ranked)
        if trimmed:
            trial = dom[:]
            for v in trimmed:
                trial[v] = sum(1 << b for _, b in ranked[v])
            found = None
            if self.net.propagate(trial, trimmed):
                found = self.solve(trial, part, limit)
            return self.store(key, found, limit)

        tree = self.tree(part, active, ranked)
        root = part[0]
        table, chosen = self.relax(root, tree, ranked)
        if table[0][0] >= limit:
            self.lower[key] = table[0][0]
            return None
        broken = {}
        for p in part:
            clash = sum(1 for q, rows in active[p] if not rows[chosen[p]] >> chosen[q] & 1)
            if clash:
                broken[p] = clash
        if not broken:
            found = table[0][0], [(v, b) for v, b in chosen.items() if b]
            self.exact[key] = found
            return found

        pick = max(broken, key=lambda v: (broken[v], len(active[v])))
        if pick != root:
            root = pick
            table, _ = self.relax(root, tree, ranked)
        best, best_cost = None, limit
        for bound, value in table:
            if bound >= best_cost:
                break
            trial = dom[:]
            trial[root] = 1 << value
            if self.net.propagate(trial, [root]):
                found = self.solve(trial, part, best_cost)
                if found:
                    best, best_cost = found, found[0]
        return self.store(key, best, limit)

    def store(self, key, found, limit):
        if found:
            self.exact[key] = found
        elif limit >= HUGE:
            self.exact[key] = None
        else:
            self.lower[key] = max(limit, self.lower.get(key, 0))
        return found

    def trim(self, dom, part, active, ranked):
        """Drop values beaten by a cheaper one that is at least as compatible."""
        trimmed = []
        for v in part:
            links = active[v]
            kept = []
            for item in ranked[v]:
                b = item[1]
                for _, a in kept:
                    for q, rows in links:
                        if rows[b] & ~rows[a] & dom[q]:
                            break
                    else:
                        break
                else:
                    kept.append(item)
            if len(kept) < len(ranked[v]):
                ranked[v] = kept
                trimmed.append(v)
        return trimmed

    def tree(self, part, active, ranked):
        """Spanning tree favouring disjoint pairs whose best values clash."""
        edges = []
        for p in part:
            mine = ranked[p]
            for q, rows in active[p]:
                if p < q:
                    theirs = ranked[q]
                    least = theirs[0][0]
                    best = None
                    for c, a in mine:
                        if best is not None and c + least >= best:
                            break
                        allowed = rows[a]
                        for d, b in theirs:
                            if allowed >> b & 1:
                                if best is None or c + d < best:
                                    best = c + d
                                break
                    edges.append((best - mine[0][0] - least, p, q))
        edges.sort(key=lambda edge: edge[0], reverse=True)
        used, first, rest = 0, [], []
        for edge in edges:
            both = 1 << edge[1] | 1 << edge[2]
            if used & both:
                rest.append(edge)
            else:
                used |= both
                first.append(edge)
        leader = {v: v for v in part}
        chosen = {v: set() for v in part}
        left = len(part) - 1
        for _, p, q in first + rest:
            a, b = p, q
            while leader[a] != a:
                leader[a] = leader[leader[a]]
                a = leader[a]
            while leader[b] != b:
                leader[b] = leader[leader[b]]
                b = leader[b]
            if a != b:
                leader[a] = b
                chosen[p].add(q)
                chosen[q].add(p)
                left -= 1
                if not left:
                    break
        return {v: [link for link in active[v] if link[0] in chosen[v]] for v in part}

    def relax(self, root, tree, ranked):
        """Solve the spanning tree; return the root's ranked totals and a plan."""
        order, parent, seen = [root], {root: None}, 1 << root
        for p in order:
            for q, rows in tree[p]:
                if not seen >> q & 1:
                    seen |= 1 << q
                    parent[q] = p, rows
                    order.append(q)
        extra = {v: {} for v in order}
        choice = {}
        for v in reversed(order):
            gained = extra[v]
            table = ranked[v]
            if gained:
                table = sorted([(c + gained[b], b) for c, b in table])
            if v == root:
                break
            p, rows = parent[v]
            above, picks = extra[p], {}
            for _, a in ranked[p]:
                allowed = rows[a]
                for c, b in table:
                    if allowed >> b & 1:
                        above[a] = above.get(a, 0) + c
                        picks[a] = b
                        break
            choice[v] = picks
        chosen = {root: table[0][1]}
        for v in order[1:]:
            chosen[v] = choice[v][chosen[parent[v][0]]]
        return table, chosen


class Query:
    def __init__(self, catalog, query):
        self.catalog = catalog
        self.net = net = catalog.network(query["overrides"])
        self.locked = query["locked"]
        self.base = net.base(self.locked)
        self.everyone = range(len(catalog.names))
        self.count = len(query["requests"])
        self.limits = []  # (package or None, allowed values) per request
        for request in query["requests"]:
            p = catalog.ids.get(request["name"])
            if request["op"] == "install":
                if p is None:
                    self.limits.append((None, 0))
                else:
                    spec = net.overrides.get(p, request["range"])
                    self.limits.append((p, catalog.mask(p, spec)))
            elif p is None:
                self.limits.append((None, 1))
            else:
                self.limits.append((p, catalog.full[p] & ~catalog.mask(p, request["range"])))

    def start(self, kept):
        """Consistent domains with only the kept requests, or None."""
        dom, changed = self.base[:], []
        for i in bits(kept):
            p, allowed = self.limits[i]
            if p is None:
                if not allowed:
                    return None
                continue
            new = dom[p] & allowed
            if not new:
                return None
            if new != dom[p]:
                dom[p] = new
                if p not in changed:
                    changed.append(p)
        return dom if self.net.propagate(dom, changed) else None

    def satisfied(self, kept):
        """Requests met by some plan for the kept ones, or None if there is none."""
        dom = self.start(kept)
        plan = None if dom is None else self.net.satisfy(dom, self.everyone)
        if plan is None:
            return None
        plan, met = dict(plan), 0
        for i, (p, allowed) in enumerate(self.limits):
            if allowed >> plan.get(p, 0) & 1:
                met |= 1 << i
        return met

    def answer(self):
        full = (1 << self.count) - 1
        dom = self.start(full)
        if dom is None or self.net.satisfy(dom[:], self.everyone) is None:
            return {"core": self.core(full)}
        catalog, count = self.catalog, len(self.everyone)
        # Pack changed, lag, size and one tie-break digit per package.
        cost = []
        for p in self.everyone:
            locked = self.locked.get(catalog.names[p])
            keep = catalog.value[p].get(locked)
            row = [0]
            for value in range(1, len(catalog.releases[p]) + 1):
                changed = locked is not None and value != keep
                score = (changed << 16 | catalog.lag[p][value]) << 8 | 1
                row.append(score << 4 * count | value << 4 * (count - 1 - p))
            cost.append(row)
        total, plan = Optimizer(self.net, cost).solve(dom, self.everyone, HUGE)
        total >>= 4 * count
        return {
            "plan": {catalog.names[p]: catalog.releases[p][value - 1]["version"]
                     for p, value in sorted(plan)},
            "score": [total >> 24, total >> 8 & 0xFFFF, total & 0xFF],
        }

    def core(self, full):
        """Smallest, then lexicographically first, unsatisfiable request set."""
        # A request whose removal restores a plan belongs to every core.
        forced, known = 0, []
        for i in range(self.count):
            others = full ^ 1 << i
            if any(others & ~met == 0 for met in known):
                forced |= 1 << i
                continue
            met = self.satisfied(others)
            if met is not None:
                forced |= 1 << i
                known.append(met)
        if self.satisfied(forced) is None:
            return list(bits(forced))

        # Scan candidates in answer order. A bitmap over the subsets of the
        # free requests marks those already known to have a plan.
        free = list(bits(full & ~forced))
        size = ((1 << len(free)) + 7) >> 3
        covered, table = 0, bytes(size)
        wins = losses = 0
        for length in range(1, len(free) + 1):
            for combo in combinations(range(len(free)), length):
                local = 0
                for i in combo:
                    local |= 1 << i
                if table[local >> 3] >> (local & 7) & 1:
                    continue
                kept = forced
                for i in combo:
                    kept |= 1 << free[i]
                met = self.satisfied(kept)
                if met is None:
                    return list(bits(kept))
                # Growing the satisfiable set rules out more candidates.
                if losses < 40 + 8 * wins:
                    for i in free:
                        if not met >> i & 1:
                            more = self.satisfied(met | 1 << i)
                            if more is None:
                                losses += 1
                            else:
                                wins += 1
                                met = more
                down = 1
                for i, request in enumerate(free):
                    if met >> request & 1:
                        down |= down << (1 << i)
                covered |= down
                table = covered.to_bytes(size, "little")
        raise AssertionError("the full request set has no plan")


def main():
    results = []
    for job in json.load(sys.stdin):
        catalog = Catalog(job["index"])
        results.append([Query(catalog, query).answer() for query in job["queries"]])
    json.dump(results, sys.stdout)


if __name__ == "__main__":
    main()
