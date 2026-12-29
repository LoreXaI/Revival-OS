"""Accounting replay. Python 3.10+, no network, hardware or third-party modules."""
from pathlib import Path
import json, math, statistics as st
M=1048576
def check(ok):
    if not ok: raise ValueError('inconsistent observation')
def costs(t,dose):
    check(len(t)==8 and min(t)>=0)
    return dict(busy=(sum(t)-t[3]-t[4])*10/dose,softirq=t[6]*10/dose,
                user_plus_system=(t[0]+t[1]+t[2])*10/dose,span=sum(t)*10/dose)
def replay(x):
    eth={}
    for r in x['eth']:
        if '-solo-' not in r['id']: continue
        _,first,last,drain=r['time']
        check(r['size_B']==256*M and first<last<=drain)
        rate=256e9/(last-first)
        group,=[g for g in x['groups'] if [r['id']]==g['ids']]
        check(math.isclose(group['body_MiB_s'],rate))
        eth[r['role']+'_'+r['port']]=dict(**costs(r['nas_ticks'],256),process=r['cpu_ns']/256e6,
            application=1000/rate,rate=rate,drain_rate=256e9/(drain-first),retx=r['retx'])
    check(len(eth)==4)
    mc={k:[a['cpu_ns']*M/a['logical_B']/1e6 for a in x['copy_4K'] if a['operation']==k] for k in ['reuse','copy']}
    mc['sustain_cpu']=st.median(v[1] for v in x['sustain_samples'])/512e6
    mc['sustain_elapsed']=st.median(v[0] for v in x['sustain_samples'])/512e6
    check(round(1000/mc['sustain_elapsed'],3)==x['copy_sustained']['logical_MiB_s'])
    def subset(dataset,variant,amount):
        return [r for r in x[dataset] if r['variant']==variant and r['payload_B']==amount*M]
    def saving(dataset,amount):
        return [a['cpu_ns']-b['cpu_ns'] for a,b in zip(subset(dataset,'stock',amount),subset(dataset,'direct',amount),strict=True)]
    check(all(r['verified'] for k in ('net','net24') for r in x[k]))
    residue,=saving('net',1)
    mc['stock_minus_direct']={k:(6*int(st.median(saving(k,8)))+residue)/49e6 for k in ('net','net24')}
    direct1,=subset('net','direct',1)
    direct8=subset('net','direct',8)
    # Sensitivity only. The older cohort has one 1-MiB run, six 8-MiB runs.
    shift={k:(st.median(z[k] for z in direct8)/8-direct1[k])*48/49e6 for k in ('cpu_ns','wall_ns')}
    layouts={c['read_KiB']:c for c in x['layout']}
    check(len(x['layout'])==2 and set(layouts)=={1024,8192})
    for n,r in layouts.items():
        check(r['af_alg_input_B']==98*M+240*r['reads'] and r['gather_B']==122816*r['reads'])
        check(r['wipe_B']==122912*r['reads'] and r['cbc']==r['ecb']==(441 if n==1024 else 423))
    rows=[]
    check([r['v'] for r in x['service']]==['REF','CTR','U8','U8','CTR','REF'])
    for j,r in enumerate(x['service']):
        v=r['v']
        tx=x['isolated'][v][j//3]
        check(tx['order']==j//3 and r['depth']==1 and r['read_B']==[8*M]*6+[M])
        check(r['user_ticks']+r['kernel_ticks']==r['worker_ticks'])
        spent=costs(r['global_ticks'],49)
        check(math.isclose(spent['busy'],r['busy_wide_ms_MiB']))
        dt=r['app_ns']/49e6
        check(math.isclose(dt*r['MiB_s'],1000) and r['tcp_delta']['total_retrans']==r['retransmits'][0])
        w=r['worker_ticks']*10/49
        check(math.isclose(w,r['worker_ms_MiB']))
        t=tx['wall_ms_MiB']
        c=tx['cpu_ms_MiB']
        ds=r['delays_ns']
        check(len(ds)==7 and all(sum(d[k] for k in ('pre_submit','to_header','header_to_drain','drain_to_recv','to_sink'))==d['total'] for d in ds))
        check(sum(d['total'] for d in ds)+r['end_after_sink_ns']==r['app_ns'])
        header=sum(d['to_header'] for d in ds)/49e6
        pump=sum(d['header_to_drain'] for d in ds)/49e6
        mean_wall=st.mean(a['wall_ms_MiB'] for a in x['isolated'][v])
        hidden=sum(min(a['header_to_drain'],mean_wall*1e6*b/M) for a,b in zip(ds[:-1],r['read_B'][1:]))/49e6
        check(abs(hidden-r['hidden_ns']/49e6)<1/49e6)
        gap=w-c
        other=(dt-w)-(t-c)
        check(math.isclose(dt-t,gap+other))
        fixed=dt-hidden-t
        check(math.isclose(fixed,(header-t)+(dt-header-pump)+(pump-hidden)))
        rows.append(dict(v=v,elapsed=dt,isolated=t,worker=w,process_isolated=c,delta_process=gap,
            delta_elapsed=dt-t,delta_nonprocess_mixed=other,
            preheader=header,post_and_edges=dt-header,transit=pump,other_edges=dt-header-pump,
            hidden_hypothesis=hidden,preheader_minus_isolated=header-t,transit_remaining=pump-hidden,
            residual_model_same_order=fixed,residual_model_mean_isolated=dt-hidden-mean_wall,
            residual_with_either_isolated=[dt-hidden-a['wall_ms_MiB'] for a in x['isolated'][v]],
            residual_model_minus_cpu_delta=fixed-gap,ideal_rate=1000/(dt-hidden),
            worker_truncation_only_lt=20/49,worker_extra_span_max_ms_MiB=sum(max(r["worker_bounds_ns"][k]) for k in ("pre_ns","post_ns"))/49e6,
            worker_user=r['user_ticks']*10/49,worker_system=r['kernel_ticks']*10/49,
            global_wider=spent,global_span_s=spent['span']*49/1000,global_pre_s=[k/1e9 for k in r['pre_wide_ns']],
            global_post_s=[k/1e9 for k in r['post_wide_ns']],retx=r['retransmits'],
            full_header_median=st.median(a['to_header'] for a in ds[:-1])/8e6,tail_header=ds[-1]['to_header']/1e6,
            copy_proxy_cpu_points=mc['sustain_cpu']*r['MiB_s']/10,
            ge0_process_plus_copy_proxy=eth['tx_ge0']['process']+mc['sustain_cpu']))
    changes={}
    for source,dest in (("REF","CTR"),("CTR","U8")):
        changes[source+"_to_"+dest]=[
            {k:b[k]-a[k] for k in ("user_ticks","kernel_ticks","worker_ticks")}
            for a,b in zip([r for r in x['service'] if r['v']==source],
                           [r for r in x['service'] if r['v']==dest],strict=True)]
    return dict(tick_deltas=changes,unit='ms/MiB unless marked; rate MiB/s; assumptions in README.md',eth=eth,copy=mc,rows=rows,
                old_direct_8vs1_sensitivity_ms_MiB=dict(cpu=shift['cpu_ns'],elapsed=shift['wall_ns']))
if __name__=='__main__':
    print(json.dumps(replay(json.loads(Path(__file__).with_name('inputs.json').read_text())),indent=2,sort_keys=True))
