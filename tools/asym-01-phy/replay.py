#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""RX84. The receiver's markers are local, ordered, 64 KiB apart."""
import json
import sys
from pathlib import Path

RAM='base scan scan base'.split()
NET='full copy trunc splice splice trunc copy full'.split()

def require(ok, text):
    if not ok:
        raise ValueError(text)

def parse(row, expected):
    require(row['mode']==expected and row['mib']==256,'mode or dose')
    keys='reads shorts drains pipe_B changed_B cpu_ns user_us system_us first_ns elapsed_ns majflt'.split()
    require(all(type(row[k])==int and row[k]>=0 for k in keys),'counter')
    require(row['verified'] is (expected=='full'),'proof')
    require(not row['changed_B'],'sentinel')
    elapsed=row['elapsed_ns']
    require(elapsed and (row['cpu_ns'] or expected=='base'),'duration')
    gaps=row['gaps_ns']
    require(len(gaps)==4095 and all(type(g)==int and g>=0 for g in gaps),'markers')
    initial=elapsed-sum(gaps)
    require((initial>0 or (initial==0 and expected=="base")) and row['first_ns']<=initial,'origin')
    require((expected in NET)==(row['first_ns']>0),'first return')
    if expected in NET:
        require(row['reads']>=4096+row['shorts'],'short calls')
    else:
        require(not row['reads'] and not row['shorts'],'local')
    if expected=='splice':
        require(row['pipe_B']>0 and row['drains']>=4096,'splice')
    else:
        require(not row['pipe_B'] and not row['drains'],'pipe')
    ordered=sorted(gaps)
    stats={str(q):ordered[(q*len(gaps)-1)//100]/1e6 for q in (50,95,99,100)}
    return dict(mode=expected,elapsed_ms=elapsed/1e6,
                delivered_MiB_s=256e9/elapsed if expected in NET else None,
                steady_MiB_s=(4095/16)*1e9/sum(gaps) if expected in NET and sum(gaps) else None,
                full_match=row['verified'],timing_eligible=row['majflt']==0,
                process_ms_MiB=row['cpu_ns']/256e6,
                user_ms_MiB=row['user_us']/256000,system_ms_MiB=row['system_us']/256000,
                first_block_ms=initial/1e6,first_return_ms=row['first_ns']/1e6,
                gap_ms=stats,short_calls=row['shorts'],source_calls=row['reads'],
                drains=row['drains'])

def run(rows,order):
    require(len(rows)==len(order),'incomplete')
    return [parse(row,mode) for row,mode in zip(rows,order)]

def contrasts(rows):
    out={}
    for left,right in [('scan','base'),('full','copy'),('copy','trunc'),('splice','trunc')]:
        a,b=([r for r in rows if r['mode']==m] for m in (left,right))
        if not (a or b):
            continue
        require(len(a)==len(b)==2 and all(r['timing_eligible'] for r in a+b),'pair')
        out[left+'-'+right]=[x['process_ms_MiB']-y['process_ms_MiB'] for x,y in zip(a,b)]
    return out

def cpu(first,last,hz=100):
    require(len(first)==len(last)>=8 and hz==100,'stat')
    delta=[b-a for a,b in zip(first,last)]
    require(min(delta)>=0 and sum(delta[:8])>0,'nonmonotone')
    busy=sum(delta[i] for i in [0,1,2,5,6,7])
    return dict(busy_ticks=busy,frame_ticks=sum(delta[:8]),softirq_ticks=delta[6],
                iowait_ticks=delta[4],frame_busy_pct=100*busy/sum(delta[:8]),
                frame_ms_MiB=busy*1000/(hz*256))

if __name__=='__main__':
    data=json.loads(Path(sys.argv[1]).read_text())
    rows=run(data['rows'],RAM+NET)
    print(json.dumps(dict(rows=rows,process_delta_ms_MiB=contrasts(rows)),indent=2))
