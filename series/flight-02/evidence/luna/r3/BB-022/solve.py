import json
import itertools
import operator
import sys

OPS = {'=': operator.eq, '!=': operator.ne, '<': operator.lt, '<=': operator.le,
       '>': operator.gt, '>=': operator.ge}

def parse(version):
    return tuple(int(part) for part in version.split('.'))

def holds(version, comparator):
    text = comparator.lstrip('<>=!^')
    op, bound = comparator[:-len(text)], parse(text)
    if op == '^':
        return bound <= version < (bound[0] + 1, 0, 0)
    return OPS[op](version, bound)

def matches(version, spec):
    if spec == '*':
        return True
    v = parse(version)
    return any(all(holds(v, item) for item in option.split()) for option in spec.split(' || '))

def tie_key(plan, names):
    key = []
    for name in names:
        if name not in plan:
            key.append((0, (0, 0, 0)))
        else:
            key.append((1, tuple(-x for x in parse(plan[name]['version']))))
    return tuple(key)

def solve_component(index, requests, overrides, locked):
    if not requests:
        return {}
    best_plan = None
    best_key = None
    forbids = {}
    for r in requests:
        if r['op'] == 'forbid':
            forbids.setdefault(r['name'], []).append(r['range'])
    roots = [(r['name'], overrides.get(r['name'], r['range']))
             for r in requests if r['op'] == 'install']
    names = sorted(set(index) | {name for name, _ in roots})

    def candidates(name, spec):
        result = []
        for release in index.get(name, []):
            version = release['version']
            if not matches(version, spec):
                continue
            if release.get('yanked') and locked.get(name) != version:
                continue
            if any(matches(version, bad) for bad in forbids.get(name, [])):
                continue
            result.append(release)
        result.sort(key=lambda r: parse(r['version']), reverse=True)
        return result

    def conflict(release, name, plan):
        version = release['version']
        for other, bad in release.get('conflicts', {}).items():
            if other != name and other in plan and matches(plan[other]['version'], bad):
                return True
        for other, selected in plan.items():
            if other == name:
                continue
            if matches(version, selected.get('conflicts', {}).get(name, '!=0.0.0')):
                # No entry means no conflict; the sentinel must never match valid versions.
                if name in selected.get('conflicts', {}):
                    return True
        return False

    def search(pos, queue, plan):
        nonlocal best_plan, best_key
        if pos == len(roots) and not queue:
            names_sorted = sorted(index)
            changed = sum(1 for name, release in plan.items()
                          if name in locked and locked[name] != release['version'])
            lag = sum(1 for name, release in plan.items() for other in index.get(name, [])
                      if not other.get('yanked') and parse(other['version']) > parse(release['version']))
            score = (changed, lag, len(plan), tie_key(plan, names_sorted))
            if best_key is None or score < best_key:
                best_key, best_plan = score, dict(plan)
            return
        if pos < len(roots):
            name, spec = roots[pos]
            search(pos + 1, queue + [(name, spec)], plan)
            return
        name, spec = queue[0]
        rest = queue[1:]
        if name in plan:
            if matches(plan[name]['version'], spec):
                search(pos, rest, plan)
            return
        for release in candidates(name, spec):
            if conflict(release, name, plan):
                continue
            new_plan = dict(plan)
            new_plan[name] = release
            reqs = [(dep, overrides.get(dep, dep_spec)) for dep, dep_spec in release.get('requires', {}).items()]
            search(pos, rest + reqs, new_plan)

    search(0, [], {})
    return best_plan

def components(index):
    graph = {name: set() for name in index}
    for name, releases in index.items():
        for release in releases:
            for other in list(release.get('requires', {})) + list(release.get('conflicts', {})):
                graph.setdefault(other, set())
                graph[name].add(other)
                graph[other].add(name)
    result = []
    unseen = set(graph)
    while unseen:
        root = min(unseen)
        stack = [root]
        group = set()
        unseen.remove(root)
        while stack:
            item = stack.pop()
            group.add(item)
            for nxt in graph[item] & unseen:
                unseen.remove(nxt)
                stack.append(nxt)
        result.append(group)
    return result

def solve(index, query):
    groups = components(index)
    for r in query['requests']:
        if r['op'] == 'install' and r['name'] not in index:
            return {'core': minimum_core(index, query)}
    plan = {}
    for group in groups:
        reqs = [r for r in query['requests'] if r['name'] in group]
        if any(r['op'] == 'install' for r in reqs):
            part = solve_component(index, reqs, query['overrides'], query['locked'])
            if part is None:
                return {'core': minimum_core(index, query)}
            plan.update({name: release['version'] for name, release in part.items()})
    changed = sum(name in query['locked'] and query['locked'][name] != version for name, version in plan.items())
    lag = sum(1 for name, version in plan.items() for release in index[name]
              if not release.get('yanked') and parse(release['version']) > parse(version))
    return {'plan': plan, 'score': [changed, lag, len(plan)]}

def satisfiable_subset(index, query, subset):
    reqs = [query['requests'][i] for i in subset]
    for r in reqs:
        if r['op'] == 'install' and r['name'] not in index:
            return False
    for group in components(index):
        part_requests = [r for r in reqs if r['name'] in group]
        if any(r['op'] == 'install' for r in part_requests):
            if solve_component(index, part_requests, query['overrides'], query['locked']) is None:
                return False
    return True

def minimum_core(index, query):
    n = len(query['requests'])
    for size in range(n + 1):
        for subset in itertools.combinations(range(n), size):
            if not satisfiable_subset(index, query, subset):
                return list(subset)
    return list(range(n))

def main():
    jobs = json.load(sys.stdin)
    json.dump([[solve(job['index'], query) for query in job['queries']] for job in jobs], sys.stdout)

if __name__ == '__main__':
    main()
