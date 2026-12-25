import json,sys
from collections import defaultdict

def rnd(a,b):
 q,r=divmod(a,b)
 return q+(2*r>b or (2*r==b and q%2==1))
def prefix(credits,d):
 if not d:return {k:0 for k in credits}
 if d==sum(credits.values()):return dict(credits)
 m=max(credits.values()); scale=4*m*m+1
 def counts(x):return {k:min(n,(2*n*x+scale)//(2*scale)) for k,n in credits.items()}
 lo,hi=0,scale
 while lo<hi:
  mid=(lo+hi)//2
  if sum(min(n,(2*n*mid+scale)//(2*scale)) for n in credits.values())>=d:hi=mid
  else:lo=mid+1
 lower=counts(lo-1); upper=counts(lo); remaining=d-sum(lower.values())
 for k in sorted(credits):
  if remaining and upper[k]>lower[k]:lower[k]+=1;remaining-=1
 return lower

def snapshot(events,query):
 seen,through=query; winners={}
 for i,e in enumerate(events[:seen]):
  old=winners.get(e['id'])
  if old is None or e['rev']>old[1]['rev']:winners[e['id']]=(i,e)
 selected=sorted(((i,e) for i,e in winners.values() if e['op']!='void' and e['at']<=through),key=lambda p:(p[1]['at'],p[0]))
 net={}; lots=[]; rejected=[]
 for _,e in selected:
  if e['op']=='capture':
   amount=e['amount']; p,q=e['rate']; total=rnd(amount*p,q); weights=e['weights']; den=sum(weights.values()); alloc={k:total*w//den for k,w in weights.items()}; left=total-sum(alloc.values())
   for k in sorted(weights,key=lambda k:(-(total*weights[k]%den),k))[:left]:alloc[k]+=1
   currency=net.setdefault(e['dst'],{})
   for k,v in alloc.items():currency[k]=currency.get(k,0)+v
   lots.append({'event':e,'remain':amount,'total':total,'alloc':alloc,'debited':{k:0 for k in alloc}})
  else:
   eligible=[l for l in lots if l['remain'] and l['event']['order']==e['order'] and l['event']['src']==e['src']]
   amount=e['amount']
   if sum(l['remain'] for l in eligible)<amount:rejected.append(e['id']);continue
   for l in eligible:
    if not amount:break
    used=min(amount,l['remain']);l['remain']-=used;amount-=used
    cap=l['event']; d=rnd(l['total']*(cap['amount']-l['remain']),cap['amount']); new=prefix(l['alloc'],d)
    for k,v in new.items():net[cap['dst']][k]-=v-l['debited'][k]
    l['debited']=new
 return {'net':net,'open':{l['event']['id']:l['remain'] for l in lots if l['remain']},'rejected':rejected}
json.dump([[snapshot(r['events'],q) for q in r['queries']] for r in json.load(sys.stdin)],sys.stdout)
