import json, sys, re, itertools
from functools import lru_cache

@lru_cache(None)
def version(s): return tuple(map(int, s.split('.')))
@lru_cache(None)
def matches(v, spec):
    v = version(v)
    if spec == '*': return True
    for part in spec.split(' || '):
        ok = True
        for token in part.split():
            op, text = re.fullmatch(r'(\^|!=|<=|>=|=|<|>)(.*)', token).groups(); b = version(text)
            if not {'=': v == b, '!=': v != b, '<': v < b, '<=': v <= b, '>': v > b, '>=': v >= b, '^': b <= v < (b[0]+1,0,0)}[op]: ok = False; break
        if ok: return True
    return False

def answer(index, query):
    requests = query['requests']; override = query['overrides']; locked = query['locked']
    names = set(index)
    for rs in index.values():
        for r in rs: names.update(r['requires']); names.update(r['conflicts'])
    names.update(r['name'] for r in requests)
    parent = {n:n for n in names}
    def root(n):
        while n != parent[n]: n = parent[n]
        return n
    def union(a,b):
        a=root(a); b=root(b)
        if a != b: parent[b]=a
    for n, rs in index.items():
        for r in rs:
            for other in set(r['requires']) | set(r['conflicts']): union(n,other)
    groups = {}
    for n in names: groups.setdefault(root(n), []).append(n)
    domains = {}
    for n in names:
        releases = index.get(n, [])
        candidates = []
        for r in releases:
            v = r['version']
            if r.get('yanked') and locked.get(n) != v: continue
            lag = sum(not other.get('yanked') and version(other['version']) > version(v) for other in releases)
            change = int(n in locked and locked[n] != v)
            candidates.append((r, change, lag))
        domains[n] = sorted(candidates, key=lambda x: (x[1],x[2],tuple(-v for v in version(x[0]['version']))))
    def component(group, indices, optimize):
        group_set = set(group); needed = set(); specs = {}; forbids = {}
        for i in indices:
            req = requests[i]; n = req['name']
            if n not in group_set: continue
            if req['op'] == 'install': needed.add(n); specs.setdefault(n, []).append(override.get(n, req['range']))
            else: forbids.setdefault(n, []).append(req['range'])
        if not needed: return ({}, (0,0,0))
        best = None; bestkey = None
        def dfs(selected, required, constraints, change, lag):
            nonlocal best, bestkey
            available = {}
            for n in required:
                cand = []
                for item in domains[n]:
                    r, c, l = item; v = r['version']
                    if any(not matches(v, s) for s in constraints.get(n, ())): continue
                    if any(matches(v, s) for s in forbids.get(n, ())): continue
                    if n in selected and selected[n] is not item: continue
                    bad = False
                    for other, chosen in selected.items():
                        if other == n: continue
                        ov = chosen[0]['version']
                        if (other in r['conflicts'] and matches(ov,r['conflicts'][other])) or (n in chosen[0]['conflicts'] and matches(v,chosen[0]['conflicts'][n])): bad = True; break
                    if not bad: cand.append(item)
                if not cand: return False
                if n not in selected: available[n] = cand
            if bestkey is not None:
                lower_change = change + sum(min(x[1] for x in d) for d in available.values())
                lower_lag = lag + sum(min(x[2] for x in d) for d in available.values())
                if (lower_change, lower_lag, len(required)) > bestkey[:3]: return False
            if not available:
                order = tuple((0,()) if n not in selected else (1, tuple(-x for x in version(selected[n][0]['version']))) for n in sorted(group))
                key = (change, lag, len(selected), order)
                if bestkey is None or key < bestkey: bestkey = key; best = dict(selected)
                return not optimize
            n = min(available, key=lambda k: (len(available[k]), k))
            for item in available[n]:
                r,c,l = item; newsel = dict(selected); newsel[n] = item
                newreq = set(required); newcon = {k:list(v) for k,v in constraints.items()}
                for dep, spec in r['requires'].items():
                    newreq.add(dep); newcon.setdefault(dep, []).append(override.get(dep,spec))
                if dfs(newsel,newreq,newcon,change+c,lag+l): return True
            return False
        dfs({}, needed, specs, 0, 0)
        if best is None: return None
        return ({n: item[0]['version'] for n,item in best.items()}, bestkey[:3])
    active_groups = [g for g in groups.values() if any(r['op']=='install' and r['name'] in g for r in requests)]
    results = [component(g, range(len(requests)), True) for g in active_groups]
    if all(r is not None for r in results):
        plan = {}; score = [0,0,0]
        for p,s in results:
            plan.update(p)
            for i in range(3): score[i] += s[i]
        return {'plan': dict(sorted(plan.items())), 'score':score}
    # An unsatisfiable request set must contain one unsatisfiable independent group.
    candidates = []
    for group, result in zip(active_groups, results):
        if result is not None: continue
        relevant = [i for i,r in enumerate(requests) if r['name'] in group]
        found = None
        for size in range(1,len(relevant)+1):
            for subset in itertools.combinations(relevant,size):
                if not any(requests[i]['op']=='install' for i in subset): continue
                if component(group,subset,False) is None: found = subset; break
            if found is not None: break
        candidates.append(found)
    return {'core':list(min(candidates,key=lambda x:(len(x),x)))}

jobs=json.load(sys.stdin)
json.dump([[answer(j['index'],q) for q in j['queries']] for j in jobs],sys.stdout)
