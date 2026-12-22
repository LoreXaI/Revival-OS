# SPDX-License-Identifier: GPL-3.0-or-later
"""Use the existing pinned event decoder. No export of pid, host paths or raw data."""
from pathlib import Path
from statistics import median
import hashlib, json, re, sys
HERE=Path(__file__).resolve().parent
A1,INDEX,ARCH=map(lambda s: Path(s).resolve(),sys.argv[1:])
sys.path.insert(0,str(A1))
from web_census import read_trace, pinned, require, MANIFEST
def expected():
    # Order is birth order. A dash denotes no exec. The units are tasks.
    images=(['timeout/revival-discovery'] +
            '- - id mkdir flock cat ip awk hostname - grep - - awk - cat awk'.split() +
            ['readlink']*21+'grep - ls awk id - awk grep -'.split())
    nested={2:1,13:12,14:12,16:15,41:40,42:40,43:40,44:40,45:40}
    return [dict(index=i,parent=nested.get(i,0) if i else None,
                 images=name.split('/') if name!='-' else []) for i,name in enumerate(images)]

def extract(case,pins,spec):
    console=pinned(ARCH/case/'console',pins[0]).decode(errors='replace').replace('\r','')
    root,=re.findall(r'^ROOT supervise (\d+)$',console,re.M)
    marks=re.findall(r'^MARK (open|close) (\d+) \d+$',console,re.M)
    require([key for key, _ in marks]==['open','close'],'boundaries')
    start,stop=[int(t) for _,t in marks]
    rows,last=read_trace(pinned(ARCH/case/'events',pins[1]),int(root))
    require(last>=stop and abs(stop-start-300_000_000_000)<100_000_000,'span')
    launches=[p for p,v in rows.items() if 'revival-discovery' in v['execs']]
    require(len(launches)==19 and rows[launches[0]]['exit']<start,'pre-open')
    slots=[]
    for number,p in enumerate(launches):
        proc=rows[p]
        require(proc['execs']==['timeout','revival-discovery'] and proc['status']==0,'refresh')
        children={p:0}
        for k,r in rows.items():
            if r['parent'] in children:children[k]=len(children)
        reads=[k for k in children if rows[k]['execs']==['readlink'] and rows[k]['parent']==p]
        require(len(reads)==21 and all(rows[k]['status']==0 for k in reads),'fd reads')
        if not number:continue
        require(len(children)==len(spec),'worker count')
        require(start<proc['t']<proc['exit']<=stop,'refresh interval')
        for k,op in zip(children,spec):
            r=rows[k]
            require(children.get(r['parent'])==op['parent'] and r['execs']==op['images'],'topology')
            require(r['tag']=='F' and r['status']==0 and r['runtime_at']>=r['exit'],'complete task')
            require(start<r['t']<=r['exit']<=stop,'boundary task')
        slots.append([rows[k]['runtime'] for k in children])
    times=[rows[p]['t'] for p in launches[1:]]
    totals=[sum(col) for col in zip(*slots)]
    return dict(pins=pins,cycles=len(launches),pre_open_readlink=21,
                timed_cycles=len(slots),timed_readlink=len(slots)*21,
                task_count_incl_timeout=len(slots)*len(spec),guest_runtime_ns_sum=sum(totals),
                guest_readlink_runtime_ns_sum=sum(totals[18:39]),
                guest_awk_tcp_runtime_ns_sum=totals[17],guest_sum_ns_by_slot=totals,
                guest_interval_start_to_start_ns_median=median([b-a for a,b in zip(times,times[1:])]))

if __name__=='__main__':
    data=json.loads(pinned(INDEX,MANIFEST))
    spec=expected()
    out={case:extract(case,v['console_trace_sha256'],spec) for case,v in data['cases'].items()}
    assert len(out)==12
    print(json.dumps(dict(schema='discovery-offline-census-v1',cells=out,slots=spec,index_sha256=MANIFEST,
                          decoder_sha256=hashlib.sha256((A1/'web_census.py').read_bytes()).hexdigest()),
                     sort_keys=True, indent=2))
