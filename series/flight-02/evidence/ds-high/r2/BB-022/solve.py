"""Exact dependency resolver and request-core finder."""

import json
import sys
from itertools import combinations


def parse_version(text):
    return tuple(int(part) for part in text.split("."))


def compile_spec(spec):
    if spec.strip() == "*":
        return None
    alternatives = []
    for option in spec.split(" || "):
        comparators = []
        for token in option.split():
            if token.startswith("^"):
                op, version = "^", token[1:]
            elif token[:2] in ("!=", "<=", ">="):
                op, version = token[:2], token[2:]
            else:
                op, version = token[0], token[1:]
            comparators.append((op, parse_version(version)))
        alternatives.append(tuple(comparators))
    return tuple(alternatives)


def comparator_holds(version, op, bound):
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
    if op == ">=":
        return version >= bound
    # Caret is always the next major version, including for major zero.
    return bound <= version < (bound[0] + 1, 0, 0)


def version_matches(version, compiled):
    if compiled is None:
        return True
    for alternative in compiled:
        ok = True
        for op, bound in alternative:
            if not comparator_holds(version, op, bound):
                ok = False
                break
        if ok:
            return True
    return False


class JobIndex:
    def __init__(self, raw_index):
        self.names = sorted(raw_index)
        self.name_to_idx = {name: i for i, name in enumerate(self.names)}
        self.P = len(self.names)
        self.spec_cache = {}
        self.match_cache = {}

        self.versions = []
        self.version_tuples = []
        self.yanked = []
        self.all_masks = []
        self.lag_lists = []
        self.offset = []
        self.rel_pkg = []
        self.rel_local = []
        self.rel_version = []
        self.rel_requires = []
        self.rel_conflicts = []

        for p, name in enumerate(self.names):
            releases = sorted(
                raw_index[name],
                key=lambda release: parse_version(release["version"]),
                reverse=True,
            )
            count = len(releases)
            self.all_masks.append((1 << count) - 1)
            self.offset.append(len(self.rel_pkg))
            versions = []
            tuples = []
            yanked = []
            lags = []
            seen_non_yanked = 0
            for i, release in enumerate(releases):
                version_text = release["version"]
                version_tuple = parse_version(version_text)
                is_yanked = bool(release.get("yanked"))
                versions.append(version_text)
                tuples.append(version_tuple)
                yanked.append(is_yanked)
                lags.append(seen_non_yanked)
                if not is_yanked:
                    seen_non_yanked += 1
                self.rel_pkg.append(p)
                self.rel_local.append(i)
                self.rel_version.append(version_text)
                self.rel_requires.append(tuple((release.get("requires") or {}).items()))
                self.rel_conflicts.append(tuple((release.get("conflicts") or {}).items()))
            self.versions.append(versions)
            self.version_tuples.append(tuples)
            self.yanked.append(yanked)
            self.lag_lists.append(lags)

        # Tie-break: earlier package names are more significant digits.
        self.weights = [0] * self.P
        weight = 1
        for p in range(self.P - 1, -1, -1):
            self.weights[p] = weight
            weight *= 10

        self.conflict_masks = self._build_conflict_masks()

    def match_mask(self, pkg_idx, spec):
        key = (pkg_idx, spec)
        cached = self.match_cache.get(key)
        if cached is not None:
            return cached
        if spec in self.spec_cache:
            compiled = self.spec_cache[spec]
        else:
            compiled = compile_spec(spec)
            self.spec_cache[spec] = compiled
        mask = 0
        for i, version in enumerate(self.version_tuples[pkg_idx]):
            if version_matches(version, compiled):
                mask |= 1 << i
        self.match_cache[key] = mask
        return mask

    def _build_conflict_masks(self):
        masks = [dict() for _ in range(len(self.rel_pkg))]
        for rid in range(len(self.rel_pkg)):
            self_pkg = self.rel_pkg[rid]
            self_name = self.names[self_pkg]
            for target_name, spec in self.rel_conflicts[rid]:
                if target_name == self_name:
                    continue
                target = self.name_to_idx.get(target_name)
                if target is None:
                    continue
                matched = self.match_mask(target, spec)
                if matched:
                    masks[rid][target] = masks[rid].get(target, 0) | matched

        # Symmetrize: conflicts matter whichever side declares them.
        outgoing = [dict(entry) for entry in masks]
        for rid in range(len(self.rel_pkg)):
            source_pkg = self.rel_pkg[rid]
            source_bit = 1 << self.rel_local[rid]
            for target, matched in outgoing[rid].items():
                bits = matched
                while bits:
                    low = bits & -bits
                    bits ^= low
                    target_local = low.bit_length() - 1
                    reverse_rid = self.offset[target] + target_local
                    dest = masks[reverse_rid]
                    dest[source_pkg] = dest.get(source_pkg, 0) | source_bit
        return masks


