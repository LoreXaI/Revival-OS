# SPDX-License-Identifier: GPL-3.0-or-later
"""Link the portable evidence and check the private, unwrapped target files."""
from pathlib import Path
import json
import sys
import math
from .variants import MODES, require
from .md import digest
from .reduce import KEYS, LONG

HERE=Path(__file__).parent
def images(root):
    d=root/'target'
    result={}
    for line in (d/'SHA256SUMS').read_text().splitlines():
        pin,name=line.split()
        require(digest(d/name)==pin,name)
        result[name]=[pin,(d/name).stat().st_size]
    require(len(result)==15 and len(set(result[m+'.modules'][0] for m in (*MODES,'return')))==1,'module set')
    require(len((d/'G512.modules').read_text().splitlines())==50,'inventory')
    for ext in ('.o','.zImage'):
        require(result['return'+ext]==result['G512'+ext],'rollback')
    return result

def summarize(r):
    c=r['counters']
    d=dict(member_reads=c[1]+c[4],sectors=c[3]+c[6],merges=c[2]+c[5],
           busy_ticks=c[0],grants=len(r['grants']) if r['grants'] is not None else None,
           bio=sum(r['bio_pages'].values()) if r['bio_pages'] is not None else None,
           worker_count=r['readers'],rpc=r.get('rpc',[None])[0])
    if 'after_117' in r:
        d.update(after_117=r['after_117'],openings=r['openings'],decision_workers=r['workers_at_decision'],
                 break_candidates=sum(x[0] not in 'T' and x[-1]%32==0 for x in r['breaks']))
    if 'gap_ns' in r:
        v=r['gap_ns']
        gaps=sorted(v[1:])
        d.update(rate=round(len(v)*1e9/sum(v),4),global_ms_MiB=round(c[0]*10/len(v),4),
                 first_ms=v[0]/1e6,p99_ms=gaps[math.ceil(.99*len(gaps))-1]/1e6,max_ms=gaps[-1]/1e6)
        if len(v)>32:
            d['last232']=round(232e9/sum(v[32:]),4)
    if 'peer_ns' in r:
        d.update(peer_max_ms=max(r['peer_ns'])/1e6)
    return d

def matrix(load,build):
    trial,md,cost,arm,guard,model=[load(k) for k in ('guest','md','cost','arm','guards','model')]
    result={}
    require(model['order']==list(MODES),'order')
    for i,m in enumerate(MODES):
        x=trial['modes'][m]
        obs=md['observations'][m]
        pins=x['test1']['kernel']
        require(x['large']['kernel']==pins and all(
            pins[Path(path).name]==pin for path,pin in obs['build']['sources'].items()),'instrumentation')
        obj=arm[m]['phase']
        require(obj['binary']==build[m+'.o'][0] and guard[m]['source']==obj['source'],'target')
        require(guard[m]['pressure']==36 and guard[m]['pair_levels']==(127 if m.endswith('-R') else 0),'guards')
        if m!='G512':
            require(arm[m]['patch']==(HERE/'patches'/(m+'.patch')).read_text(),'published diff')
        rows=x['test1']['rows']|x['large']['rows']
        require(set(rows)==set(KEYS+LONG),'doses')
        result[m]=dict(arm_text=obj['text'],arm_branches=obj['static_bcond'],
                       slots_264=cost[m]['ordered_264_MiB']['slots'],
                       guest={k:summarize(rows[k]) for k in KEYS+LONG},
                       observed={k:summarize(v) for k,v in x['record']['rows'].items()},
                       model={k:data['rows'][i] for k,data in model['factorial']['data'].items()})
    return dict(order=MODES,guest_units='ARM926, MiB/s, ms, busy HZ100, sectors 512 B, bio in [3968,4864)',
                simulated_columns=model['factorial']['columns'],rows=result,linked=build)

if __name__=='__main__':
    root=Path(sys.argv[1])
    print(json.dumps(matrix(lambda k:json.loads((root/(k+'.json')).read_text()),images(root)),
                     sort_keys=True,separators=(',',':')))
