"""Dependency resolver with constraint propagation and exact optimisation."""

import json
import sys

_VER_CACHE = {}
_RANGE_CACHE = {}


def parse_ver(text):
    value = _VER_CACHE.get(text)
    if value is None:
        value = tuple(int(part) for part in text.split('.'))
        _VER_CACHE[text] = value
    return value


def parse_range(spec):
    value = _RANGE_CACHE.get(spec)
    if value is not None:
        return value
    if spec == '*':
        value = None
    else:
        alternatives = []
        for alternative in spec.split(' || '):
            terms = []
            for comparator in alternative.split():
                if comparator.startswith('^'):
                    terms.append((4, parse_ver(comparator[1:])))
                elif comparator.startswith('<='):
                    terms.append((1, parse_ver(comparator[2:])))
                elif comparator.startswith('>='):
                    terms.append((5, parse_ver(comparator[2:])))
                elif comparator.startswith('!='):
                    terms.append((6, parse_ver(comparator[2:])))
                elif comparator.startswith('='):
                    terms.append((0, parse_ver(comparator[1:])))
                elif comparator.startswith('<'):
                    terms.append((2, parse_ver(comparator[1:])))
                else:
                    terms.append((3, parse_ver(comparator[1:])))
            alternatives.append(terms)
        value = alternatives
    _RANGE_CACHE[spec] = value
    return value


def matches(version, parsed_range):
    if parsed_range is None:
        return True
    for terms in parsed_range:
        good = True
        for op, bound in terms:
            if op == 0:
                good = version == bound
            elif op == 1:
                good = version <= bound
            elif op == 2:
                good = version < bound
            elif op == 3:
                good = version > bound
            elif op == 4:
                good = bound <= version < (bound[0] + 1, 0, 0)
            elif op == 5:
                good = version >= bound
            else:
                good = version != bound
            if not good:
                break
        if good:
            return True
    return False


def prepare_index(index):
    names = sorted(name for name, releases in index.items() if releases)
    release_lists = []
    for name in names:
        releases = []
        for release in index[name]:
            version = release["version"]
            releases.append({
                "version": version,
                "vt": parse_ver(version),
                "yanked": bool(release.get("yanked", False)),
                "requires": release.get("requires", {}),
                "conflicts": release.get("conflicts", {}),
            })
        releases.sort(key=lambda r: r["vt"], reverse=True)
        release_lists.append(releases)
    return names, release_lists


