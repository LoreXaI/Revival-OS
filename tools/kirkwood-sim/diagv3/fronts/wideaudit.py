"""Verify longer growth horizons and replay the recorded order."""
from pathlib import Path
import sys
import re
import json

import review as v
from review import check
from interreview import growth, percentiles
from wide import ARMS

def summarize(data):
    rows=[]
    for idx,record in enumerate(data['orders']):
        ext=record['ext']
        check(record['pins']['zImage']==data['build']['kernel'],'image')
        check(ext==data['orders'][0]['ext'],'same layout')
        check([r['id'] for r in record['runs']]==list(range(len(ARMS)))[::1-2*idx],'reverse')
        for r in record['runs']:
            a=v.reduce_arm(r,ext)
            k=r['id']
            span=r['span']
            check(ARMS[k]==(a['md'],a['region'],a['mode'],a['policy'],span),'mode')
            check(a['clean'] and not a['outside_sectors'] and not a['after_choice_mismatch'],'isolation')
            check(r['growth']==[4096//span,4128] and a['future']==64,'marker')
            check(len(r['read_us'])==512,'length')
            series=growth(r,ext,span)
            for w in series:
                if r['policy'] in (3,4):
                    pattern=(0,2,1,3) if r['policy']==3 else (0,1,2,3)
                    selection=[q[0] for q in w['md'] if q[0]%(span//4)==0]
                    check(selection==[x*(span//4) for x in pattern],'emission order')
            s=a['scsi']
            rows.append(dict(order=idx,id=k,span=span,policy=a['policy'],region=a['region'],
                grants=len(series),both=sum(len({e[2] for e in w['md']})==2 for w in series),
                scsi_grants=sum(len(w['scsi']) for w in series),md_grants=sum(len(w['md']) for w in series),
                counts=a['counts'],first=series[0],phase=s['phase'],both_ns=s['useful_both_ns'],
                union_ns=s['useful_union_ns'],latency_us=percentiles(r['read_us'][256:]),
                busy_ticks=r['ticks'],duration_ns=r['duration_ns'],cpu_ns=r['cpu_ns']))
    check(len(rows)==32,'total')
    return dict(rows=rows,fit=False,scope='32 MiB useful, 16 MiB granted, 64 pages unused; guest only')

def load(path):
    d=v.extract(path)
    spans=re.findall(r'(?m)^SPAN (\d+)$',(path/'console').read_text())
    for r,h in zip(d['runs'],spans,strict=True):
        r['span']=int(h)
    return d

def main(folder,args):
    raw=folder/'wide-events.json'
    result=folder/'wide.json'
    if args:
        build=json.loads(Path(args[0]).read_text())
        data=dict(build=build,orders=[load(Path(p)) for p in args[1:]])
        result.write_text(v.dump(summarize(data)))
        raw.write_text(json.dumps(data,separators=(',',':'),sort_keys=True)+'\n')
    else:
        check(v.dump(summarize(json.loads(raw.read_text())))==result.read_text(),'result')

if __name__=='__main__':
    main(Path(sys.argv[1]),sys.argv[2:])
