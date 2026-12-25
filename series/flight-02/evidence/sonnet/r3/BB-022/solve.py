"""Dependency resolver: CDCL SAT with core-guided optimisation, per independent group."""

import json
import sys

CHANGED_WEIGHT = 100_000
LAG_WEIGHT = 100
SIZE_WEIGHT = 1


def parse(version):
    return tuple(int(part) for part in version.split("."))


def holds(version, comparator):
    text = comparator.lstrip("<>=!^")
    op, bound = comparator[:-len(text)], parse(text)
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


def compile_range(spec):
    if spec.strip() == "*":
        return lambda version: True
    options = [option.split() for option in spec.split(" || ")]
    return lambda version: any(all(holds(version, c) for c in option) for option in options)


def bits(mask):
    while mask:
        top = mask.bit_length() - 1
        yield top
        mask ^= 1 << top


class Solver:
    """CDCL over literals 2v (true) and 2v+1 (false).

    Variables below `nbase` also carry binary clauses stored as bit masks:
    `on_true[v]` / `on_false[v]` are variables forced false, `implied[v]`
    literals forced true when v becomes true.
    """

    def __init__(self, nbase, on_true, on_false, implied):
        self.nbase = nbase
        self.on_true, self.on_false, self.implied = on_true, on_false, implied
        self.val = [0] * (2 * nbase)
        self.level = [0] * nbase
        self.reason = [None] * nbase
        self.activity = [0.0] * nbase
        self.watches = [[] for _ in range(2 * nbase)]
        self.trail, self.marks = [], []
        self.head = 0
        self.true_mask = self.false_mask = 0
        self.ok = True
        self.bump = 1.0
        self.packages = []  # (presence var, release mask, release vars newest first)
        self.variables = []  # everything that must be assigned in a model
        self.scan = 0  # variables before this position are assigned
        self.model = 0

    def new_var(self):
        v = len(self.level)
        self.val += (0, 0)
        self.level.append(0)
        self.reason.append(None)
        self.activity.append(0.0)
        self.watches.append([])
        self.watches.append([])
        self.variables.append(v)
        return v

    def assign(self, lit, reason):
        v = lit >> 1
        self.val[lit] = 1
        self.val[lit ^ 1] = -1
        self.level[v] = len(self.marks)
        self.reason[v] = reason
        self.trail.append(lit)
        if v < self.nbase:
            if lit & 1:
                self.false_mask |= 1 << v
            else:
                self.true_mask |= 1 << v

    def cancel(self, depth):
        if len(self.marks) <= depth:
            return
        start = self.marks[depth]
        clear_true = clear_false = 0
        for lit in self.trail[start:]:
            self.val[lit] = self.val[lit ^ 1] = 0
            v = lit >> 1
            if v < self.nbase:
                if lit & 1:
                    clear_false |= 1 << v
                else:
                    clear_true |= 1 << v
        self.true_mask &= ~clear_true
        self.false_mask &= ~clear_false
        del self.trail[start:]
        del self.marks[depth:]
        self.head = start
        self.scan = 0

    def add(self, lits):
        """Add a clause at decision level zero."""
        if not self.ok:
            return
        val = self.val
        kept = []
        for lit in lits:
            if val[lit] == 1:
                return
            if val[lit] == 0:
                kept.append(lit)
        if not kept:
            self.ok = False
        elif len(kept) == 1:
            self.assign(kept[0], None)
            if self.propagate() is not None:
                self.ok = False
        else:
            self.watches[kept[0]].append(kept)
            self.watches[kept[1]].append(kept)

    def propagate(self):
        val, trail, watches = self.val, self.trail, self.watches
        while self.head < len(trail):
            lit = trail[self.head]
            self.head += 1
            v = lit >> 1
            false_lit = lit ^ 1
            if v < self.nbase:
                mask = self.on_false[v] if lit & 1 else self.on_true[v]
                if mask:
                    clash = mask & self.true_mask
                    if clash:
                        return [false_lit, 2 * (clash.bit_length() - 1) + 1]
                    mask &= ~self.false_mask
                    while mask:
                        other = mask.bit_length() - 1
                        mask ^= 1 << other
                        self.assign(2 * other + 1, [2 * other + 1, false_lit])
                if not lit & 1:
                    for forced in self.implied[v]:
                        if val[forced] == -1:
                            return [false_lit, forced]
                        if not val[forced]:
                            self.assign(forced, [forced, false_lit])
            watching = watches[false_lit]
            if not watching:
                continue
            kept = []
            for position, clause in enumerate(watching):
                if clause[0] == false_lit:
                    clause[0], clause[1] = clause[1], false_lit
                first = clause[0]
                if val[first] == 1:
                    kept.append(clause)
                    continue
                for k in range(2, len(clause)):
                    if val[clause[k]] != -1:
                        clause[1], clause[k] = clause[k], false_lit
                        watches[clause[1]].append(clause)
                        break
                else:
                    kept.append(clause)
                    if val[first] == -1:
                        kept.extend(watching[position + 1:])
                        watches[false_lit] = kept
                        return clause
                    self.assign(first, clause)
            watches[false_lit] = kept
        return None

    def analyze(self, conflict):
        current = len(self.marks)
        learnt, seen = [None], set()
        pending, index, lit, clause = 0, len(self.trail) - 1, None, conflict
        while True:
            for other in clause:
                v = other >> 1
                if other == lit or v in seen or not self.level[v]:
                    continue
                seen.add(v)
                self.activity[v] += self.bump
                if self.level[v] == current:
                    pending += 1
                else:
                    learnt.append(other)
            while self.trail[index] >> 1 not in seen:
                index -= 1
            lit = self.trail[index]
            index -= 1
            pending -= 1
            if not pending:
                break
            clause = self.reason[lit >> 1]
        learnt[0] = lit ^ 1
        self.bump *= 1.05
        if self.bump > 1e50:
            self.activity = [a * 1e-50 for a in self.activity]
            self.bump *= 1e-50
        back = 0
        for k in range(1, len(learnt)):
            if self.level[learnt[k] >> 1] > back:
                back = self.level[learnt[k] >> 1]
                learnt[1], learnt[k] = learnt[k], learnt[1]
        return learnt, back

    def failed(self, lit):
        """Assumptions that together rule out the assumption `lit`."""
        core = [lit]
        if not self.level[lit >> 1]:
            return core
        seen = {lit >> 1}
        for other in reversed(self.trail[self.marks[0]:]):
            v = other >> 1
            if v not in seen:
                continue
            if self.reason[v] is None:
                core.append(other)
            else:
                seen.update(q >> 1 for q in self.reason[v] if self.level[q >> 1])
        return core

    def decision(self):
        val, activity = self.val, self.activity
        chosen = None
        for presence, mask, releases in self.packages:
            if val[2 * presence] == 1 and not mask & self.true_mask:
                if chosen is None or activity[presence] > activity[chosen[0]]:
                    chosen = presence, releases
        if chosen is not None:
            for x in chosen[1]:
                if not val[2 * x]:
                    return 2 * x
        variables = self.variables
        for position in range(self.scan, len(variables)):
            v = variables[position]
            if not val[2 * v]:
                self.scan = position
                return 2 * v + 1
        return None

    def solve(self, assumptions=()):
        """Return (True, None) and set `model`, or (False, failed assumptions)."""
        if not self.ok:
            return False, []
        conflicts, limit = 0, 100
        self.scan = 0
        while True:
            conflict = self.propagate()
            if conflict is not None:
                if not self.marks:
                    self.ok = False
                    return False, []
                learnt, back = self.analyze(conflict)
                self.cancel(back)
                if len(learnt) == 1:
                    self.assign(learnt[0], None)
                else:
                    self.watches[learnt[0]].append(learnt)
                    self.watches[learnt[1]].append(learnt)
                    self.assign(learnt[0], learnt)
                conflicts += 1
                if conflicts >= limit:
                    conflicts, limit = 0, limit * 3 // 2
                    self.cancel(0)
                continue
            depth = len(self.marks)
            if depth < len(assumptions):
                lit = assumptions[depth]
                if self.val[lit] == -1:
                    core = self.failed(lit)
                    self.cancel(0)
                    return False, core
                self.marks.append(len(self.trail))
                if not self.val[lit]:
                    self.assign(lit, None)
                continue
            lit = self.decision()
            if lit is None:
                self.model = self.true_mask
                self.cancel(0)
                return True, None
            self.marks.append(len(self.trail))
            self.assign(lit, None)


