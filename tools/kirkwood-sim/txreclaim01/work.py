"""Frozen cost sensitivities and references, no fitting."""
import json
from hashlib import sha256
from pathlib import Path
import sys


def report(e):
    obs=json.loads((e/'observed.json').read_bytes())
    if obs['exclusive_order'] != ['empty','E','T','ET','R','ER','TR','ETR']:
        raise ValueError('mask')
    t0=obs['t0_85']['02']
    d=obs['ge0_diag']
    result={}
    for name,obj,ns in [('GE0_OBS',d,d['duration_ns']),
                        ('T0_85_02',t0,t0['metrics']['duration_ns'])]:
        irq,poll=(a['exclusive'] for _,a in sorted(obj['causes'].items()))
        guard=sum(i[4]+i[6] for i in (irq,poll))
        # Neither total is an estimate of suppressed IRQ.
        counts={'irq_TX_only':sum(irq[1:4]),'irq_E_only':irq[1],
                'main_RX_without_E':guard,'irq_ET_no_RX':irq[3]}
        def costs(n):
            return {str(ns_each):round(n*ns_each*100/ns,6)
                    for ns_each in (100,500,1000,2000,4000,8000)}
        result[name]=dict(ns=ns,counts=counts,
            hypothetical_cpu_points_by_ns={k:costs(n) for k,n in counts.items()})
    result['GE0_OBS']['kick_inclusive_share_pct']=round(
        100*d['kick_ns_inclusive']/d['duration_ns'],6)
    src=e.parents[1]/'eth06/turn84-v1/plateau-84a.json'
    data=src.read_bytes()
    tx=json.loads(data)['rows'][4]['tx']
    seg=tx['tcp']['data_segs_out']
    rate=tx['body_MiB_s']
    if seg!=185396 or round(rate,2)!=112.12:
        raise ValueError('84a')
    result['84a']=dict(sha256=sha256(data).hexdigest(),
        source='8500f9270a5e1c3df9141e954e0de927c3dc72ab',data_segs_out=seg,
        MiB_s=rate,payload_KiB_per_250us=rate*1024/4000,
        segments_per_250us=seg*rate/256/4000)
    return result


if __name__=='__main__':
    print(json.dumps(report(Path(sys.argv[1]).resolve()),sort_keys=True,indent=2))
