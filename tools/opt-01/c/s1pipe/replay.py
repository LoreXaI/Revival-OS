#!/usr/bin/env python3
"""S1-PIPE. Offline, no socket. All times integral ns unless marked."""
import json, statistics as stats
from pathlib import Path
base=Path(__file__).parent
def check(ok,why):
    if not ok: raise ValueError(why)
M=2**20
def tx_cases(lines):
    check(lines[0]=='S1V1 tx 49 100' and len(lines)==18 and lines[-1].startswith('DONE 8 '),'TX shape')
    result={k:[] for k in ('REF','CTR','U4','U8')}
    for i,nom in enumerate(['REF','CTR','U4','U8','U8','U4','CTR','REF']):
        tag,order,pos,name,*rest=lines[2*i+1].split()
        check((tag,int(order),int(pos),name)==('ROW',i//4,i%4,nom),'TX order')
        _,cpu,wall,lo,hi,*_=map(int,rest)
        tag,*ns=lines[2*i+2].split()
        ns=list(map(int,ns))
        check(tag=='NS' and len(ns)==49 and min(ns)>0 and 0<=wall-sum(ns)<1000000 and hi>lo,'TX time')
        result[name].append(dict(order=int(order),wall_ms_MiB=wall/49e6,cpu_ms_MiB=cpu/49e6,
            throughput=49e9/wall,global_ticks=hi-lo,median_ms=stats.median(ns)/1e6,
            p95_ms=sorted(ns)[46]/1e6,max_ms=max(ns)/1e6,above70_positions=[i for i,n in enumerate(ns,1) if n>70e6]))
    return result

def demand(s,r,d,total):
    check(len(s)==len(r)==len(d) and all(0<=a<=b<=c<=total for a,b,c in zip(s,r,d)),'timeline')
    times={}
    for col,w in [(s,1),(r,-1)]:
        for t in col: times[t]=times.get(t,0)+w
    t0=q=0
    occ={}
    for t,delta in sorted(times.items()):
        if t>t0: occ[q]=occ.get(q,0)+t-t0
        q+=delta
        check(q>=0,'negative depth')
        t0=t
    occ[0]=occ.get(0,0)+total-t0
    check(q==0 and sum(occ.values())==total and sum(k*v for k,v in occ.items())==sum(r)-sum(s),'occupancy')
    return dict(occupancy_ns=occ,peak=max(occ),mean=(sum(r)-sum(s))/total,
                pct_ge2=sum(v for k,v in occ.items() if k>=2)*100/total,
                pct_ge4=sum(v for k,v in occ.items() if k>=4)*100/total,
                pct_exact4=occ.get(4,0)*100/total,
                max_recv_to_delivery_ms=max(c-b for b,c in zip(r,d))/1e6)

def metrics(row):
    x=demand(row['submit_ns'],row['recv_ns'],row['delivery_ns'],row['app_ns'])
    check(x['peak']==row['peak_reads'],'peak mismatch')
    return dict(x,id=row['id'],cap_B=row['cap_B'],throughput=row['MiB_s'],max_gap_ms=row['max_gap_ns']/1e6,
                retx=[row['tcp'][k]['total_retrans'] for k in ('nas','pc')],order=row['recv_order'],
                worker_ms_MiB=row['worker']['worker_ms']/49)
def guest(row):
    x=demand(*[[z[j] for z in row['reads']] for j in (2,3,4)],row['duration_ns'])
    return dict(x,mode=row['mode'],cap_KiB=row['cap_KiB'])

def optimistic(pump,weights,app,wall_ns_mib,q,credit=None):
    """Fixed intervals. At most the next transformation can overlap each transit.
    No accelerated chain, no savings for response n-1 (last) or serial demand.
    Optional credit is a hypothetical amount already queued at uniform rate.
    """
    check(q in (1,2,4) and len(weights)==len(pump)>0 and all(t>=0 for t in pump)
          and sum(pump)<app and wall_ns_mib>0,'geometry')
    if credit is None:
        pairs=[min(t,wall_ns_mib*n) for t,n in zip(pump[:-1],weights[1:])]
    else:
        check(credit>=0,'bytes')
        pairs=[min(t*min(1,credit/(m*M)),wall_ns_mib*n) for t,m,n in zip(pump[:-1],weights[:-1],weights[1:])]
    delta=sum(pairs) if q>1 else 0
    return dict(hidden_ms_MiB=delta/49e6,max_saved_pct=100*delta/app,
                max_gain_pct=100*delta/(app-delta),rate_ceiling_MiB_s=49e9/(app-delta))
def serial(row,cost):
    check(row['depth']==1 and sum(row['read_B'])==49*M,'not QD1 49 MiB')
    n=row['app_ns']
    spans=row['delays_ns']
    keys='pre_submit to_header header_to_drain drain_to_recv to_sink'.split()
    check(len(spans)==len(row['read_B']) and all(min(s[k] for k in keys)>=0 and
          sum(s[k] for k in keys)==s['total'] for s in spans),'partition')
    parts={k:sum(s[k] for s in spans) for k in keys}
    parts['end']=n-sum(parts.values())
    check(parts['end']>=0 and parts['end']==row.get('end_after_sink_ns',parts['end']),'invalid tail')
    pump=[z['header_to_drain'] for z in spans]
    weights=[x/M for x in row['read_B']]
    model={str(q):optimistic(pump,weights,n,cost*1e6,q) for q in (1,2,4)}
    for cap in (128,512,1024,2048):
        model['QD2_'+str(cap)+'KiB']=optimistic(pump,weights,n,cost*1e6,2,cap*1024)
    # Smallest whole KiB per transition in the uniform-rate scenario.
    lo,hi=0,max(row['read_B'])//1024
    while lo<hi:
        mid=(lo+hi)//2
        if optimistic(pump,weights,n,cost*1e6,2,mid*1024)['max_gain_pct']>=2:
            hi=mid
        else:
            lo=mid+1
    needed=lo if model['2']['max_gain_pct']>=2 else None
    return dict(min_KiB_for_2pct_uniform=needed,ms_MiB={k:v/49e6 for k,v in parts.items()},elapsed_ms_MiB=n/49e6,tx_service_ns=None,
                worker_ms_MiB=row['worker_ms_MiB'],global_wider_ms_MiB=row['busy_wide_ms_MiB'],
                throughput=row['MiB_s'],retx=row['retransmits'],model=model)
def build():
    raw=base/'input'
    def read(name):return json.loads((raw/name).read_text())
    tx=tx_cases((raw/'tx.txt').read_text().splitlines())
    v=read('b1.json')
    spans=[]
    prev=0
    for i,(a,b,c) in enumerate(zip(v['submit_ns'],v['recv_ns'],v['delivery_ns'],strict=True)):
        pr=v['proxy']
        spans.append(dict(pre_submit=a-prev,to_header=pr['submit_to_header_ns'][i],header_to_drain=pr['header_to_drain_ns'][i],
                          drain_to_recv=pr['drain_to_recv_ns'][i],to_sink=c-b,total=c-prev))
        prev=c
    b1=dict(depth=v['peak_reads'],app_ns=v['app_ns'],delays_ns=spans,read_B=[M]*49,
            worker_ms_MiB=v['worker']['worker_ms']/49,busy_wide_ms_MiB=v['system_wider']['busy_ns']/49e6,
            MiB_s=v['MiB_s'],retransmits=[v['tcp'][s]['total_retrans'] for s in ('nas','pc')])
    ordinary=[metrics(r) for r in read('ordinary.json')]
    arms=[guest(r) for r in read('guest.json')]
    def model(r,k):return serial(r,stats.mean(a['wall_ms_MiB'] for a in tx[k]))
    output=dict(physical_isolated=tx,physical_ordinary=ordinary,guest_ordinary=arms,
                B1=model(b1,'REF'),phy01=[model(r,'REF') for r in read('history.json')])
    if (raw/'service.json').exists():
        rows=read('service.json')
        check([r['v'] for r in rows]==['REF','CTR','U8','U8','CTR','REF'] and len({r['seal'] for r in rows})==6,'order')
        check(all(r['read_B']==[8*M]*6+[M] for r in rows),'dose')
        output['service']=[dict(model(r,r['v']),v=r['v'],seal=r['seal'],cesa_irq_window=r['cesa_irqs'],worker_ticks=r['worker_ticks'],worker_bounds=r['worker_bounds_ns'],peak_ms=r['p95_max_ms'],
                            pre_ns=r['pre_wide_ns'],post_ns=r['post_wide_ns']) for r in rows]
        for obs,src,edge in zip(output['service'],rows,read('tcp.json'),strict=True):
            check(edge['profile']==obs['v'] and edge['seal']==src['seal'],'TCP identity')
            a,b=edge['nas']
            deltas={k:b[k]-a[k] for k in ('busy_time','total_retrans','rwnd_limited','sndbuf_limited')}
            check(min(deltas.values())>=0 and deltas['total_retrans']==obs['retx'][0],'TCP counters')
            obs['tcp_delta_us_except_retrans']=deltas
            obs['tcp_notsent_bytes_edges']=[x['notsent_bytes'] for x in (a,b)]
            obs['tcp_unacked_edges']=[x['unacked'] for x in (a,b)]
        output['comparisons']={}
        for src,dst in [('REF','CTR'),('CTR','U8'),('REF','U8')]:
            before,after=([r for r in output['service'] if r['v']==k] for k in (src,dst))
            output['comparisons'][src+'-'+dst]=[dict(
                isolated_1MiB_cpu_saved_ms_MiB=tx[src][j]['cpu_ms_MiB']-tx[dst][j]['cpu_ms_MiB'],
                worker_saved_ms_MiB=x['worker_ms_MiB']-y['worker_ms_MiB'],
                global_wider_saved_ms_MiB=x['global_wider_ms_MiB']-y['global_wider_ms_MiB'],
                elapsed_saved_ms_MiB=x['elapsed_ms_MiB']-y['elapsed_ms_MiB'],
                phase_saved_ms_MiB={k:v-y['ms_MiB'][k] for k,v in x['ms_MiB'].items()})
                for j,(x,y) in enumerate(zip(before,after,strict=True))]
    return output
if __name__=='__main__':
    print(json.dumps(build(),indent=2,sort_keys=True))