def totalizer(solver, inputs):
    """Literals out[k] forced true when more than k inputs are true."""
    if len(inputs) == 1:
        return inputs
    half = len(inputs) // 2
    left = totalizer(solver, inputs[:half])
    right = totalizer(solver, inputs[half:])
    out = [2 * solver.new_var() for _ in inputs]
    for i in range(len(left) + 1):
        for j in range(len(right) + 1):
            if not i + j:
                continue
            clause = [out[i + j - 1]]
            if i:
                clause.append(left[i - 1] ^ 1)
            if j:
                clause.append(right[j - 1] ^ 1)
            solver.add(clause)
    return out


def optimise(solver, softs):
    """OLL with stratification. `softs` maps assumption literal to weight.

    Leaves in `softs` the literals that every optimal model can satisfy.
    """
    sums = {}

    def relax(lit, weight):
        softs[lit] -= weight
        if not softs[lit]:
            del softs[lit]
        if lit in sums:
            out, k = sums[lit]
            if k < len(out):
                nxt = out[k] ^ 1
                sums[nxt] = out, k + 1
                softs[nxt] = softs.get(nxt, 0) + weight

    threshold = max(softs.values(), default=0)
    while softs:
        forced = [lit for lit in softs if solver.val[lit] == -1]
        if forced:
            for lit in forced:
                relax(lit, softs[lit])
            continue
        ok, core = solver.solve([lit for lit, w in softs.items() if w >= threshold])
        if ok:
            lower = [w for w in softs.values() if w < threshold]
            if not lower:
                return
            threshold = max(lower)
            continue
        weight = min(softs[lit] for lit in core)
        for lit in core:
            relax(lit, weight)
        if len(core) == 1:
            solver.add([core[0] ^ 1])
        else:
            out = totalizer(solver, [lit ^ 1 for lit in core])
            solver.add([out[0]])
            nxt = out[1] ^ 1
            sums[nxt] = out, 2
            softs[nxt] = softs.get(nxt, 0) + weight
    solver.solve()


