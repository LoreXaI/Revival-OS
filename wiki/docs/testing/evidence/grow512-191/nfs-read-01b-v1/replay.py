"""Summarise the timings and before/after counters, retaining all pauses."""
import json, math
from pathlib import Path
def score(r):
    t=r['delivery_ns']
    if len(t)<2:
        return
    gap=[y-x for x,y in zip(t,t[1:])]
    assert min(gap)>0 and r['verified']
    size=len(t)
    sec=t[-1]/1e9
    m=r['members']
    reads=sum(m[k][0] for k in ('rd0','rd1'))
    sectors=sum(m[k][2] for k in ('rd0','rd1'))
    cpu=r['cpu']
    busy=sum(cpu[i] for i in [0,1,2,5,6,7])
    out=[r['test'],size,size/sec,(size-1)*1e9/(t[-1]-t[0]),t[0]/1e6,
         sorted(gap)[math.ceil(.99*len(gap))-1]/1e6,max(gap)/1e6,gap.index(max(gap))+2,
         reads,sectors/2048,sectors/(2*reads) if reads else None,
         busy*10/size,cpu[4]*10,r['tcp'],r['irq']]
    print(' '.join(str(round(x,2)) if isinstance(x,float) else str(x) for x in out))
    stalls=[(i,round(v/1e6,2)) for i,v in enumerate([t[0]]+gap,1) if v>=350000000]
    if stalls:print('>=350 ms',stalls[:10],len(stalls))
    if r.get("profile_verified"):
        print(r["dialect"],r["signing"],r["encryption"],round(r["daemon"]*10/size,2),"daemon ms/MiB")
    if r.get("cipher"):
        print(r["cipher"][0],"connect_ms",round(r["handshake_ns"]/1e6,2))
    if 'read' in r:
        rpc=r['read']
        assert r['cache']==0 and r['client_B']==size*2**20
        assert not rpc["errors"] and not rpc["extra_transmissions"] and r["advice"]=="ordinary"
        assert rpc["operations"]*r["bdi_kib"]==size*1024
        print('NFS',rpc['operations'],r['client_B']/1024/rpc['operations'],round(rpc['response_ms']/(1000*sec),2))
if __name__=='__main__':
    print("path MiB MiB/s rest first_ms p99_ms max_ms at_MiB reads disk_MiB KiB/read busy_ms/MiB wait_ms retrans IRQ")
    for row in json.loads(Path(__file__).with_name('data.json').read_text()):score(row)
