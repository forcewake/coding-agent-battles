"""Dependency resolver behind the package manager's install command.

A query is a problem over one variable per package: value 0 means absent, value
k means the k-th newest release. Every rule links at most two packages. The
objective is a sum of per-package costs packed into one integer (changed, lag,
size, then one digit per package in name order), so a cost also spells out its
plan and no two plans tie. Reachability needs no rule of its own: dropping
unreachable packages always gives a valid plan with a smaller cost.
"""

import json
import sys
from itertools import combinations

WIDTH = 9                       # absent plus at most eight releases
BITS = [tuple(k for k in range(WIDTH) if m >> k & 1) for m in range(1 << WIDTH)]
INF = 1 << 700
HALF = 1 << 600                 # anything this large is infeasible
FIELD = 12


def parse(version):
    return tuple(int(part) for part in version.split("."))


def parse_range(spec):
    options = []
    for option in spec.split("||"):
        tests = []
        for item in option.split():
            if item == "*":
                continue
            text = item.lstrip("<>=!^")
            tests.append((item[:-len(text)], parse(text)))
        options.append(tests)
    return options


def holds(version, op, bound):
    if op == "^":
        return bound <= version < (bound[0] + 1, 0, 0)
    if op == "=":
        return version == bound
    if op == "!=":
        return version != bound
    if op == "<":
        return version < bound
    if op == "<=":
        return version <= bound
    if op == ">":
        return version > bound
    return version >= bound


# An edge (p to q) is (allowed, extra, serial, memo). allowed[v] is the mask of
# q's values compatible with p = v, and extra[v][w] an additional cost or None.
# Serial 0 marks edges taken directly from the index. Edges live as long as
# their index, so their ids can serve in cache keys.

def summarize(edge, mask):
    """Union and intersection of the masks allowed by the values in mask."""
    allowed = edge[0]
    union, common = 0, (1 << WIDTH) - 1
    for v in BITS[mask]:
        union |= allowed[v]
        common &= allowed[v]
    edge[3][mask] = result = (union, common)
    return result


def propagate(domains, edges, stack):
    """Drop unsupported values. Return False when a package has none left."""
    while stack:
        p = stack.pop()
        mask = domains[p]
        for q, edge in edges[p].items():
            old = domains[q]
            new = old & (edge[3].get(mask) or summarize(edge, mask))[0]
            if new != old:
                if not new:
                    return False
                domains[q] = new
                stack.append(q)
    return True


