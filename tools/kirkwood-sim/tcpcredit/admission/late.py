# SPDX-License-Identifier: GPL-3.0-or-later
"""Post-reserve sensitivity. Change only job eligibility on known lead traces."""
from dataclasses import replace
import json
from pathlib import Path
import sys
from .lab import Case
from .overlap import PHASES, judge, record
from ..overload.series import check, score, save


def replay(src):
    cases=json.loads((src/'lead/runs.json').read_text())
    out={}
    for name in ('plain','held','spaced'):
        for phase in PHASES:
            key=f'{name}/{phase}'
            c=Case('load',phase_us=phase,block_us=1800,ack_hold_us=0 if name=='plain' else 12000,
                   gap_slots=4 if name=='spaced' else 0)
            ref=cases[key]['ref']
            schedules={}
            for action in ('split','defer'):
                records=[]
                due=ref['background']['release_ns']
                for i in range(len(due)+1):
                    r=record(replace(c,action=action,skip_jobs=i),'ref','rack',[])
                    if not i or i==len(due):
                        baseline=cases[key][action+'0' if not i else 'ref']
                        check(all(baseline[k]==r[k] for k in r),'endpoint')
                    check(r['background']['used_ns']==ref['background']['used_ns'],'lost work')
                    check(r['background']['end'][:i]==ref['background']['end'][:i],'changed past')
                    records.append(dict(eligible_ns=due[i] if i<len(due) else None,
                        first=r['first'],later=r['later'],losses=r['bursts'],work=r['background'],
                        guard=score(ref,r),service=judge(ref,r),total_ns=r['horizon_ns']))
                schedules[action]=records
            out[key]=schedules
    return out


if __name__=='__main__':
    print(save(Path(sys.argv[2]),replay(Path(sys.argv[1]))))
