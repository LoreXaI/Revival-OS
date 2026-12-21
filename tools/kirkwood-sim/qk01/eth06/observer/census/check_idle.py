# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify the public relative counters. Caller supplies the e08 standby and spinning files."""
from hashlib import sha256
import json
from pathlib import Path
import sys
from eth06.observer.protocol.ordinary import summarize,need,TICK

STANDBY='3511e697c52d790a5746d660e9d4b05807bfae9cadec1a71b10a108a642898f7'
SPINNING='c3d30739fde647cf40bab589f233fdfcf0bd196090d8933b68fa9534170e50ed'
REVIEW='5124d1e3008f6d7a087f01ea777a6582eb8bc0de5aa8bb5872dd878dc2346b6d'

def verified(path,pin):
    raw=Path(path).read_bytes()
    need(sha256(raw).hexdigest()==pin)
    return json.loads(raw)

def report(standby,spinning,review):
    need(review['same_boot'] and all(review[k] is False for k in ('paired','timing_eligible','fit_allowed')))
    results={}
    for profile,case in (('standby',standby),('spinning',spinning)):
        need(case['schema']=='sys01-ordinary-storage-v1' and case['profile']==profile
             and case['physical'] is True and case['tick_ns']==TICK and
             all(case[k] is False for k in ('paired','timing_eligible','fit_allowed')))
        need(case['p1_sha256']==standby['p1_sha256'] and set(case['cases'])=={'ord-1','cal-1','cal-2'})
        for tag,points in case['cases'].items():
            need(summarize(points,tag!='ord-1')==review[profile]['spans'][tag])
            edge=review[profile]['io'][tag]
            need(edge['block_delta_sectors']==[[0,0]]*3 and edge['inflight_at_edges']==[[0]*3]*2)
        _,a,_,b=case['cases']['ord-1']
        cpu=[v-u for u,v in zip(a['ticks'],b['ticks'],strict=True)]
        shell=[v-u for u,v in zip(a['shell'],b['shell'],strict=True)]
        span=dict(system_ticks=cpu,shell_ticks=shell,task_creations=b['tasks']-a['tasks'],
                  busy_ticks=sum(cpu[:3]+cpu[5:7]),lo_ns=b['lo']-a['hi']-TICK,
                  hi_ns=b['hi']-a['lo']+TICK)
        need(span==review[profile]['quiet_and_tail'] and sum(cpu)==1100)
        results[profile]=span
    return dict(spans=results,paired=False,timing_eligible=False,fit_allowed=False)

if __name__=='__main__':
    print(json.dumps(report(*(verified(f,p) for f,p in zip(sys.argv[1:],(STANDBY,SPINNING,REVIEW),
                                                        strict=True))),indent=2,sort_keys=True))