def build_query(prepared, query):
    names, release_lists = prepared
    n = len(names)
    var_index = {name: i for i, name in enumerate(names)}
    counts = [len(release_lists[i]) for i in range(n)]
    full_domains = [(1 << (counts[i] + 1)) - 1 for i in range(n)]
    base_domains = full_domains.copy()
    locked = query.get("locked", {})
    overrides = query.get("overrides", {})

    for i, name in enumerate(names):
        for r, release in enumerate(release_lists[i], 1):
            if release["yanked"] and locked.get(name) != release["version"]:
                base_domains[i] &= ~(1 << r)

    mask_cache = {}

    def allowed_mask(j, spec):
        key = (j, spec)
        cached = mask_cache.get(key)
        if cached is not None:
            return cached
        parsed = parse_range(spec)
        result = 0
        for s, release in enumerate(release_lists[j], 1):
            if matches(release["vt"], parsed):
                result |= (1 << s)
        mask_cache[key] = result
        return result

    release_reqs = [[None] for _ in range(n)]
    for i in range(n):
        for r, release in enumerate(release_lists[i], 1):
            release_reqs[i].append([])
            if not (base_domains[i] & (1 << r)):
                continue
            okay = True
            reqs = []
            for dep_name, original_spec in release["requires"].items():
                effective = overrides.get(dep_name, original_spec)
                if dep_name not in var_index:
                    okay = False
                    break
                j = var_index[dep_name]
                allowed = allowed_mask(j, effective)
                if j == i:
                    if not (allowed & (1 << r)):
                        okay = False
                        break
                    continue
                if allowed == 0:
                    okay = False
                    break
                reqs.append((j, allowed))
            if not okay:
                base_domains[i] &= ~(1 << r)
            else:
                release_reqs[i][r] = reqs

    pairs = {}

    def get_pair(a, b):
        key = (a, b)
        pair = pairs.get(key)
        if pair is None:
            pair = [[0] * (counts[a] + 1), [0] * (counts[b] + 1)]
            pairs[key] = pair
        return pair

    for i in range(n):
        active_i = base_domains[i]
        for r, release in enumerate(release_lists[i], 1):
            if not (active_i & (1 << r)):
                continue
            for target_name, bad_spec in release["conflicts"].items():
                if target_name == names[i] or target_name not in var_index:
                    continue
                j = var_index[target_name]
                targets = allowed_mask(j, bad_spec) & base_domains[j]
                if not targets:
                    continue
                bit_r = 1 << r
                if i < j:
                    pair = get_pair(i, j)
                    pair[0][r] |= targets
                    bits = targets
                    while bits:
                        lsb = bits & -bits
                        bits -= lsb
                        s = lsb.bit_length() - 1
                        pair[1][s] |= bit_r
                else:
                    pair = get_pair(j, i)
                    pair[1][r] |= targets
                    bits = targets
                    while bits:
                        lsb = bits & -bits
                        bits -= lsb
                        s = lsb.bit_length() - 1
                        pair[0][s] |= bit_r

    req_by_target = [[] for _ in range(n)]
    degree = [0] * n
    for i in range(n):
        active_i = base_domains[i]
        for r in range(1, counts[i] + 1):
            bit_r = 1 << r
            if not (active_i & bit_r):
                continue
            for j, allowed in release_reqs[i][r]:
                req_by_target[j].append((i, bit_r, allowed))
                degree[i] += 1
                degree[j] += 1

    conf_neighbors = [[] for _ in range(n)]
    for (a, b), pair in pairs.items():
        arr_a, arr_b = pair
        for r in range(1, counts[a] + 1):
            if not (base_domains[a] & (1 << r)):
                arr_a[r] = 0
            else:
                arr_a[r] &= base_domains[b] & ~1
        for s in range(1, counts[b] + 1):
            if not (base_domains[b] & (1 << s)):
                arr_b[s] = 0
            else:
                arr_b[s] &= base_domains[a] & ~1
        if any(arr_a) or any(arr_b):
            conf_neighbors[b].append((a, arr_a))
            conf_neighbors[a].append((b, arr_b))
            degree[a] += 1
            degree[b] += 1

    parent = list(range(n))

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a, b):
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    for j in range(n):
        for i, _bit, _allowed in req_by_target[j]:
            if i != j:
                union(i, j)
    for (a, b) in pairs:
        union(a, b)

    component_map = {}
    for i in range(n):
        root = find(i)
        component_map.setdefault(root, []).append(i)
    components = list(component_map.values())

    def propagate(dom, queue):
        stack = list(queue)
        inq = [False] * n
        for x in stack:
            inq[x] = True
        while stack:
            j = stack.pop()
            inq[j] = False
            dj = dom[j]
            if dj == 0:
                return False
            for i, bit, allowed in req_by_target[j]:
                di = dom[i]
                if (di & bit) and not (dj & allowed):
                    di &= ~bit
                    if di == 0:
                        return False
                    dom[i] = di
                    if not inq[i]:
                        inq[i] = True
                        stack.append(i)
            for i, arr in conf_neighbors[j]:
                di = dom[i]
                bits = di & ~1
                if not bits:
                    continue
                remove = 0
                while bits:
                    lsb = bits & -bits
                    bits -= lsb
                    r = lsb.bit_length() - 1
                    if not (dj & ~arr[r]):
                        remove |= lsb
                if remove:
                    di &= ~remove
                    if di == 0:
                        return False
                    dom[i] = di
                    if not inq[i]:
                        inq[i] = True
                        stack.append(i)
        return True

    requests = query.get("requests", [])
    req_effects = []
    all_packages_queue = list(range(n))
    for request in requests:
        op = request["op"]
        name = request["name"]
        if op == "install":
            spec = overrides.get(name, request["range"])
            if name not in var_index:
                req_effects.append(("bad", 0, 0))
            else:
                pkg = var_index[name]
                req_effects.append(("mask", pkg, allowed_mask(pkg, spec)))
        else:
            if name not in var_index:
                req_effects.append(("none", 0, 0))
            else:
                pkg = var_index[name]
                disallowed = allowed_mask(pkg, request["range"])
                req_effects.append(("mask", pkg, full_domains[pkg] & ~disallowed))

    def prepare_domains(subset_mask):
        dom = base_domains.copy()
        bits = subset_mask
        while bits:
            lsb = bits & -bits
            bits -= lsb
            k = lsb.bit_length() - 1
            kind, pkg, allowed = req_effects[k]
            if kind == "bad":
                return None
            if kind == "mask":
                dom[pkg] &= allowed
                if dom[pkg] == 0:
                    return None
        if n and not propagate(dom, all_packages_queue):
            return None
        return dom

    def sat_component(dom, component):
        var = -1
        best_count = 1 << 30
        best_degree = -1
        for i in component:
            mask = dom[i]
            count = mask.bit_count()
            if count > 1:
                if count < best_count or (count == best_count and degree[i] > best_degree):
                    best_count = count
                    best_degree = degree[i]
                    var = i
        if var < 0:
            return True
        bits = dom[var]
        while bits:
            lsb = bits & -bits
            bits -= lsb
            next_dom = dom.copy()
            next_dom[var] = lsb
            if propagate(next_dom, [var]):
                if sat_component(next_dom, component):
                    return True
        return False

    feasible_cache = {}

    def check(subset_mask):
        cached = feasible_cache.get(subset_mask)
        if cached is not None:
            return cached
        dom = prepare_domains(subset_mask)
        if dom is None:
            feasible_cache[subset_mask] = False
            return False
        for component in components:
            if not sat_component(dom, component):
                feasible_cache[subset_mask] = False
                return False
        feasible_cache[subset_mask] = True
        return True

    max_r = max(counts) if counts else 0
    max_lag_total = n * max_r
    b2 = n + 1
    b1 = (max_lag_total + 1) * b2
    base_num = max(2, max_r + 1)
    big = base_num ** n
    option_cost = []
    option_parts = []
    min_cost_tables = []
    for i, name in enumerate(names):
        weight = base_num ** (n - 1 - i)
        costs = [0] * (counts[i] + 1)
        parts = [(0, 0, 0)] * (counts[i] + 1)
        for r, release in enumerate(release_lists[i], 1):
            changed = 1 if (name in locked and locked[name] != release["version"]) else 0
            lag = 0
            for newer in release_lists[i][:r - 1]:
                if not newer["yanked"]:
                    lag += 1
            size = 1
            parts[r] = (changed, lag, size)
            primary = changed * b1 + lag * b2 + size
            tie = r * weight
            costs[r] = primary * big + tie
        costs[0] = 0
        parts[0] = (0, 0, 0)
        option_cost.append(costs)
        option_parts.append(parts)
        table = [None] * (1 << (counts[i] + 1))
        for mask in range(1, len(table)):
            lsb = mask & -mask
            r = lsb.bit_length() - 1
            rest = mask ^ lsb
            if rest == 0:
                table[mask] = costs[r]
            else:
                previous = table[rest]
                table[mask] = costs[r] if costs[r] < previous else previous
        min_cost_tables.append(table)

    def optimize(dom):
        assignment = [0] * n
        total_parts = [0, 0, 0]
        for component in components:
            best_cost = [None]
            best_assign = [None]
            mincost = min_cost_tables
            ocost = option_cost

            def rec(d):
                lb = 0
                var = -1
                best_count = 1 << 30
                best_degree = -1
                for i in component:
                    mask = d[i]
                    if mask == 0:
                        return
                    c = mincost[i][mask]
                    lb += c
                    if best_cost[0] is not None and lb >= best_cost[0]:
                        return
                    count = mask.bit_count()
                    if count > 1:
                        if count < best_count or (count == best_count and degree[i] > best_degree):
                            best_count = count
                            best_degree = degree[i]
                            var = i
                if var < 0:
                    if best_cost[0] is None or lb < best_cost[0]:
                        best_cost[0] = lb
                        best_assign[0] = {
                            i: (d[i] & -d[i]).bit_length() - 1 for i in component
                        }
                    return
                options = []
                bits = d[var]
                while bits:
                    lsb = bits & -bits
                    bits -= lsb
                    r = lsb.bit_length() - 1
                    options.append((ocost[var][r], lsb))
                options.sort(key=lambda item: item[0])
                for _c, lsb in options:
                    next_dom = d.copy()
                    next_dom[var] = lsb
                    if propagate(next_dom, [var]):
                        rec(next_dom)

            rec(dom)
            if best_assign[0] is None:
                return None
            for i, r in best_assign[0].items():
                assignment[i] = r
                part = option_parts[i][r]
                total_parts[0] += part[0]
                total_parts[1] += part[1]
                total_parts[2] += part[2]
        plan = {}
        for i, r in enumerate(assignment):
            if r:
                plan[names[i]] = release_lists[i][r - 1]["version"]
        return {"plan": plan, "score": total_parts}

    return {
        "check": check,
        "prepare_domains": prepare_domains,
        "optimize": optimize,
        "feasible_cache": feasible_cache,
        "n": n,
        "var_index": var_index,
    }