class Solver:
    """Branch and bound with elimination, component splitting and caching.

    Solutions are costs. A result below the given limit is exact; any other
    result is a lower bound, at least HALF if there is no solution at all.
    With `first` set, any solution will do.
    """

    def __init__(self):
        self.costs = {}
        self.edges = {}
        self.folds = {}
        self.caches = ({}, {})
        self.first = False
        self.marks = []         # distinguishes overridden packages in cache keys

    def cost_row(self, values):
        """Shared copy of a cost list, followed by its serial number."""
        key = tuple(values)
        row = self.costs.get(key)
        if row is None:
            row = self.costs[key] = key + (len(self.costs),)
        return row

    def new_edge(self, allowed, extra):
        key = (tuple(allowed), extra and tuple(map(tuple, extra)))
        edge = self.edges.get(key)
        if edge is None:
            edge = self.edges[key] = key + (len(self.edges) + 1, {})
        return edge

    def solve(self, domains, costs, edges, limit):
        """Solve a propagated state. Takes ownership of domains only."""
        total = 0
        copied = False
        for p in [p for p, m in domains.items() if not m & (m - 1)]:
            v = domains.pop(p).bit_length() - 1
            total += costs[p][v]
            for q, edge in edges[p].items():
                if edge[1] is not None and q in domains:
                    if not copied:
                        costs, copied = dict(costs), True
                    extra, row, mask = edge[1][v], costs[q], domains[q]
                    costs[q] = self.cost_row(
                        [row[w] + extra[w] if mask >> w & 1 else 0 for w in range(WIDTH)])
        picks = {}
        for p, mask in domains.items():
            row = costs[p]
            picks[p] = v = min(BITS[mask], key=row.__getitem__)
            total += row[v]
        if total >= limit:
            return total

        active = {}
        for p, mask in domains.items():
            active[p] = near = {}
            for q, edge in edges[p].items():
                other = domains.get(q)
                if other is not None and (edge[1] is not None or other
                        & ~(edge[3].get(mask) or summarize(edge, mask))[1]):
                    near[q] = edge
        groups, seen = [], set()
        for p in domains:
            if p in seen or not active[p]:
                continue
            seen.add(p)
            group = [p]
            for q in group:
                for r in active[q]:
                    if r not in seen:
                        seen.add(r)
                        group.append(r)
            groups.append(group)
        groups.sort(key=len)
        for group in groups:
            low = sum(costs[p][picks[p]] for p in group)
            total += self.solve_group(group, low, picks, domains, costs, active,
                                      limit - total + low) - low
            if total >= HALF:
                return INF
            if total >= limit:
                return total
        return total

    def solve_group(self, group, low, picks, domains, costs, edges, limit):
        clashes, derived, extras = [], [], 0
        for p in group:
            v = picks[p]
            for q, edge in edges[p].items():
                if p < q:
                    if edge[2]:
                        derived.append((p, q, edge[2]))
                    w = picks[q]
                    if not edge[0][v] >> w & 1:
                        clashes.append((p, q))
                    elif edge[1] is not None and edge[1][v][w]:
                        extras += edge[1][v][w]
                        if not self.first:
                            clashes.append((p, q))
        if not clashes:
            return low + extras

        if not self.first:
            # Disjoint clashing pairs each raise the bound independently.
            used, bound = set(), low
            for p, q in clashes:
                if p in used or q in used:
                    continue
                used.add(p)
                used.add(q)
                allowed, extra = edges[p][q][:2]
                left, right, other = costs[p], costs[q], domains[q]
                if extra is None:
                    pair = min(left[v] + min([right[w] for w in BITS[allowed[v] & other]])
                               for v in BITS[domains[p]])
                else:
                    pair = min(left[v] + min([right[w] + extra[v][w]
                                              for w in BITS[allowed[v] & other]])
                               for v in BITS[domains[p]])
                bound += pair - left[picks[p]] - right[picks[q]]
            if bound >= limit:
                return bound

        marks = self.marks
        key = tuple(sorted([((costs[p][WIDTH] << 10 | marks[p]) << 6 | p) << WIDTH | domains[p]
                            for p in group]))
        if derived:
            derived.sort()
            key = key, tuple(derived)
        cache = self.caches[self.first]
        hit = cache.get(key)
        if hit is not None and (hit[1] or hit[0] >= limit):
            return hit[0]
        result = self.reduce(group, low, picks, clashes, {p: domains[p] for p in group},
                             {p: costs[p] for p in group}, edges, limit)
        if result >= HALF:
            result = INF
        cache[key] = result, result < limit or result >= HALF
        return result

    def reduce(self, group, low, picks, clashes, domains, costs, edges, limit):
        """Eliminate loosely linked packages and dominated values, else branch."""
        base, changed = 0, False
        todo = [p for p in group if len(edges[p]) <= 2]
        while todo:
            p = todo.pop()
            if p not in domains or len(edges[p]) > 2:
                continue
            changed = True
            near = list(edges[p])
            if not near:
                base += min(costs[p][v] for v in BITS[domains[p]])
                del domains[p]
                continue
            if len(near) == 1:
                possible = self.fold_leaf(p, *near, domains, costs, edges)
            else:
                possible = self.fold_link(p, *sorted(near), domains, costs, edges)
            del domains[p], costs[p], edges[p]
            if not possible or not propagate(domains, edges, near[:]):
                return INF
            todo += [q for q in near if len(edges[q]) <= 2]

        for p, mask in domains.items():
            values = self.undominated(mask, costs[p],
                                      [(e[0], e[1], domains[q]) for q, e in edges[p].items()])
            if values != mask:
                domains[p] = values
                changed = True
        if changed:
            return base + self.solve(domains, costs, edges, limit - base)
        return self.branch(low, picks, clashes, domains, costs, edges, limit)

    def fold_leaf(self, p, q, domains, costs, edges):
        """Move p's best reply to each value of q into q's costs."""
        allowed, extra = edges[q].pop(p)[:2]
        mask, own, row = domains[p], costs[p], costs[q]
        values, keep = [0] * WIDTH, 0
        for w in BITS[domains[q]]:
            fits = allowed[w] & mask
            if fits:
                keep |= 1 << w
                if extra is None:
                    values[w] = row[w] + min([own[v] for v in BITS[fits]])
                else:
                    plus = extra[w]
                    values[w] = row[w] + min([own[v] + plus[v] for v in BITS[fits]])
        domains[q], costs[q] = keep, self.cost_row(values)
        return keep

    def fold_link(self, p, q, r, domains, costs, edges):
        """Replace p by an edge between its two neighbours."""
        left, right = edges[q].pop(p), edges[r].pop(p)
        old = edges[q].pop(r, None)
        edges[r].pop(q, None)
        key = (domains[p], domains[q], domains[r], costs[p][WIDTH], costs[q][WIDTH],
               costs[r][WIDTH], id(left), id(right), id(old))
        fold = self.folds.get(key)
        if fold is None:
            fold = self.folds[key] = self.make_link(
                domains[p], costs[p], left, right, old,
                domains[q], costs[q], domains[r], costs[r])
        domains[q], domains[r], costs[q], costs[r], go, back = fold
        if go:
            edges[q][r], edges[r][q] = go, back
        return domains[q]

    def make_link(self, mask, own, left, right, old, mask_q, cost_q, mask_r, cost_r):
        plain = left[1] is None and right[1] is None
        memo, table = {}, {}
        for a in BITS[mask_q]:
            reach = left[0][a] & mask
            row = {}
            for b in BITS[mask_r & old[0][a] if old else mask_r]:
                fits = reach & right[0][b]
                if not fits:
                    continue
                if plain:
                    best = memo.get(fits)
                    if best is None:
                        best = memo[fits] = min([own[v] for v in BITS[fits]])
                else:
                    best = min([own[v] + (left[1][a][v] if left[1] else 0)
                                + (right[1][b][v] if right[1] else 0) for v in BITS[fits]])
                if old and old[1]:
                    best += old[1][a][b]
                row[b] = best
            if row:
                table[a] = row

        # Push as much as possible into single costs to tighten the bounds.
        row_q, row_r = [0] * WIDTH, [0] * WIDTH
        lows = {}
        for a, row in table.items():
            least = min(row.values())
            row_q[a] = cost_q[a] + least
            for b in row:
                row[b] -= least
                if b not in lows or row[b] < lows[b]:
                    lows[b] = row[b]
        for b, least in lows.items():
            row_r[b] = cost_r[b] + least
        go, back = [0] * WIDTH, [0] * WIDTH
        plus = [[0] * WIDTH for _ in range(WIDTH)]
        minus = [[0] * WIDTH for _ in range(WIDTH)]
        soft = False
        for a, row in table.items():
            for b, cost in row.items():
                go[a] |= 1 << b
                back[b] |= 1 << a
                cost -= lows[b]
                if cost:
                    soft = True
                    plus[a][b] = minus[b][a] = cost
        keep_q = sum(1 << a for a in table)
        keep_r = sum(1 << b for b in lows)
        links = None, None
        if soft or any(go[a] != keep_r for a in table):
            links = (self.new_edge(go, plus if soft else None),
                     self.new_edge(back, minus if soft else None))
        return (keep_q, keep_r, self.cost_row(row_q), self.cost_row(row_r), *links)

    def undominated(self, mask, row, links):
        """Drop values that another one can always replace at no extra cost."""
        values = sorted(BITS[mask], key=row.__getitem__)
        for i in range(len(values) - 1, -1, -1):
            v = values[i]
            for u in (values if self.first else values[:i]):
                if u == v or not mask >> u & 1:
                    continue
                slack = row[v] - row[u]
                for allowed, extra, other in links:
                    fits = allowed[v] & other
                    if fits & ~allowed[u]:
                        break
                    if extra is not None and not self.first:
                        mine, theirs = extra[u], extra[v]
                        slack -= max([mine[w] - theirs[w] for w in BITS[fits]])
                        if slack < 0:
                            break
                else:
                    mask ^= 1 << v
                    break
        return mask

    def branch(self, low, picks, clashes, domains, costs, edges, limit):
        clashing = {p for pair in clashes for p in pair}
        p = max(clashing, key=lambda p: (len(edges[p]) / domains[p].bit_count(), -p))
        row = costs[p]
        rest = low - row[picks[p]]
        result = INF
        for v in sorted(BITS[domains[p]], key=row.__getitem__):
            cap = min(limit, result)
            if not self.first and rest + row[v] >= cap:
                result = min(result, rest + row[v])
                break
            child = dict(domains)
            child[p] = 1 << v
            if propagate(child, edges, [p]):
                result = min(result, self.solve(child, costs, edges, cap))
                if self.first and result < HALF:
                    break
        return result