class QueryContext:
    __slots__ = (
        "js", "overrides", "locked_present", "locked_bit", "baseline",
        "initial_dom", "initial_active", "req_cache",
    )

    def __init__(self, job_solver, baseline, initial_dom, initial_active):
        self.js = job_solver.js
        self.overrides = job_solver.overrides
        self.locked_present = job_solver.locked_present
        self.locked_bit = job_solver.locked_bit
        self.baseline = baseline
        self.initial_dom = initial_dom
        self.initial_active = initial_active
        self.req_cache = [None] * len(self.js.rel_pkg)

    def get_reqs(self, rid):
        cached = self.req_cache[rid]
        if cached is not None:
            return cached
        js = self.js
        result = []
        for target_name, spec in js.rel_requires[rid]:
            target = js.name_to_idx.get(target_name)
            if target is None:
                result.append((-1, 0))
                continue
            effective = self.overrides.get(target_name, spec)
            allowed = js.match_mask(target, effective) & self.baseline[target]
            result.append((target, allowed))
        self.req_cache[rid] = result
        return result


class QuerySolver:
    def __init__(self, js, query):
        self.js = js
        self.requests = query.get("requests") or []
        self.n = len(self.requests)
        self.overrides = query.get("overrides") or {}
        locked = query.get("locked") or {}

        self.locked_present = [False] * js.P
        self.locked_bit = [0] * js.P
        for p, name in enumerate(js.names):
            if name not in locked:
                continue
            self.locked_present[p] = True
            locked_version = locked[name]
            for i, version in enumerate(js.versions[p]):
                if version == locked_version:
                    self.locked_bit[p] = 1 << i
                    break

        yanked_base = []
        for p in range(js.P):
            allowed = 0
            for i in range(len(js.versions[p])):
                if not js.yanked[p][i]:
                    allowed |= 1 << i
                elif self.locked_present[p] and self.locked_bit[p] == (1 << i):
                    allowed |= 1 << i
            yanked_base.append(allowed)
        self.yanked_base = yanked_base

        request_info = []
        for request in self.requests:
            op = request["op"]
            name = request["name"]
            p = js.name_to_idx.get(name, -1)
            if op == "install":
                if p < 0:
                    request_info.append(("install", -1, 0))
                else:
                    spec = self.overrides.get(name, request["range"])
                    request_info.append(("install", p, js.match_mask(p, spec)))
            else:
                if p < 0:
                    request_info.append(("forbid", -1, 0))
                else:
                    request_info.append(("forbid", p, js.match_mask(p, request["range"])))
        self.request_info = request_info

    def make_context(self, subset_mask):
        js = self.js
        baseline = self.yanked_base.copy()
        roots = {}
        bits = subset_mask
        while bits:
            low = bits & -bits
            bits ^= low
            i = low.bit_length() - 1
            op, p, mask = self.request_info[i]
            if op == "forbid":
                if p >= 0 and mask:
                    baseline[p] &= ~mask
            else:
                if p < 0:
                    return None
                if p in roots:
                    roots[p] &= mask
                else:
                    roots[p] = mask

        dom = [0] * js.P
        active = 0
        for p, mask in roots.items():
            allowed = baseline[p] & mask
            if allowed == 0:
                return None
            dom[p] = allowed
            active |= 1 << p
        return QueryContext(self, baseline, dom, active)

    def solve(self):
        full = (1 << self.n) - 1
        ctx = self.make_context(full)
        if ctx is not None:
            result = optimize(ctx)
            if result is not None:
                plan, score = result
                return {"plan": plan, "score": score}
        return {"core": self.find_core(full)}

    def find_core(self, full):
        n = self.n
        cache = {full: False}

        def is_sat(mask):
            if mask in cache:
                return cache[mask]
            if mask == 0:
                cache[mask] = True
                return True
            ctx = self.make_context(mask)
            if ctx is None:
                answer = False
            else:
                answer = has_solution(ctx)
            cache[mask] = answer
            return answer

        # First obtain some minimal unsatisfiable subset as a size upper bound.
        mus = full
        for i in range(n):
            bit = 1 << i
            if mus & bit:
                trial = mus & ~bit
                if not is_sat(trial):
                    mus = trial
        mus_size = mus.bit_count()

        if mus_size <= 2:
            for k in range(1, mus_size + 1):
                for combo in combinations(range(n), k):
                    mask = 0
                    for i in combo:
                        mask |= 1 << i
                    if not is_sat(mask):
                        return list(combo)
            return []

        # Indices whose single removal makes the full query satisfiable are
        # present in every unsatisfiable subset.
        mandatory = 0
        for i in range(n):
            bit = 1 << i
            if is_sat(full & ~bit):
                mandatory |= bit

        if mandatory and not is_sat(mandatory):
            return [i for i in range(n) if (mandatory >> i) & 1]

        optional = [i for i in range(n) if not ((mandatory >> i) & 1)]
        max_add = mus_size - mandatory.bit_count()
        for q in range(1, max_add + 1):
            for combo in combinations(optional, q):
                mask = mandatory
                for i in combo:
                    mask |= 1 << i
                if not is_sat(mask):
                    return sorted(list(combo) + [i for i in range(n) if (mandatory >> i) & 1])
        return []


