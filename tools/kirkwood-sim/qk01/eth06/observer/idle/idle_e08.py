# SPDX-License-Identifier: GPL-3.0-or-later
"""Compare descriptive F0 spans without pairing boots or calibrating CPU."""
import json
from hashlib import sha256
from pathlib import Path
import sys
from . import replay, storage_cost
from ..protocol import ordinary


NEW = "3511e697c52d790a5746d660e9d4b05807bfae9cadec1a71b10a108a642898f7"
OLD = "89ed63bff9dd7d2259b22e0f2d28e299d64fd6b99361cf0fbf56700f04735dcb"
GUEST = "9e139fb4674917e683c08063dcd76867929229f86eff3faf9035d97bb07d874c"


def compare(new,old,guest):
    need = storage_cost.need
    need(new['schema']=='sys01-ordinary-storage-v1' and new['physical'] is True
         and all(new[k] is False for k in ('paired','timing_eligible','fit_allowed'))
         and new['profile'] in ('standby','spinning') and new['tick_ns']==ordinary.TICK
         and new['p1_sha256']=='f84e7320300dc3f706383d9da3c0f14327514caa1ff747437447821bc6e63794',
         'physical scope')
    previous = ordinary.report(old)
    need(new['cases'].keys()==previous.keys(),'missing case')
    actual = {k:ordinary.summarize(v,k!='ord-1') for k,v in new['cases'].items()}
    storage_cost.report(guest)
    comparable = new['profile']=='standby'
    result=dict(fit_allowed=False,paired=False,timing_eligible=False,
                profile=new['profile'],spans=actual,stock=previous['ord-1'],
                standby_guest_phases={}, descriptive_difference=None)
    for name in ('stock','reference'):
        task_bins,_=replay.playback(guest['cases'][name])
        if name=='reference' and not comparable:
            continue
        physical=(previous if name=='stock' else actual)['ord-1']
        target=[physical[w]['task_creations'] for w in ('quiet','tail')]
        result['standby_guest_phases'][name]=dict(target=target,**replay.phase(task_bins,*target))
    if comparable:
        result['descriptive_difference']={
            w:{k:actual['ord-1'][w][k]-previous['ord-1'][w][k]
               for k in ('busy_ticks','task_creations')}
            for w in previous['ord-1']}
    return result


if __name__=='__main__':
    new,old,guest=map(Path,sys.argv[1:])
    for source,digest in ((new,NEW),(old,OLD),(guest,GUEST)):
        storage_cost.need(sha256(source.read_bytes()).hexdigest()==digest,'source')
    print(json.dumps(compare(*(json.loads(p.read_bytes()) for p in (new,old,guest))),
                     sort_keys=True,indent=2))
