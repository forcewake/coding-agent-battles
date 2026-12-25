import json
import sys
import itertools
from functools import lru_cache


def version(s):
    return tuple(map(int, s.split('.')))


@lru_cache(None)
def matches(v, spec):
    if spec == '*': return True
    v = version(v)
    for alternative in spec.split(' || '):
        good = True
        for item in alternative.split():
            i = 0
            while item[i] in '<>=!^': i += 1
            op, bound = item[:i], version(item[i:])
            good &= {'=': v == bound, '!=': v != bound, '<': v < bound,
                     '<=': v <= bound, '>': v > bound, '>=': v >= bound,
                     '^': bound <= v < (bound[0]+1, 0, 0)}[op]
        if good: return True
    return False


def answer(index, query):
    requests, overrides, locked = query['requests'], query['overrides'], query['locked']
    graph = {name: set() for name in index}
    for name, releases in index.items():
        for r in releases:
            for other in list(r['requires']) + list(r['conflicts']):
                graph.setdefault(other, set()).add(name)
                graph[name].add(other)
    for r in requests: graph.setdefault(r['name'], set())
    groups, component = [], {}
    for name in graph:
        if name in component: continue
        group, stack = set(), [name]
        while stack:
            n = stack.pop()
            if n in group: continue
            group.add(n); stack.extend(graph[n] - group)
        idx = len(groups); groups.append(group)
        for n in group: component[n] = idx
    domains = {}
    for name in graph:
        releases = index.get(name, [])
        nonyanked = [version(r['version']) for r in releases if not r.get('yanked')]
        domains[name] = []
        for r in releases:
            v = r['version']
            if r.get('yanked') and locked.get(name) != v: continue
            changed = int(name in locked and locked[name] != v)
            lag = sum(x > version(v) for x in nonyanked)
            domains[name].append((r, changed, lag))
        domains[name].sort(key=lambda x: (x[1], x[2], tuple(-p for p in version(x[0]['version']))))

    @lru_cache(None)
    def solve_group(g, positions, optimize):
        rs = [requests[i] for i in positions]
        installs, forbids = {}, {}
        for r in rs:
            target = installs if r['op'] == 'install' else forbids
            target.setdefault(r['name'], []).append(overrides.get(r['name'], r['range']) if r['op'] == 'install' else r['range'])
        best, bestkey = None, None
        def search(plan, required, constraints, score):
            nonlocal best, bestkey
            if bestkey is not None and score > bestkey[:3]: return False
            choices = {}
            for name in required:
                options = []
                for r, changed, lag in domains.get(name, []):
                    v = r['version']
                    if not all(matches(v, x) for x in constraints.get(name, ())): continue
                    if any(matches(v, x) for x in forbids.get(name, ())): continue
                    valid = True
                    for other, selected in plan.items():
                        if other != name and ((other in r['conflicts'] and matches(selected['version'], r['conflicts'][other])) or
                            (name in selected['conflicts'] and matches(v, selected['conflicts'][name]))):
                            valid = False; break
                    if valid: options.append((r, changed, lag))
                if name in plan:
                    if not any(r is plan[name] for r, _, _ in options): return False
                else:
                    if not options: return False
                    choices[name] = options
            if not choices:
                names = sorted(groups[g])
                tie = tuple((1, tuple(-x for x in version(plan[n]['version']))) if n in plan else (0, ()) for n in names)
                key = (*score, tie)
                if bestkey is None or key < bestkey: bestkey, best = key, dict(plan)
                return True
            name = min(choices, key=lambda n: (len(choices[n]), n))
            found = False
            for r, changed, lag in choices[name]:
                p = dict(plan); p[name] = r
                req = set(required); cons = {n: list(v) for n, v in constraints.items()}
                for dep, spec in r['requires'].items():
                    req.add(dep); cons.setdefault(dep, []).append(overrides.get(dep, spec))
                if search(p, req, cons, (score[0]+changed, score[1]+lag, score[2]+1)):
                    found = True
                    if not optimize: return True
            return found
        search({}, set(installs), installs, (0,0,0))
        return None if best is None else (best, bestkey[:3])

    def solve(positions, optimize):
        selected = {}
        for i in positions: selected.setdefault(component[requests[i]['name']], []).append(i)
        plan, score = {}, [0,0,0]
        for g, pos in selected.items():
            result = solve_group(g, tuple(pos), optimize)
            if result is None: return None
            part, costs = result; plan.update(part)
            score = [a+b for a,b in zip(score,costs)]
        return plan, score
    allpos = tuple(range(len(requests)))
    result = solve(allpos, True)
    if result is None:
        for size in range(1, len(requests)+1):
            for subset in itertools.combinations(allpos, size):
                if solve(subset, False) is None: return {'core': list(subset)}
    plan, score = result
    return {'plan': {n: plan[n]['version'] for n in sorted(plan)}, 'score': score}


if __name__ == '__main__':
    jobs = json.load(sys.stdin)
    json.dump([[answer(job['index'], q) for q in job['queries']] for job in jobs], sys.stdout)
