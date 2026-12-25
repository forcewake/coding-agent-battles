import json,sys

def dispatch(req):
 travel=req['travel'];jobs=req['jobs'];crews=sorted(req['crews'],key=lambda x:x['id']);n=len(jobs);routes=[]
 for c in crews:
  skills=set(c['skills']);start,end=c['shift'];per={}
  def walk(seq,mask,now,site,starts,dist):
   back=travel[site][c['base']];ret=now+back;duty=ret-start;ids=tuple(jobs[i]['id'] for i in seq)
   r=(mask,seq,starts,ret,duty,dist+back,ids);arr=per.setdefault(mask,[])
   if not any(x[4]<=duty and x[5]<=dist+back and x[6]<=ids for x in arr):
    arr[:]=[x for x in arr if not(duty<=x[4] and dist+back<=x[5] and ids<=x[6])];arr.append(r)
   if ret>end or len(seq)>=5:return
   for i,j in enumerate(jobs):
    bit=1<<i
    if mask&bit or not set(j['skills'])<=skills:continue
    leg=travel[site][j['site']];arrival=now+leg;service=None
    for lo,hi in sorted(j['windows']):
     t=max(arrival,lo)
     if t+j['duration']<=hi:service=t;break
    if service is None:continue
    finish=service+j['duration']
    if finish+travel[j['site']][c['base']]>end:continue
    walk(seq+(i,),mask|bit,finish,j['site'],starts+(service,),dist+leg)
  walk((),0,start,c['base'],(),0)
  routes.append([r for opts in per.values() for r in opts])
 # Keep a Pareto frontier in peak duty, travel, and route-list lexicographic order.
 states={(0,0):[(0,0,())]}
 for ci,opts in enumerate(routes):
  nxt={}
  for (used,chg),vals in states.items():
   for peak,dist,chosen in vals:
    for r in opts:
     mask=r[0]
     if used&mask:continue
     newmask=used|mask;add=sum(1 for i in r[1] if jobs[i]['preferred'] is not None and jobs[i]['preferred']!=crews[ci]['id'])
     key=(newmask,chg+add);cand=(max(peak,r[4]),dist+r[5],chosen+(r,));seqkey=tuple(x[6] for x in cand[2]);arr=nxt.setdefault(key,[])
     if not any(x[0]<=cand[0] and x[1]<=cand[1] and tuple(y[6] for y in x[2])<=seqkey for x in arr):
      arr[:]=[x for x in arr if not(cand[0]<=x[0] and cand[1]<=x[1] and seqkey<=tuple(y[6] for y in x[2]))];arr.append(cand)
  states=nxt
 def value(mask):return sum(jobs[i]['value'] for i in range(n) if mask>>i&1)
 best123=None;tied=[]
 for (mask,chg),vals in states.items():
  q=(-value(mask),-mask.bit_count(),chg)
  if best123 is None or q<best123:best123=q;tied=[mask]
  elif q==best123:tied.append(mask)
 essential=(1<<n)-1
 for m in tied:essential &=m
 final=None;chosen=None
 for (mask,chg),vals in states.items():
  if (-value(mask),-mask.bit_count(),chg)!=best123:continue
  for peak,dist,rs in vals:
   seqs=tuple(r[6] for r in rs);key=(peak,dist,seqs)
   if final is None or key<final:final=key;chosen=(mask,rs)
 mask,rs=chosen;out=[]
 for crew,r in zip(crews,rs):out.append([crew['id'],[[jobs[i]['id'],t] for i,t in zip(r[1],r[2])],r[3]])
 return {'score':[-best123[0],-best123[1],best123[2],final[0],final[1]],'routes':out,
 'unserved':sorted(jobs[i]['id'] for i in range(n) if not(mask>>i&1)),
 'essential':sorted(jobs[i]['id'] for i in range(n) if essential>>i&1)}

json.dump([dispatch(r) for r in json.load(sys.stdin)],sys.stdout)
