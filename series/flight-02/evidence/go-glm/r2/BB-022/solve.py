"""Dependency resolver behind the package manager's install command."""

import json
import sys
from itertools import combinations

OPS = {
    "=": lambda a, b: a == b,
    "!=": lambda a, b: a != b,
    "<": lambda a, b: a < b,
    "<=": lambda a, b: a <= b,
    ">": lambda a, b: a > b,
    ">=": lambda a, b: a >= b,
}


def parsev(text):
    return tuple(int(part) for part in text.split("."))


def parse_comparator(text):
    for op in ("<=", ">=", "!="):
        if text.startswith(op):
            return op, parsev(text[len(op):])
    for op in ("<", ">", "="):
        if text.startswith(op):
            return op, parsev(text[len(op):])
    if text.startswith("^"):
        return "^", parsev(text[1:])
    raise ValueError(text)


_SPECS = {}


def parse_spec(spec):
    parsed = _SPECS.get(spec)
    if parsed is None:
        if spec == "*":
            parsed = ()
        else:
            parsed = tuple(
                tuple(parse_comparator(item) for item in option.split())
                for option in spec.split(" || ")
            )
        _SPECS[spec] = parsed
    return parsed


def holds(version, comparator):
    op, bound = comparator
    if op == "^":
        return bound <= version < (bound[0] + 1, 0, 0)
    return OPS[op](version, bound)


def matches(version, parsed):
    if not parsed:
        return True
    return any(all(holds(version, item) for item in alt) for alt in parsed)


def tiebreak(a, b):
    """True when plan a wins the tie-break against plan b."""
    for name in sorted(set(a) | set(b)):
        in_a = name in a
        in_b = name in b
        if in_a and not in_b:
            return False
        if in_b and not in_a:
            return True
        va, vb = parsev(a[name]), parsev(b[name])
        if va != vb:
            return va > vb
    return False


def prepare(index):
    """Precompute per-job release facts and symmetric conflict pairs."""
    pkgs = {}
    for name, releases in index.items():
        entries = []
        for release in releases:
            entries.append({
                "vt": parsev(release["version"]),
                "vs": release["version"],
                "yanked": bool(release.get("yanked")),
                "requires": release.get("requires", {}),
                "conflicts": release.get("conflicts", {}),
            })
        for entry in entries:
            entry["lag"] = sum(
                1 for other in entries
                if not other["yanked"] and other["vt"] > entry["vt"]
            )
        pkgs[name] = entries
    pairs = {}
    for name, entries in pkgs.items():
        for i, entry in enumerate(entries):
            for target, spec in entry["conflicts"].items():
                if target == name or target not in pkgs:
                    continue
                parsed = parse_spec(spec)
                for j, other in enumerate(pkgs[target]):
                    if matches(other["vt"], parsed):
                        pairs.setdefault((name, i), []).append((target, j))
                        pairs.setdefault((target, j), []).append((name, i))
    return pkgs, pairs