def answer_query(prepared, query):
    ctx = build_query(prepared, query)
    requests = query.get("requests", [])
    m = len(requests)
    full_mask = (1 << m) - 1
    dom = ctx["prepare_domains"](full_mask)
    if dom is not None:
        result = ctx["optimize"](dom)
        if result is not None:
            return result
    check = ctx["check"]
    check_cache = ctx["feasible_cache"]
    check_cache[full_mask] = False

    def find_core():
        for size in range(1, m + 1):
            def dfs(start, chosen_mask, chosen_list, need):
                if need == 0:
                    if not check(chosen_mask):
                        return chosen_list
                    return None
                if m - start < need:
                    return None
                remaining_mask = full_mask & ~((1 << start) - 1)
                if check(chosen_mask | remaining_mask):
                    return None
                last = m - need
                for i in range(start, last + 1):
                    result = dfs(i + 1, chosen_mask | (1 << i), chosen_list + [i], need - 1)
                    if result is not None:
                        return result
                return None

            result = dfs(0, 0, [], size)
            if result is not None:
                return result
        return []

    return {"core": find_core()}


def main():
    jobs = json.load(sys.stdin)
    output = []
    for job in jobs:
        prepared = prepare_index(job["index"])
        output.append([answer_query(prepared, query) for query in job["queries"]])
    json.dump(output, sys.stdout)


if __name__ == "__main__":
    main()
