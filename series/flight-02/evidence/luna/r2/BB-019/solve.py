import json,sys
from collections import defaultdict
from functools import cmp_to_key

def rnd(n,d):
 q,r=divmod(n,d)
 return q+int(2*r>d or (2*r==d and q%2==1))

def debit_counts(credits,D):
 if D<=0:return {x:0 for x in credits}
 if D>=sum(credits.values()):return dict(credits)
 names=sorted(credits);S=1<<256;lo=0;hi=S
 def count(x):return sum(min(n,(2*n*x+S)//(2*S)) for n in credits.values())
 while lo<hi:
  m=(lo+hi)//2
  if count(m)>=D:hi=m
  else:lo=m+1
 x=lo;before=x-1
 base={name:min(n,(2*n*before+S)//(2*S)) for name,n in credits.items()}
 left=D-sum(base.values());cand=[]
 for name,n in credits.items():
  k=base[name]+1
  if k<=n:cand.append(((2*k-1,2*n),name))
 def cmp(a,b):
  v=a[0][0]*b[0][1]-b[0][0]*a[0][1]
  return (v>0)-(v<0) or ((a[1]>b[1])-(a[1]<b[1]))
 cand.sort(key=cmp_to_key(cmp))
 for _,name in cand[:left]:base[name]+=1
 return base

def snapshot(events,query):
 seen,through=query;winners={}
 for pos,e in enumerate(events[:seen]):
  old=winners.get(e['id'])
  if old is None or e['rev']>old[0]['rev']:winners[e['id']]=(e,pos)
 records=sorted(((e,pos) for e,pos in winners.values() if e['op']!='void' and e['at']<=through),key=lambda ep:(ep[0]['at'],ep[1]))
 net=defaultdict(dict);lots={};rejected=[]
 for e,pos in records:
  if e['op']=='capture':
   A=e['amount'];p,q=e['rate'];T=rnd(A*p,q);weights=e['weights'];tot=sum(weights.values());shares={};rem=[];used=0
   for name,w in weights.items():
    z,r=divmod(T*w,tot);shares[name]=z;used+=z;rem.append((r,name))
   for _,name in sorted(rem,key=lambda z:(-z[0],z[1]))[:T-used]:shares[name]+=1
   currency=e['dst'];bucket=net[currency]
   for name,value in shares.items():bucket.setdefault(name,0);bucket[name]+=value
   lots[e['id']]={'event':e,'pos':pos,'A':A,'F':0,'shares':shares,'currency':currency,'paid':{name:0 for name in shares}}
  elif e['op']=='refund':
   amount=e['amount'];candidates=[lot for lot in lots.values() if lot['F']<lot['A'] and lot['event']['order']==e['order'] and lot['event']['src']==e['src']]
   candidates.sort(key=lambda l:(l['event']['at'],l['pos']))
   if sum(l['A']-l['F'] for l in candidates)<amount:rejected.append(e['id']);continue
   for lot in candidates:
    used=min(amount,lot['A']-lot['F']);newF=lot['F']+used
    newD=rnd(sum(lot['shares'].values())*newF,lot['A']);new=debit_counts(lot['shares'],newD)
    for name in lot['shares']:net[lot['currency']][name]-=new[name]-lot['paid'][name]
    lot['F']=newF;lot['paid']=new;amount-=used
    if not amount:break
 openlots={key:lot['A']-lot['F'] for key,lot in lots.items() if lot['F']<lot['A']}
 return {'net':{c:dict(v) for c,v in net.items()},'open':openlots,'rejected':rejected}

def main():
 data=json.load(sys.stdin);json.dump([[snapshot(r['events'],q) for q in r['queries']] for r in data],sys.stdout)
if __name__=='__main__':main()
