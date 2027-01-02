"""One observation per completed MiB after the first. Frequency bands include intentional breaks."""
from matrix import *
from math import ceil
def latency(a):
 t=a['delivery_ns']
 x=[(y-z)/1e6 for z,y in zip(t,t[1:])]
 assert len(x)==263 and sorted(x)[ceil(.99*len(x))-1]==a['p99_ms']
 a['median_ms']=statistics.median(x)
 a['N']=len(x)
 for k in (50,100,200,350):a[str(k)]=sum(v>=k for v in x)
 a['positions']=[(i,round(v,2)) for i,v in enumerate(x,2) if v>=50]
def fmt(x):return f'{x:.2f}'.replace('.',',')
keys=['MiB_s','first_ms','median_ms','p95_ms','p99_ms','max_ms']
if __name__=='__main__':
 for r in old+g+e:latency(r)
 for n in range(1,11):
  p='P'+str(n)
  a=profile(g,n) or profile(old,n)
  b=profile(e,n)
  sep=lambda items:' / '.join(items)
  v=[sep([fmt(max(r[k] for r in rows) if k=='max_ms' else avg(rows,k)) for rows in [a,b]]) for k in keys]
  x,y=avg(a,'p99_ms'),avg(b,'p99_ms')
  delta=f'{y-x:+.2f} ({100*(y/x-1):+.1f}%)'.replace('.',',')
  aa=fmt(max(r['p99_ms'] for r in a)-min(r['p99_ms'] for r in a)) if len(a)>1 else '—'
  freq=[sep([str(sum(r[k] for r in rows)) for rows in (a,b)]) for k in ['N','50','100','350']]
  print('| '+' | '.join([p]+v+[delta,aa]+freq)+' |')
 print()
 for series,rows in [('G512-1',old),('G512-2',g),('E256',e)]:
  for a in rows:
   print('| '+' | '.join([series,a['test']]+[fmt(a[k]) for k in keys]+[', '.join(f'{i} ({v:.2f})' for i,v in a['positions']) or '—'])+' |')