def hitting_set(sets, size):
    """Smallest, then lexicographically first, set of positions hitting every mask."""
    def search(start, room, open_sets):
        if not open_sets:
            return []
        if not room:
            return None
        for i in range(start, size):
            if any(not s >> i for s in open_sets):
                return None
            rest = [s for s in open_sets if not s >> i & 1]
            if len(rest) == len(open_sets):
                continue
            found = search(i + 1, room - 1, rest)
            if found is not None:
                return [i] + found
        return None

    for count in range(size + 1):
        found = search(0, count, sets)
        if found is not None:
            return found


class Index:
    def __init__(self, raw):
        self.names = sorted(raw)
        self.releases = {}  # name -> variables, newest first
        self.info = []
        for name in self.names:
            ordered = sorted(raw[name], key=lambda r: parse(r["version"]), reverse=True)
            lag = 0
            first = len(self.info)
            for release in ordered:
                self.info.append((name, parse(release["version"]), lag, release))
                lag += not release.get("yanked")
            self.releases[name] = list(range(first, len(self.info)))
        total = len(self.info)
        self.presence = {name: total + i for i, name in enumerate(self.names)}
        self.nbase = total + len(self.names)
        self.all = {name: sum(1 << x for x in xs) for name, xs in self.releases.items()}
        self.matched = {}

        self.conflicts = [0] * self.nbase
        self.on_false = [0] * self.nbase
        self.implied = [[] for _ in range(self.nbase)]
        for x, (name, _, _, release) in enumerate(self.info):
            self.conflicts[x] |= self.all[name] & ~(1 << x)
            self.implied[x].append(2 * self.presence[name])
            self.on_false[self.presence[name]] |= 1 << x
            for other in release["requires"]:
                if other in self.releases and other != name:
                    self.implied[x].append(2 * self.presence[other])
                    self.on_false[self.presence[other]] |= 1 << x
            for other, spec in release["conflicts"].items():
                if other == name or other not in self.releases:
                    continue
                bad = self.matching(other, spec)
                self.conflicts[x] |= bad
                for y in bits(bad):
                    self.conflicts[y] |= 1 << x
        self.excluded = {}
        self.solved = {}

    def matching(self, name, spec):
        key = name, spec
        if key not in self.matched:
            test = compile_range(spec)
            self.matched[key] = sum(1 << x for x in self.releases[name] if test(self.info[x][1]))
        return self.matched[key]

    def exclusions(self, overrides):
        """Conflict masks plus releases ruled out by requirements."""
        key = tuple(sorted((n, s) for n, s in overrides.items() if n in self.releases))
        if key not in self.excluded:
            masks = list(self.conflicts)
            dead = set()
            for x, (name, _, _, release) in enumerate(self.info):
                for other, spec in release["requires"].items():
                    if other not in self.releases:
                        dead.add(x)
                        continue
                    good = self.matching(other, overrides.get(other, spec))
                    if not good or (other == name and not good >> x & 1):
                        dead.add(x)
                    elif other != name:
                        bad = self.all[other] & ~good
                        masks[x] |= bad
                        for y in bits(bad):
                            masks[y] |= 1 << x
            self.excluded[key] = masks, dead
        return key, self.excluded[key]

    def solve_group(self, group, requests, overrides, locked):
        """Return ("plan", {name: version}) or ("core", positions in `requests`)."""
        signature, (masks, dead) = self.exclusions(overrides)
        key = (tuple(group), signature, tuple(locked.get(n) for n in group), tuple(requests))
        if key not in self.solved:
            self.solved[key] = self.search(group, requests, overrides, locked, masks, dead)
        return self.solved[key]

    def search(self, group, requests, overrides, locked, masks, dead):
        solver = Solver(self.nbase, masks, self.on_false, self.implied)
        usable = {}
        for name in group:
            usable[name] = [
                x for x in self.releases[name]
                if x not in dead and (not self.info[x][3].get("yanked")
                                      or locked.get(name) == self.info[x][3]["version"])
            ]
            presence = self.presence[name]
            solver.variables.extend(self.releases[name])
            solver.variables.append(presence)
            solver.packages.append((presence, self.all[name], usable[name]))
        for name in group:
            absent = 2 * self.presence[name] + 1
            for x in self.releases[name]:
                if x not in usable[name]:
                    solver.add([2 * x + 1])
            solver.add([absent] + [2 * x for x in usable[name]])
            if not usable[name]:
                continue
            # Requirements shared by every release, and the union of their ranges.
            shared = None
            for x in usable[name]:
                needs = {o for o in self.info[x][3]["requires"] if o != name}
                shared = needs if shared is None else shared & needs
            for other in sorted(shared):
                solver.add([absent, 2 * self.presence[other]])
                union = 0
                for x in usable[name]:
                    spec = self.info[x][3]["requires"][other]
                    union |= self.matching(other, overrides.get(other, spec))
                if union != self.all[other]:
                    solver.add([absent] + [2 * y for y in bits(union)])

        selectors = []
        for op, name, spec in requests:
            s = solver.new_var()
            selectors.append(2 * s)
            good = self.matching(name, spec)
            if op == "install":
                solver.add([2 * s + 1, 2 * self.presence[name]])
                ruled_out = self.all[name] & ~good
            else:
                ruled_out = good
            for x in bits(ruled_out):
                solver.add([2 * s + 1, 2 * x + 1])

        core = self.smallest_core(solver, selectors, requests)
        if core is not None:
            return "core", core

        for lit in selectors:
            solver.add([lit])
        softs = {}

        def soft(cheap, name, weight):
            v = solver.new_var()
            solver.add([2 * self.presence[name] + 1, 2 * v] + [2 * x for x in cheap])
            softs[2 * v + 1] = weight

        for name in group:
            if not usable[name]:
                continue
            if name in locked:
                same = [x for x in usable[name]
                        if self.info[x][3]["version"] == locked[name]]
                soft(same, name, CHANGED_WEIGHT)
            for k in range(1, max(self.info[x][2] for x in usable[name]) + 1):
                soft([x for x in usable[name] if self.info[x][2] < k], name, LAG_WEIGHT)
            softs[2 * self.presence[name] + 1] = SIZE_WEIGHT
        optimise(solver, softs)
        for lit in list(softs):
            solver.add([lit])

        # Tie-break: in name order prefer absent, then the newest version.
        plan = {}
        for name in group:
            absent = 2 * self.presence[name] + 1
            if solver.model & self.all[name]:
                if not (solver.val[absent] != -1 and solver.solve([absent])[0]):
                    for x in usable[name]:
                        if solver.model >> x & 1:
                            break
                        if solver.val[2 * x] != -1 and solver.solve([2 * x])[0]:
                            break
            chosen = solver.model & self.all[name]
            if chosen:
                x = chosen.bit_length() - 1
                plan[name] = self.info[x][3]["version"]
                solver.add([2 * x])
            else:
                solver.add([absent])
        return "plan", plan

    def smallest_core(self, solver, selectors, requests):
        """None if all requests can hold, else the smallest failing positions."""
        count = len(requests)
        if solver.solve(selectors)[0]:
            return None
        corrections = []
        while True:
            candidate = hitting_set(corrections, count)
            if not solver.solve([selectors[i] for i in candidate])[0]:
                return tuple(candidate)
            held = set(candidate)

            def absorb():
                for i, (op, name, spec) in enumerate(requests):
                    hit = solver.model & self.matching(name, spec)
                    if bool(hit) if op == "install" else not hit:
                        held.add(i)

            absorb()
            for i in range(count):
                if i not in held and solver.solve([selectors[j] for j in held | {i}])[0]:
                    held.add(i)
                    absorb()
            corrections.append(sum(1 << i for i in range(count) if i not in held))