def propagate(ctx, dom, active):
    js = ctx.js
    offsets = js.offset
    conflict_masks = js.conflict_masks
    P = js.P
    changed = True
    while changed:
        changed = False

        # Selected (singleton-domain) packages force requirements and conflicts.
        bits = active
        while bits:
            lowp = bits & -bits
            bits ^= lowp
            p = lowp.bit_length() - 1
            d = dom[p]
            if d == 0:
                return -1
            if (d & (d - 1)) == 0:
                local = d.bit_length() - 1
                rid = offsets[p] + local
                for target, allowed in ctx.get_reqs(rid):
                    if allowed == 0:
                        return -1
                    if active & (1 << target):
                        old = dom[target]
                        new = old & allowed
                        if new != old:
                            if new == 0:
                                return -1
                            dom[target] = new
                            changed = True
                    else:
                        dom[target] = allowed
                        active |= 1 << target
                        changed = True
                for target, conflict in conflict_masks[rid].items():
                    if active & (1 << target):
                        old = dom[target]
                        new = old & ~conflict
                        if new != old:
                            if new == 0:
                                return -1
                            dom[target] = new
                            changed = True

        # Arc consistency for undecided packages.
        bits = active
        while bits:
            lowp = bits & -bits
            bits ^= lowp
            p = lowp.bit_length() - 1
            d = dom[p]
            if d & (d - 1):
                newd = d
                rbits = d
                while rbits:
                    low = rbits & -rbits
                    rbits ^= low
                    local = low.bit_length() - 1
                    rid = offsets[p] + local
                    ok = True
                    for target, allowed in ctx.get_reqs(rid):
                        if allowed == 0:
                            ok = False
                            break
                        if target == p:
                            if not (allowed & low):
                                ok = False
                                break
                        elif active & (1 << target):
                            if (dom[target] & allowed) == 0:
                                ok = False
                                break
                    if ok:
                        for target, conflict in conflict_masks[rid].items():
                            if active & (1 << target):
                                if (dom[target] & ~conflict) == 0:
                                    ok = False
                                    break
                    if not ok:
                        newd &= ~low
                if newd != d:
                    if newd == 0:
                        return -1
                    dom[p] = newd
                    changed = True
    return active


