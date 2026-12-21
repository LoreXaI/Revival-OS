"""Confronto di intervalli host relativi in ns. Il file spans.json basta."""
import json
from pathlib import Path
src=json.loads(Path(__file__).with_name('spans.json').read_bytes())
def need(x):
 if not x: raise ValueError('inconsistent observation')
def bounds(a,b,windows):
 return [sum(a<=x<y<=b for x,y in windows),sum(a<y and x<b for x,y in windows)]
for group in src['series']:
 print(group['session'],'GET health full/touch, IRQ full/touch, dashboard started')
 for row in group['rows']:
  lo,x,y,hi=row['bracket']
  end=row['elapsed']
  need(lo<=x<=0<end<=y<=hi)
  need(row['dashboard_count']==sum(0<=a<end for a,b in row['dashboard']))
  for k,T in [('health',4000000000),('irq',1000000000)]:
   spans=row[k]
   need(all(a<b for a,b in spans) and all(c-a>=T-1 and b<=c for (a,b),(c,d) in zip(spans,spans[1:])))
  print(row['id'],*(bounds(0,end,row[k]) for k in ('health','irq')),row['dashboard_count'])
  if 'aa-05-' in row['id']:
   print('  gap45 ns',row['gap45'],'ticks',row['ticks'],'worker',row['worker_ticks'])
   for k in ('health','irq','dashboard'):
    s=row[k]
    print(' ',k,'bracket inner',bounds(x,y,s),'outer',bounds(lo,hi,s),'gap',bounds(*row['gap45'],s),'gap overlap ns',sum(max(0,min(b,row['gap45'][1])-max(a,row['gap45'][0])) for a,b in s))