def groups_for(index, query):
    """Split the packages reachable from install requests into independent groups."""
    locked = query["locked"]
    stack = [r["name"] for r in query["requests"]
             if r["op"] == "install" and r["name"] in index.releases]
    reached = set(stack)
    edges = []
    while stack:
        name = stack.pop()
        for x in index.releases[name]:
            release = index.info[x][3]
            if release.get("yanked") and locked.get(name) != release["version"]:
                continue
            for other in release["requires"]:
                if other in index.releases:
                    edges.append((name, other))
                    if other not in reached:
                        reached.add(other)
                        stack.append(other)
    parent = {name: name for name in reached}

    def find(name):
        while parent[name] != name:
            parent[name] = parent[parent[name]]
            name = parent[name]
        return name

    for name in reached:
        for x in index.releases[name]:
            edges.extend((name, other) for other in index.info[x][3]["conflicts"]
                         if other in reached)
    for a, b in edges:
        parent[find(a)] = find(b)
    groups = {}
    for name in sorted(reached):
        groups.setdefault(find(name), []).append(name)
    return list(groups.values())


def answer(index, query):
    overrides, locked = query["overrides"], query["locked"]
    requests = query["requests"]
    cores = [(1, [i]) for i, r in enumerate(requests)
             if r["op"] == "install" and r["name"] not in index.releases]
    plan = {}
    for group in groups_for(index, query):
        members = set(group)
        positions, local = [], []
        for i, r in enumerate(requests):
            if r["name"] in members:
                spec = r["range"]
                if r["op"] == "install":
                    spec = overrides.get(r["name"], spec)
                positions.append(i)
                local.append((r["op"], r["name"], spec))
        kind, result = index.solve_group(group, local, overrides, locked)
        if kind == "core":
            cores.append((len(result), [positions[i] for i in result]))
        else:
            plan.update(result)
    if cores:
        return {"core": min(cores)[1]}
    changed = lag = 0
    for name, version in plan.items():
        changed += locked.get(name, version) != version
        lag += next(index.info[x][2] for x in index.releases[name]
                    if index.info[x][3]["version"] == version)
    return {"plan": plan, "score": [changed, lag, len(plan)]}


def main():
    results = []
    for job in json.load(sys.stdin):
        index = Index(job["index"])
        results.append([answer(index, query) for query in job["queries"]])
    json.dump(results, sys.stdout)


if __name__ == "__main__":
    main()