def lower_bound(ctx, dom, active):
    js = ctx.js
    lag_lists = js.lag_lists
    weights = js.weights
    locked_present = ctx.locked_present
    locked_bit = ctx.locked_bit
    changed = 0
    lag = 0
    tie = 0
    bits = active
    while bits:
        low = bits & -bits
        bits ^= low
        p = low.bit_length() - 1
        d = dom[p]
        local_low = d & -d
        local = local_low.bit_length() - 1
        lag += lag_lists[p][local]
        tie += (local + 1) * weights[p]
        if locked_present[p] and not (d & locked_bit[p]):
            changed += 1
    return (changed, lag, active.bit_count(), tie)


def optimize(ctx):
    js = ctx.js
    lag_lists = js.lag_lists
    weights = js.weights
    locked_present = ctx.locked_present
    locked_bit = ctx.locked_bit
    best = None
    best_plan = None
    seen = set()

    def dfs(dom, active):
        nonlocal best, best_plan
        active = propagate(ctx, dom, active)
        if active < 0:
            return
        key = tuple(dom)
        if key in seen:
            return
        seen.add(key)

        if best is not None:
            if lower_bound(ctx, dom, active) >= best:
                return

        chosen_p = -1
        chosen_d = 0
        chosen_size = 100
        bits = active
        while bits:
            low = bits & -bits
            bits ^= low
            p = low.bit_length() - 1
            d = dom[p]
            if d & (d - 1):
                size = d.bit_count()
                if size < chosen_size or (size == chosen_size and (chosen_p < 0 or p < chosen_p)):
                    chosen_p = p
                    chosen_d = d
                    chosen_size = size

        if chosen_p < 0:
            changed = 0
            lag = 0
            tie = 0
            bits = active
            while bits:
                low = bits & -bits
                bits ^= low
                p = low.bit_length() - 1
                d = dom[p]
                local = d.bit_length() - 1
                lag += lag_lists[p][local]
                tie += (local + 1) * weights[p]
                if locked_present[p] and not (d & locked_bit[p]):
                    changed += 1
            cost = (changed, lag, active.bit_count(), tie)
            if best is None or cost < best:
                best = cost
                plan = {}
                bits = active
                while bits:
                    low = bits & -bits
                    bits ^= low
                    p = low.bit_length() - 1
                    local = dom[p].bit_length() - 1
                    plan[js.names[p]] = js.versions[p][local]
                best_plan = plan
            return

        order = []
        rbits = chosen_d
        while rbits:
            low = rbits & -rbits
            rbits ^= low
            local = low.bit_length() - 1
            changed = 1 if (locked_present[chosen_p] and not (low & locked_bit[chosen_p])) else 0
            order.append((changed, lag_lists[chosen_p][local], local, low))
        order.sort()
        for _, _, _, low in order:
            next_dom = dom.copy()
            next_dom[chosen_p] = low
            dfs(next_dom, active)

    dfs(ctx.initial_dom.copy(), ctx.initial_active)
    if best is None:
        return None
    return best_plan, [best[0], best[1], best[2]]


def has_solution(ctx):
    seen = set()

    def dfs(dom, active):
        active = propagate(ctx, dom, active)
        if active < 0:
            return False
        key = tuple(dom)
        if key in seen:
            return False
        seen.add(key)

        chosen = -1
        chosen_size = 100
        bits = active
        while bits:
            low = bits & -bits
            bits ^= low
            p = low.bit_length() - 1
            d = dom[p]
            if d & (d - 1):
                size = d.bit_count()
                if size < chosen_size or (size == chosen_size and (chosen < 0 or p < chosen)):
                    chosen = p
                    chosen_size = size
        if chosen < 0:
            return True

        rbits = dom[chosen]
        while rbits:
            low = rbits & -rbits
            rbits ^= low
            next_dom = dom.copy()
            next_dom[chosen] = low
            if dfs(next_dom, active):
                return True
        return False

    return dfs(ctx.initial_dom.copy(), ctx.initial_active)


def main():
    sys.setrecursionlimit(10000)
    jobs = json.load(sys.stdin)
    output = []
    for job in jobs:
        js = JobIndex(job["index"])
        answers = []
        for query in job["queries"]:
            answers.append(QuerySolver(js, query).solve())
        output.append(answers)
    json.dump(output, sys.stdout)


if __name__ == "__main__":
    main()
