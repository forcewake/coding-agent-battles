import json,sys

def dispatch(req):
 jobs=sorted(req['jobs'],key=lambda j:j['id']); crews=sorted(req['crews'],key=lambda c:c['id']); travel=req['travel']; n=len(jobs)
 options=[]
 for crew in crews:
  start,end=crew['shift']; base=crew['base']; skills=set(crew['skills']); opts={}
  def dominates(a,b):
   return a[1]<=b[1] and a[2]<=b[2] and (a[2]<b[2] or a[3]<=b[3])
  def add(mask,change,duty,dist,seq,visits,ret):
   bucket=opts.setdefault(mask,[]); item=(change,duty,dist,seq,visits,ret)
   if bucket and change>bucket[0][0]:return
   if bucket and change<bucket[0][0]:bucket.clear()
   if any(dominates(a,item) for a in bucket):return
   bucket[:]=[a for a in bucket if not dominates(item,a)]
   bucket.append(item)
  def walk(mask,site,now,dist,change,seq,visits):
   back=travel[site][base]; ret=now+back
   if ret<=end:add(mask,change,ret-start,dist+back,seq,visits,ret)
   if len(seq)==5:return
   for i,j in enumerate(jobs):
    if mask>>i&1 or not set(j['skills'])<=skills:continue
    leg=travel[site][j['site']]; arrival=now+leg
    starts=[max(arrival,lo) for lo,hi in j['windows'] if max(arrival,lo)+j['duration']<=hi]
    if not starts:continue
    t=min(starts); finish=t+j['duration']
    if finish>end:continue
    walk(mask|1<<i,j['site'],finish,dist+leg,change+int(j['preferred'] is not None and j['preferred']!=crew['id']),seq+(j['id'],),visits+((j['id'],t),))
  walk(0,base,start,0,0,(),())
  options.append(opts)
 states={0:[(0,0,0,(),())]}
 for opts in options:
  nxt={}
  for mask,front in states.items():
   for sub,choices in opts.items():
    if mask&sub:continue
    union=mask|sub
    for a in front:
     for b in choices:
      c=(a[0]+b[0],max(a[1],b[1]),a[2]+b[2],a[3]+(b[3],),a[4]+(b,))
      bucket=nxt.setdefault(union,[])
      if bucket and c[0]>bucket[0][0]:continue
      if bucket and c[0]<bucket[0][0]:bucket.clear()
      if any(dominates(x,c) for x in bucket):continue
      bucket[:]=[x for x in bucket if not dominates(c,x)]
      bucket.append(c)
  states=nxt
 bestfirst=None; essential=(1<<n)-1; best=None; bestmask=0
 for mask,front in states.items():
  val=sum(j['value'] for i,j in enumerate(jobs) if mask>>i&1); first=(-val,-mask.bit_count(),front[0][0])
  if bestfirst is None or first<bestfirst:bestfirst=first;essential=mask
  elif first==bestfirst:essential &= mask
  for x in front:
   key=first+(x[1],x[2],x[3])
   if best is None or key<best[0]:best=(key,x);bestmask=mask
 key,x=best
 routes=[[c['id'],[list(v) for v in b[4]],b[5]] for c,b in zip(crews,x[4])]
 return {'score':[-key[0],-key[1],key[2],key[3],key[4]],'routes':routes,'unserved':[j['id'] for i,j in enumerate(jobs) if not bestmask>>i&1],'essential':[j['id'] for i,j in enumerate(jobs) if essential>>i&1]}
json.dump([dispatch(r) for r in json.load(sys.stdin)],sys.stdout)
