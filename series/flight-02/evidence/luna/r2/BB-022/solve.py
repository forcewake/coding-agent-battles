import json
import sys
from itertools import combinations


def version(s):
    return tuple(map(int, s.split('.')))


def matches(v, spec):
    if spec == '*': return True
    v = version(v)
    for alt in spec.split(' || '):
        ok = True
        for token in alt.split():
            if token[0] == '^':
                b = version(token[1:]); good = b <= v < (b[0]+1,0,0)
            else:
                op = token[:2] if token[:2] in ('>=','<=','!=') else token[0]
                b = version(token[len(op):]); good = {'=':v==b,'!=':v!=b,'<':v<b,'<=':v<=b,'>':v>b,'>=':v>=b}[op]
            ok &= good
        if ok: return True
    return False


def solve(index, query, reqs):
    overrides, locked = query['overrides'], query['locked']
    names = sorted(index)
    rels = {n: sorted(index[n], key=lambda r: version(r['version']), reverse=True) for n in names}
    forbids = {n: [r['range'] for r in reqs if r['op']=='forbid' and r['name']==n] for n in names}
    root = {}
    for r in reqs:
        if r['op']=='install' and r['name'] in index:
            root.setdefault(r['name'], []).append(overrides.get(r['name'],r['range']))
        elif r['op']=='install' and r['name'] not in index:
            return None
    best = None; bestkey = None; visited=set()
    def candidates(n, specs):
        out=[]
        for r in rels[n]:
            v=r['version']
            if r.get('yanked') and locked.get(n)!=v: continue
            if any(not matches(v,s) for s in specs): continue
            if any(matches(v,s) for s in forbids[n]): continue
            out.append(r)
        return out
    def recurse(chosen, demands):
        nonlocal best,bestkey
        # constraints from all currently selected releases
        for n,r in chosen.items():
            for target,spec in r.get('requires',{}).items():
                spec=overrides.get(target,spec)
                if target not in index: return
                if target in chosen:
                    if not matches(chosen[target]['version'],spec): return
                else: demands.setdefault(target,[]).append(spec)
        for a,ra in chosen.items():
            for b,rb in chosen.items():
                if a!=b and b in ra.get('conflicts',{}) and matches(rb['version'],ra['conflicts'][b]): return
        todo=[n for n in demands if n not in chosen]
        if not todo:
            plan={n:r['version'] for n,r in chosen.items()}
            changed=sum(1 for n,v in plan.items() if n in locked and locked[n]!=v)
            lag=sum(sum(1 for rr in rels[n] if not rr.get('yanked') and version(rr['version'])>version(v)) for n,v in plan.items())
            score=(changed,lag,len(plan))
            tie=tuple((0,()) if n not in plan else (1,tuple(-x for x in version(plan[n]))) for n in names)
            key=score+ (tie,)
            if bestkey is None or key<bestkey: bestkey=key; best=(plan,score)
            return
        n=min(todo,key=lambda x:(len(candidates(x,demands[x])),x))
        for r in candidates(n,demands[n]):
            # conflicts with already assigned releases, in either direction
            bad=False
            for a,ra in chosen.items():
                if n in ra.get('conflicts',{}) and matches(r['version'],ra['conflicts'][n]): bad=True
                if a in r.get('conflicts',{}) and matches(ra['version'],r['conflicts'][a]): bad=True
            if bad: continue
            nd={k:list(v) for k,v in demands.items()}; nc=dict(chosen); nc[n]=r
            recurse(nc,nd)
    recurse({}, {n:list(s) for n,s in root.items()})
    return best


def answer(index,q):
    req=q['requests']; result=solve(index,q,req)
    if result is not None:
        plan,score=result
        return {'plan':plan,'score':list(score)}
    for size in range(len(req)+1):
        for inds in combinations(range(len(req)),size):
            if solve(index,q,[req[i] for i in inds]) is None: return {'core':list(inds)}
    return {'core':[]}


def main():
    jobs=json.load(sys.stdin)
    json.dump([[answer(j['index'],q) for q in j['queries']] for j in jobs],sys.stdout)

if __name__=='__main__': main()