class Index:
    def __init__(self, raw):
        self.names = sorted(raw)
        self.position = {name: p for p, name in enumerate(self.names)}
        count = len(self.names)
        self.labels, self.parsed, self.yanked = [], [], []
        self.ranges, self.masks = {}, {}
        self.rows, self.edges = {}, {}
        self.solver = Solver()
        releases = []
        for name in self.names:
            ordered = sorted(raw[name], key=lambda rel: parse(rel["version"]), reverse=True)
            releases.append(ordered)
            self.labels.append([rel["version"] for rel in ordered])
            self.parsed.append([parse(rel["version"]) for rel in ordered])
            self.yanked.append([bool(rel.get("yanked")) for rel in ordered])

        self.broken = [0] * count                       # values needing unknown names
        self.needs = [{} for _ in range(count)]         # p -> q -> [(value, range)]
        self.clashes = [{} for _ in range(count)]       # p -> q -> value -> mask
        for p, ordered in enumerate(releases):
            for k, rel in enumerate(ordered, 1):
                for name, spec in rel["requires"].items():
                    q = self.position.get(name)
                    if q is None:
                        self.broken[p] |= 1 << k
                    else:
                        self.needs[p].setdefault(q, []).append((k, spec))
                for name, spec in rel["conflicts"].items():
                    q = self.position.get(name)
                    if q is None or q == p:
                        continue
                    mask = self.mask(q, spec)
                    if mask:
                        self.clashes[p].setdefault(q, [0] * WIDTH)[k] |= mask
                        back = self.clashes[q].setdefault(p, [0] * WIDTH)
                        for w in BITS[mask]:
                            back[w] |= 1 << k
        linked = [set(self.needs[p]) | set(self.clashes[p]) for p in range(count)]
        self.needed_by = [[] for _ in range(count)]
        for p in range(count):
            for q in self.needs[p]:
                if q != p:
                    linked[q].add(p)
                    self.needed_by[q].append(p)
        self.links = [{q: self.edge(p, q, {}) for q in sorted(linked[p]) if q != p}
                      for p in range(count)]

    def mask(self, p, spec):
        """Values of package p inside a range."""
        key = p, spec
        mask = self.masks.get(key)
        if mask is None:
            options = self.ranges.get(spec)
            if options is None:
                options = self.ranges[spec] = parse_range(spec)
            mask = 0
            for k, version in enumerate(self.parsed[p], 1):
                if any(all(holds(version, op, bound) for op, bound in tests)
                       for tests in options):
                    mask |= 1 << k
            self.masks[key] = mask
        return mask

    def edge(self, p, q, overrides):
        """Rules between two packages, given override masks by position."""
        ahead, behind = self.needs[p].get(q), self.needs[q].get(p)
        key = (p, q, overrides.get(q) if ahead else None, overrides.get(p) if behind else None)
        edge = self.edges.get(key)
        if edge is not None:
            return edge
        allowed = [(2 << len(self.parsed[q])) - 1] * WIDTH
        for k, spec in ahead or ():
            allowed[k] &= self.mask(q, spec) if key[2] is None else key[2]
        for k, mask in enumerate(self.clashes[p].get(q, ())):
            allowed[k] &= ~mask
        for w, spec in behind or ():
            mask = self.mask(p, spec) if key[3] is None else key[3]
            for k in range(WIDTH):
                if not mask >> k & 1:
                    allowed[k] &= ~(1 << w)
        edge = self.edges[key] = (tuple(allowed), None, 0, {})
        return edge

    def cost_row(self, p, locked):
        """Packed cost of each value of p, given its locked version or None."""
        row = self.rows.get((p, locked))
        if row is None:
            count = len(self.names)
            size = 4 * count
            values, lag = [0] * WIDTH, 0
            for k, label in enumerate(self.labels[p], 1):
                changed = locked is not None and label != locked
                values[k] = ((((changed << FIELD) + lag) << FIELD) + 1 << size) \
                    + (k << 4 * (count - 1 - p))
                lag += not self.yanked[p][k - 1]
            row = self.rows[p, locked] = self.solver.cost_row(values)
        return row