def solve_query(pkgs, pairs, query):
    requests = query["requests"]
    overrides = query.get("overrides") or {}
    locked = query.get("locked") or {}

    # Effective requires with overrides; None marks an unusable release.
    req_eff = {}
    for name, entries in pkgs.items():
        for i, entry in enumerate(entries):
            effective = []
            valid = True
            for target, spec in entry["requires"].items():
                parsed = parse_spec(overrides.get(target, spec))
                if target == name:
                    if not matches(entry["vt"], parsed):
                        valid = False
                        break
                    continue
                if target not in pkgs:
                    valid = False
                    break
                effective.append((target, parsed))
            req_eff[(name, i)] = effective if valid else None

    inst = {}
    forb = []
    for pos, request in enumerate(requests):
        name = request["name"]
        if request["op"] == "install":
            inst[pos] = (name, parse_spec(overrides.get(name, request["range"])))
        else:
            forb.append((name, parse_spec(request["range"]), pos))

    masks = {}

    def match_mask(name, parsed):
        key = (name, parsed)
        mask = masks.get(key)
        if mask is None:
            mask = 0
            for j, entry in enumerate(pkgs.get(name, ())):
                if matches(entry["vt"], parsed):
                    mask |= 1 << j
            masks[key] = mask
        return mask

    def build(positions):
        dom = {}
        for name, entries in pkgs.items():
            mask = 0
            for i, entry in enumerate(entries):
                if req_eff[(name, i)] is None:
                    continue
                if entry["yanked"] and locked.get(name) != entry["vs"]:
                    continue
                mask |= 1 << i
            if mask:
                for pos, (target, parsed) in inst.items():
                    if pos in positions and target == name:
                        mask &= match_mask(name, parsed)
                        if not mask:
                            break
                for target, parsed, pos in forb:
                    if pos in positions and target == name and mask:
                        mask &= ~match_mask(name, parsed)
            dom[name] = mask
        return dom

    def search(dom0, roots, mode):
        """mode "sat": return True/False. mode "best": return (cost, plan) or None."""
        dom = dict(dom0)
        assigned = {}
        forced = set(roots)
        trail = []
        p_c = p_l = p_s = 0
        best = None

        def undo(mark):
            while len(trail) > mark:
                kind, a, b = trail.pop()
                if kind == "dom":
                    dom[a] = b
                elif kind == "forced":
                    forced.discard(a)
                else:
                    del assigned[a]

        def propagate(name, i):
            for target, parsed in req_eff[(name, i)]:
                if target in assigned:
                    if not matches(pkgs[target][assigned[target]]["vt"], parsed):
                        return False
                else:
                    new = dom[target] & match_mask(target, parsed)
                    if new != dom[target]:
                        trail.append(("dom", target, dom[target]))
                        dom[target] = new
                    if not new:
                        return False
                    if target not in forced:
                        trail.append(("forced", target, 0))
                        forced.add(target)
            for target, j in pairs.get((name, i), ()):
                if target in assigned:
                    if assigned[target] == j:
                        return False
                elif dom[target] & (1 << j):
                    trail.append(("dom", target, dom[target]))
                    dom[target] = dom[target] & ~(1 << j)
                    if not dom[target] and target in forced:
                        return False
            trail.append(("as", name, i))
            assigned[name] = i
            return True

        def domain_min(name):
            best_c = best_l = None
            lock = locked.get(name)
            mask = dom[name]
            while mask:
                b = mask & -mask
                mask ^= b
                entry = pkgs[name][b.bit_length() - 1]
                cost = 1 if (lock is not None and lock != entry["vs"]) else 0
                if best_c is None or cost < best_c:
                    best_c = cost
                if best_l is None or entry["lag"] < best_l:
                    best_l = entry["lag"]
            return best_c or 0, best_l or 0

        def bound():
            """Lexicographic lower bound on the final (changed, lag, size)."""
            fu = [name for name in forced if name not in assigned]
            lb_c, lb_l, lb_s = p_c, p_l, p_s + len(fu)
            for name in fu:
                cost, lag = domain_min(name)
                lb_c += cost
                lb_l += lag
            definite = set(fu)
            frontier = list(fu)
            while frontier:
                nxt = []
                for name in frontier:
                    common = None
                    mask = dom[name]
                    while mask:
                        b = mask & -mask
                        mask ^= b
                        targets = {
                            t for t, _ in req_eff[(name, b.bit_length() - 1)]
                            if t != name and t not in assigned and t not in definite
                        }
                        common = targets if common is None else (common & targets)
                    for target in common or ():
                        definite.add(target)
                        nxt.append(target)
                frontier = nxt
            for name in definite:
                if name in forced or name in assigned:
                    continue
                cost, lag = domain_min(name)
                lb_c += cost
                lb_l += lag
                lb_s += 1
            return lb_c, lb_l, lb_s

        def rec():
            nonlocal p_c, p_l, p_s, best
            name = None
            for candidate in sorted(forced):
                if candidate not in assigned:
                    name = candidate
                    break
            if name is None:
                if mode == "sat":
                    return True
                cost = (p_c, p_l, p_s)
                plan = {n: pkgs[n][i]["vs"] for n, i in assigned.items()}
                if best is None or cost < best[0]:
                    best = (cost, plan)
                elif cost == best[0] and tiebreak(plan, best[1]):
                    best = (cost, plan)
                return False
            entries = pkgs[name]
            lock = locked.get(name)
            order = []
            mask = dom[name]
            while mask:
                b = mask & -mask
                mask ^= b
                i = b.bit_length() - 1
                entry = entries[i]
                cost = 1 if (lock is not None and lock != entry["vs"]) else 0
                order.append((cost, entry["lag"],
                              tuple(-x for x in entry["vt"]), i))
            order.sort()
            for cost, lag, _negvt, i in order:
                mark = len(trail)
                p_c += cost
                p_l += lag
                p_s += 1
                found = False
                if propagate(name, i):
                    if mode == "sat":
                        found = rec()
                    elif best is None or bound() <= best[0]:
                        rec()
                undo(mark)
                p_c -= cost
                p_l -= lag
                p_s -= 1
                if found:
                    return True
            return False

        if mode == "sat":
            return rec()
        rec()
        return best

    # Full-request state.
    all_positions = set(range(len(requests)))
    full_dom = build(all_positions)
    root_names = []
    seen = set()
    for pos in sorted(inst):
        target = inst[pos][0]
        if target not in seen:
            seen.add(target)
            root_names.append(target)

    reach = set()
    stack = [n for n in root_names if n in pkgs]
    reach.update(stack)
    while stack:
        name = stack.pop()
        mask = full_dom[name]
        while mask:
            b = mask & -mask
            mask ^= b
            for target, _parsed in req_eff[(name, b.bit_length() - 1)]:
                if target not in reach:
                    reach.add(target)
                    stack.append(target)

    parent = {name: name for name in reach}

    def find(name):
        while parent[name] != name:
            parent[name] = parent[parent[name]]
            name = parent[name]
        return name

    def union(a, b):
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    for name in reach:
        mask = full_dom[name]
        while mask:
            b = mask & -mask
            mask ^= b
            for target, _parsed in req_eff[(name, b.bit_length() - 1)]:
                union(name, target)
    for (name, i), plist in pairs.items():
        if name in reach and (full_dom[name] >> i) & 1:
            for target, _j in plist:
                if target in reach:
                    union(name, target)

    comp_positions = {}
    absent_installs = []
    for pos, request in enumerate(requests):
        name = request["name"]
        if request["op"] == "install":
            if name in pkgs:
                comp_positions.setdefault(find(name), []).append(pos)
            else:
                absent_installs.append(pos)
        elif name in reach:
            comp_positions.setdefault(find(name), []).append(pos)

    cores = []
    plans = []
    for comp_id, positions in comp_positions.items():
        names = {n for n in reach if find(n) == comp_id}
        roots = [n for n in root_names if n in names]
        result = search(full_dom, roots, "best")
        if result is not None:
            plans.append(result)
            continue
        # Unsatisfiable: smallest core, fewest requests then lexicographic.
        positions.sort()
        found = None
        for size in range(1, len(positions) + 1):
            for sub in combinations(positions, size):
                sub_dom = build(set(sub))
                sub_roots = sorted({inst[p][0] for p in sub if p in inst})
                if not search(sub_dom, sub_roots, "sat"):
                    found = list(sub)
                    break
            if found:
                break
        cores.append(found or positions)
    cores.extend([pos] for pos in absent_installs)

    if cores:
        best_core = min(cores, key=lambda c: (len(c), c))
        return {"core": best_core}

    plan = {}
    score = [0, 0, 0]
    for cost, part in plans:
        plan.update(part)
        score[0] += cost[0]
        score[1] += cost[1]
        score[2] += cost[2]
    return {"plan": plan, "score": score}


def main():
    sys.setrecursionlimit(10000)
    jobs = json.load(sys.stdin)
    answers = []
    for job in jobs:
        pkgs, pairs = prepare(job["index"])
        answers.append([solve_query(pkgs, pairs, query) for query in job["queries"]])
    json.dump(answers, sys.stdout)


if __name__ == "__main__":
    main()
