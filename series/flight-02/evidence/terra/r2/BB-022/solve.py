import json, sys, itertools, operator
from functools import lru_cache

ops={'=':operator.eq,'!=':operator.ne,'<':operator.lt,'<=':operator.le,'>':operator.gt,'>=':operator.ge}
def ver(s): return tuple(map(int,s.split('.')))
@lru_cache(None)
def matches(v,s):
    if s=='*': return True
    v=ver(v)
    for alt in s.split(' || '):
        ok=True
        for x in alt.split():
            t=x.lstrip('<>=!^'); o=x[:-len(t)]; b=ver(t)
            if not (b<=v<(b[0]+1,0,0) if o=='^' else ops[o](v,b)): ok=False; break
        if ok: return True
    return False

def answer(index,q):
    req=q['requests']; override=q['overrides']; locked=q['locked']
    names=set(index)|{r['name'] for r in req}
    for releases in index.values():
        for r in releases: names.update(r['requires']); names.update(r['conflicts'])
    graph={n:set() for n in names}
    for n,releases in index.items():
        for r in releases:
            for k in list(r['requires'])+list(r['conflicts']):
                graph[n].add(k); graph[k].add(n)
    components=[]; seen=set()
    for n in sorted(names):
        if n in seen: continue
        todo=[n]; seen.add(n); group=set()
        while todo:
            x=todo.pop(); group.add(x)
            for y in graph[x]-seen: seen.add(y); todo.append(y)
        components.append(group)
    allplan={}; score=[0,0,0]; failures=[]
    for group in components:
        ids=[i for i,r in enumerate(req) if r['name'] in group]
        if not any(req[i]['op']=='install' for i in ids): continue
        releases={}
        for n in group:
            rs=index.get(n,[])
            releases[n]=sorted([r for r in rs if not r.get('yanked') or locked.get(n)==r['version']],key=lambda r:ver(r['version']),reverse=True)
        costs={(n,r['version']):(int(n in locked and locked[n]!=r['version']),sum(ver(t['version'])>ver(r['version']) and not t.get('yanked') for t in index.get(n,[])),1) for n in group for r in releases[n]}
        def solve(chosen_ids, optimize):
            constraints={}; forbidden={}
            for i in chosen_ids:
                r=req[i]; n=r['name']
                if r['op']=='install': constraints.setdefault(n,[]).append(override.get(n,r['range']))
                else: forbidden.setdefault(n,[]).append(r['range'])
            best=None; bestplan=None
            def dfs(plan,cons,sc):
                nonlocal best,bestplan
                if best is not None and sc>best: return False
                for n,r in plan.items():
                    if any(not matches(r['version'],s) for s in cons.get(n,())): return False
                if len(plan)==len(cons):
                    tie=tuple((0,) if n not in plan else (1,tuple(-x for x in ver(plan[n]['version']))) for n in sorted(group))
                    key=(sc,tie)
                    if bestplan is None or key<(best, bestplan[0]): best=sc; bestplan=(tie,dict(plan))
                    return True
                choice=None; candidates=None
                for n in cons:
                    if n in plan: continue
                    valid=[]
                    for r in releases.get(n,[]):
                        v=r['version']
                        if any(not matches(v,s) for s in cons[n]) or any(matches(v,s) for s in forbidden.get(n,())): continue
                        if any((m!=n and m in plan and matches(plan[m]['version'],s)) for m,s in r['conflicts'].items()): continue
                        if any(n!=m and n in other['conflicts'] and matches(v,other['conflicts'][n]) for m,other in plan.items()): continue
                        valid.append(r)
                    if not valid: return False
                    if candidates is None or len(valid)<len(candidates): choice=n; candidates=valid
                candidates.sort(key=lambda r:costs[(choice,r['version'])])
                found=False
                for r in candidates:
                    c=costs[(choice,r['version'])]; newscore=tuple(sc[i]+c[i] for i in range(3))
                    if best is not None and newscore>best: continue
                    nc={k:list(v) for k,v in cons.items()}
                    for n,s in r['requires'].items(): nc.setdefault(n,[]).append(override.get(n,s))
                    plan[choice]=r
                    found=dfs(plan,nc,newscore) or found
                    del plan[choice]
                    if found and not optimize: return True
                return found
            dfs({},constraints,(0,0,0))
            return None if bestplan is None else (best,bestplan[1])
        result=solve(ids,True)
        if result is None:
            for size in range(1,len(ids)+1):
                core=next((list(c) for c in itertools.combinations(ids,size) if solve(c,False) is None),None)
                if core is not None: failures.append(core); break
        else:
            sc,plan=result
            for i in range(3): score[i]+=sc[i]
            allplan.update({n:r['version'] for n,r in plan.items()})
    if failures: return {'core':min(failures,key=lambda x:(len(x),x))}
    return {'plan':dict(sorted(allplan.items())),'score':score}

def main():
    jobs=json.load(sys.stdin)
    json.dump([[answer(j['index'],q) for q in j['queries']] for j in jobs],sys.stdout)
if __name__=='__main__': main()
