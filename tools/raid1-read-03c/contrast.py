"""Descriptive contrasts only. Never pool latency quantiles across requests."""
from pathlib import Path
import json
import sys
import statistics

def vm(d,k):
    lo,hi=d['vm'][k]
    return hi-lo

def measures(d):
    r=d['rc']
    return dict(p99=d['time_us']['p99'], maximum=d['time_us']['max'],
                MiB_s=d['guest_MiB_s'], cpu=d['busy_ticks_MiB'],
                reads=sum(v[0] for v in d['read_merge_sector']),
                direct=vm(d,'pgscan_direct'),background=vm(d,'pgscan_kswapd'),
                stalls=vm(d,'allocstall_normal')+vm(d,'allocstall_movable'),
                refault=vm(d,'workingset_refault_file'),used=r['used'],added=r['added'],
                windows=r['partial'],extra=r['direct_extra']+r['direct_insert'],
                prefix=r['direct_prefix'],fallback=r['direct_fallback'])

def compare(runs):
    rows=[]
    blocks=[]
    for group in ('cross','reverse'):
        a=[d for d in runs[group]['doses'] if d['service']=='nfs']
        rows.extend(a)
        for i in [0,3]:
            left,first,second,right=a[i:i+4]
            assert left['mode']==right['mode']==8 and {first['mode'],second['mode']}=={9,10}
            l=measures(left)
            r=measures(right)
            ref={k:(l[k]+r[k])/2 for k in l}
            contrasts={}
            for d in (first,second):
                m=measures(d)
                contrasts[str(d['mode'])]={k:round(m[k]-ref[k],5) for k in m}
            blocks.append(dict(boot=group,offset=i,midpoint=ref,delta=contrasts,
                               spread={k:round(abs(l[k]-r[k]),5) for k in l}))
    summary={}
    for mode in [8,9,10]:
        m=[measures(d) for d in rows if d['mode']==mode]
        summary[str(mode)]=dict(n=len(m),mean={k:round(statistics.mean(v[k] for v in m),4) for k in m[0]},
                              sum_extra_direct=sum(v['extra'] for v in m))
    return dict(nfs=summary,blocks=blocks,units='unweighted means of dose metrics, including p99_us and max_us; scans in pages, CPU busy ticks/MiB; each contrast subtracts mean of bracketing mode 8 doses; shared middle controls')
if __name__=='__main__':
    print(json.dumps(compare(json.loads(Path(sys.argv[1]).read_bytes())['runs']),indent=2,sort_keys=True))