class Query:
    def __init__(self, index, query):
        self.index, self.solver = index, index.solver
        count = len(index.names)
        self.locked = locked = query["locked"]
        overrides = {index.position[name]: index.mask(index.position[name], spec)
                     for name, spec in query["overrides"].items() if name in index.position}
        self.solver.marks = [overrides.get(p, -1) + 1 for p in range(count)]

        self.links = index.links
        if overrides:
            self.links = list(index.links)
            copied = set()
            for p in overrides:
                for q in index.needed_by[p]:
                    for a, b in ((p, q), (q, p)):
                        if a not in copied:
                            copied.add(a)
                            self.links[a] = dict(self.links[a])
                        self.links[a][b] = index.edge(a, b, overrides)

        self.domains = []
        for p, name in enumerate(index.names):
            mask = 1
            for k, label in enumerate(index.labels[p], 1):
                if not index.yanked[p][k - 1] or locked.get(name) == label:
                    mask |= 1 << k
            mask &= ~index.broken[p]
            for k, spec in index.needs[p].get(p, ()):
                if not overrides.get(p, index.mask(p, spec)) >> k & 1:
                    mask &= ~(1 << k)
            self.domains.append(mask)
        propagate(self.domains, self.links, list(range(count)))

        # Each request limits one package to a mask. Position -1 stands for an
        # unknown package: installing it fails and forbidding it does nothing.
        self.limits = []
        self.roots = set()
        for request in query["requests"]:
            p = index.position.get(request["name"], -1)
            if p < 0:
                mask = 0 if request["op"] == "install" else 1
            elif request["op"] == "install":
                self.roots.add(p)
                mask = overrides.get(p, index.mask(p, request["range"]))
            else:
                mask = ~index.mask(p, request["range"])
            self.limits.append((p, mask))

    def reach(self, domains, roots):
        """Packages that some remaining release may pull in, starting from roots."""
        found, seen = list(roots), set(roots)
        for p in found:
            mask = domains[p]
            for q, edge in self.links[p].items():
                if q not in seen and not (edge[3].get(mask) or summarize(edge, mask))[1] & 1:
                    seen.add(q)
                    found.append(q)
        return found

    def solve(self, limits, first):
        """Cost of the best (or any) plan under these limits, or None."""
        domains, stack = list(self.domains), []
        for p, mask in limits:
            if not mask:
                return None
            if p < 0:
                continue
            new = domains[p] & mask
            if not new:
                return None
            if new != domains[p]:
                domains[p] = new
                stack.append(p)
        if not propagate(domains, self.links, stack):
            return None
        found = self.reach(domains, [p for p, mask in enumerate(domains) if not mask & 1])
        found.sort()
        # The domains already reflect locks. Ignoring their costs allows more reuse.
        locked, names = {} if first else self.locked, self.index.names
        costs = {p: self.index.cost_row(p, locked.get(names[p])) for p in found}
        self.solver.first = first
        cost = self.solver.solve({p: domains[p] for p in found}, costs, self.links, INF)
        return None if cost >= HALF else cost

    def value(self, cost, p):
        return cost >> 4 * (len(self.index.names) - 1 - p) & 15

    def answer(self):
        cost = self.solve(self.limits, False)
        if cost is None:
            return {"core": self.core()}
        plan = {}
        for p, name in enumerate(self.index.names):
            k = self.value(cost, p)
            if k:
                plan[name] = self.index.labels[p][k - 1]
        cost >>= 4 * len(self.index.names)
        low = (1 << FIELD) - 1
        return {"plan": plan, "score": [cost >> 2 * FIELD, cost >> FIELD & low, cost & low]}

    def core(self):
        """Smallest infeasible request set. It never spans unlinked packages."""
        found = [(1, [i]) for i, (_, mask) in enumerate(self.limits) if not mask]
        reached = set(self.reach(self.domains, sorted(self.roots)))
        while reached:
            group = [reached.pop()]
            for p in group:
                mask = self.domains[p]
                for q, edge in self.links[p].items():
                    if q in reached and self.domains[q] \
                            & ~(edge[3].get(mask) or summarize(edge, mask))[1]:
                        reached.remove(q)
                        group.append(q)
            core = self.group_core([i for i, (p, _) in enumerate(self.limits) if p in group])
            if core:
                found.append((len(core), core))
        return min(found)[1]

    def group_core(self, members):
        """Smallest core among these requests, or None if they are feasible.

        Candidates are visited by size, then in lexicographic order. Those
        inside a request set known to be feasible need no check.
        """
        bits = [1 << j for j in range(len(members))]
        items = [(bit, *self.limits[i]) for bit, i in zip(bits, members)]
        full = (1 << len(members)) - 1
        feasible, infeasible = [], []

        def extend(mask):
            """A known feasible superset of mask, or None."""
            for known in feasible:
                if not mask & ~known:
                    return known
            for known in infeasible:
                if not known & ~mask:
                    return None
            cost = self.solve([(p, allowed) for bit, p, allowed in items if mask & bit], True)
            if cost is None:
                infeasible.append(mask)
                return None
            known = sum(bit for bit, p, allowed in items if allowed >> self.value(cost, p) & 1)
            feasible[:] = [known] + [old for old in feasible if old & ~known]
            return known

        if extend(full) is not None:
            return None
        # Any irreducible core speeds up the later checks.
        small = full
        for bit in reversed(bits):
            if extend(small ^ bit) is None:
                small ^= bit
        infeasible.insert(0, small)

        size = 0
        while True:
            # A request whose removal alone restores feasibility is in every core.
            forced = [bit for bit in bits if full ^ bit in feasible]
            size = max(size + 1, len(forced))
            fixed = sum(forced)
            rest = [bit for bit in bits if not bit & fixed]
            for chosen in combinations(rest, size - len(forced)):
                guess = fixed + sum(chosen)
                if any(not guess & ~known for known in feasible):
                    continue
                known = extend(guess)
                if known is None:
                    return [i for i, bit in zip(members, bits) if guess & bit]
                # Small candidates are few. Otherwise grow the feasible set to
                # a maximal one, which rules out many more candidates.
                if size > 2:
                    for bit in bits:
                        if not known & bit:
                            known = extend(known | bit) or known


def main():
    sys.setrecursionlimit(20000)
    results = []
    for job in json.load(sys.stdin):
        index = Index(job["index"])
        results.append([Query(index, query).answer() for query in job["queries"]])
    json.dump(results, sys.stdout)


if __name__ == "__main__":
    main()
